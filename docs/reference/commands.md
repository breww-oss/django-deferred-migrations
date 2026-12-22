# Commands

Every command except `makemigrations` accepts `--database`, or doesn't use a database at all.

## `migrate_pre_deploy`

Checks and applies migrations before new code rolls out. See [what each phase does](../guides/deploying.md#what-each-phase-does).

| Option | Default | What it does |
|---|---|---|
| `--database` | `default` | The database to migrate |

It always migrates every app to its latest migration. It exits non-zero if a check fails or it can't get a lock.

## `migrate_post_deploy`

Runs the queued drops, once the old code has gone.

| Option | Default | What it does |
|---|---|---|
| `--database` | `default` | The database whose queue to run |
| `--wait-before-seconds N` | `0` | Wait first, if there is anything to run |
| `--dry-run` | | Show [what would happen](../guides/stuck-queue.md#see-what-is-in-the-queue), and run nothing |
| `--fail-on-error` | | Exit non-zero if a drop fails. Without it, a failure exits 0 |

## `migrate_full`

Runs both phases with no wait. [For local development only](../guides/local-development.md).

| Option | Default | What it does |
|---|---|---|
| `--database` | `default` | The database to migrate |
| `--prompt-before-post` | | Ask before running the drops |
| `--fail-on-error` | | Exit non-zero if a drop fails |

## `check_deploy_safety`

Reports unsafe migrations. Exits non-zero if there are any. See [Checks](checks.md).

| Option | Default | What it does |
|---|---|---|
| `--unapplied-only` | | Only check migrations not yet applied to `--database`. Needs a database connection |
| `--database` | `default` | Used with `--unapplied-only` |

## `fix_deploy_safety`

Edits existing migration files to fix what it can. See [Fix a migration that already exists](../guides/generating-migrations.md#fix-a-migration-that-already-exists).

```sh
python manage.py fix_deploy_safety [app_label] [migration_name]
```

| Option | Default | What it does |
|---|---|---|
| `app_label` | All apps | Only this app |
| `migration_name` | All migrations | Only this migration. The start of its name is enough if only one matches |
| `--database` | `default` | Migrations applied to this database are never edited |

## `deferred_migrations_baseline`

Writes [baseline files](../guides/adopting.md#baselines).

| Option | Default | What it does |
|---|---|---|
| `--app LABEL` | Every app of yours | Only this app. Can be repeated |
| `--overwrite` | | Replace existing files |

## `deferred_migrations_resolve`

[Skips a queued drop](../guides/stuck-queue.md#skip-a-drop-that-can-never-succeed), or puts it back.

```sh
python manage.py deferred_migrations_resolve ID --skip --reason "..."
python manage.py deferred_migrations_resolve ID --unskip
```

| Option | Default | What it does |
|---|---|---|
| `--skip` | | Never run this row. Needs `--reason` |
| `--unskip` | | Return a skipped row to the queue |
| `--reason` | | Why it can never run |
| `--database` | `default` | The database whose queue to change |

## `makemigrations`

Your usual `makemigrations`, with the same options, which also [makes new migrations deploy-safe](../guides/generating-migrations.md).

## `migrate`

Django's `migrate`, [refused at the command line](../guides/deploying.md#plain-migrate) unless you pass `--plan`, `--check`, `--fake` or `--prune`, or set [`DEFERRED_MIGRATIONS_ALLOW_COMMAND_LINE_MIGRATE`](settings.md#deferred_migrations_allow_command_line_migrate).
