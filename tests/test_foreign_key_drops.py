import pathlib
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from io import StringIO

import psycopg
import pytest
from django.core.management import CommandError
from django.core.management import call_command
from django.db import DatabaseError
from django.db import OperationalError
from django.db import connection
from django.db import migrations
from django.db import models
from django.db.migrations.operations.base import Operation
from django.db.migrations.state import ModelState
from django.db.migrations.state import ProjectState
from django.db.migrations.writer import MigrationWriter
from django.db.models.functions import Lower
from psycopg import errors as psycopg_errors
from pytest_django import Settings

from deferred_migrations import backfill
from deferred_migrations.autofix import AutoFixer
from deferred_migrations.autofix import ForeignKeyDrop
from deferred_migrations.locking import LockRetriesExhausted
from deferred_migrations.locking import ddl_lock_timeout
from deferred_migrations.locking import is_lock_conflict
from deferred_migrations.locking import is_lock_timeout
from deferred_migrations.management.commands import migrate_pre_deploy
from deferred_migrations.models import DeferredOperation
from deferred_migrations.operations import DeferredDeleteModel
from deferred_migrations.operations import DeferredRemoveField
from deferred_migrations.operations import RemoveConstraintIfExists
from deferred_migrations.operations import stored_as
from deferred_migrations.runner import execute_row
from deferred_migrations.safety.names import has_own_table
from deferred_migrations.safety.rewrite import rewrite_migration_source
from deferred_migrations.safety.rules import foreign_keys_dropped
from deferred_migrations.safety.walker import check_graph
from deferred_migrations.schema import constraint_exists
from tests.makemigrations_harness import TEST_APP
from tests.makemigrations_harness import GeneratedMigrations
from tests.makemigrations_harness import forget_test_models
from tests.makemigrations_harness import run_makemigrations
from tests.makemigrations_harness import widget_fields
from tests.migration_helpers import apply_operations
from tests.migration_helpers import column_names
from tests.migration_helpers import define_test_model
from tests.migration_helpers import unapply_operations
from tests.safety_graph import build_graph
from tests.safety_graph import make_migration

# --- E107 -------------------------------------------------------------------------------------------------------------


def e107_messages(operations: list, atomic: bool = True, **attributes: object) -> list[str]:
    base = [
        make_migration("deferred_migrations", "0001_initial", []),
        make_migration(
            "shop",
            "0001_initial",
            [
                migrations.CreateModel("Account", [("id", models.BigAutoField(primary_key=True))]),
                migrations.CreateModel("User", [("id", models.BigAutoField(primary_key=True))]),
                migrations.CreateModel(
                    "Report",
                    [
                        ("id", models.BigAutoField(primary_key=True)),
                        ("account", models.ForeignKey("shop.Account", models.CASCADE)),
                        ("created_by", models.ForeignKey("shop.User", models.CASCADE)),
                        ("loose", models.ForeignKey("shop.User", models.CASCADE, db_constraint=False, related_name="+")),
                        ("favourited_by", models.ManyToManyField("shop.User", related_name="favourites")),
                        ("title", models.CharField(max_length=10)),
                    ],
                    options={"constraints": [models.UniqueConstraint(fields=["title"], name="report_title_uniq")]},
                ),
            ],
        ),
    ]
    migration = make_migration("shop", "0002", operations, [("shop", "0001_initial"), ("deferred_migrations", "0001_initial")], atomic=atomic, **attributes)
    findings = check_graph(build_graph([*base, migration]), lambda key: key == ("shop", "0002"), connection)
    return [finding.message for finding in findings if finding.rule_id == "E107"]


def test_e107_two_foreign_key_drops_in_one_transaction() -> None:
    messages = e107_messages([DeferredRemoveField("report", "account"), DeferredRemoveField("report", "created_by")])

    assert len(messages) == 2
    assert all("drops a foreign key constraint in the same transaction as other DDL" in message for message in messages)
    assert "Remove field account from report" in messages[0]
    assert "Remove field created_by from report" in messages[1]


# The production shape: reporting.0049 removed a constraint as well as its foreign keys.
def test_e107_a_foreign_key_drop_followed_by_a_constraint_removal() -> None:
    assert len(e107_messages([DeferredRemoveField("report", "account"), migrations.RemoveConstraint("report", "report_title_uniq")])) == 1


# Earlier DDL holds its lock through the drop just as later DDL waits behind it.
@pytest.mark.parametrize(
    "earlier",
    [
        pytest.param(migrations.AddField("report", "note", models.TextField(null=True)), id="on the same table"),
        pytest.param(migrations.AddField("account", "note", models.TextField(null=True)), id="on the referenced table"),
        pytest.param(migrations.RemoveConstraint("report", "report_title_uniq"), id="a constraint removal"),
    ],
)
def test_e107_a_foreign_key_drop_preceded_by_other_ddl(earlier: Operation) -> None:
    assert len(e107_messages([earlier, DeferredRemoveField("report", "account")])) == 1


def test_e107_a_many_to_many_removal_drops_both_through_foreign_keys() -> None:
    messages = e107_messages([DeferredRemoveField("report", "favourited_by")])

    assert len(messages) == 1
    assert "drops 2 foreign key constraints" in messages[0]


def test_e107_a_model_deletion_drops_every_foreign_key_it_has() -> None:
    messages = e107_messages([DeferredDeleteModel("Report")])

    assert len(messages) == 1
    assert "drops 4 foreign key constraints" in messages[0]


@pytest.mark.parametrize(
    "operations",
    [
        pytest.param([DeferredRemoveField("report", "account")], id="a lone drop"),
        pytest.param([migrations.AlterModelOptions("report", {"ordering": ["id"]}), DeferredRemoveField("report", "account")], id="only state changes precede"),
        pytest.param([DeferredRemoveField("report", "account"), migrations.AlterModelOptions("report", {"ordering": ["id"]})], id="only state changes follow"),
        pytest.param([DeferredRemoveField("report", "loose"), DeferredRemoveField("report", "title")], id="no constraint on the foreign key"),
        pytest.param([DeferredRemoveField("report", "title"), migrations.AddField("report", "note", models.TextField(null=True))], id="not a foreign key"),
        # Operations Django runs no SQL for take no lock, so they cannot deadlock with the drop.
        pytest.param([DeferredRemoveField("report", "account"), migrations.AlterField("report", "title", models.CharField(max_length=10, help_text="Shown on the report", verbose_name="heading", choices=[("a", "A")]))], id="an alter field that changes no column"),
        pytest.param([migrations.CreateModel("VipUser", [], options={"proxy": True}, bases=("shop.user",)), DeferredRemoveField("report", "account")], id="a proxy model"),
        pytest.param([DeferredRemoveField("report", "account"), migrations.CreateModel("Legacy", [("id", models.BigAutoField(primary_key=True))], options={"managed": False})], id="an unmanaged model"),
    ],
)
def test_e107_is_not_reported_when_the_drop_is_the_only_ddl(operations: list) -> None:
    assert e107_messages(operations) == []


@pytest.mark.parametrize(
    "other",
    [
        pytest.param(migrations.AlterField("report", "title", models.CharField(max_length=20)), id="a longer column"),
        pytest.param(migrations.AlterField("report", "title", models.CharField(max_length=10, db_column="heading")), id="a renamed column"),
        pytest.param(migrations.AlterField("report", "title", models.CharField(max_length=10, null=True)), id="a nullable column"),
    ],
)
def test_e107_an_alter_field_that_changes_the_column_is_ddl(other: Operation) -> None:
    assert len(e107_messages([DeferredRemoveField("report", "account"), other])) == 1


def test_e107_is_not_reported_outside_a_transaction() -> None:
    assert e107_messages([DeferredRemoveField("report", "account"), DeferredRemoveField("report", "created_by"), RemoveConstraintIfExists("report", "report_title_uniq")], atomic=False) == []


def test_e107_can_be_suppressed() -> None:
    assert e107_messages([DeferredRemoveField("report", "account"), DeferredRemoveField("report", "created_by")], deploy_safety_allowed={"E107": "Nothing reads either table."}) == []


def test_remove_constraint_if_exists_is_safe_in_a_non_atomic_migration() -> None:
    base = [make_migration("shop", "0001_initial", [migrations.CreateModel("Report", [("id", models.BigAutoField(primary_key=True)), ("title", models.CharField(max_length=10))], options={"constraints": [models.UniqueConstraint(fields=["title"], name="report_title_uniq")]})])]

    def rules(operation: migrations.RemoveConstraint) -> list[str]:
        migration = make_migration("shop", "0002", [operation], [("shop", "0001_initial")], atomic=False)
        return [finding.rule_id for finding in check_graph(build_graph([*base, migration]), lambda key: key == ("shop", "0002"), connection)]

    assert rules(migrations.RemoveConstraint("report", "report_title_uniq")) == ["E106"]
    assert rules(RemoveConstraintIfExists("report", "report_title_uniq")) == []


# --- RemoveConstraintIfExists -----------------------------------------------------------------------------------------


@pytest.fixture
def constrained_state(shop_state: ProjectState) -> ProjectState:
    return apply_operations(
        "dm_shop",
        shop_state,
        [
            migrations.AddConstraint("order", models.UniqueConstraint(fields=["reference"], name="order_reference_uniq")),
            migrations.AddConstraint("order", models.UniqueConstraint(fields=["reference"], condition=models.Q(status="new"), name="order_new_reference_uniq")),
            migrations.AddConstraint("order", models.CheckConstraint(condition=models.Q(amount__gte=0), name="order_amount_positive")),
        ],
        name="0002",
    )


def constraint_names(table: str) -> set[str]:
    with connection.cursor() as cursor:
        return set(connection.introspection.get_constraints(cursor, table))


NAMES = ["order_reference_uniq", "order_new_reference_uniq", "order_amount_positive"]


@pytest.mark.django_db
def test_remove_constraint_if_exists_can_be_re_run_after_the_constraint_is_gone(constrained_state: ProjectState) -> None:
    operations = [RemoveConstraintIfExists("order", name) for name in NAMES]
    apply_operations("dm_shop", constrained_state, operations, atomic=False, name="0003")

    # An interrupted non-atomic migration is re-run from its first operation, against a database where every drop already happened.
    apply_operations("dm_shop", constrained_state, operations, atomic=False, name="0003")

    assert not constraint_names("dm_shop_order") & set(NAMES)


@pytest.mark.django_db
def test_remove_constraint_if_exists_rolls_back_and_tolerates_a_constraint_already_restored(constrained_state: ProjectState) -> None:
    operations = [RemoveConstraintIfExists("order", name) for name in NAMES]
    apply_operations("dm_shop", constrained_state, operations, atomic=False, name="0003")
    unapply_operations("dm_shop", constrained_state, operations, atomic=False, name="0003")

    assert constraint_names("dm_shop_order") >= set(NAMES)

    unapply_operations("dm_shop", constrained_state, operations, atomic=False, name="0003")

    assert constraint_names("dm_shop_order") >= set(NAMES)


def collected_sql(operation: migrations.RemoveConstraint, direction: str, before: ProjectState, after: ProjectState) -> list[str]:
    with connection.schema_editor(collect_sql=True, atomic=False) as editor:
        if direction == "forwards":
            operation.database_forwards("dm_shop", editor, before, after)
        else:
            operation.database_backwards("dm_shop", editor, after, before)

    return editor.collected_sql


# sqlmigrate prints the SQL whatever the database holds, so it is collected where the existence check would skip it: forwards once the constraint is gone, backwards while it is still there.
@pytest.mark.parametrize("direction", ["forwards", "backwards"])
@pytest.mark.django_db
def test_remove_constraint_if_exists_matches_removeconstraint_in_sqlmigrate(constrained_state: ProjectState, direction: str) -> None:
    after = constrained_state.clone()
    migrations.RemoveConstraint("order", "order_reference_uniq").state_forwards("dm_shop", after)

    if direction == "forwards":
        apply_operations("dm_shop", constrained_state, [RemoveConstraintIfExists("order", "order_reference_uniq")], atomic=False, name="0003")

    collected = collected_sql(RemoveConstraintIfExists("order", "order_reference_uniq"), direction, constrained_state, after)

    assert collected
    assert collected == collected_sql(migrations.RemoveConstraint("order", "order_reference_uniq"), direction, constrained_state, after)


def test_remove_constraint_if_exists_is_written_with_its_import() -> None:
    migration = migrations.Migration("0003", "dm_shop")
    migration.operations = [RemoveConstraintIfExists("order", "order_reference_uniq")]

    source = MigrationWriter(migration).as_string()

    assert "import deferred_migrations.operations" in source
    assert "deferred_migrations.operations.RemoveConstraintIfExists(" in source


# --- Deadlock retries -------------------------------------------------------------------------------------------------


def test_a_deadlock_is_a_lock_conflict_but_not_a_lock_timeout() -> None:
    error = DatabaseError("deadlock detected")
    error.__cause__ = psycopg_errors.DeadlockDetected("deadlock detected")

    assert is_lock_conflict(error)
    assert not is_lock_timeout(error)


@pytest.fixture
def parent_and_child(scratch_tables: list[str]) -> None:
    scratch_tables.extend(["dm_deadlock_child", "dm_deadlock_parent"])

    with connection.cursor() as cursor:
        cursor.execute("CREATE TABLE dm_deadlock_parent (id integer PRIMARY KEY)")
        cursor.execute("CREATE TABLE dm_deadlock_child (id integer, parent_id integer CONSTRAINT dm_deadlock_child_parent_fk REFERENCES dm_deadlock_parent (id))")


# The shape of the production deadlock: the FK drop locks the child, then queues for the parent, which a request already holds; the request then asks for the child.
# The request only asks once the migration is seen waiting on a lock, so the cycle exists before the migration's deadlock check runs, and the request's much longer deadlock_timeout makes the migration the victim.
def deadlock_the_fk_drop(migration_pid: int, release_after_seconds: float) -> tuple[threading.Thread, list[BaseException]]:
    ready = threading.Event()
    errors: list[BaseException] = []

    def request() -> None:
        try:
            with psycopg.connect(**connection.get_connection_params()) as other:
                other.execute("SET deadlock_timeout = '30s'")
                other.execute("LOCK TABLE dm_deadlock_parent IN ACCESS SHARE MODE")
                ready.set()

                for _ in range(500):
                    if other.execute("SELECT wait_event_type = 'Lock' FROM pg_stat_activity WHERE pid = %s", [migration_pid]).fetchone()[0]:
                        break

                    threading.Event().wait(0.01)
                else:
                    raise AssertionError("the migration never waited on the parent's lock")

                other.execute("SELECT * FROM dm_deadlock_child")
                threading.Event().wait(release_after_seconds)
                other.rollback()
        except BaseException as error:
            errors.append(error)
            ready.set()

    thread = threading.Thread(target=request)
    thread.start()
    assert ready.wait(5)
    return thread, errors


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("parent_and_child")
def test_a_non_atomic_fk_drop_chosen_as_the_deadlock_victim_is_retried(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    # The migration's deadlock check runs 3s after it starts waiting, which leaves the request thread a wide margin to ask for the child table first, and still comes well before its 10s lock timeout.
    settings.DEFERRED_MIGRATIONS_DDL_LOCK_TIMEOUT = "10s"
    settings.DEFERRED_MIGRATIONS_LOCK_RETRIES = 3
    delays: list[float] = []
    attempts: list[type[BaseException] | None] = []
    original = connection.SchemaEditorClass.execute

    # Records how each attempt ended, so the test fails if the retry followed anything but a real deadlock (a lock timeout would be retried too).
    def recording(self: object, sql: object, params: object = ()) -> None:
        try:
            original(self, sql, params)
        except DatabaseError as error:
            attempts.append(type(error.__cause__))
            raise

        attempts.append(None)

    monkeypatch.setattr(connection.SchemaEditorClass, "execute", recording)

    with connection.cursor() as cursor:
        cursor.execute("SET deadlock_timeout = '3s'")
        cursor.execute("SELECT pg_backend_pid()")
        migration_pid = cursor.fetchone()[0]

    request, errors = deadlock_the_fk_drop(migration_pid, release_after_seconds=0.2)

    try:
        with ddl_lock_timeout(connection, sleep=delays.append), connection.schema_editor(atomic=False) as editor:
            editor.execute('ALTER TABLE "dm_deadlock_child" DROP CONSTRAINT "dm_deadlock_child_parent_fk"')
    finally:
        request.join(10)

    assert errors == []
    assert attempts == [psycopg_errors.DeadlockDetected, None]
    assert len(delays) == 1

    with connection.cursor() as cursor:
        assert "dm_deadlock_child_parent_fk" not in connection.introspection.get_constraints(cursor, "dm_deadlock_child")


# A deadlocked concurrent build leaves an INVALID index, which re-running the statement alone would skip, so it is never retried in place.
@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("parent_and_child")
def test_a_deadlocked_concurrent_build_is_not_retried_in_place(monkeypatch: pytest.MonkeyPatch) -> None:
    def deadlocks(self: object, sql: object, params: object = ()) -> None:
        raise deadlock_error()

    monkeypatch.setattr(connection.SchemaEditorClass, "execute", deadlocks)

    with pytest.raises(OperationalError) as caught, ddl_lock_timeout(connection, sleep=lambda seconds: pytest.fail("a concurrent build was retried in place")), connection.schema_editor(atomic=False) as editor:
        editor.execute('CREATE INDEX CONCURRENTLY IF NOT EXISTS "dm_deadlock_child_id" ON "dm_deadlock_child" ("id")')

    assert is_lock_conflict(caught.value)


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("parent_and_child")
def test_a_deadlock_on_every_attempt_still_ends_in_lock_retries_exhausted(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    settings.DEFERRED_MIGRATIONS_LOCK_RETRIES = 2
    deadlock = psycopg_errors.DeadlockDetected("deadlock detected")

    def always_deadlocks(self: object, sql: object, params: object = ()) -> None:
        raise DatabaseError("deadlock detected") from deadlock

    monkeypatch.setattr(connection.SchemaEditorClass, "execute", always_deadlocks)

    with pytest.raises(LockRetriesExhausted) as caught, ddl_lock_timeout(connection, sleep=lambda seconds: None), connection.schema_editor(atomic=False) as editor:
        editor.execute('ALTER TABLE "dm_deadlock_child" DROP CONSTRAINT "dm_deadlock_child_parent_fk"')

    assert caught.value.attempts == 2


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("parent_and_child")
def test_a_deadlock_inside_a_transaction_is_not_retried(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    deadlock = psycopg_errors.DeadlockDetected("deadlock detected")
    calls: list[object] = []

    def always_deadlocks(self: object, sql: object, params: object = ()) -> None:
        calls.append(sql)
        raise DatabaseError("deadlock detected") from deadlock

    monkeypatch.setattr(connection.SchemaEditorClass, "execute", always_deadlocks)

    with pytest.raises(DatabaseError), ddl_lock_timeout(connection, sleep=lambda seconds: pytest.fail("retried inside a transaction")), connection.schema_editor(atomic=True) as editor:
        editor.execute('ALTER TABLE "dm_deadlock_child" DROP CONSTRAINT "dm_deadlock_child_parent_fk"')

    assert len(calls) == 1


# --- makemigrations ---------------------------------------------------------------------------------------------------


def define_owned_widget() -> None:
    define_test_model("Owner", {"name": models.CharField(max_length=50)})
    define_test_model("Buyer", {"name": models.CharField(max_length=50)})
    fields = widget_fields(owner=models.ForeignKey(f"{TEST_APP}.Owner", models.CASCADE, null=True), buyer=models.ForeignKey(f"{TEST_APP}.Buyer", models.CASCADE, null=True))
    define_test_model("Widget", fields, {"constraints": [models.UniqueConstraint(fields=["name"], name="widget_name_uniq")]})


def set_up_owned_widget(generated_app: GeneratedMigrations) -> None:
    define_owned_widget()
    run_makemigrations(interactive=False)
    forget_test_models()


def operation_names(generated_app: GeneratedMigrations, name: str) -> list[str]:
    return [type(operation).__name__ for operation in generated_app.load(name).operations]


@pytest.mark.django_db
def test_a_migration_of_only_removals_drops_its_foreign_keys_outside_a_transaction(generated_app: GeneratedMigrations) -> None:
    set_up_owned_widget(generated_app)
    define_test_model("Owner", {"name": models.CharField(max_length=50)})
    define_test_model("Buyer", {"name": models.CharField(max_length=50)})
    define_test_model("Widget", widget_fields())

    output = run_makemigrations(interactive=False)

    removal = generated_app.names()[-1]
    written = generated_app.load(removal)
    assert written.atomic is False
    assert sorted(operation_names(generated_app, removal)) == ["DeferredRemoveField", "DeferredRemoveField", "RemoveConstraintIfExists"]
    assert "drops its foreign keys in a non-atomic migration" in output
    assert "0 findings need a manual fix" in output


@pytest.mark.django_db
def test_a_foreign_key_drop_followed_by_other_ddl_moves_to_a_non_atomic_follow_up(generated_app: GeneratedMigrations) -> None:
    set_up_owned_widget(generated_app)
    define_test_model("Owner", {"name": models.CharField(max_length=50)})
    define_test_model("Buyer", {"name": models.CharField(max_length=50)})
    define_test_model("Widget", widget_fields(buyer=models.ForeignKey(f"{TEST_APP}.Buyer", models.CASCADE, null=True), extra=models.TextField(null=True)), {"constraints": [models.UniqueConstraint(fields=["name"], name="widget_name_uniq")]})

    output = run_makemigrations(interactive=False)

    original, follow_up = generated_app.names()[-2:]
    assert generated_app.load(original).atomic is True
    assert "DeferredRemoveField" not in operation_names(generated_app, original)
    assert "AddField" in operation_names(generated_app, original)
    assert operation_names(generated_app, follow_up) == ["DeferredRemoveField"]
    assert generated_app.load(follow_up).atomic is False
    assert set(generated_app.load(follow_up).dependencies) == {(TEST_APP, original), ("deferred_migrations", "0001_initial")}
    assert follow_up.endswith("_remove_widget_owner_foreign_keys")
    assert generated_app.max_migration() == follow_up
    assert "0 findings need a manual fix" in output


@pytest.mark.django_db
def test_deleting_the_referenced_model_moves_with_the_foreign_key_drop(generated_app: GeneratedMigrations) -> None:
    set_up_owned_widget(generated_app)
    define_test_model("Buyer", {"name": models.CharField(max_length=50)})
    define_test_model("Widget", widget_fields(buyer=models.ForeignKey(f"{TEST_APP}.Buyer", models.CASCADE, null=True), extra=models.TextField(null=True)), {"constraints": [models.UniqueConstraint(fields=["name"], name="widget_name_uniq")]})

    output = run_makemigrations(interactive=False)

    original, follow_up = generated_app.names()[-2:]
    assert "AddField" in operation_names(generated_app, original)
    # The Owner table must outlive the foreign key that points at it, or the state Django renders between them is broken.
    assert operation_names(generated_app, follow_up) == ["DeferredRemoveField", "DeferredDeleteModel"]
    assert "0 findings need a manual fix" in output


# An AlterField of another field on the same model does not need the removal to have run, so it stays atomic while the drop moves.
@pytest.mark.django_db
def test_a_change_to_another_field_on_the_same_model_stays_behind_when_the_drop_moves(generated_app: GeneratedMigrations) -> None:
    define_test_model("Owner", {"name": models.CharField(max_length=50)})
    define_test_model("Widget", widget_fields(owner=models.ForeignKey(f"{TEST_APP}.Owner", models.CASCADE, null=True)))
    run_makemigrations(interactive=False)
    forget_test_models()
    define_test_model("Owner", {"name": models.CharField(max_length=50)})
    define_test_model("Widget", widget_fields(name=models.CharField(max_length=60)))

    output = run_makemigrations(interactive=False)

    original, follow_up = generated_app.names()[-2:]
    assert generated_app.load(original).atomic is True
    assert operation_names(generated_app, original) == ["AlterField"]
    assert generated_app.load(follow_up).atomic is False
    assert operation_names(generated_app, follow_up) == ["DeferredRemoveField"]
    assert "0 findings need a manual fix" in output


# A RunPython after the drop may read the column, so the fixer cannot move the drop past it and says so; E107 is then left for a person.
@pytest.mark.django_db
def test_hand_written_code_after_the_drop_leaves_it_for_a_person(generated_app: GeneratedMigrations) -> None:
    set_up_owned_widget(generated_app)
    define_test_model("Owner", {"name": models.CharField(max_length=50)})
    define_test_model("Buyer", {"name": models.CharField(max_length=50)})
    define_test_model("Widget", widget_fields(extra=models.TextField(null=True)))
    changes = {TEST_APP: [make_generated_migration([DeferredRemoveField("widget", "owner"), DeferredRemoveField("widget", "buyer"), migrations.RunPython(migrations.RunPython.noop), migrations.AddField("widget", "extra", models.TextField(null=True))], generated_app)]}

    report = AutoFixer(changes, connection).run()

    assert changes[TEST_APP][0].atomic is True
    assert any("left in an atomic migration" in note and "RunSQL, RunPython or SeparateDatabaseAndState follows it" in note for note in report.notes)
    assert "E107" in {finding.rule_id for finding in report.findings}


def make_generated_migration(operations: list[Operation], generated_app: GeneratedMigrations) -> migrations.Migration:
    latest = generated_app.names()[-1]
    migration = migrations.Migration("0099_hand_written", TEST_APP)
    migration.operations = operations
    migration.dependencies = [(TEST_APP, latest), ("deferred_migrations", "0001_initial")]
    return migration


# The guard on the fixer itself: a migration it took out of a transaction must never fail a re-run.
@pytest.mark.django_db
def test_the_fixer_refuses_to_write_a_non_atomic_migration_that_cannot_be_re_run(generated_app: GeneratedMigrations, monkeypatch: pytest.MonkeyPatch) -> None:
    set_up_owned_widget(generated_app)
    changes = {TEST_APP: [make_generated_migration([DeferredRemoveField("widget", "owner"), migrations.AddField("widget", "extra", models.TextField(null=True))], generated_app)]}
    # Simulate a bug that judged every operation re-runnable.
    monkeypatch.setattr("deferred_migrations.autofix.is_safe_to_rerun", lambda operation: True)

    with pytest.raises(CommandError, match="cannot be re-run safely"):
        AutoFixer(changes, connection).run()


# --- fix_deploy_safety ------------------------------------------------------------------------------------------------

HAND_WRITTEN = """from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("reporting", "0048_previous"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="report",
            name="report_title_uniq",
        ),
        migrations.RemoveField(
            model_name="report",
            name="brewery",
        ),
        migrations.RemoveField(
            model_name="report",
            name="created_by",
        ),
    ]
"""


def test_rewrite_makes_the_migration_non_atomic_and_the_constraint_removal_rerun_safe() -> None:
    result = rewrite_migration_source(HAND_WRITTEN, remove_field_count=2, delete_model_count=0, remove_constraint_count=1, make_non_atomic=True)

    assert result.problems == []
    assert "    atomic = False\n\n    dependencies = [\n" in result.source
    assert "RemoveConstraintIfExists(\n" in result.source
    assert "migrations.RemoveConstraint(" not in result.source
    assert "from deferred_migrations.operations import RemoveConstraintIfExists\n" in result.source

    again = rewrite_migration_source(result.source, remove_field_count=0, delete_model_count=0, make_non_atomic=True)

    assert not again.changed


def test_rewrite_turns_an_explicit_atomic_true_off() -> None:
    source = HAND_WRITTEN.replace("    dependencies = [", "    atomic = True\n\n    dependencies = [")

    result = rewrite_migration_source(source, remove_field_count=2, delete_model_count=0, remove_constraint_count=1, make_non_atomic=True)

    assert "atomic = True" not in result.source
    assert result.source.count("atomic = False") == 1


# --- Deadlock retries outside the schema editor -----------------------------------------------------------------------


def deadlock_error() -> OperationalError:
    error = OperationalError("deadlock detected")
    error.__cause__ = psycopg_errors.DeadlockDetected("deadlock detected")
    return error


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("test_app")
def test_migrate_pre_deploy_re_runs_migrate_after_a_deadlock(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    settings.DEFERRED_MIGRATIONS_LOCK_RETRIES = 3
    monkeypatch.setattr("deferred_migrations.management.commands.migrate_pre_deploy.retry_delay_seconds", lambda attempt: 0)
    real = migrate_pre_deploy.ddl_lock_timeout
    attempts: list[int] = []

    # An atomic migration's deadlock rolls its whole transaction back, which reaches the command as an OperationalError.
    @contextmanager
    def deadlocks_once(database: object) -> Iterator[None]:
        attempts.append(1)

        if len(attempts) == 1:
            raise deadlock_error()

        with real(database):
            yield

    monkeypatch.setattr(migrate_pre_deploy, "ddl_lock_timeout", deadlocks_once)
    output = StringIO()

    call_command("migrate_pre_deploy", stdout=output)

    assert len(attempts) == 2
    assert "Lock conflict" in output.getvalue()
    assert "retrying migrate (attempt 2 of 3)" in output.getvalue()


@pytest.mark.django_db(transaction=True)
@pytest.mark.usefixtures("parent_and_child")
def test_the_post_deploy_runner_retries_a_deadlocked_drop(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    settings.DEFERRED_MIGRATIONS_LOCK_RETRIES = 3
    row = DeferredOperation(app_label="dm", migration_name="0002", operation_index=0, sequence=0, kind=DeferredOperation.Kind.DROP_COLUMN, table_name="dm_deadlock_child", column_name="parent_id", sql='ALTER TABLE "dm_deadlock_child" DROP COLUMN IF EXISTS "parent_id"')
    original = connection.SchemaEditorClass.execute
    calls: list[object] = []

    def deadlocks_once(self: object, sql: object, params: object = ()) -> None:
        calls.append(sql)

        if len(calls) == 1:
            raise deadlock_error()

        return original(self, sql, params)

    monkeypatch.setattr(connection.SchemaEditorClass, "execute", deadlocks_once)
    delays: list[float] = []

    assert execute_row(connection, row, delays.append) is None
    assert len(delays) == 1
    assert "parent_id" not in column_names("dm_deadlock_child")


# --- Review fixes: what moves with a foreign key drop -----------------------------------------------------------------


def hand_migration(generated_app: GeneratedMigrations, operations: list[Operation]) -> dict[str, list[migrations.Migration]]:
    return {TEST_APP: [make_generated_migration(operations, generated_app)]}


def described(changes: dict[str, list[migrations.Migration]]) -> list[tuple[bool, list[str]]]:
    return [(migration.atomic, [type(operation).__name__ for operation in migration.operations]) for migration in changes[TEST_APP]]


# A state-only SeparateDatabaseAndState after the drop used to move with it and leave behind an operation that needed its state change, crashing the run with a KeyError.
@pytest.mark.django_db
def test_a_separate_database_and_state_after_the_drop_leaves_it_for_a_person(generated_app: GeneratedMigrations) -> None:
    set_up_owned_widget(generated_app)
    changes = hand_migration(
        generated_app,
        [
            DeferredRemoveField("widget", "owner"),
            migrations.SeparateDatabaseAndState(state_operations=[migrations.RenameModel("Buyer", "Purchaser")]),
            migrations.AddField("purchaser", "extra", models.TextField(null=True)),
        ],
    )

    report = AutoFixer(changes, connection).run()

    assert described(changes) == [(True, ["DeferredRemoveField", "SeparateDatabaseAndState", "AddField"])]
    assert any("SeparateDatabaseAndState follows it" in note for note in report.notes)
    assert "E107" in {finding.rule_id for finding in report.findings}


@pytest.mark.parametrize(
    "other",
    [
        pytest.param(migrations.AlterField("owner", "name", models.CharField(max_length=80)), id="a change to the referenced model"),
        pytest.param(migrations.CreateModel("Gadget", [("id", models.BigAutoField(primary_key=True)), ("owner", models.ForeignKey(f"{TEST_APP}.Owner", models.CASCADE))]), id="a new model with a foreign key to the same model"),
        pytest.param(migrations.AlterField("widget", "name", models.CharField(max_length=80)), id="a change to another field of the same model"),
    ],
)
@pytest.mark.django_db
def test_operations_that_do_not_need_the_drop_stay_behind_when_it_moves(generated_app: GeneratedMigrations, other: Operation) -> None:
    set_up_owned_widget(generated_app)
    changes = hand_migration(generated_app, [DeferredRemoveField("widget", "owner"), other])

    report = AutoFixer(changes, connection).run()

    assert described(changes) == [(True, [type(other).__name__]), (False, ["DeferredRemoveField"])]
    assert report.findings == []


@pytest.mark.django_db
def test_a_self_referencing_foreign_key_drop_moves_without_the_rest_of_its_model(generated_app: GeneratedMigrations) -> None:
    define_test_model("Widget", widget_fields(parent=models.ForeignKey(f"{TEST_APP}.Widget", models.CASCADE, null=True)))
    run_makemigrations(interactive=False)
    forget_test_models()
    changes = hand_migration(generated_app, [DeferredRemoveField("widget", "parent"), migrations.AlterField("widget", "name", models.CharField(max_length=80))])

    report = AutoFixer(changes, connection).run()

    assert described(changes) == [(True, ["AlterField"]), (False, ["DeferredRemoveField"])]
    assert report.findings == []


# An operation on the removed field itself must still follow the removal, so it moves too, and must be re-runnable to do so.
@pytest.mark.django_db
def test_an_operation_on_the_removed_field_must_move_with_it(generated_app: GeneratedMigrations) -> None:
    set_up_owned_widget(generated_app)
    changes = hand_migration(generated_app, [DeferredRemoveField("widget", "owner"), migrations.AddField("widget", "owner", models.IntegerField(null=True)), migrations.AddField("widget", "extra", models.TextField(null=True))])

    report = AutoFixer(changes, connection).run()

    assert described(changes)[0][0] is True
    assert any("Add field owner to widget follows it, depends on it and cannot be re-run safely" in note for note in report.notes)


# Not worth a split: the only other operation runs no SQL, so the drop cannot deadlock. The AlterField cannot be re-run, so the migration stays atomic.
@pytest.mark.django_db
def test_a_drop_beside_only_non_ddl_operations_stays_where_it_is(generated_app: GeneratedMigrations) -> None:
    set_up_owned_widget(generated_app)
    changes = hand_migration(generated_app, [DeferredRemoveField("widget", "owner"), migrations.AlterField("widget", "name", models.CharField(max_length=50, help_text="Shown to customers"))])

    report = AutoFixer(changes, connection).run()

    assert described(changes) == [(True, ["DeferredRemoveField", "AlterField"])]
    assert report.findings == []
    assert report.notes == []


# --- Review fixes: fix_deploy_safety end to end -----------------------------------------------------------------------

HAND_WRITTEN_HEADER = """from django.db import migrations
from django.db import models


class Migration(migrations.Migration):
    dependencies = [
        ("{app}", "{previous}"),
    ]

    operations = [
{operations}
    ]
"""


def write_hand_migration(generated_app: GeneratedMigrations, name: str, operations: str) -> pathlib.Path:
    path = generated_app.directory / f"{name}.py"
    path.write_text(HAND_WRITTEN_HEADER.format(app=TEST_APP, previous=generated_app.names()[-1], operations=operations))
    (generated_app.directory / "max_migration.txt").write_text(f"{name}\n")
    return path


# The regression the review found: a RemoveConstraint in a migration that stays atomic made every other fix in it refuse.
@pytest.mark.django_db
def test_fix_deploy_safety_still_fixes_an_atomic_migration_with_a_constraint_removal(generated_app: GeneratedMigrations) -> None:
    set_up_owned_widget(generated_app)
    path = write_hand_migration(
        generated_app,
        "0099_hand_written",
        """        migrations.RemoveConstraint(model_name="widget", name="widget_name_uniq"),
        migrations.AddField(model_name="widget", name="extra", field=models.TextField(null=True)),
        migrations.RemoveField(model_name="widget", name="note"),""",
    )
    stdout = StringIO()

    call_command("fix_deploy_safety", TEST_APP, stdout=stdout)

    source = path.read_text()
    assert f"Fixed {TEST_APP}.0099_hand_written" in stdout.getvalue()
    assert "DeferredRemoveField(" in source
    assert "migrations.RemoveConstraint(" in source
    assert "atomic = False" not in source


@pytest.mark.django_db
def test_fix_deploy_safety_moves_a_reporting_0049_shaped_migration_out_of_its_transaction(generated_app: GeneratedMigrations) -> None:
    set_up_owned_widget(generated_app)
    path = write_hand_migration(
        generated_app,
        "0099_hand_written",
        """        migrations.RemoveConstraint(model_name="widget", name="widget_name_uniq"),
        migrations.RemoveField(model_name="widget", name="owner"),
        migrations.RemoveField(model_name="widget", name="buyer"),""",
    )
    stdout = StringIO()

    call_command("fix_deploy_safety", TEST_APP, stdout=stdout)

    source = path.read_text()
    assert f"Fixed {TEST_APP}.0099_hand_written" in stdout.getvalue()
    assert "    atomic = False\n" in source
    assert "RemoveConstraintIfExists(" in source
    assert "migrations.RemoveConstraint(" not in source
    assert source.count("DeferredRemoveField(") == 2


# E107 on an already-deferred migration that also holds something that cannot be re-run needs a person to split it.
@pytest.mark.django_db
def test_fix_deploy_safety_leaves_an_e107_it_cannot_fix_for_a_person(generated_app: GeneratedMigrations) -> None:
    set_up_owned_widget(generated_app)
    path = write_hand_migration(
        generated_app,
        "0099_hand_written",
        """        DeferredRemoveField(model_name="widget", name="owner"),
        DeferredRemoveField(model_name="widget", name="buyer"),
        migrations.AddField(model_name="widget", name="extra", field=models.TextField(null=True)),""",
    )
    path.write_text(path.read_text().replace("from django.db import models\n", "from django.db import models\n\nfrom deferred_migrations.operations import DeferredRemoveField\n").replace("    dependencies = [\n", '    dependencies = [\n        ("deferred_migrations", "0001_initial"),\n'))
    before = path.read_text()
    stdout = StringIO()

    call_command("fix_deploy_safety", TEST_APP, stdout=stdout)

    assert path.read_text() == before
    assert "Needs a decision" in stdout.getvalue()
    assert "E107" in stdout.getvalue()


# --- Review fixes: backfill deadlocks ---------------------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_a_deadlocked_backfill_batch_is_retried_in_place(settings: Settings, scratch_tables: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    scratch_tables.append("dm_deadlock_backfill")
    settings.DEFERRED_MIGRATIONS_LOCK_RETRIES = 3

    with connection.cursor() as cursor:
        cursor.execute("CREATE TABLE dm_deadlock_backfill (id integer PRIMARY KEY, value integer)")
        cursor.execute("INSERT INTO dm_deadlock_backfill SELECT n, NULL FROM generate_series(1, 5) n")

    original = backfill.run_update
    calls: list[str] = []

    def deadlocks_once(database: object, sql: str, params: list[object]) -> int:
        calls.append(sql)

        if len(calls) == 1:
            raise deadlock_error()

        return original(database, sql, params)

    monkeypatch.setattr(backfill, "run_update", deadlocks_once)

    updated = backfill.run_batched_update(connection, "dm_deadlock_backfill", "id", "value = id", "value IS NULL", "test", sleep=lambda seconds: None)

    assert updated == 5
    assert len(calls) >= 2


# --- CodeRabbit review fixes ------------------------------------------------------------------------------------------


def widget_state(**fields: models.Field) -> ModelState:
    return ModelState(TEST_APP, "Widget", [("id", models.BigAutoField(primary_key=True)), *fields.items()], options={})


@pytest.mark.parametrize(
    ("target", "expected"),
    [
        pytest.param(f"{TEST_APP}.Owner", (TEST_APP, "owner"), id="qualified"),
        pytest.param("Owner", (TEST_APP, "owner"), id="unqualified"),
        pytest.param("self", (TEST_APP, "widget"), id="self"),
    ],
)
def test_a_hand_written_foreign_key_target_resolves_like_django(target: str, expected: tuple[str, str]) -> None:
    drop = ForeignKeyDrop.of(DeferredRemoveField("widget", "owner"), widget_state(owner=models.ForeignKey(target, models.CASCADE)), can_deadlock=True)

    assert drop.related == {expected}
    assert drop.is_needed_by(migrations.DeleteModel(expected[1].capitalize()), TEST_APP)


# Dropping the unique constraint a to_field relies on fails while the foreign key still exists, so that change has to wait for the drop.
def test_a_change_to_the_to_field_target_needs_the_drop() -> None:
    drop = ForeignKeyDrop.of(DeferredRemoveField("widget", "owner"), widget_state(owner=models.ForeignKey(f"{TEST_APP}.Owner", models.CASCADE, to_field="code")), can_deadlock=True)

    assert drop.is_needed_by(migrations.AlterField("owner", "code", models.CharField(max_length=10)), TEST_APP)
    assert not drop.is_needed_by(migrations.AlterField("owner", "name", models.CharField(max_length=80)), TEST_APP)


def test_a_model_without_a_table_drops_no_foreign_keys() -> None:
    fields = [("id", models.BigAutoField(primary_key=True)), ("a", models.ForeignKey("shop.Account", models.CASCADE)), ("b", models.ForeignKey("shop.User", models.CASCADE))]

    assert foreign_keys_dropped(DeferredDeleteModel("Legacy"), ModelState("shop", "Legacy", fields, options={"managed": False})) == 0
    assert foreign_keys_dropped(DeferredDeleteModel("Legacy"), ModelState("shop", "Legacy", fields, options={})) == 2


def test_e107_an_alter_constraint_is_not_ddl() -> None:
    other = migrations.AlterConstraint("report", "report_title_uniq", models.UniqueConstraint(fields=["title"], name="report_title_uniq", violation_error_message="Pick another title."))

    assert e107_messages([DeferredRemoveField("report", "account"), other]) == []


@pytest.mark.django_db
def test_constraint_exists_finds_a_constraint_on_a_schema_qualified_table() -> None:
    with connection.cursor() as cursor:
        cursor.execute("CREATE SCHEMA dm_billing")
        cursor.execute("CREATE TABLE dm_billing.orders (id integer, code text CONSTRAINT orders_code_uniq UNIQUE)")
        cursor.execute("CREATE UNIQUE INDEX orders_code_partial ON dm_billing.orders (code) WHERE id > 0")

    with connection.schema_editor() as editor:
        assert constraint_exists(editor, '"dm_billing"."orders"', "orders_code_uniq")
        assert constraint_exists(editor, '"dm_billing"."orders"', "orders_code_partial")
        assert not constraint_exists(editor, '"dm_billing"."orders"', "orders_missing")
        assert not constraint_exists(editor, "orders", "orders_code_uniq")
        assert not constraint_exists(editor, "dm_no_such_table", "orders_code_uniq")


ATOMIC_SOURCE = """from django.db import migrations


class Migration(migrations.Migration):
{atomic}    dependencies = [
        ("reporting", "0048_previous"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="report",
            name="brewery",
        ),
    ]
"""


@pytest.mark.parametrize(
    ("atomic", "expected"),
    [
        pytest.param("    atomic = True  # keep this comment\n\n", "    atomic = False  # keep this comment\n", id="a trailing comment"),
        pytest.param("    atomic=True\n\n", "    atomic = False\n", id="no spaces"),
        pytest.param("    atomic = False\n\n", "    atomic = False\n", id="already non-atomic"),
    ],
)
def test_rewrite_turns_off_atomic_however_it_is_written(atomic: str, expected: str) -> None:
    result = rewrite_migration_source(ATOMIC_SOURCE.format(atomic=atomic), remove_field_count=1, delete_model_count=0, make_non_atomic=True)

    assert result.problems == []
    assert expected in result.source
    assert result.source.count("atomic") == 1


@pytest.mark.parametrize(
    "atomic",
    [
        pytest.param("    atomic = True\n    atomic = True\n\n", id="assigned twice"),
        pytest.param("    atomic = settings.MIGRATIONS_ATOMIC\n\n", id="not a literal"),
        pytest.param("    atomic = 1\n\n", id="not a boolean"),
    ],
)
def test_rewrite_refuses_an_atomic_setting_it_cannot_change(atomic: str) -> None:
    source = ATOMIC_SOURCE.format(atomic=atomic)

    result = rewrite_migration_source(source, remove_field_count=1, delete_model_count=0, make_non_atomic=True)

    assert result.source == source
    assert not result.changed
    assert "set atomic = False by hand" in result.problems[0]


def test_rewrite_ignores_an_atomic_keyword_inside_an_operation() -> None:
    source = ATOMIC_SOURCE.format(atomic="").replace("    operations = [\n", "    operations = [\n        migrations.RunPython(\n            migrations.RunPython.noop,\n            atomic=True,\n        ),\n")

    result = rewrite_migration_source(source, remove_field_count=1, delete_model_count=0, make_non_atomic=True)

    assert result.problems == []
    assert "    atomic = False\n\n    dependencies = [" in result.source
    assert "            atomic=True,\n" in result.source


# A CHECK constraint and an ordinary index can share a name; the index must not make a dropped CHECK look present, on a re-run or a rollback.
@pytest.mark.django_db
def test_an_index_sharing_a_check_constraints_name_does_not_hide_its_removal(constrained_state: ProjectState) -> None:
    with connection.cursor() as cursor:
        cursor.execute("CREATE INDEX order_amount_positive ON dm_shop_order (amount)")

    operations = [RemoveConstraintIfExists("order", "order_amount_positive")]
    apply_operations("dm_shop", constrained_state, operations, atomic=False, name="0003")
    apply_operations("dm_shop", constrained_state, operations, atomic=False, name="0003")

    with connection.cursor() as cursor:
        assert connection.introspection.get_constraints(cursor, "dm_shop_order")["order_amount_positive"]["check"] is False

    unapply_operations("dm_shop", constrained_state, operations, atomic=False, name="0003")

    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM pg_constraint WHERE conname = 'order_amount_positive' AND contype = 'c'")
        assert cursor.fetchone()[0] == 1


def test_rewrite_refuses_a_directly_imported_remove_constraint_when_making_a_migration_non_atomic() -> None:
    source = HAND_WRITTEN.replace("from django.db import migrations\n", "from django.db import migrations\nfrom django.db.migrations import RemoveConstraint\n")

    result = rewrite_migration_source(source, remove_field_count=2, delete_model_count=0, remove_constraint_count=1, make_non_atomic=True)

    assert result.source == source
    assert result.problems == ["RemoveConstraint is imported directly; rewrite this migration by hand."]

    # An atomic migration leaves its RemoveConstraint alone, so the import does not matter there.
    assert rewrite_migration_source(source, remove_field_count=2, delete_model_count=0).problems == []


# --- CodeRabbit review fixes, round 3 ---------------------------------------------------------------------------------


# An E010 names a baseline migration that is not in the graph, so looking it up crashed the command before it reported anything.
@pytest.mark.django_db
def test_fix_deploy_safety_reports_an_e010_without_crashing(generated_app: GeneratedMigrations) -> None:
    (generated_app.directory / "deferred_migrations_baseline.txt").write_text("0099_squashed_away\n")
    stdout = StringIO()

    call_command("fix_deploy_safety", TEST_APP, stdout=stdout)

    assert "Needs a decision" in stdout.getvalue()
    assert "E010" in stdout.getvalue()


# A plain removal whose E001 is suppressed is not rewritten, so the migration must not leave its transaction around it.
@pytest.mark.django_db
def test_fix_deploy_safety_keeps_a_migration_atomic_while_a_plain_removal_stays_in_it(generated_app: GeneratedMigrations) -> None:
    set_up_owned_widget(generated_app)
    path = write_hand_migration(
        generated_app,
        "0099_hand_written",
        """        DeferredRemoveField(model_name="widget", name="owner"),
        DeferredRemoveField(model_name="widget", name="buyer"),
        m.RemoveField(model_name="widget", name="note"),""",
    )
    source = path.read_text().replace("from django.db import models\n", "from django.db import models\nfrom django.db import migrations as m\n\nfrom deferred_migrations.operations import DeferredRemoveField\n")
    source = source.replace("    dependencies = [\n", '    deploy_safety_allowed = {"E001": "note is unused."}\n\n    dependencies = [\n        ("deferred_migrations", "0001_initial"),\n')
    path.write_text(source)
    stdout = StringIO()

    call_command("fix_deploy_safety", TEST_APP, stdout=stdout)

    assert path.read_text() == source
    assert "Needs a decision" in stdout.getvalue()
    assert "E107" in stdout.getvalue()


@pytest.mark.parametrize(
    "operation",
    [
        pytest.param(migrations.RemoveConstraint("owner", "owner_code_uniq"), id="a constraint removal"),
        pytest.param(migrations.AlterUniqueTogether("owner", set()), id="a unique_together change"),
    ],
)
def test_removing_the_uniqueness_a_to_field_relies_on_needs_the_drop(operation: Operation) -> None:
    to_field = ForeignKeyDrop.of(DeferredRemoveField("widget", "owner"), widget_state(owner=models.ForeignKey(f"{TEST_APP}.Owner", models.CASCADE, to_field="code")), can_deadlock=True)
    to_primary_key = ForeignKeyDrop.of(DeferredRemoveField("widget", "owner"), widget_state(owner=models.ForeignKey(f"{TEST_APP}.Owner", models.CASCADE)), can_deadlock=True)

    assert to_field.is_needed_by(operation, TEST_APP)
    assert not to_primary_key.is_needed_by(operation, TEST_APP)


# The concurrent-build pass moved the re-added owner field to the follow-up already; appending the drop after it would remove the new field instead of the old one.
@pytest.mark.django_db
def test_a_drop_is_not_appended_after_a_moved_operation_that_needs_it(generated_app: GeneratedMigrations) -> None:
    set_up_owned_widget(generated_app)
    changes = hand_migration(
        generated_app,
        [
            DeferredRemoveField("widget", "owner"),
            migrations.AddField("widget", "owner", models.IntegerField(null=True, db_index=True, db_column="owner_number")),
            migrations.AddField("widget", "extra", models.TextField(null=True)),
        ],
    )

    report = AutoFixer(changes, connection).run()

    assert isinstance(changes[TEST_APP][0].operations[0], DeferredRemoveField)
    assert any("was already moved to" in note for note in report.notes)


@pytest.mark.parametrize(
    ("constraint", "expected"),
    [
        pytest.param(models.UniqueConstraint(fields=["code"], name="u"), "constraint", id="a plain unique constraint"),
        pytest.param(models.UniqueConstraint(fields=["code"], condition=models.Q(status="new"), name="u"), "unique_index", id="a conditional unique constraint"),
        pytest.param(models.UniqueConstraint(Lower("code"), name="u"), "unique_index", id="an expression unique constraint"),
        pytest.param(models.CheckConstraint(condition=models.Q(amount__gte=0), name="c"), "constraint", id="a check constraint"),
    ],
)
def test_constraints_are_looked_up_where_django_keeps_them(constraint: models.BaseConstraint, expected: str) -> None:
    assert stored_as(constraint) == expected


# A plain unique constraint replaced by a same-named unique index (say, a conditional constraint), interrupted after the index was built: the index must not look like the table constraint on the re-run.
@pytest.mark.django_db
def test_an_index_sharing_a_unique_constraints_name_does_not_hide_its_removal(constrained_state: ProjectState) -> None:
    operations = [RemoveConstraintIfExists("order", "order_reference_uniq")]
    apply_operations("dm_shop", constrained_state, operations, atomic=False, name="0003")

    with connection.cursor() as cursor:
        cursor.execute("CREATE UNIQUE INDEX order_reference_uniq ON dm_shop_order (reference) WHERE status = 'new'")

    apply_operations("dm_shop", constrained_state, operations, atomic=False, name="0003")

    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM pg_class WHERE relname = 'order_reference_uniq'")
        assert cursor.fetchone()[0] == 1


@pytest.mark.django_db
def test_a_constraint_name_wrapped_in_double_quotes_is_found() -> None:
    with connection.cursor() as cursor:
        cursor.execute("CREATE TABLE dm_quoted (amount integer CONSTRAINT amount_ok CHECK (amount >= 0))")

    with connection.schema_editor() as editor:
        assert constraint_exists(editor, "dm_quoted", '"amount_ok"', stored_as="constraint")
        assert constraint_exists(editor, "dm_quoted", "amount_ok", stored_as="constraint")


@pytest.mark.parametrize(
    "noop",
    [
        pytest.param(migrations.RunSQL(migrations.RunSQL.noop, migrations.RunSQL.noop), id="RunSQL.noop"),
        pytest.param(migrations.RunPython(migrations.RunPython.noop, migrations.RunPython.noop), id="RunPython.noop"),
    ],
)
def test_e107_djangos_explicit_no_ops_are_not_ddl(noop: Operation) -> None:
    assert e107_messages([DeferredRemoveField("report", "account"), noop]) == []
    assert len(e107_messages([DeferredRemoveField("report", "account"), migrations.RunSQL("SELECT 1")])) == 1


@pytest.mark.parametrize(
    "imports",
    [
        pytest.param("from django.db.migrations import (\n    RemoveConstraint as DropConstraint,\n)\n", id="parenthesised"),
        pytest.param("from django.db.migrations import *\n", id="star"),
    ],
)
def test_rewrite_refuses_other_direct_remove_constraint_imports(imports: str) -> None:
    source = HAND_WRITTEN.replace("from django.db import migrations\n", f"from django.db import migrations\n{imports}")

    result = rewrite_migration_source(source, remove_field_count=2, delete_model_count=0, remove_constraint_count=1, make_non_atomic=True)

    assert result.problems == ["RemoveConstraint is imported directly; rewrite this migration by hand."]


def test_rewrite_ignores_atomic_in_a_docstring() -> None:
    source = ATOMIC_SOURCE.format(atomic='    """\n    atomic = True\n    """\n\n')

    result = rewrite_migration_source(source, remove_field_count=1, delete_model_count=0, make_non_atomic=True)

    assert result.problems == []
    assert '    """\n    atomic = True\n    """\n' in result.source
    assert "    atomic = False\n\n    dependencies = [" in result.source


# --- Review round 2 ---------------------------------------------------------------------------------------------------


# E107 runs over every operation makemigrations is about to write, so judging one must not change it: an options dict that gained `indexes` and `constraints` would be written into the file.
def test_judging_a_create_model_leaves_its_options_unchanged() -> None:
    created = migrations.CreateModel("Ledger", [("id", models.BigAutoField(primary_key=True))], options={"ordering": ["id"]})

    e107_messages([created, DeferredRemoveField("report", "account")])

    assert created.options == {"ordering": ["id"]}


# A swapped-out model has no table of its own, so creating it runs no SQL beside the drop.
@pytest.mark.parametrize(
    ("swapped_to", "expected"),
    [
        pytest.param("shop.User", 0, id="swapped out"),
        pytest.param("shop.LegacyUser", 1, id="the setting names this model"),
    ],
)
def test_e107_creating_a_swapped_out_model_is_not_ddl(settings: Settings, swapped_to: str, expected: int) -> None:
    settings.DM_TEST_SWAPPABLE_USER = swapped_to
    created = migrations.CreateModel("LegacyUser", [("id", models.BigAutoField(primary_key=True))], options={"swappable": "DM_TEST_SWAPPABLE_USER"})

    assert len(e107_messages([created, DeferredRemoveField("report", "account")])) == expected


# Mirrors Django's Options.swapped, which decides whether a model's operations run: the model name is compared case-insensitively, an empty setting means not swapped, and a malformed one means swapped.
@pytest.mark.parametrize(
    ("setting", "owns_table"),
    [
        pytest.param("shop.LegacyUser", True, id="the setting names this model"),
        pytest.param("shop.legacyuser", True, id="the setting names this model in lower case"),
        pytest.param("shop.User", False, id="swapped for another model"),
        pytest.param("", True, id="an empty setting"),
        pytest.param(None, True, id="no setting"),
        pytest.param("not-a-model-label", False, id="a malformed setting"),
    ],
)
def test_has_own_table_decides_swapping_as_django_does(settings: Settings, setting: str | None, owns_table: bool) -> None:
    settings.DM_TEST_SWAPPABLE_USER = setting

    assert has_own_table(ModelState("shop", "LegacyUser", [("id", models.BigAutoField(primary_key=True))], options={"swappable": "DM_TEST_SWAPPABLE_USER"})) is owns_table


# Django skips every operation on a model without its own table (allow_migrate_model), so field and index changes there run no SQL beside the drop.
@pytest.mark.parametrize(
    "other",
    [
        pytest.param(migrations.AlterField("legacy", "code", models.CharField(max_length=40)), id="a wider column"),
        pytest.param(migrations.AddField("legacy", "note", models.TextField(null=True)), id="a new column"),
        pytest.param(migrations.AddIndex("legacy", models.Index(fields=["code"], name="legacy_code_idx")), id="a new index"),
    ],
)
def test_e107_a_change_to_an_unmanaged_model_is_not_ddl(other: Operation) -> None:
    unmanaged = migrations.CreateModel("Legacy", [("id", models.BigAutoField(primary_key=True)), ("code", models.CharField(max_length=20))], options={"managed": False})

    assert e107_messages([unmanaged, DeferredRemoveField("report", "account"), other]) == []


@pytest.mark.django_db
def test_fix_deploy_safety_accepts_the_start_of_a_migration_name(generated_app: GeneratedMigrations) -> None:
    path = write_hand_migration(generated_app, "0002_hand_written", """        migrations.RemoveField(model_name="widget", name="note"),""")
    stdout = StringIO()

    call_command("fix_deploy_safety", TEST_APP, "0002", stdout=stdout)

    assert f"Fixed {TEST_APP}.0002_hand_written" in stdout.getvalue()
    assert "DeferredRemoveField" in path.read_text()


@pytest.mark.django_db
def test_fix_deploy_safety_refuses_an_app_or_migration_it_cannot_find(generated_app: GeneratedMigrations) -> None:
    write_hand_migration(generated_app, "0002_hand_written", """        migrations.RemoveField(model_name="widget", name="note"),""")

    with pytest.raises(CommandError, match="No installed app with label"):
        call_command("fix_deploy_safety", "no_such_app", stdout=StringIO())

    with pytest.raises(CommandError, match="Cannot find a migration matching '0009'"):
        call_command("fix_deploy_safety", TEST_APP, "0009", stdout=StringIO())

    with pytest.raises(CommandError, match="More than one migration matches '000'"):
        call_command("fix_deploy_safety", TEST_APP, "000", stdout=StringIO())


@pytest.mark.django_db
def test_fix_deploy_safety_says_when_there_is_nothing_to_fix(generated_app: GeneratedMigrations) -> None:
    stdout = StringIO()

    call_command("fix_deploy_safety", TEST_APP, stdout=stdout)

    assert stdout.getvalue() == "Nothing to fix.\n"
