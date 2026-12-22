# Operations and Python API

The descriptions below are generated from the source. The guides explain how the pieces fit together.

## Where each operation can go

Import every operation from `deferred_migrations.operations`.

| Operation | Migration | Inside `SeparateDatabaseAndState` |
|---|---|---|
| `DeferredRemoveField`, `DeferredDeleteModel` | Either | No |
| `DeferredRenameModel` | Atomic | No |
| `InstallColumnSync`, `InstallNotNullFill` | Atomic | No |
| `BackfillColumnSync`, `BackfillNotNull`, `SetNotNull` | `atomic = False` | Yes |
| `AddIndexConcurrently`, `AddConstraintConcurrently`, `AddFieldConcurrently` | `atomic = False` | Yes |
| `RemoveConstraintIfExists` | Either | Yes |

The ones marked "No" record their place in the migration so they can queue a drop. Nested in another operation, they raise `ImproperlyConfigured` when the migration runs. [E015](checks.md#e015) reports it first.

Like Django's own operations, they change nothing in the database for proxy, unmanaged and swapped-out models, or for models that a database router excludes. `sqlmigrate` shows their SQL, with a comment in place of anything that depends on the database's contents.

## Removing and renaming

::: deferred_migrations.operations.DeferredRemoveField

::: deferred_migrations.operations.DeferredDeleteModel

::: deferred_migrations.operations.DeferredRenameModel

::: deferred_migrations.operations.RemoveConstraintIfExists

## Changing columns

::: deferred_migrations.operations.InstallColumnSync

::: deferred_migrations.operations.BackfillColumnSync

::: deferred_migrations.operations.InstallNotNullFill

::: deferred_migrations.operations.BackfillNotNull

::: deferred_migrations.operations.SetNotNull

## Indexes and constraints

::: deferred_migrations.operations.AddIndexConcurrently

::: deferred_migrations.operations.AddFieldConcurrently

::: deferred_migrations.operations.AddConstraintConcurrently

## Running the queue

[Find out when a drop fails](../guides/deploying.md#find-out-when-a-drop-fails) has an example.

::: deferred_migrations.runner.run_deferred_operations

::: deferred_migrations.runner.describe_run_result

::: deferred_migrations.runner.RunResult

## The queue table

Each queued statement is a `deferred_migrations.models.DeferredOperation`, an ordinary Django model you can query.

| Field | Contents |
|---|---|
| `app_label`, `migration_name` | The migration that queued it |
| `operation_index` | The operation's position in the migration, from 0. Django adds an operation of its own after each model rename, so later operations count one higher |
| `sequence` | The statement's position within the operation |
| `kind` | `drop_column`, `drop_table`, `drop_trigger` or `drop_view` |
| `table_name`, `column_name` | What it acts on. For `drop_view`, `column_name` holds the view's name |
| `sql` | The statement that will run |
| `status` | `pending`, `done`, `failed` or `skipped` |
| `attempts`, `last_error` | How many runs have tried it, and the last failure |
| `resolution_reason` | Why it was skipped |
| `created_at`, `executed_at` | When it was queued, and when it ran |

Change a row's status with [`deferred_migrations_resolve`](commands.md#deferred_migrations_resolve) rather than by hand. The command makes sure no run is in progress.
