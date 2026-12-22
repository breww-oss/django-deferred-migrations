# Removing fields and models

`makemigrations` writes these for you. This page explains what they do, for when you write one by hand or need to know what the database looks like during a rollout.

## Remove a field

```python
from django.db import migrations

from deferred_migrations.operations import DeferredRemoveField


class Migration(migrations.Migration):
    dependencies = [
        ("deferred_migrations", "0001_initial"),
        ("sales", "0219_previous"),
    ]
    operations = [DeferredRemoveField(model_name="invoice", name="legacy_ref")]
```

`DeferredRemoveField` takes the same arguments as Django's `RemoveField` and changes Django's state in the same way. In the database, before the rollout, it:

1. drops the column's foreign key constraint, if it has one, so new code can delete the rows it points at;
2. [relaxes the column](#how-the-old-column-is-relaxed), so inserts from new code can leave it out;
3. queues the `DROP COLUMN` for after the rollout.

For a `ManyToManyField` with an automatic through table, it drops that table's foreign keys and queues the table's drop. If you have your own `through` model, delete that model separately.

### How the old column is relaxed

New code doesn't know the column exists, so its inserts leave it out. The first rule that matches decides what those rows contain:

| The field | What happens | Old code reads |
|---|---|---|
| Is a `GeneratedField` | Nothing | The computed value |
| Is unique, alone or as part of a constraint | `NOT NULL` is dropped, unless it has a `db_default` | NULL, or the `db_default` |
| Has a `db_default` | Nothing | The `db_default` |
| Has a callable `default` | `NOT NULL` is dropped | NULL |
| Has a constant `default` | It becomes the database default | The default |
| Is a `NOT NULL` text field | `""` becomes the database default | `""` |
| Has `auto_now` or `auto_now_add` | The migration's own time becomes the database default | That time |
| Is any other `NOT NULL` field | `NOT NULL` is dropped | NULL |
| Is any other nullable field | Nothing | NULL |

!!! warning "Old code can read NULL from a field it thinks is never null"
    This happens wherever `NOT NULL` is dropped, for example an integer, date or foreign key with no default. Only rows created by new code during the rollout are affected. If old code would fail on `None`, first ship a release that no longer uses the field, and remove it in the next one.

### If you reverse it

Reversing while the drop is still queued restores `NOT NULL`, the default and the foreign key, and takes the drop off the queue. It fails if new code has since inserted rows with NULL in the column, until you fix those rows.

After the drop has run, reversing adds the column again, but its data is gone.

Foreign keys are recreated with Django's standard name, so one that had a different name comes back under a new name.

## Delete a model

```python
operations = [DeferredDeleteModel(name="OldThing")]
```

First remove the fields on other models that point at it. `makemigrations` puts these in the right order.

Before the rollout it drops the table's own foreign keys, and those of its automatic many-to-many tables. It then queues a `DROP TABLE` for each.

!!! warning "Check what else depends on the table"
    Nothing checks whether a database view, an inherited table or a foreign key that Django doesn't manage still uses it. If something does, the drop fails after the rollout and [holds up the queue](stuck-queue.md). Remove the dependant first.

## Foreign keys and deadlocks

Dropping a foreign key locks both its own table and the table it points at. In a transaction those locks are held until the migration commits. A migration that drops two foreign keys therefore holds one referenced table while it waits for the other, and a request that uses the same tables in the opposite order deadlocks with it.

Outside a transaction each drop commits on its own, and a deadlock is retried. So `makemigrations` writes these removals in an `atomic = False` migration, and check [E107](../reference/checks.md#e107) flags the ones that could deadlock.

Django's `RemoveConstraint` can't go in such a migration, because it fails if it runs a second time. Use `RemoveConstraintIfExists`, which takes the same arguments:

```python
from django.db import migrations

from deferred_migrations.operations import DeferredRemoveField, RemoveConstraintIfExists


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("deferred_migrations", "0001_initial"),
        ("reporting", "0048_previous"),
    ]
    operations = [
        RemoveConstraintIfExists(model_name="report", name="report_title_uniq"),
        DeferredRemoveField(model_name="report", name="brewery"),
        DeferredRemoveField(model_name="report", name="created_by"),
    ]
```

*New in 1.1:* `RemoveConstraintIfExists` and check E107.

## Add the same name again

Until the drop has run, its column or table still exists. A migration that adds the same name fails in `migrate_pre_deploy`, before any new code runs, with a message naming the queued row. Run `migrate_post_deploy` first, or use a different name.

A [skipped](stuck-queue.md#skip-a-drop-that-can-never-succeed) drop holds its name until you unskip it and let it run.

## Disk space

PostgreSQL's `DROP COLUMN` only hides the column. The space, and the column's place in the limit of 1,600 columns per table, come back when the table is next rewritten.
