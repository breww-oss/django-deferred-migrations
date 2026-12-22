# Quickstart

This sets up the package and takes one field removal through both phases on your own machine.

## Install

```sh
pip install django-deferred-migrations
```

Add the app at the top of `INSTALLED_APPS`:

```python title="settings.py"
INSTALLED_APPS = [
    "deferred_migrations",
    # ... your other apps
]
```

It replaces the `makemigrations` and `migrate` commands, so it must come before any other app that ships either of them, such as django-linear-migrations. The system checks [W001 and W002](reference/checks.md#system-checks) warn you if it doesn't.

The app must be installed wherever migrations run. There is no separate step to create its tables: `migrate_pre_deploy` and `migrate_full` do that first.

## Record where checking starts

In a project that already has migrations, write a baseline so only new ones are checked. Skip this in a new project.

```sh
python manage.py deferred_migrations_baseline
```

Commit the `deferred_migrations_baseline.txt` files it writes. [Adopting in an existing project](guides/adopting.md) explains them.

## Bring your database up to date

Plain `migrate` is now [refused at the command line](guides/deploying.md#plain-migrate). For local development, use:

```sh
python manage.py migrate_full
```

## Remove a field

Delete a field from a model, here `legacy_ref` on `Invoice` in an app called `sales`, and generate the migration as usual:

```console
$ python manage.py makemigrations sales
Migrations for 'sales':
  sales/migrations/0002_remove_invoice_legacy_ref.py
    - Remove field legacy_ref from invoice (column dropped after deploy)
Made deploy-safe: sales.0002_remove_invoice_legacy_ref: Remove field legacy_ref from invoice is deferred until after deploy
1 migration made deploy-safe; 0 findings need a manual fix (see the fixing-deploy-safety skill).
```

The migration uses `DeferredRemoveField` in place of `RemoveField`:

```python
operations = [
    deferred_migrations.operations.DeferredRemoveField(
        model_name="invoice",
        name="legacy_ref",
    ),
]
```

## Run the two phases

The first phase is safe while old code is running. The column stays, and its drop is queued:

```console
$ python manage.py migrate_pre_deploy
...
  Applying sales.0002_remove_invoice_legacy_ref... OK
Queued for post-deploy: sales.0002_remove_invoice_legacy_ref[0.0] drop_column sales_invoice
```

The second phase runs once the old code has gone:

```console
$ python manage.py migrate_post_deploy
Ran row 1: sales.0002_remove_invoice_legacy_ref[0.0] drop_column sales_invoice
```

## Add it to CI and your deploy

1. Run `python manage.py check_deploy_safety` in CI. It needs no database.
2. Run `migrate_pre_deploy` before the rollout.
3. Run `migrate_post_deploy --wait-before-seconds N` after it, where `N` is the longest time an old process can keep serving once the rollout has finished.

!!! warning "Both phases must run"
    If `migrate_post_deploy` never runs, nothing fails, but removed columns and tables stay in the database. A failed drop also exits 0 by default. [Deploying](guides/deploying.md#find-out-when-a-drop-fails) shows how to get told about it.

## Next steps

- Set up your deploy: [Deploying](guides/deploying.md)
- See what `makemigrations` does for you: [Generating migrations](guides/generating-migrations.md)
- Test your project's migrations: [Local development and testing](guides/local-development.md)
