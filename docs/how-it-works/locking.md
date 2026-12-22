# Locks, retries and backfills

## The problem with waiting

A schema change needs a strong lock on its table. If a long transaction is using the table, the change waits, and every later query on the table waits behind it. A migration that takes a millisecond can stop the site for as long as that transaction runs.

So each schema change here waits for only a short time, 2 seconds by default. Then it gives up, lets the other queries through, and tries again after a pause.

## What gets the timeout

`migrate_pre_deploy` and `migrate_post_deploy` apply it to every statement Django's schema editor runs, including those in `RunSQL`. There are three exceptions:

- **Data statements**, such as `SELECT`, `INSERT`, `UPDATE` and `WITH`. They wait for row locks as usual. This goes by the statement's first word, so a `SELECT` that calls a function which alters a table isn't covered.
- **Concurrent statements**, such as `CREATE INDEX CONCURRENTLY`. They are meant to wait for open transactions, and don't block reads or writes while they do.
- **Queries in `RunPython`**, which don't use the schema editor.

Plain `migrate`, where it is allowed, has no timeout or retries.

## Retries

A statement that times out or is picked to end a deadlock is retried. The pause before each retry is random, up to a limit that doubles each time, from 1 second to 30.

What is retried depends on the migration:

| Where it happened | What is retried |
|---|---|
| An atomic migration | The migration is rolled back and run again. Migrations already applied are not repeated |
| An `atomic = False` migration | Only that statement. Earlier work, such as a backfill, isn't repeated |
| An atomic step inside a non-atomic migration, such as `RunPython(atomic=True)` | The whole migration, from its first operation |
| A concurrent index build that deadlocks | The whole migration, so the half-built index is cleaned up first |
| A backfill | Only that batch |
| A queued drop | Only that drop |

After 10 attempts by default, `migrate_pre_deploy` exits with an error, so the deploy stops while the old code is still serving. In `migrate_post_deploy`, the drop is marked `failed` and tried again on the next run.

*Changed in 1.1:* deadlocks are retried. Before that, only lock timeouts were.

## Backfills

A backfill copies or fills existing rows before the rollout. It works through the primary key in batches, each in its own short transaction, so it never holds many row locks for long. If it is interrupted, the next run skips the rows that are already right.

The first batch covers 1,000 rows. After that, each one is sized to take about [`DEFERRED_MIGRATIONS_BACKFILL_TARGET_SECONDS`](../reference/settings.md#deferred_migrations_backfill_target_seconds), based on how fast recent ones went. A batch can be at most twice the size of the last, but can shrink at once. A lock timeout halves it.

The default maximum is 10,000 rows because the speed is measured in rows read, not rows written. After a long stretch where nothing needed changing, batches are large, and the first one that does need writing would otherwise lock a lot of rows at once.

### Progress

In a terminal with [rich](https://github.com/Textualize/rich) installed, you get a live progress bar:

```sh
pip install "django-deferred-migrations[rich]"
```

Everywhere else, including the log of a Kubernetes Job, it prints a line every 10 seconds:

```text
backfill sales_invoice.sent_to_accountant: 3,100,000/6,195,549 (50%), 1,204 written, 5,300 rows/s, batch 8,000, ~4m left
```

The two large numbers are primary key values, not row counts. Set rich's `TTY_INTERACTIVE` environment variable to `0` or `1` to force either style. `--verbosity 0` turns progress off.

## Which locks each step takes

| Step | Lock | Blocks |
|---|---|---|
| Drop a foreign key | `ACCESS EXCLUSIVE` on both tables | Reads and writes, briefly |
| Relax a column, set `NOT NULL`, drop a column | `ACCESS EXCLUSIVE` | Reads and writes, briefly |
| Create a trigger | `SHARE ROW EXCLUSIVE` | Writes, briefly |
| Add a foreign key `NOT VALID` | `SHARE ROW EXCLUSIVE` on both tables | Writes, briefly |
| Validate a constraint | `SHARE UPDATE EXCLUSIVE`, and `ROW SHARE` on a referenced table | Neither |
| Build an index concurrently | `SHARE UPDATE EXCLUSIVE` | Neither |

`SetNotNull` avoids the usual full scan under a strong lock. It adds a `CHECK (column IS NOT NULL) NOT VALID` constraint, validates it while writes carry on, and then PostgreSQL uses it as proof when setting `NOT NULL`.
