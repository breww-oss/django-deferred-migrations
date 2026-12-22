from io import StringIO

import pytest
from django.core.management import CommandError
from django.core.management import call_command
from django.db import migrations
from django.db import models

from deferred_migrations.models import DeferredOperation
from deferred_migrations.operations import DeferredRenameModel
from tests.makemigrations_harness import TEST_APP
from tests.makemigrations_harness import GeneratedMigrations
from tests.makemigrations_harness import forget_test_models
from tests.makemigrations_harness import run_makemigrations
from tests.makemigrations_harness import widget_fields
from tests.migration_helpers import define_test_model
from tests.migration_helpers import relation_kind


@pytest.mark.django_db
def test_an_eligible_model_rename_is_written_deferred_with_the_rename_record_dependency(generated_app: GeneratedMigrations) -> None:
    define_test_model("Gizmo", widget_fields())

    output = run_makemigrations()

    written = generated_app.load(generated_app.names()[1])
    assert [type(operation) for operation in written.operations] == [DeferredRenameModel]
    assert ("deferred_migrations", "0002_modelrename") in written.dependencies
    assert "deferred_migrations.E" not in output


@pytest.mark.django_db
def test_update_refuses_an_eligible_model_rename(generated_app: GeneratedMigrations) -> None:
    define_test_model("Widget", widget_fields(extra=models.TextField(null=True)))
    run_makemigrations(interactive=False)
    forget_test_models()
    define_test_model("Gizmo", widget_fields(extra=models.TextField(null=True)))

    with pytest.raises(CommandError, match="normal makemigrations run"):
        run_makemigrations("--update")


@pytest.mark.django_db(transaction=True)
def test_a_generated_model_rename_serves_the_old_name_until_post_deploy(generated_app: GeneratedMigrations) -> None:
    call_command("migrate", "deferred_migrations_testapp", verbosity=0)
    define_test_model("Gizmo", widget_fields())
    run_makemigrations()

    call_command("migrate_pre_deploy", stdout=StringIO())

    assert relation_kind("deferred_migrations_testapp_widget") == "v"

    call_command("migrate_post_deploy", stdout=StringIO())

    assert relation_kind("deferred_migrations_testapp_widget") is None
    assert relation_kind("deferred_migrations_testapp_gizmo") == "r"


# Django writes RenameModel then AlterModelTable, which renames the table and then renames it back. Pinning the name first means neither touches the database.
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("update", [False, True])
def test_a_class_rename_that_pins_the_old_table_changes_nothing_in_the_database(generated_app: GeneratedMigrations, update: bool) -> None:
    if update:
        define_test_model("Widget", widget_fields(extra=models.TextField(null=True)))
        run_makemigrations(interactive=False)
        forget_test_models()

    call_command("migrate", TEST_APP, "0001", verbosity=0)
    define_test_model("Gizmo", widget_fields(**({"extra": models.TextField(null=True)} if update else {})), {"db_table": f"{TEST_APP}_widget"})
    output = run_makemigrations(*(["--update"] if update else []))

    written = generated_app.load(generated_app.names()[-1])
    assert [type(operation) for operation in written.operations][-2:] == [migrations.AlterModelTable, migrations.RenameModel]
    assert "deferred_migrations.E" not in output

    call_command("migrate_pre_deploy", stdout=StringIO())

    assert relation_kind(f"{TEST_APP}_widget") == "r"
    assert relation_kind(f"{TEST_APP}_gizmo") is None
    assert not DeferredOperation.objects.exists()

    call_command("migrate", TEST_APP, "0001", verbosity=0)
    assert relation_kind(f"{TEST_APP}_widget") == "r"


@pytest.mark.django_db
def test_a_class_rename_to_a_different_pinned_table_is_still_e005(generated_app: GeneratedMigrations) -> None:
    define_test_model("Gizmo", widget_fields(), {"db_table": "gizmos"})

    assert "deferred_migrations.E005" in run_makemigrations()
