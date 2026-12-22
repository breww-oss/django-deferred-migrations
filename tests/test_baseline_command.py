from io import StringIO
from pathlib import Path

import pytest
from django.core.management import CommandError
from django.core.management import call_command
from django.test import override_settings


# MIGRATION_MODULES={} clears any per-test override so the loader sees every app's real migrations, which is what the baseline command reads.
@pytest.mark.django_db
@override_settings(MIGRATION_MODULES={})
def test_baseline_names_the_apps_leaf_and_does_not_overwrite_an_existing_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = tmp_path / "deferred_migrations_baseline.txt"
    monkeypatch.setattr("deferred_migrations.management.commands.deferred_migrations_baseline.baseline_path", lambda app_label: path)

    call_command("deferred_migrations_baseline", "--app", "deferred_migrations", stdout=StringIO())
    assert path.read_text() == "0002_modelrename\n"

    path.write_text("0002_already_chosen\n")
    call_command("deferred_migrations_baseline", "--app", "deferred_migrations", stdout=StringIO())
    assert path.read_text() == "0002_already_chosen\n"


@pytest.mark.django_db
@override_settings(MIGRATION_MODULES={})
@pytest.mark.parametrize(("app_label", "message"), [("deferred_migration", "No installed app with label"), ("contenttypes", "third-party"), ("testapp_without_migrations", "has no migrations")])
def test_baseline_refuses_an_app_it_cannot_write_a_baseline_for(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, app_label: str, message: str) -> None:
    path = tmp_path / "deferred_migrations_baseline.txt"
    monkeypatch.setattr("deferred_migrations.management.commands.deferred_migrations_baseline.baseline_path", lambda app_label: path)

    if app_label == "testapp_without_migrations":
        app_label = "deferred_migrations"
        monkeypatch.setattr("django.db.migrations.graph.MigrationGraph.leaf_nodes", lambda graph, app=None: [])

    # Nothing is written for the valid app either.
    with pytest.raises(CommandError, match=message):
        call_command("deferred_migrations_baseline", "--app", "deferred_migrations", "--app", app_label, stdout=StringIO())

    assert not path.exists()
