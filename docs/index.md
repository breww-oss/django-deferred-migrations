# django-deferred-migrations

Deploy-safe Django migrations for PostgreSQL. You can drop a column, rename a table or tighten a column to `NOT NULL` in one pull request and one deploy, and the old code keeps working while the new release rolls out.

[Start with the quickstart](quickstart.md){ .md-button .md-button--primary }

## The problem

In a rolling deploy, migrations run first, while the old release still serves all traffic. Old and new processes then run side by side until the rollout ends. A migration that breaks the old code's view of the schema causes errors for that whole time:

- `RemoveField` and `DeleteModel` drop a column or table that old code still selects.
- A new `NOT NULL` column with no database default makes old code's inserts fail.
- Tightening a column to `NOT NULL` breaks old code that still writes NULL.
- A rename takes away the table or column name old code uses.
- Building an index or constraint blocks writes for the whole build.

The usual answer is to split each change across two deploys and remember to ship the second one. That is easy to forget, and it has to wait until every environment has taken the first.

## What this package does

It splits every migration run into two phases, one on each side of the rollout. Operations such as `DeferredRemoveField` update Django's state straight away, make the old schema tolerate the new code, and queue the `DROP` to run after the rollout.

Removing a field with a plain `RemoveField`:

| Step | Database | Old code | New code |
|---|---|---|---|
| `migrate` | `DROP COLUMN legacy_ref` | Fails: the column does not exist | Not running yet |
| Rollout | | Fails on every query that selects `legacy_ref` | Works |

With `DeferredRemoveField`:

| Step | Database | Old code | New code |
|---|---|---|---|
| `migrate_pre_deploy` | Inserts may now omit `legacy_ref`; the drop is queued | Works | Not running yet |
| Rollout | | Works: the column is still there | Works: its model has no such field |
| `migrate_post_deploy` | Waits for old processes to finish, then `DROP COLUMN legacy_ref` | Gone | Works |

Only the destructive SQL is deferred, never a whole migration, so later migrations never wait for unrun work. It doesn't matter how many pull requests land in one app between deploys.

You also get:

- **Safe migrations from `makemigrations`.** It writes removals, renames, indexes and constraints in their safe form. [Generating migrations](guides/generating-migrations.md)
- **A CI check.** `check_deploy_safety` finds migrations that would break old code or lock a table for too long. [Checks](reference/checks.md)
- **Short lock waits.** Every schema change runs with a lock timeout and retries, so it can't queue behind a long transaction and stall the site. [Locks, retries and backfills](how-it-works/locking.md)

## Requirements

| | Supported |
|---|---|
| Python | 3.12 or later |
| Django | 5.2, 6.0 or 6.1 |
| PostgreSQL | 14 or later; 15 or later with Django 6.1 |
| psycopg | 3 |

Other databases are not supported: `migrate_pre_deploy` and `migrate_post_deploy` raise `ImproperlyConfigured` on them.

These pages describe the latest release. For an older one, read the README [at its Git tag](https://github.com/breww-oss/django-deferred-migrations/tags).

## How it compares

| Tool | Approach | How this package differs |
|---|---|---|
| [django-syzygy](https://github.com/charettes/django-syzygy) 1.2.3 | Sorts whole migrations into pre-deploy and post-deploy, and runs them in two passes | A pre-deploy migration can't depend on an unapplied post-deploy one, which happens whenever two pull requests to one app land between deploys. It also ships its own `makemigrations`, and doesn't manage lock timeouts |
| [django-safemigrate](https://github.com/aspiredu/django-safemigrate) 6.0 | Authors mark each migration as before, after or always | Whole migrations can block each other in the same way, and safety relies on the author's label rather than on inspecting the operations |
| [pgroll](https://github.com/xataio/pgroll) 0.16.3 | A standalone tool that serves old and new schema versions side by side through views | No Django integration, so each migration is written twice. Clients choose a version through `search_path`, which is awkward behind a connection pooler |
| [django-pg-zero-downtime-migrations](https://github.com/tbicr/django-pg-zero-downtime-migrations) | Replaces Django's PostgreSQL backend to add lock timeouts and rewrite unsafe SQL | It doesn't defer drops until after the rollout. We haven't evaluated it in depth |

The versions are the ones we evaluated in 2026. Several ideas here came from these projects: preparing a column before its drop and inspecting operations (django-syzygy), grouped deploy logs (django-safemigrate), and the two-phase lifecycle, synced columns, batched backfills and jittered lock retries (pgroll).

## Getting help

Report bugs and suggest improvements on [GitHub](https://github.com/breww-oss/django-deferred-migrations/issues). To work on the package itself, see the [contributing guide](https://github.com/breww-oss/django-deferred-migrations/blob/main/CONTRIBUTING.md).

django-deferred-migrations is built and used in production at [Breww](https://breww.com).
