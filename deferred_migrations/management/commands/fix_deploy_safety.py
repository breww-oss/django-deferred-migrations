import sys
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from django.apps import apps
from django.core.management import BaseCommand
from django.core.management import CommandError
from django.db import DEFAULT_DB_ALIAS
from django.db import connections
from django.db.migrations.exceptions import AmbiguityError
from django.db.migrations.loader import MigrationLoader
from django.db.migrations.operations import DeleteModel
from django.db.migrations.operations import RemoveConstraint
from django.db.migrations.operations import RemoveField

from deferred_migrations.autofix import should_run_outside_transaction
from deferred_migrations.safety.rewrite import rewrite_migration_source
from deferred_migrations.safety.rules import RENAME_RECORD_DEPENDENCY
from deferred_migrations.safety.rules import required_queue_dependency
from deferred_migrations.safety.walker import check_installed_project

FIXABLE = {"E001", "E002", "E008", "E107"}


class Command(BaseCommand):
    help = "Rewrite plain RemoveField / DeleteModel into their deferred versions, add the queue dependency, and move foreign key drops out of a transaction."
    requires_system_checks = []

    def add_arguments(self, parser: ArgumentParser) -> None:
        parser.add_argument("app_label", nargs="?")
        parser.add_argument("migration_name", nargs="?")
        parser.add_argument("--database", default=DEFAULT_DB_ALIAS, help="The database whose applied migrations are never edited.")

    def handle(self, *args: str, app_label: str | None, migration_name: str | None, database: str, **options: object) -> None:
        loader = MigrationLoader(None, ignore_no_migrations=True)

        if app_label is not None:
            self.check_app_label(app_label)

        if migration_name is not None:
            migration_name = self.full_migration_name(loader, app_label, migration_name)

        # A loader without a connection reports nothing as applied, so read that from the database; the fixer must never edit a migration that has already run.
        applied = set(MigrationLoader(connections[database], ignore_no_migrations=True).applied_migrations)
        findings = [finding for finding in check_installed_project(applied, database) if (app_label is None or finding.app_label == app_label) and (migration_name is None or finding.migration_name == migration_name)]

        if not findings:
            self.stdout.write("Nothing to fix.")
            return

        by_migration: dict[tuple[str, str], Counter[str]] = {}
        outside_transaction: dict[tuple[str, str], bool] = {}
        removal_findings = Counter((finding.app_label, finding.migration_name, finding.rule_id) for finding in findings if finding.rule_id in ("E001", "E002"))

        for finding in findings:
            key = (finding.app_label, finding.migration_name)

            # Only a fixable finding is looked up: an E010 names a baseline migration that is not in the graph at all.
            if finding.rule_id not in FIXABLE:
                self.stdout.write(f"Needs a decision: {finding.format()}")
                continue

            migration = loader.graph.nodes[key]
            # The rewriter can only add the 0001 dependency; a DeferredRenameModel needs 0002, which is left for a person.
            needs_rename_record = finding.rule_id == "E008" and required_queue_dependency(migration) == RENAME_RECORD_DEPENDENCY

            if key not in outside_transaction:
                # The eligibility check defers every plain removal, but the rewriter only rewrites those with a finding to fix; a suppressed one keeps its text, so the migration only leaves its transaction when every plain removal has one.
                plain_removals = Counter("E001" if type(operation) is RemoveField else "E002" for operation in migration.operations if type(operation) in (RemoveField, DeleteModel))
                every_removal_fixed = all(plain_removals[rule_id] == removal_findings[(*key, rule_id)] for rule_id in ("E001", "E002"))
                outside_transaction[key] = migration.atomic and every_removal_fixed and should_run_outside_transaction(key[0], migration.operations, loader.graph.make_state(nodes=key, at_end=False, real_apps=loader.unmigrated_apps))

            # An E107 is fixed by making the whole migration non-atomic, which only works when everything in it can be re-run.
            needs_split = finding.rule_id == "E107" and not outside_transaction[key]

            if not needs_rename_record and not needs_split:
                by_migration.setdefault((finding.app_label, finding.migration_name), Counter())[finding.rule_id] += 1
            else:
                self.stdout.write(f"Needs a decision: {finding.format()}")

        for key, counts in sorted(by_migration.items()):
            migration = loader.graph.nodes[key]
            path = Path(sys.modules[migration.__class__.__module__].__file__)
            non_atomic = outside_transaction[key]
            remove_constraints = sum(type(operation) is RemoveConstraint for operation in migration.operations) if non_atomic else 0
            result = rewrite_migration_source(path.read_text(), counts["E001"], counts["E002"], remove_constraints, make_non_atomic=non_atomic)

            if result.problems:
                for problem in result.problems:
                    self.stdout.write(f"Not changed {key[0]}.{key[1]}: {problem}")

                continue

            if result.changed:
                path.write_text(result.source)
                self.stdout.write(f"Fixed {key[0]}.{key[1]}")

    def check_app_label(self, app_label: str) -> None:
        try:
            apps.get_app_config(app_label)
        except LookupError as error:
            raise CommandError(str(error)) from error

    # As Django's own commands do, take the start of a name when only one migration has it.
    def full_migration_name(self, loader: MigrationLoader, app_label: str, prefix: str) -> str:
        if (app_label, prefix) in loader.graph.nodes:
            return prefix

        try:
            return loader.get_migration_by_prefix(app_label, prefix).name
        except AmbiguityError as error:
            raise CommandError(f"More than one migration matches '{prefix}' in app '{app_label}'. Please be more specific.") from error
        except KeyError as error:
            raise CommandError(f"Cannot find a migration matching '{prefix}' from app '{app_label}'.") from error
