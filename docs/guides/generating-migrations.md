# Generating migrations

The package replaces `makemigrations` with one that makes each new migration deploy-safe before writing it. Use it as you always have. It runs whichever `makemigrations` you had before, so it works with django-linear-migrations and similar packages.

It only touches migrations generated in the same run. They have never been applied anywhere, so nothing already applied is ever rewritten.

## What it changes

| Django would write | It writes | Guide |
|---|---|---|
| `RemoveField`, `DeleteModel` | `DeferredRemoveField`, `DeferredDeleteModel` | [Removing fields and models](removing.md) |
| `RenameField`, `RenameModel` | A synced pair of columns, or a compatibility view, if the rename is eligible | [Renaming fields and models](renaming.md) |
| `AddIndex` on an existing table | `AddIndexConcurrently` | [Indexes and constraints](indexes-constraints.md) |
| `AddField` with an index, unique or foreign key constraint | `AddFieldConcurrently` | [Indexes and constraints](indexes-constraints.md) |
| `AddConstraint` (unique or check) | `AddConstraintConcurrently` | [Indexes and constraints](indexes-constraints.md) |
| `RemoveConstraint` beside a foreign key removal | `RemoveConstraintIfExists` | [Foreign keys and deadlocks](removing.md#foreign-keys-and-deadlocks) |

It also adds the dependency on `deferred_migrations` that its operations need.

Anything else that [the checks](../reference/checks.md) would flag is written as Django generated it and listed in the output, ending with a summary:

```text
2 migrations made deploy-safe; 1 finding needs a manual fix (see the fixing-deploy-safety skill).
```

`makemigrations` still exits 0 when findings are left, so keep `check_deploy_safety` in CI.

## Why it sometimes writes two migrations

Concurrent index builds, backfills and foreign key drops must run outside a transaction, in a migration with `atomic = False`. If such a migration is interrupted, Django runs it again from the start, so everything in it must be safe to run twice.

- If every operation in the migration can be re-run, the whole migration becomes `atomic = False`.
- Otherwise the operations that need it move to a second, non-atomic migration, along with anything that depends on them. Other migrations from the same run that depended on the first are pointed at the second.

Sometimes neither is safe. The operation is then left as it was and reported, so you can split the migration by hand. This happens when:

- a later migration in the same app was generated in the same run;
- `RunSQL` or `RunPython` follows the operation in the same migration, because it may rely on it;
- an operation that depends on it can't be re-run.

A migration that contains `RunSQL` or `RunPython` is never made non-atomic for you. Only you know whether that code can run twice.

*Changed in 1.1:* removals that drop foreign keys are also moved out of a transaction.

## Renames need an interactive run

Django asks whether you renamed a field or model. With `--noinput` it assumes you didn't, and writes a removal plus an addition, which loses the data. This package refuses instead, and lists each rename it detected.

Run `makemigrations` interactively and answer the question. If it really is a removal and an unrelated addition, make the two changes in separate runs.

## Options

| Option | Effect |
|---|---|
| `--dry-run`, `--check` | Write nothing, and print what would be made safe |
| `--update` | Applies fixes that fit in the same migration. Stops if a rename or index build needs a second migration, and asks for a normal run |
| `--merge`, `--empty` | Unchanged |

To turn the fixes off, set [`DEFERRED_MIGRATIONS_FIX_ON_MAKEMIGRATIONS = False`](../reference/settings.md#deferred_migrations_fix_on_makemigrations).

## Fix a migration that already exists

For a migration that was written by hand or generated before you installed the package, run:

```sh
python manage.py fix_deploy_safety
python manage.py check_deploy_safety
```

`fix_deploy_safety` edits migration files that haven't been applied to your database. It leaves alone any that your [baseline](adopting.md#baselines) covers. It:

- changes `migrations.RemoveField(` and `migrations.DeleteModel(` to the deferred operations;
- adds the import and the dependency;
- sets `atomic = False` when a removal drops a foreign key and everything in the migration can be re-run.

It prints `Needs a decision` for everything else, and `Not changed` with a reason for a file it can't edit reliably, for example one that imports `RemoveField` directly.

To limit it, pass an app label and optionally a migration. The start of the migration's name is enough if only one matches:

```sh
python manage.py fix_deploy_safety sales 0002
```

An app or migration that doesn't exist is an error. *Changed in 1.1.1:* before that, only the full name worked, and anything else did nothing and exited 0.

!!! note
    "Not applied" means not applied to the database you're connected to. If a migration has already run in production, don't edit it, even if your local database hasn't applied it. [Move the baseline](adopting.md#baselines) instead.

## Use with django-linear-migrations

Put `deferred_migrations` above `django_linear_migrations` in `INSTALLED_APPS`. Both packages' features then work together:

- `max_migration.txt` always names the app's last migration, including a second migration this package generated.
- Nothing waits at the migration level, so any number of pull requests to one app can land between deploys.
- `deferred_migrations_baseline.txt` sits beside `max_migration.txt` and never changes it.

## AI coding assistants

The package includes an [Agent Skill](https://agentskills.io), `fixing-deploy-safety`, which tells an assistant how to fix each check and when a suppression is acceptable. Copy or symlink its directory into your assistant's skills directory, for example `.claude/skills/` for Claude Code. This prints where it is:

```sh
python -c "import deferred_migrations, pathlib; print(pathlib.Path(deferred_migrations.__file__).parent / 'skills')"
```
