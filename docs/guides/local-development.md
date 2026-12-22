# Local development and testing

## Migrate your local database

`migrate_full` runs both phases, one straight after the other:

```sh
python manage.py migrate_full
```

!!! danger "Never use `migrate_full` in a deploy"
    It drops columns while old code is still serving, which is the failure this package exists to prevent.

## Try the state in between

To see what production looks like during a rollout, stop between the phases:

```sh
python manage.py migrate_full --prompt-before-post
```

It applies the migrations, lists the queued operations and asks before running them. Answer no, try the new code against that schema, then run `migrate_post_deploy`. It needs an interactive terminal.

## Reverse a migration

Reversing uses Django's own `migrate <app> <migration>`, which is [refused at the command line](deploying.md#plain-migrate) by default. Allow it in your local settings only:

```python title="settings/local.py"
DEFERRED_MIGRATIONS_ALLOW_COMMAND_LINE_MIGRATE = True
```

```sh
python manage.py migrate sales 0001
```

If the drop is still queued, reversing a removal restores the column's `NOT NULL`, default and foreign key, and takes the drop off the queue. The data is untouched. It [fails if new rows have NULL in the column](removing.md#if-you-reverse-it), until you fix them. If the drop has run, the column comes back empty, as it does with Django's `RemoveField`.

With the setting on, a plain `migrate` leaves drops queued. Use `migrate_full` for everyday work.

## Switch branches

If you switch to a branch without a migration you've already applied, `migrate_post_deploy` reports its rows as `Left alone` and doesn't run them. They run when you switch back. If the branch is never coming back, reverse its migrations before you leave it.

## Test databases

**A new test database needs nothing.** Django's test runner and pytest-django call `migrate` from code on an empty database, so the queued drops run too and the schema matches your models.

**A kept test database keeps dropped columns.** With `manage.py test --keepdb` or pytest-django's `--reuse-db`, new migrations are applied to a database that isn't new, so their drops are only queued. Nothing prints a warning at the test runner's default verbosity. Most tests still pass, because the old columns accept inserts that omit them, but:

- the schema no longer matches your models, which can hide a mistake in raw SQL;
- adding a column or table with the same name again fails, because the old one is still there.

Rebuild the test database when you have added a migration that removes or renames something:

```sh
python manage.py test --noinput      # without --keepdb
pytest --create-db                   # with pytest-django
```

**With pytest-django's `--no-migrations`**, tables are created straight from your models, so there is nothing to defer. Your migrations aren't tested either.

## Check migrations in CI

```sh
python manage.py makemigrations --check --dry-run
python manage.py check_deploy_safety
```

`check_deploy_safety` needs no database. It reads the migration files and applies [its rules](../reference/checks.md) to every migration after each app's [baseline](adopting.md#baselines).

It reads operations, not your SQL. A hand-written `RunSQL` or `RunPython`, and the SQL you pass to a trigger operation, need a test.

## Test a migration

To test a migration that changes data, apply it in two phases and act as old code in between. This tests the [column reshaping recipe](changing-columns.md#change-a-columns-type), which replaces `amount` with `amount_pence`:

```python title="sales/tests/test_amount_pence.py"
from django.core.management import call_command
from django.db import connection
from django.test import TransactionTestCase

from deferred_migrations.runner import run_deferred_operations


def run_sql(sql):
    with connection.cursor() as cursor:
        cursor.execute(sql)
        return cursor.fetchall() if cursor.description else None


class AmountPenceTests(TransactionTestCase):
    def setUp(self):
        # Go back to just before the migrations under test.
        call_command("migrate", "sales", "0219_previous", verbosity=0)

    def tearDown(self):
        call_command("migrate", "sales", verbosity=0)
        run_deferred_operations()

    def test_old_code_keeps_working_during_the_rollout(self):
        run_sql("INSERT INTO sales_invoice (amount) VALUES (1.50)")

        # Pre-deploy: apply the migrations. The drops are queued.
        call_command("migrate", "sales", "0221_backfill", verbosity=0)
        self.assertEqual(run_sql("SELECT amount_pence FROM sales_invoice"), [(150,)])

        # Old code only knows about amount.
        run_sql("INSERT INTO sales_invoice (amount) VALUES (2.25)")
        self.assertEqual(run_sql("SELECT amount_pence FROM sales_invoice WHERE amount = 2.25"), [(225,)])

        # Post-deploy: run the drops.
        result = run_deferred_operations()
        self.assertIsNone(result.failed)
        self.assertEqual(run_sql("SELECT 1 FROM information_schema.columns WHERE table_name = 'sales_invoice' AND column_name = 'amount'"), [])
        self.assertEqual(run_sql("SELECT sum(amount_pence) FROM sales_invoice"), [(375,)])
```

- Use `TransactionTestCase`. `TestCase` wraps each test in a transaction, and backfills and concurrent index builds need to run outside one.
- Use raw SQL to act as old code. Your models already describe the new schema.
- `call_command("migrate")` works here because it is called from code. It leaves the drops queued because the test database already exists.
