# Indexes and constraints

Building an index or checking a constraint normally blocks writes to the table until it finishes. The operations here build them without that, and `makemigrations` uses them for you on existing tables.

They need a migration with `atomic = False`. The examples use these imports:

```python
from django.db import migrations, models
from django.db.models import Q

from deferred_migrations.operations import (
    AddConstraintConcurrently,
    AddFieldConcurrently,
    AddIndexConcurrently,
)
```

## Add an index

```python
atomic = False
operations = [
    AddIndexConcurrently("invoice", models.Index(fields=["channel"], name="invoice_channel_idx")),
]
```

Import it from `deferred_migrations.operations`, not from Django. Django's own version fails if the migration is interrupted and runs again. This one skips an index that is already built, and replaces a half-built one.

## Add a field with an index or foreign key

```python
atomic = False
dependencies = [("deferred_migrations", "0001_initial"), ("sales", "0219_previous")]
operations = [
    AddFieldConcurrently("invoice", "store", models.ForeignKey("shop.Store", models.SET_NULL, null=True)),
]
```

It adds the column on its own, builds the index concurrently, then adds the foreign key and checks it in separate steps. Adding the foreign key blocks writes to both tables for a moment. Checking the existing rows doesn't.

Use it for `unique=True` and `OneToOneField` too. The result matches what Django's `AddField` would have built, including the constraint's name.

It can't add a many-to-many or primary key field.

## Add a unique or check constraint

```python
atomic = False
operations = [
    AddConstraintConcurrently("order", models.CheckConstraint(condition=Q(price__gte=0), name="price_positive")),
    AddConstraintConcurrently("order", models.UniqueConstraint(fields=["reference"], name="order_reference_unique")),
]
```

If existing rows break a unique constraint, the build fails and the half-built index is removed, so it can't reject writes from the release that's still running.

It doesn't support `ExclusionConstraint`. Django's `AddConstraint` is the only choice there, and it blocks writes while it builds.

## Make an existing field unique

`AddFieldConcurrently` is for new columns. For a field that already exists, change Django's state and the database separately:

```python
atomic = False
operations = [
    migrations.SeparateDatabaseAndState(
        state_operations=[
            migrations.AlterField("order", "reference", models.CharField(max_length=20, unique=True)),
        ],
        database_operations=[
            AddConstraintConcurrently("order", models.UniqueConstraint(fields=["reference"], name="order_reference_uniq")),
        ],
    ),
]
```

You can choose any name. Django finds the constraint by looking in the database, not by its name.

## Add a foreign key constraint to an existing field

Use this when a `ForeignKey` had `db_constraint=False`. It only adds the constraint, so keep the field's other options, such as `null`, as they are:

```python
atomic = False
operations = [
    migrations.SeparateDatabaseAndState(
        state_operations=[
            migrations.AlterField("invoice", "store", models.ForeignKey("shop.Store", models.SET_NULL, null=True)),
        ],
        database_operations=[
            migrations.RunSQL(
                """
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_constraint co JOIN pg_class c ON c.oid = co.conrelid
                        WHERE co.conname = 'sales_invoice_store_id_fk'
                          AND c.relname = 'sales_invoice'
                          AND pg_catalog.pg_table_is_visible(c.oid)
                    ) THEN
                        ALTER TABLE sales_invoice
                            ADD CONSTRAINT sales_invoice_store_id_fk
                            FOREIGN KEY (store_id) REFERENCES shop_store (id)
                            DEFERRABLE INITIALLY DEFERRED NOT VALID;
                    END IF;
                END $$;
                """,
                reverse_sql="ALTER TABLE sales_invoice DROP CONSTRAINT IF EXISTS sales_invoice_store_id_fk",
            ),
            migrations.RunSQL(
                "ALTER TABLE sales_invoice VALIDATE CONSTRAINT sales_invoice_store_id_fk",
                reverse_sql=migrations.RunSQL.noop,
            ),
        ],
    ),
]
```

`NOT VALID` adds the constraint without checking existing rows, and `VALIDATE CONSTRAINT` then checks them while writes carry on. The `IF NOT EXISTS` test is there because an interrupted non-atomic migration runs again from the start, and adding the same constraint twice is an error. Validating twice is fine.

## Make a foreign key nullable

When an `AlterField` changes a foreign key's column, Django drops the constraint and adds it again. That checks every row while holding a lock, and no rule reports it. On a large table, change only the column and leave the constraint alone:

```python
operations = [
    migrations.SeparateDatabaseAndState(
        state_operations=[
            migrations.AlterField("invoice", "store", models.ForeignKey("shop.Store", models.SET_NULL, null=True)),
        ],
        database_operations=[
            migrations.RunSQL(
                "ALTER TABLE sales_invoice ALTER COLUMN store_id DROP NOT NULL",
                reverse_sql="ALTER TABLE sales_invoice ALTER COLUMN store_id SET NOT NULL",
            ),
        ],
    ),
]
```

Reversing it checks every row under a lock, and fails while any row has NULL in the column.

## Other changes to an existing field

| Change | What to do |
|---|---|
| Add `db_index=True` | Leave it off the field. Declare an index in `Meta.indexes` and use `AddIndexConcurrently` |
| Change an indexed text column to `text` | Django rebuilds its index while blocking writes. [Suppress E102](adopting.md#suppressions) for a small table, or use `SeparateDatabaseAndState` and build the new index concurrently |
| Make it the primary key | There is no ready-made recipe. Build a unique index concurrently, [make the column `NOT NULL`](changing-columns.md#make-an-existing-column-not-null), then attach the index with `ADD CONSTRAINT ... PRIMARY KEY USING INDEX` in a `RunSQL` |
| Add to `unique_together` | Use a `UniqueConstraint` in `Meta.constraints` instead, with `AddConstraintConcurrently` |

## Why re-running matters

Django records a non-atomic migration only when it finishes. If it is interrupted, for example by a pod being evicted, the next run starts again from the first operation. Every operation in it must cope with its work already being done. [E106](../reference/checks.md#e106) flags the ones that can't, except `RunSQL` and `RunPython`, which it can't read.
