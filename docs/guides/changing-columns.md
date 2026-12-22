# Changing columns

`makemigrations` can't make these changes safe for you, because it can't choose a fill value or a conversion. It writes Django's version and reports it. Replace it with one of these recipes.

The examples use these imports:

```python
from django.db import migrations, models
from django.db.models import F

from deferred_migrations.operations import (
    BackfillColumnSync,
    BackfillNotNull,
    DeferredRemoveField,
    InstallColumnSync,
    InstallNotNullFill,
    SetNotNull,
)
```

Each recipe that uses them also needs `("deferred_migrations", "0001_initial")` in the first migration's `dependencies`.

## Add a `NOT NULL` column

Fixes [E003](../reference/checks.md#e003). Give it a constant `db_default`:

```python
migrations.AddField("invoice", "channel", models.CharField(max_length=20, db_default="web"))
```

Old code's inserts leave the column out and get the default. An ordinary `default` isn't enough, because Django applies it in Python and old code doesn't know the field.

If you want to remove the `db_default` later, make the column nullable in the same change. Otherwise keep it.

## Make an existing column `NOT NULL`

Fixes [E004](../reference/checks.md#e004). A `db_default` doesn't help here. Old code has `null=True` and sends an explicit NULL, which a default doesn't replace.

```python
# 0220
operations = [InstallNotNullFill("lead", "source", fill_sql="'unknown'")]
```

```python
# 0221
atomic = False
operations = [
    BackfillNotNull("lead", "source", fill_sql="'unknown'"),
    SetNotNull("lead", "source", models.CharField(max_length=50)),
]
```

1. `InstallNotNullFill` adds a trigger that replaces NULL with `fill_sql` on every insert and update. Its removal is queued for after the rollout, so old code can keep writing NULL until it has gone.
2. `BackfillNotNull` fills the existing NULLs in batches.
3. `SetNotNull` sets `NOT NULL` without a long lock. Its field must match the current one in everything except `null`.

`fill_sql` is a SQL expression, so quote text as in the example. It can use other fields of the same row by name, as in `fill_sql="{first_name} || ' ' || {last_name}"`.

Reversing doesn't turn the filled values back into NULL.

## Change a column's type

Fixes [E006](../reference/checks.md#e006). Add a new column, keep the two in sync during the rollout, copy the existing rows, then remove the old column:

```python
# 0220
operations = [
    migrations.AddField("invoice", "amount_pence", models.BigIntegerField(null=True)),
    InstallColumnSync(
        "invoice",
        from_field="amount",
        to_field="amount_pence",
        forwards_sql="round({from} * 100)::bigint",
        backwards_sql="({to} / 100.0)::numeric(12,2)",
    ),
]
```

```python
# 0221
atomic = False
operations = [
    BackfillColumnSync(
        "invoice",
        from_field="amount",
        to_field="amount_pence",
        forwards_sql="round({from} * 100)::bigint",
    ),
    DeferredRemoveField("invoice", "amount"),
]
```

`{from}` and `{to}` stand for the two columns. `forwards_sql` works out the new value from the old, and `backwards_sql` does the reverse. Pass `backwards_sql=None` only if old code can cope with not seeing what new code writes.

You don't need this recipe to widen a `varchar`, to increase the precision of a `numeric`, or to change a text column with no index to `text`. A plain `AlterField` is safe for those.

Write a [migration test](local-development.md#test-a-migration) for the conversion. Nothing else checks your SQL.

### How the trigger behaves

- **On insert**, if the new column is NULL and the old one isn't, the new one is filled from the old. Otherwise, if the new column has a value that doesn't match, the old one is filled from it.
- **On update**, whichever column changed updates the other.
- **If both columns change in one update**, neither is touched.

The backfill writes exactly what `forwards_sql` gives, so a conversion that loses precision never changes the column old code reads.

### Rules

- The SQL must always give the same result for the same row. Don't use `random()`, `now()` or a sequence.
- `forwards_sql` in the backfill must match the install exactly.
- Add the new column nullable, or `NOT NULL` with a constant `default` and a `NOT NULL` source. Leave `preserve_default` alone.
- Don't give the new column a `db_default`. The trigger couldn't tell that an insert from old code needs filling.
- The model needs a single-column primary key. A composite one raises `ValueError`.
- Placeholders are replaced as plain text, so other braces, as in `'{}'::jsonb`, are safe.

[E007](../reference/checks.md#e007) checks the parts of this that it can.

### Make the new column `NOT NULL`

Add it nullable, then use the [`NOT NULL` recipe](#make-an-existing-column-not-null) in the same pull request. The two triggers run in the right order.

You can skip the fill trigger if the old column is `NOT NULL` and `forwards_sql` is just `"{from}"`. In that case, put `SetNotNull` straight after `BackfillColumnSync`.

## Change a `GeneratedField`

Django can't alter a `GeneratedField`. Remove it and add it again **in the same atomic migration**, so old code never sees it missing:

```python
class Migration(migrations.Migration):
    deploy_safety_allowed = {
        "E104": "order has about 2,000 rows, so the rewrite takes well under a second.",
    }

    operations = [
        migrations.RemoveField("order", "total"),
        migrations.AddField(
            "order",
            "total",
            models.GeneratedField(
                expression=F("price") * F("quantity"),
                output_field=models.BigIntegerField(),
                db_persist=True,
            ),
        ),
    ]
```

Keep the plain `RemoveField` here. `makemigrations` and the checks recognise the pattern.

Adding a stored generated column rewrites the table under a lock that blocks reads and writes, so [E104](../reference/checks.md#e104) always fires. [Suppress it](adopting.md#suppressions) for a small table. A virtual one (`db_persist=False`, PostgreSQL 18 or later) doesn't rewrite the table.

To remove a field that a generated field uses, change or remove the generated field first. Otherwise the drop fails after the rollout. [E011](../reference/checks.md#e011) catches this.

## Add a computed default

Fixes [E104](../reference/checks.md#e104). A `db_default` such as `RandomUUID()` makes PostgreSQL rewrite the whole table. Instead:

1. Add the field with `null=True` and no `db_default`.
2. Follow the [`NOT NULL` recipe](#make-an-existing-column-not-null), with the expression as `fill_sql`.
3. Add the `db_default` with an `AlterField`.
