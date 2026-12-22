# Settings

All settings are optional.

| Setting | Default |
|---|---|
| [`DEFERRED_MIGRATIONS_ALLOW_COMMAND_LINE_MIGRATE`](#deferred_migrations_allow_command_line_migrate) | `False` |
| [`DEFERRED_MIGRATIONS_FIX_ON_MAKEMIGRATIONS`](#deferred_migrations_fix_on_makemigrations) | `True` |
| [`DEFERRED_MIGRATIONS_DDL_LOCK_TIMEOUT`](#deferred_migrations_ddl_lock_timeout) | `"2s"` |
| [`DEFERRED_MIGRATIONS_LOCK_RETRIES`](#deferred_migrations_lock_retries) | `10` |
| [`DEFERRED_MIGRATIONS_RETRY_BASE_SECONDS`](#deferred_migrations_retry_base_seconds) | `1` |
| [`DEFERRED_MIGRATIONS_RETRY_MAX_SECONDS`](#deferred_migrations_retry_max_seconds) | `30` |
| [`DEFERRED_MIGRATIONS_BACKFILL_TARGET_SECONDS`](#deferred_migrations_backfill_target_seconds) | `0.5` |
| [`DEFERRED_MIGRATIONS_BACKFILL_MIN_ROWS`](#deferred_migrations_backfill_min_rows) | `100` |
| [`DEFERRED_MIGRATIONS_BACKFILL_MAX_ROWS`](#deferred_migrations_backfill_max_rows) | `10000` |
| [`DEFERRED_MIGRATIONS_BACKFILL_PAUSE_SECONDS`](#deferred_migrations_backfill_pause_seconds) | `0.05` |

## Commands

### `DEFERRED_MIGRATIONS_ALLOW_COMMAND_LINE_MIGRATE`

Whether `migrate` can be typed at the command line. If you allow it, it leaves drops queued, except on a new database. Useful in local settings, [to reverse migrations](../guides/local-development.md#reverse-a-migration). It also turns off the W002 system check.

### `DEFERRED_MIGRATIONS_FIX_ON_MAKEMIGRATIONS`

Whether `makemigrations` [makes new migrations safe](../guides/generating-migrations.md). Set it to `False` to get Django's own output. It also turns off the W001 system check.

## Locks

[Locks, retries and backfills](../how-it-works/locking.md) explains how these work together.

### `DEFERRED_MIGRATIONS_DDL_LOCK_TIMEOUT`

How long a schema change or a backfill batch waits for a lock before it gives up and retries. Any value PostgreSQL accepts for `lock_timeout`, such as `"500ms"`. Concurrent index builds don't use it, because they wait without blocking other queries.

While a schema change waits, other queries on the table can queue behind it, so this is roughly the longest pause your users could notice. Keep it above PostgreSQL's `deadlock_timeout`, which is 1 second by default.

### `DEFERRED_MIGRATIONS_LOCK_RETRIES`

How many times to try before giving up. Must be at least 1.

### `DEFERRED_MIGRATIONS_RETRY_BASE_SECONDS`

The longest pause after the first failed attempt. It doubles after each one, and the actual pause is a random time up to that limit.

### `DEFERRED_MIGRATIONS_RETRY_MAX_SECONDS`

The most a single pause can grow to.

## Backfills

A value that makes no sense, such as a maximum below the minimum, raises `ImproperlyConfigured` when a backfill starts.

### `DEFERRED_MIGRATIONS_BACKFILL_TARGET_SECONDS`

How long each batch should take. Batches grow or shrink to match.

### `DEFERRED_MIGRATIONS_BACKFILL_MIN_ROWS`

The fewest rows a batch covers.

### `DEFERRED_MIGRATIONS_BACKFILL_MAX_ROWS`

The most rows a batch covers. [Why it isn't higher](../how-it-works/locking.md#backfills).

### `DEFERRED_MIGRATIONS_BACKFILL_PAUSE_SECONDS`

How long to pause between batches, to leave room for other work.
