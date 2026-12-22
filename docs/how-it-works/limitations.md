# Limitations

## Long-running background workers

The wait in `migrate_post_deploy` covers processes that stop within their grace period. A background task that started on old code and is still running when its column is dropped may fail. After a model rename, such a task fails on any query for that model, because the view with the old name has gone.

If that matters, stop using the field in one release and remove it in the next, or wait for those tasks to finish before you run `migrate_post_deploy`.

## Old code can read NULL

Old code can read NULL from a field it thinks is never null, in rows that new code creates during the rollout. [How the old column is relaxed](../guides/removing.md#how-the-old-column-is-relaxed) lists when.

## Custom fields that inherit `empty_strings_allowed`

A custom field gets `empty_strings_allowed = True` from Django's `Field` unless it says otherwise. If its `db_type` isn't a text type and it is `NOT NULL` with no default, removing it tries to set a default of `''`, which PostgreSQL rejects, so the migration fails. Set `empty_strings_allowed = False` on the field, as Django's own non-text fields do.

## Hand-written SQL and Python

`RunSQL` and `RunPython` aren't checked. [What isn't checked](../reference/checks.md#what-isnt-checked) lists the other gaps.

## Composite primary keys

`InstallColumnSync`, `BackfillColumnSync`, `InstallNotNullFill` and `BackfillNotNull` need a single-column primary key, and raise `ValueError` without one.

## Names that contain a double quote

A table or column whose name contains `"`, for example a `db_table` written as `'"billing"."orders"'`, can't be removed or renamed with the deferred operations. They raise `ValueError`.

## PostgreSQL only

The package relies on PostgreSQL's locks, triggers and concurrent index builds, and won't support other databases.
