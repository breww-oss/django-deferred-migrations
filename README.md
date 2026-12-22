<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/breww-oss/django-deferred-migrations/main/.github/assets/logo-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/breww-oss/django-deferred-migrations/main/.github/assets/logo-light.svg">
    <img alt="django-deferred-migrations by Breww" src="https://raw.githubusercontent.com/breww-oss/django-deferred-migrations/main/.github/assets/logo-light.svg" width="340">
  </picture>
</p>

# django-deferred-migrations

[![Tests](https://github.com/breww-oss/django-deferred-migrations/actions/workflows/test.yml/badge.svg)](https://github.com/breww-oss/django-deferred-migrations/actions/workflows/test.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/breww-oss/django-deferred-migrations/badge)](https://scorecard.dev/viewer/?uri=github.com/breww-oss/django-deferred-migrations)
[![PyPI](https://img.shields.io/pypi/v/django-deferred-migrations.svg)](https://pypi.org/project/django-deferred-migrations/)
[![Python versions](https://img.shields.io/pypi/pyversions/django-deferred-migrations.svg)](https://pypi.org/project/django-deferred-migrations/)
[![Django versions](https://img.shields.io/pypi/frameworkversions/django/django-deferred-migrations.svg)](https://pypi.org/project/django-deferred-migrations/)
[![Licence](https://img.shields.io/pypi/l/django-deferred-migrations.svg)](https://github.com/breww-oss/django-deferred-migrations/blob/main/LICENSE)

Deploy-safe Django migrations for PostgreSQL. Destructive schema changes (dropping a column or table, tightening a column to NOT NULL, reshaping a column) ship in one pull request and one deploy, and old code keeps working while the new release rolls out.

Built and used in production at [Breww](https://breww.com).

## Why

In a rolling deploy, migrations run first, while old code still serves requests. A plain `RemoveField` drops the column straight away, so every old process fails until the rollout ends.

This package splits each migration run in two. The first phase makes the schema work for old and new code, and queues the `DROP`. The second runs the drop once the old code has gone. Only the destructive SQL waits, never a whole migration, so later migrations are never held up.

`makemigrations` writes the safe version for you, and a CI check catches what it can't fix.

## Quickstart

```sh
pip install django-deferred-migrations
```

Add the app at the top of `INSTALLED_APPS`, because it replaces the `makemigrations` and `migrate` commands:

```python
INSTALLED_APPS = [
    "deferred_migrations",
    # ... your other apps
]
```

In an existing project, record where checking starts, and commit the files it writes:

```sh
python manage.py deferred_migrations_baseline
```

Then remove a field and run `makemigrations` as usual. It writes a `DeferredRemoveField`. To deploy it:

```sh
python manage.py check_deploy_safety     # in CI
python manage.py migrate_pre_deploy      # while the old release is still serving
# roll out the new release and wait for it to complete
python manage.py migrate_post_deploy --wait-before-seconds 300
```

For local development, `python manage.py migrate_full` runs both phases. Plain `migrate` is refused at the command line by default.

## Documentation

**[breww-oss.github.io/django-deferred-migrations](https://breww-oss.github.io/django-deferred-migrations/)**

- [Quickstart](https://breww-oss.github.io/django-deferred-migrations/quickstart/)
- [Deploying](https://breww-oss.github.io/django-deferred-migrations/guides/deploying/), with Helm or a CI pipeline
- [Local development and testing](https://breww-oss.github.io/django-deferred-migrations/guides/local-development/)
- [Adopting in an existing project](https://breww-oss.github.io/django-deferred-migrations/guides/adopting/)
- [Fixing a stuck queue](https://breww-oss.github.io/django-deferred-migrations/guides/stuck-queue/)
- [Commands](https://breww-oss.github.io/django-deferred-migrations/reference/commands/), [settings](https://breww-oss.github.io/django-deferred-migrations/reference/settings/) and [operations](https://breww-oss.github.io/django-deferred-migrations/reference/api/)

## Requirements

Python 3.12 or later, Django 5.2, 6.0 or 6.1, and psycopg 3. PostgreSQL 14 or later, or 15 or later with Django 6.1. Other databases are not supported.

## Checks reference

<!-- Check messages in released versions link to these anchors (README.md#e001 and so on), so keep them. -->

| Rule | Reports |
|---|---|
| <a id="e001"></a>[E001](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e001) | `RemoveField` |
| <a id="e002"></a>[E002](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e002) | `DeleteModel` |
| <a id="e003"></a>[E003](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e003) | A `NOT NULL` column with no database default |
| <a id="e004"></a>[E004](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e004) | An existing column made `NOT NULL` |
| <a id="e005"></a>[E005](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e005) | A renamed table or column |
| <a id="e006"></a>[E006](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e006) | A column type change that rewrites the table |
| <a id="e007"></a>[E007](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e007) | Trigger operations set up wrongly |
| <a id="e008"></a>[E008](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e008) | A missing dependency on `deferred_migrations` |
| <a id="e009"></a>[E009](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e009) | An invalid suppression |
| <a id="e010"></a>[E010](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e010) | A baseline naming a missing migration |
| <a id="e011"></a>[E011](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e011) | Removal of a field that a generated field uses |
| <a id="e012"></a>[E012](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e012) | `DeferredRenameModel` on an ineligible model |
| <a id="e013"></a>[E013](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e013) | A type change on a model renamed in the same deploy |
| <a id="e014"></a>[E014](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e014) | A rename written as a removal and an addition |
| <a id="e101"></a>[E101](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e101) | `AddIndex` on an existing table |
| <a id="e102"></a>[E102](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e102) | A field change that builds an index or constraint |
| <a id="e103"></a>[E103](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e103) | A constraint added to an existing table |
| <a id="e104"></a>[E104](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e104) | `AddField` that rewrites the table |
| <a id="e105"></a>[E105](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e105) | A concurrent operation in an atomic migration |
| <a id="e106"></a>[E106](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e106) | A non-atomic migration that can't be re-run |
| <a id="e107"></a>[E107](https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e107) | Foreign key drops that can deadlock |

<!-- The skill packaged with 1.1.0 and earlier links to this heading. -->
### Adding a unique or foreign key constraint to an existing field

See [Make an existing field unique](https://breww-oss.github.io/django-deferred-migrations/guides/indexes-constraints/#make-an-existing-field-unique) and [Add a foreign key constraint to an existing field](https://breww-oss.github.io/django-deferred-migrations/guides/indexes-constraints/#add-a-foreign-key-constraint-to-an-existing-field).

## Contributing

See [CONTRIBUTING.md](https://github.com/breww-oss/django-deferred-migrations/blob/main/CONTRIBUTING.md).

## Licence

[MIT](https://github.com/breww-oss/django-deferred-migrations/blob/main/LICENSE).
