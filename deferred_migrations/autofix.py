from dataclasses import dataclass
from dataclasses import field

from django.apps import apps
from django.conf import settings
from django.core.management import CommandError
from django.db import models
from django.db.backends.base.base import BaseDatabaseWrapper
from django.db.migrations import swappable_dependency
from django.db.migrations.autodetector import MigrationAutodetector
from django.db.migrations.graph import MigrationGraph
from django.db.migrations.loader import MigrationLoader
from django.db.migrations.migration import Migration
from django.db.migrations.operations import AddConstraint
from django.db.migrations.operations import AddField
from django.db.migrations.operations import AddIndex
from django.db.migrations.operations import AlterConstraint
from django.db.migrations.operations import AlterField
from django.db.migrations.operations import AlterIndexTogether
from django.db.migrations.operations import AlterModelTable
from django.db.migrations.operations import AlterUniqueTogether
from django.db.migrations.operations import DeleteModel
from django.db.migrations.operations import RemoveConstraint
from django.db.migrations.operations import RemoveField
from django.db.migrations.operations import RemoveIndex
from django.db.migrations.operations import RenameField
from django.db.migrations.operations import RenameIndex
from django.db.migrations.operations import RenameModel
from django.db.migrations.operations import RunPython
from django.db.migrations.operations import RunSQL
from django.db.migrations.operations import SeparateDatabaseAndState
from django.db.migrations.operations.base import Operation
from django.db.migrations.operations.models import IndexOperation
from django.db.migrations.state import ModelState
from django.db.migrations.state import ProjectState
from django.db.migrations.utils import resolve_relation
from django.db.models import Field

from deferred_migrations.checks import PACKAGE
from deferred_migrations.eligibility import field_rename_problem
from deferred_migrations.eligibility import model_rename_problem
from deferred_migrations.eligibility import option_field_names
from deferred_migrations.operations import AddConstraintConcurrently
from deferred_migrations.operations import AddFieldConcurrently
from deferred_migrations.operations import AddIndexConcurrently
from deferred_migrations.operations import BackfillColumnSync
from deferred_migrations.operations import DeferredDeleteModel
from deferred_migrations.operations import DeferredRemoveField
from deferred_migrations.operations import DeferredRenameModel
from deferred_migrations.operations import InstallColumnSync
from deferred_migrations.operations import RemoveConstraintIfExists
from deferred_migrations.operations import SetNotNull
from deferred_migrations.safety.baselines import is_first_party
from deferred_migrations.safety.baselines import read_baseline
from deferred_migrations.safety.findings import Finding
from deferred_migrations.safety.names import table_name
from deferred_migrations.safety.rules import changes_schema
from deferred_migrations.safety.rules import foreign_key_drop_problem
from deferred_migrations.safety.rules import foreign_keys_dropped
from deferred_migrations.safety.rules import is_constant_default
from deferred_migrations.safety.rules import is_safe_to_rerun
from deferred_migrations.safety.rules import removed_model_name
from deferred_migrations.safety.rules import required_queue_dependency
from deferred_migrations.safety.walker import check_graph
from deferred_migrations.safety.walker import touched_model_keys


@dataclass
class FixReport:
    changed: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    fixed: set[tuple[str, str]] = field(default_factory=set)

    def lines(self, dry_run: bool) -> list[str]:
        prefix = "Would make deploy-safe" if dry_run else "Made deploy-safe"
        lines = [f"{prefix}: {change}" for change in self.changed]
        lines += self.notes
        lines += [finding.format() for finding in self.findings]

        if self.changed or self.findings:
            fixed, found = len(self.fixed), len(self.findings)
            migrations = "1 migration" if fixed == 1 else f"{fixed} migrations"
            findings = "1 finding needs" if found == 1 else f"{found} findings need"
            made = "would be made" if dry_run else "made"
            lines.append(f"{migrations} {made} deploy-safe; {findings} a manual fix (see the fixing-deploy-safety skill).")

        return lines


def expand_field_rename(operation: RenameField, field: Field) -> tuple[list[Operation], list[Operation]]:
    model_name, old_name, new_name = operation.model_name, operation.old_name, operation.new_name
    final = field.clone()
    follow_up: list[Operation] = [BackfillColumnSync(model_name, from_field=old_name, to_field=new_name, forwards_sql="{from}")]

    if field.null:
        added = AddField(model_name, new_name, final)
    elif is_constant_default(field):
        # PostgreSQL 11+ adds a column with a constant default without rewriting the table, and Django then drops the database default.
        added = AddField(model_name, new_name, final, preserve_default=True)
    else:
        nullable = field.clone()
        nullable.null = True
        added = AddField(model_name, new_name, nullable)
        follow_up.append(SetNotNull(model_name, new_name, final))

    follow_up.append(DeferredRemoveField(model_name, old_name, renamed_to=new_name))
    return [added, InstallColumnSync(model_name, from_field=old_name, to_field=new_name, forwards_sql="{from}", backwards_sql="{to}")], follow_up


def concurrent_version(operation: Operation) -> Operation | None:
    # Matched by exact type: subclasses such as the deferred operations are not plain builds.
    if type(operation) is AddField and not operation.field.many_to_many and not operation.field.primary_key:
        return AddFieldConcurrently(operation.model_name, operation.name, operation.field, operation.preserve_default)

    if type(operation) is AddIndex:
        return AddIndexConcurrently(operation.model_name, operation.index)

    if type(operation) is AddConstraint and isinstance(operation.constraint, (models.UniqueConstraint, models.CheckConstraint)):
        return AddConstraintConcurrently(operation.model_name, operation.constraint)

    return None


def fields_built(build: AddFieldConcurrently | AddIndexConcurrently | AddConstraintConcurrently) -> set[str]:
    if isinstance(build, AddFieldConcurrently):
        return {build.name}

    if isinstance(build, AddIndexConcurrently):
        return option_field_names(build.index)

    return option_field_names(build.constraint)


def name_built(build: AddFieldConcurrently | AddIndexConcurrently | AddConstraintConcurrently) -> str | None:
    if isinstance(build, AddIndexConcurrently):
        return build.index.name

    if isinstance(build, AddConstraintConcurrently):
        return build.constraint.name

    return None


# Django's index and constraint operations answer references_field with True for every model, so they are matched on their own fields and names instead.
def depends_on_build(operation: Operation, build: AddFieldConcurrently | AddIndexConcurrently | AddConstraintConcurrently, app_label: str) -> bool:
    if isinstance(operation, IndexOperation):
        if operation.model_name_lower != build.model_name_lower:
            return False

        if isinstance(operation, AddIndex):
            return bool(option_field_names(operation.index) & fields_built(build))

        if isinstance(operation, AddConstraint):
            return bool(option_field_names(operation.constraint) & fields_built(build))

        if isinstance(operation, (RemoveIndex, RemoveConstraint, AlterConstraint)):
            return operation.name == name_built(build)

        if isinstance(operation, RenameIndex):
            return name_built(build) is not None and operation.old_name == name_built(build)

        return True

    # RunSQL, RunPython and SeparateDatabaseAndState claim to reference every model; moving one would silently take a data step out of its atomic migration.
    if isinstance(operation, (RunSQL, RunPython, SeparateDatabaseAndState)):
        return False

    if isinstance(operation, (AlterUniqueTogether, AlterIndexTogether)):
        return operation.name_lower == build.model_name_lower and any(fields_built(build) & set(group) for group in operation.option_value or ())

    return any(operation.references_field(build.model_name, field_name, app_label) for field_name in fields_built(build))


# E106 trusts RunSQL and RunPython to be idempotent, but the autofix never makes an author's code non-atomic on their behalf.
def runs_hand_written_code(operation: Operation) -> bool:
    if isinstance(operation, SeparateDatabaseAndState):
        return any(runs_hand_written_code(nested) for nested in operation.database_operations)

    return isinstance(operation, (RunSQL, RunPython))


# Matched by exact type, like the other swaps: only Django's own RemoveConstraint is known to fail on a re-run once its constraint is gone.
def rerun_safe_version(operation: Operation) -> Operation:
    if type(operation) is RemoveConstraint:
        return RemoveConstraintIfExists(operation.model_name, operation.name)

    return operation


# Matched by exact type: the deferred operations subclass these.
def deferred_version(operation: Operation) -> Operation:
    if type(operation) is RemoveField:
        return DeferredRemoveField(operation.model_name, operation.name)

    if type(operation) is DeleteModel:
        return DeferredDeleteModel(operation.name)

    return operation


# Whether an atomic migration, once its removals are deferred, drops a foreign key and can run outside a transaction as it is.
def should_run_outside_transaction(app_label: str, operations: list[Operation], state: ProjectState) -> bool:
    candidate = [rerun_safe_version(deferred_version(operation)) for operation in operations]

    if not all(is_safe_to_rerun(operation) and not runs_hand_written_code(operation) for operation in candidate):
        return False

    state = state.clone()

    for operation in candidate:
        if isinstance(operation, (DeferredRemoveField, DeferredDeleteModel)) and foreign_keys_dropped(operation, removed_model_state(state, app_label, operation)) > 0:
            return True

        operation.state_forwards(app_label, state)

    return False


def removed_model_state(state: ProjectState, app_label: str, operation: DeferredRemoveField | DeferredDeleteModel) -> ModelState | None:
    return state.models.get((app_label, removed_model_name(operation)))


# A hand-written migration can name the target without its app ("Owner") or as "self", which Django resolves against the owning model.
def related_model_keys(model_state: ModelState, relation: Field) -> set[tuple[str, str]]:
    if relation.remote_field is None or not isinstance(relation.remote_field.model, str):
        return set()

    return {resolve_relation(relation.remote_field.model, model_state.app_label, model_state.name_lower)}


# The non-primary-key target fields (to_field) the removed foreign keys point at: changing one, say dropping its unique constraint, fails while a constraint still depends on it.
def related_field_keys(model_state: ModelState, relation: Field) -> set[tuple[str, str, str]]:
    if relation.many_to_many or (target_field := getattr(relation.remote_field, "field_name", None)) is None:
        return set()

    return {(*model_key, target_field) for model_key in related_model_keys(model_state, relation)}


@dataclass
class ForeignKeyDrop:
    operation: DeferredRemoveField | DeferredDeleteModel
    # Every model the removal's foreign keys point at.
    related: set[tuple[str, str]]
    # Every to_field target of the removal's foreign keys, as (app_label, model_name, field_name).
    related_fields: set[tuple[str, str, str]]
    can_deadlock: bool

    @classmethod
    def of(cls, operation: DeferredRemoveField | DeferredDeleteModel, model_state: ModelState, can_deadlock: bool) -> "ForeignKeyDrop":
        if isinstance(operation, DeferredRemoveField):
            fields = [model_state.fields[operation.name]] if operation.name in model_state.fields else []
        else:
            fields = list(model_state.fields.values())

        related = set().union(*(related_model_keys(model_state, removed) for removed in fields))
        related_fields = set().union(*(related_field_keys(model_state, removed) for removed in fields))
        return cls(operation, related, related_fields, can_deadlock)

    @property
    def model_name_lower(self) -> str:
        return removed_model_name(self.operation)

    def removes(self, field_names: set[str]) -> bool:
        return isinstance(self.operation, DeferredDeleteModel) or self.operation.name in field_names

    # Whether a later operation must still run after this removal if the removal moves: one that uses the removed field or model, or deletes a model the removed foreign keys point at.
    # Anything else on the same model, or on a model the keys point at, is valid on either side of the removal, so it stays where it is.
    def is_needed_by(self, operation: Operation, app_label: str) -> bool:
        to_field_models = {(model_app, model_name) for model_app, model_name, _ in self.related_fields}

        # A to_field target must stay unique while the foreign key exists, and its uniqueness can come from a named constraint or unique_together on the target model. Removing any of those waits for the drop; telling which constraint backs the field is not worth the risk.
        if isinstance(operation, (RemoveConstraint, AlterConstraint)) and (app_label, operation.model_name_lower) in to_field_models:
            return True

        if isinstance(operation, AlterUniqueTogether) and (app_label, operation.name_lower) in to_field_models:
            return True

        # Index and constraint operations claim to reference every model, so they are matched on their own model and fields instead.
        if isinstance(operation, IndexOperation):
            if operation.model_name_lower != self.model_name_lower:
                return False

            if isinstance(operation, AddIndex):
                return self.removes(option_field_names(operation.index))

            if isinstance(operation, AddConstraint):
                return self.removes(option_field_names(operation.constraint))

            return isinstance(self.operation, DeferredDeleteModel)

        if isinstance(operation, (AlterUniqueTogether, AlterIndexTogether)):
            return operation.name_lower == self.model_name_lower and self.removes({name for group in operation.option_value or () for name in group})

        if isinstance(operation, DeleteModel) and (app_label, operation.name_lower) in self.related:
            return True

        if any(operation.references_field(model_name, field_name, model_app) for model_app, model_name, field_name in self.related_fields if model_app == app_label):
            return True

        if isinstance(self.operation, DeferredRemoveField):
            return operation.references_field(self.operation.model_name_lower, self.operation.name, app_label)

        return operation.references_model(self.operation.name_lower, app_label)


# For an operation that moves only because it needs a removal, anything later that touches the same models must move with it.
def needs_moved_operation(operation: Operation, moved: Operation, app_label: str) -> bool:
    touched = touched_model_keys(app_label, moved)

    if isinstance(operation, IndexOperation):
        return (app_label, operation.model_name_lower) in touched

    if isinstance(operation, (AlterUniqueTogether, AlterIndexTogether)):
        return (app_label, operation.name_lower) in touched

    return any(operation.references_model(model_name, model_app) for model_app, model_name in touched)


def rename_follow_up_suffix(operations: list[Operation]) -> str:
    removals = [operation for operation in operations if isinstance(operation, DeferredRemoveField)]

    if len(removals) == 1:
        return f"rename_{removals[0].model_name_lower}_{removals[0].name}_to_{removals[0].renamed_to}_backfill"

    return "backfill_renamed_columns"


def removal_follow_up_suffix(operations: list[Operation]) -> str:
    if len(operations) == 1:
        return f"{operations[0].migration_name_fragment}_foreign_keys"

    return "drop_foreign_keys"


def concurrent_follow_up_suffix(operations: list[Operation]) -> str:
    if len(operations) == 1:
        return f"{operations[0].migration_name_fragment}_concurrent"

    return "concurrent_builds"


class AutoFixer:
    def __init__(self, changes: dict[str, list[Migration]], connection: BaseDatabaseWrapper, replaced: dict[str, str] | None = None, allow_new_migrations: bool = True) -> None:
        self.changes = changes
        self.connection = connection
        self.replaced = replaced or {}
        self.allow_new_migrations = allow_new_migrations
        self.report = FixReport()
        self.loader = MigrationLoader(None, ignore_no_migrations=True)
        self.graph = self.build_graph()
        self.follow_ups: dict[str, Migration] = {}
        # Every migration this run took out of a transaction, which must hold nothing that fails on a re-run.
        self.made_non_atomic: set[tuple[str, str]] = set()

    def run(self) -> FixReport:
        self.expand_field_renames()
        self.defer_model_renames()
        # One walk serves both passes: a deferred removal changes the state exactly as the plain one, so it cannot change an index or constraint finding.
        findings = self.findings()
        self.defer_removals(findings)
        self.make_builds_concurrent(findings)
        self.place_foreign_key_drops()
        self.add_queue_dependencies()
        self.report.findings = self.findings()
        self.refuse_unsafe_non_atomic_migrations()
        return self.report

    # A guard on the fixer itself: it only takes a migration out of a transaction when everything in it can be re-run, so an E106 here is a bug in this package, and writing the migration would let a half-applied deploy fail on its re-run.
    def refuse_unsafe_non_atomic_migrations(self) -> None:
        unsafe = [finding for finding in self.report.findings if finding.rule_id == "E106" and (finding.app_label, finding.migration_name) in self.made_non_atomic]

        if unsafe:
            raise CommandError("\n".join(["makemigrations made these migrations non-atomic although they cannot be re-run safely, so nothing was written. Please report this as a bug.", *(finding.format() for finding in unsafe)]))

    # The same scope as check_deploy_safety, which skips third-party apps that have no baseline.
    def fixes_app(self, app_label: str) -> bool:
        return app_label != PACKAGE and (is_first_party(apps.get_app_config(app_label)) or read_baseline(app_label) is not None)

    def new_keys(self) -> set[tuple[str, str]]:
        return {(app_label, migration.name) for app_label, migrations in self.changes.items() if self.fixes_app(app_label) for migration in migrations}

    # Two passes: a migration can depend on another app's migration from the same run, which must already be a node.
    def build_graph(self) -> MigrationGraph:
        graph = self.loader.graph

        for app_label, migrations in self.changes.items():
            for migration in migrations:
                graph.add_node((app_label, migration.name), migration)

        for app_label, migrations in self.changes.items():
            for migration in migrations:
                self.add_dependencies(app_label, migration)

        # --update always writes the merged leaf under a new name, so the leaf it replaces must leave the graph or its operations would apply twice.
        for app_label, old_name in self.replaced.items():
            if (app_label, old_name) in graph.nodes and (new_migrations := self.changes.get(app_label)):
                graph.remove_replaced_nodes((app_label, new_migrations[-1].name), [(app_label, old_name)])

        return graph

    def add_to_graph(self, app_label: str, migration: Migration) -> None:
        self.loader.graph.add_node((app_label, migration.name), migration)
        self.add_dependencies(app_label, migration)

    def add_dependencies(self, app_label: str, migration: Migration) -> None:
        graph = self.loader.graph

        for dependency in migration.dependencies:
            # The autodetector writes swappable dependencies as ("__setting__", name); the migration writer only turns them into swappable_dependency() in the file.
            if dependency[0] == "__setting__":
                dependency = swappable_dependency(getattr(settings, dependency[1]))

            if (resolved := self.loader.check_key(dependency, app_label)) is not None and resolved in graph.nodes:
                graph.add_dependency(migration, (app_label, migration.name), resolved)

    def state_before(self, app_label: str, migration: Migration, index: int) -> ProjectState:
        state = self.graph.make_state(nodes=(app_label, migration.name), at_end=False, real_apps=self.loader.unmigrated_apps)

        for operation in migration.operations[:index]:
            operation.state_forwards(app_label, state)

        return state

    def findings(self) -> list[Finding]:
        new_keys = self.new_keys()
        return check_graph(self.graph, lambda key: key in new_keys, self.connection, track_renamed_in_batch=True)

    def expand_field_renames(self) -> None:
        follow_ups: dict[str, list[Operation]] = {}

        for app_label, migrations in self.changes.items():
            if not self.fixes_app(app_label):
                continue

            for migration in migrations:
                index = 0

                while index < len(migration.operations):
                    operation = migration.operations[index]

                    if type(operation) is RenameField and (expanded := self.expand_if_eligible(app_label, migration, index, operation)) is not None:
                        immediate, later = expanded
                        migration.operations[index : index + 1] = immediate
                        follow_ups.setdefault(app_label, []).extend(later)
                        self.record_change(app_label, migration, f"{operation.describe()} keeps both columns in sync until after deploy")
                        index += len(immediate)
                        continue

                    index += 1

        for app_label, operations in follow_ups.items():
            self.append_follow_up(app_label, operations, rename_follow_up_suffix(operations))

    def expand_if_eligible(self, app_label: str, migration: Migration, index: int, operation: RenameField) -> tuple[list[Operation], list[Operation]] | None:
        state = self.state_before(app_label, migration, index)
        field = state.models[(app_label, operation.model_name_lower)].fields[operation.old_name]

        # A rename that keeps its column through db_column changes nothing physical and is already safe.
        if field.db_column is not None:
            return None

        problem = field_rename_problem(state, app_label, operation.model_name_lower, operation.old_name, self.connection) or self.later_rename_blocker(app_label, migration, index, operation)

        if problem is not None:
            self.report.notes.append(f"{app_label}.{migration.name}: {operation.describe()} was left as a RenameField, which check_deploy_safety reports as E005: {problem} This version only renames plain columns automatically.")
            return None

        if not self.allow_new_migrations:
            raise CommandError(f"{operation.describe()} needs a generated follow-up migration, which --update cannot write. Run a normal makemigrations run instead.")

        return expand_field_rename(operation, field)

    def later_rename_blocker(self, app_label: str, migration: Migration, index: int, operation: RenameField) -> str | None:
        position = self.changes[app_label].index(migration)
        later = [*migration.operations[index + 1 :], *(other for following in self.changes[app_label][position + 1 :] for other in following.operations)]
        meta_reason = f"{app_label}.{operation.model_name}.{operation.new_name} is referenced by Meta indexes, constraints or together options."

        for other in later:
            if isinstance(other, (AddField, AlterField, RemoveField, RenameField)) and other.model_name_lower == operation.model_name_lower:
                if (other.old_name if isinstance(other, RenameField) else other.name) == operation.new_name:
                    return f"{operation.new_name} is changed again later in this run."
            elif isinstance(other, AddIndex) and other.model_name_lower == operation.model_name_lower:
                if operation.new_name in option_field_names(other.index):
                    return meta_reason
            elif isinstance(other, AddConstraint) and other.model_name_lower == operation.model_name_lower:
                if operation.new_name in option_field_names(other.constraint):
                    return meta_reason
            elif isinstance(other, (AlterUniqueTogether, AlterIndexTogether)) and other.name_lower == operation.model_name_lower:
                if any(operation.new_name in group for group in other.option_value or ()):
                    return meta_reason

        return None

    def append_follow_up(self, app_label: str, operations: list[Operation], suffix: str) -> Migration:
        migrations = self.changes[app_label]
        number = max(MigrationAutodetector.parse_number(migration.name) or 0 for migration in migrations) + 1
        follow_up = Migration(f"{number:04d}_{suffix}", app_label)
        follow_up.atomic = False
        self.made_non_atomic.add((app_label, follow_up.name))
        follow_up.dependencies = [(app_label, migrations[-1].name)]
        follow_up.operations = operations
        # Appended last so django-linear-migrations records it in max_migration.txt.
        migrations.append(follow_up)
        self.follow_ups[app_label] = follow_up
        self.add_to_graph(app_label, follow_up)
        self.report.fixed.add((app_label, follow_up.name))
        return follow_up

    def defer_model_renames(self) -> None:
        for app_label, migrations in self.changes.items():
            if not self.fixes_app(app_label):
                continue

            for migration in migrations:
                for index, operation in enumerate(migration.operations):
                    if type(operation) is not RenameModel:
                        continue

                    state = self.state_before(app_label, migration, index)

                    # A pinned table keeps its name, so the rename is already safe.
                    if state.models[(app_label, operation.old_name_lower)].options.get("db_table"):
                        continue

                    if self.pin_table_first(app_label, migration, index, operation, state):
                        continue

                    if (problem := model_rename_problem(state, app_label, operation.old_name)) is not None:
                        self.report.notes.append(f"{app_label}.{migration.name}: {operation.describe()} was left as a RenameModel, which check_deploy_safety reports as E005: {problem}")
                        continue

                    if not self.allow_new_migrations:
                        raise CommandError(f"{operation.describe()} is made deploy-safe only by a normal makemigrations run, not --update.")

                    migration.operations[index] = DeferredRenameModel(operation.old_name, operation.new_name)
                    self.record_change(app_label, migration, f"{operation.describe()} serves the old name through a view until after deploy")

    # Setting Meta.db_table to the old name in the same run as the rename makes Django rename the table and then rename it back. Pinned first, the name never changes.
    def pin_table_first(self, app_label: str, migration: Migration, index: int, operation: RenameModel, state: ProjectState) -> bool:
        old_table = table_name(state.models[(app_label, operation.old_name_lower)], self.connection.ops.max_name_length())

        for later_index in range(index + 1, len(migration.operations)):
            later = migration.operations[later_index]

            if type(later) is AlterModelTable and later.name_lower == operation.new_name_lower:
                if later.table != old_table:
                    return False

                del migration.operations[later_index]
                migration.operations.insert(index, AlterModelTable(operation.old_name, old_table))
                self.record_change(app_label, migration, f"{operation.describe()} keeps the table name {old_table}")
                return True

        return False

    def defer_removals(self, findings: list[Finding]) -> None:
        for finding in findings:
            if finding.rule_id not in ("E001", "E002") or finding.operation_index is None:
                continue

            migration = next(migration for migration in self.changes[finding.app_label] if migration.name == finding.migration_name)
            operation = migration.operations[finding.operation_index]

            # Matched by exact type: the deferred operations subclass these, and a finding on a SeparateDatabaseAndState points at the wrapper, which is left for a person.
            if (deferred := deferred_version(operation)) is operation:
                continue

            migration.operations[finding.operation_index] = deferred

            self.record_change(finding.app_label, migration, f"{operation.describe()} is deferred until after deploy")

    def make_builds_concurrent(self, findings: list[Finding]) -> None:
        swapped: dict[tuple[str, str], dict[int, Operation]] = {}

        for finding in findings:
            if finding.rule_id not in ("E101", "E102", "E103") or finding.operation_index is None:
                continue

            migration = next(migration for migration in self.changes[finding.app_label] if migration.name == finding.migration_name)
            original = migration.operations[finding.operation_index]

            if (replacement := concurrent_version(original)) is None:
                continue

            migration.operations[finding.operation_index] = replacement
            swapped.setdefault((finding.app_label, migration.name), {})[finding.operation_index] = original

        for (app_label, name), originals in swapped.items():
            migration = next(migration for migration in self.changes[app_label] if migration.name == name)
            self.place_concurrent_builds(app_label, migration, originals)

    def place_concurrent_builds(self, app_label: str, migration: Migration, originals: dict[int, Operation]) -> None:
        described = ", ".join(original.describe() for original in originals.values())

        if all(is_safe_to_rerun(operation) and not runs_hand_written_code(operation) for operation in migration.operations):
            migration.atomic = False
            self.made_non_atomic.add((app_label, migration.name))
            self.record_change(app_label, migration, f"{described} builds without blocking writes in a non-atomic migration")
            return

        # Hand-written code is opaque, so a step after a build may read what it creates, and moving the build would run it too late.
        if any(runs_hand_written_code(operation) for operation in migration.operations[min(originals) + 1 :]):
            self.revert_concurrent_builds(app_label, migration, originals, "hand-written RunSQL or RunPython follows it, which may depend on what it builds; split it by hand")
            return

        if (moving := self.operations_to_move(app_label, migration, set(originals))) is None:
            self.revert_concurrent_builds(app_label, migration, originals, "a later operation in the same migration depends on it and cannot be re-run safely; split it by hand")
            return

        migrations = self.changes[app_label]
        position = migrations.index(migration)
        follow_up = self.follow_ups.get(app_label)
        moved = [migration.operations[index] for index in moving]

        if follow_up is not None and position + 1 < len(migrations) and migrations[position + 1] is follow_up:
            follow_up.operations.extend(moved)
        elif position == len(migrations) - 1:
            if not self.allow_new_migrations:
                raise CommandError(f"{described} needs a generated follow-up migration to build without blocking writes, which --update cannot write. Run a normal makemigrations run instead.")

            follow_up = self.append_follow_up(app_label, moved, concurrent_follow_up_suffix(moved))
        else:
            self.revert_concurrent_builds(app_label, migration, originals, "a later migration in this app, generated in this run, follows it; split it by hand")
            return

        migration.operations = [operation for index, operation in enumerate(migration.operations) if index not in moving]
        self.record_change(app_label, migration, f"{described} builds without blocking writes, moved to {follow_up.name}")
        self.repoint_dependents((app_label, migration.name), (app_label, follow_up.name))

    # A later operation that touches what a moved build creates must run after it, so it moves too when it can be re-run.
    def operations_to_move(self, app_label: str, migration: Migration, swapped: set[int]) -> list[int] | None:
        moving = set(swapped)

        for index in range(min(swapped) + 1, len(migration.operations)):
            if index in moving:
                continue

            operation = migration.operations[index]
            builds = [migration.operations[position] for position in swapped if position < index]

            if not any(depends_on_build(operation, build, app_label) for build in builds):
                continue

            if not is_safe_to_rerun(operation):
                return None

            moving.add(index)

        return sorted(moving)

    # The graph keeps the old edge, which MigrationGraph cannot remove; it is harmless because the follow-up itself depends on the original.
    def repoint_dependents(self, old: tuple[str, str], new: tuple[str, str]) -> None:
        for migrations in self.changes.values():
            for migration in migrations:
                key = (migration.app_label, migration.name)

                if key != new and old in migration.dependencies:
                    migration.dependencies = [new if dependency == old else dependency for dependency in migration.dependencies]
                    self.graph.add_dependency(migration, key, new)

    def revert_concurrent_builds(self, app_label: str, migration: Migration, originals: dict[int, Operation], reason: str) -> None:
        for index, original in originals.items():
            migration.operations[index] = original

        self.report.notes.append(f"{app_label}.{migration.name}: {', '.join(original.describe() for original in originals.values())} left as written, which check_deploy_safety reports: {reason}.")

    # A foreign key drop locks the referenced table until its transaction commits, so it runs outside one: there each statement commits as it goes and a lock timeout or deadlock is retried.
    def place_foreign_key_drops(self) -> None:
        for app_label, migrations in self.changes.items():
            if not self.fixes_app(app_label):
                continue

            # A copy, because a follow-up appended here must not be visited again.
            for migration in list(migrations):
                if not migration.atomic or migration is self.follow_ups.get(app_label):
                    continue

                if (drops := self.foreign_key_drops(app_label, migration)) is not None:
                    self.place_foreign_key_drops_of(app_label, migration, drops)

    # Each deferred removal that drops a foreign key, keyed by its position; None when there is none.
    def foreign_key_drops(self, app_label: str, migration: Migration) -> dict[int, ForeignKeyDrop] | None:
        state = self.state_before(app_label, migration, 0)
        ddl: set[int] = set()
        removed: dict[int, ModelState] = {}

        # One walk: each operation is judged against the state just before it runs.
        for index, operation in enumerate(migration.operations):
            if changes_schema(operation, app_label, state.models):
                ddl.add(index)

            if isinstance(operation, (DeferredRemoveField, DeferredDeleteModel)) and (model_state := removed_model_state(state, app_label, operation)) is not None:
                # A clone: state_forwards changes model states in place.
                removed[index] = model_state.clone()

            operation.state_forwards(app_label, state)

        drops = {index: ForeignKeyDrop.of(migration.operations[index], model_state, foreign_key_drop_problem(migration.operations[index], model_state, bool(ddl - {index})) is not None) for index, model_state in removed.items() if foreign_keys_dropped(migration.operations[index], model_state) > 0}
        return drops or None

    def place_foreign_key_drops_of(self, app_label: str, migration: Migration, drops: dict[int, ForeignKeyDrop]) -> None:
        described = ", ".join(migration.operations[index].describe() for index in drops)
        candidate = [rerun_safe_version(operation) for operation in migration.operations]

        if all(is_safe_to_rerun(operation) and not runs_hand_written_code(operation) for operation in candidate):
            migration.operations = candidate
            migration.atomic = False
            self.made_non_atomic.add((app_label, migration.name))
            self.record_change(app_label, migration, f"{described} drops its foreign keys in a non-atomic migration, where a lock timeout or deadlock is retried")
            return

        # A foreign key drop that is the only DDL in its transaction cannot deadlock, so it is not worth splitting the migration for.
        if not any(drop.can_deadlock for drop in drops.values()):
            return

        # Hand-written code is opaque, and a SeparateDatabaseAndState's state and database halves can each depend on the removal in ways the operations do not declare.
        if any(runs_hand_written_code(operation) or isinstance(operation, SeparateDatabaseAndState) for operation in migration.operations[min(drops) + 1 :]):
            self.leave_foreign_key_drops(app_label, migration, described, "RunSQL, RunPython or SeparateDatabaseAndState follows it, which may depend on it")
            return

        moving = set(drops)

        for index in range(min(drops) + 1, len(migration.operations)):
            if index in moving:
                continue

            operation = migration.operations[index]
            needs_drop = any(drop.is_needed_by(operation, app_label) for position, drop in drops.items() if position < index)
            # Checked against every operation already moving, not just the drops, so whatever needs a moved operation moves too.
            needs_moved = any(needs_moved_operation(operation, migration.operations[position], app_label) for position in moving if position < index and position not in drops)

            if not needs_drop and not needs_moved:
                continue

            if not is_safe_to_rerun(rerun_safe_version(migration.operations[index])):
                self.leave_foreign_key_drops(app_label, migration, described, f"{migration.operations[index].describe()} follows it, depends on it and cannot be re-run safely")
                return

            moving.add(index)

        migrations = self.changes[app_label]
        position = migrations.index(migration)
        follow_up = self.follow_ups.get(app_label)
        moved = [rerun_safe_version(migration.operations[index]) for index in sorted(moving)]

        if follow_up is not None and position + 1 < len(migrations) and migrations[position + 1] is follow_up:
            # The follow-up already holds operations an earlier pass moved, which ran after these in the original migration. Appending would run them first, so any of them that needs a removal makes the split unsafe.
            if (blocker := next((later for later in follow_up.operations if any(drop.is_needed_by(later, app_label) for drop in drops.values()) or any(needs_moved_operation(later, migration.operations[index], app_label) for index in moving if index not in drops)), None)) is not None:
                self.leave_foreign_key_drops(app_label, migration, described, f"{blocker.describe()} was already moved to {follow_up.name} and depends on it")
                return

            follow_up.operations.extend(moved)
        elif position == len(migrations) - 1 and self.allow_new_migrations:
            follow_up = self.append_follow_up(app_label, moved, removal_follow_up_suffix(moved))
        else:
            reason = "--update cannot write the follow-up migration it needs" if position == len(migrations) - 1 else "a later migration in this app, generated in this run, follows it"
            self.leave_foreign_key_drops(app_label, migration, described, reason)
            return

        migration.operations = [operation for index, operation in enumerate(migration.operations) if index not in moving]
        self.record_change(app_label, migration, f"{described} drops its foreign keys outside a transaction, moved to {follow_up.name}")
        self.repoint_dependents((app_label, migration.name), (app_label, follow_up.name))

    def leave_foreign_key_drops(self, app_label: str, migration: Migration, described: str, reason: str) -> None:
        self.report.notes.append(f"{app_label}.{migration.name}: {described} left in an atomic migration, which check_deploy_safety reports as E107: {reason}; split it by hand.")

    def add_queue_dependencies(self) -> None:
        for app_label, migrations in self.changes.items():
            if not self.fixes_app(app_label):
                continue

            for migration in migrations:
                needed = required_queue_dependency(migration)

                if needed is None or needed in migration.dependencies or needed not in self.graph.nodes:
                    continue

                migration.dependencies.append(needed)
                self.graph.add_dependency(migration, (app_label, migration.name), needed)

    def record_change(self, app_label: str, migration: Migration, description: str) -> None:
        self.report.changed.append(f"{app_label}.{migration.name}: {description}")
        self.report.fixed.add((app_label, migration.name))
