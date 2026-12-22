# Adopting in an existing project

## Start from here

Your existing migrations were written without the checks, and most have already run. A baseline tells the checks where to start:

```sh
python manage.py deferred_migrations_baseline
```

!!! warning "Deploy pending migrations first"
    The baseline also hides migrations that are written but not yet applied everywhere, and `migrate_pre_deploy` won't check them either. Create it when every environment is up to date. Otherwise, edit the file to name the last migration that has been applied everywhere.

This writes `migrations/deferred_migrations_baseline.txt` in each of your apps, naming its latest migration. Commit the files, then add `check_deploy_safety` to CI. Only migrations written from now on are checked.

Change your deploy at the same time. Once the package is installed, `migrate` is [refused at the command line](deploying.md#plain-migrate), so a deploy script that still uses it will fail.

Before you [rename a model](renaming.md#rename-a-model), deploy the package once.

## Baselines

The file holds one migration name. That migration, and every earlier one in the same app, isn't checked.

| Situation | What happens, or what to do |
|---|---|
| Your app has no baseline file | All its migrations are checked. New apps are covered, and a file deleted by accident fails loudly |
| The file names a migration that doesn't exist | [E010](../reference/checks.md#e010). None of the app's migrations are checked until you fix it |
| You squash past the named migration | Change the file to name the squashed migration |
| Upgrading the package flags old migrations | Move the baseline past them. Never edit a migration that has been applied |

The command keeps existing files. To move them all to the latest migration, pass `--overwrite`. To do one app, add `--app`:

```sh
python manage.py deferred_migrations_baseline --app sales --overwrite
```

It stops with an error if the app doesn't exist, has no migrations or is a third-party app. *Changed in 1.1.1:* before that, it did nothing and exited 0.

!!! warning
    Moving a baseline hides unsafe migrations that haven't been deployed yet. Run `check_deploy_safety` before you use `--overwrite`.

`migrate_pre_deploy` only checks migrations that haven't been applied, so a new rule never stops a deploy because of an old migration.

## Suppressions

To allow one rule in one migration, give the reason on the `Migration` class:

```python
class Migration(migrations.Migration):
    deploy_safety_allowed = {"E103": "lead_status has about 40 rows per account."}
```

It applies to that rule for the whole migration. An empty reason or an unknown rule is reported as [E009](../reference/checks.md#e009), which can't be suppressed.

The E1xx rules are about locks and can't see how big a table is, so a small table is the usual good reason. Write down something a reviewer can check. Never suppress [E107](../reference/checks.md#e107) just to get a deploy through.

`makemigrations` can't read a suppression you haven't written yet, so it may still make the operation concurrent. That does no harm on a small table.

## Third-party apps

Apps installed in `site-packages` or `dist-packages` aren't checked, unless they ship their own baseline file. An app you install in editable mode lives elsewhere, so it counts as yours.

A third-party app's own `RemoveField` therefore runs as normal, before the rollout. Read the release notes when you upgrade one.

## Squash migrations

Squashing works as usual, but empty the queue before you delete the history it relies on:

1. Squash, and deploy the squashed migration with its `replaces` list. Queued drops from the replaced migrations still run.
2. Run `migrate_post_deploy` in every environment until nothing is left. `migrate_post_deploy --dry-run` shows what remains.
3. Only then remove `replaces`, and run `migrate --prune` if you use it.

If you remove `replaces` too early, rows from the replaced migrations are left alone. After `migrate --prune`, the next `migrate_pre_deploy` deletes the column and table drops among them, so those columns are never dropped. Trigger and view drops are kept, and block later drops on the same table until you deal with them.
