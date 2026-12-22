# Renaming fields and models

Rename the field or model in your code, run `makemigrations` interactively, and answer yes when Django asks whether you renamed it. If the rename is eligible, the migration it writes keeps both names working during the rollout.

## Rename a field

A field rename becomes two migrations:

```python
# 0220
operations = [
    migrations.AddField("invoice", "sent_to_accountant", models.BooleanField(default=False)),
    InstallColumnSync(
        "invoice",
        from_field="emailed_to_accountant",
        to_field="sent_to_accountant",
        forwards_sql="{from}",
        backwards_sql="{to}",
    ),
]
```

```python
# 0221_rename_invoice_emailed_to_accountant_to_sent_to_accountant_backfill
atomic = False
operations = [
    BackfillColumnSync(
        "invoice",
        from_field="emailed_to_accountant",
        to_field="sent_to_accountant",
        forwards_sql="{from}",
    ),
    DeferredRemoveField("invoice", "emailed_to_accountant", renamed_to="sent_to_accountant"),
]
```

Before the rollout, the new column is added, a trigger keeps it equal to the old one, and existing rows are copied in batches. After the rollout, the trigger and then the old column are dropped.

A `NOT NULL` field with a constant default is added in its final form. Without one, it is added nullable, and `SetNotNull` tightens it after the copy.

If you write this by hand, pass `renamed_to`. It stops the old column getting a default that would overwrite what new code writes, and it lets a reversal copy the data back after the old column has gone.

The copy runs before the rollout and reads every row, so a large table makes the deploy longer. [Backfills](../how-it-works/locking.md#backfills) explains the pace and how to change it.

### Which fields are eligible

The field must be a plain column. A rename is left as `RenameField` if the field:

- is a foreign key, a many-to-many field, a primary key or a `GeneratedField`;
- has an index, a unique constraint or a `db_default`;
- is used by a generated field, or by the model's `indexes`, `constraints`, `unique_together` or `index_together`;
- has a type PostgreSQL can't compare for equality, such as `json`, `xml` or a geometric type (`jsonb`, which Django's `JSONField` uses, is fine);
- is on an unmanaged or proxy model, or one with a composite primary key;
- is changed again later in the same `makemigrations` run.

The output gives the reason, and `check_deploy_safety` reports it as [E005](../reference/checks.md#e005).

### Rename an ineligible field

Keep the old column name, so only the Python name changes:

```python
operations = [
    migrations.AlterField("customer", "name", models.CharField(max_length=50, db_column="name")),
    migrations.RenameField("customer", "name", "full_name"),
]
```

Set `db_column="name"` on the field in the model too.

If the field already has `db_column`, the rename changes nothing in the database and needs no special handling.

## Rename a model

!!! warning "Deploy the package first"
    Don't rename a model in the same deploy that installs this package. Old code needs the package running to find the renamed model's `ContentType`.

A model rename is written as `DeferredRenameModel("Gadget", "Gizmo")`. Before the rollout it:

- renames the table, and creates a view with the old name. Old code reads and writes through the view, including upserts and `SELECT ... FOR UPDATE`;
- copies the table's `SELECT`, `INSERT`, `UPDATE` and `DELETE` grants to the view;
- points any drops already queued for the old table at the new one.

After the rollout, the view is dropped before anything else in the queue.

Django renames the model's `ContentType` as usual. While old code is still running, lookups under the old name are given the renamed row, so `ContentType.objects.get_for_model()` and generic relations keep working.

### Which models are eligible

The rename is left as `RenameModel` if the model is unmanaged, a proxy, or already sets `Meta.db_table`. None of these change a name in the database, so they are safe.

Two cases do change names, and are reported as [E005](../reference/checks.md#e005):

- **The model is on either side of an automatic many-to-many table.** That table's name or columns come from the model's name, even if you set `Meta.db_table`. Convert it to an explicit `through` model first.
- **The model is a parent in multi-table inheritance.** The child's `<parent>_ptr` field is renamed too, and setting `Meta.db_table` doesn't prevent that. There is no recipe for this one, so keep the model's name if you can.

### Rename only the Python class

To keep the table's name and change nothing in the database, rename the class and set `Meta.db_table` to the current table name. Then run `makemigrations`. It writes the `AlterModelTable` before the `RenameModel`, so the table never changes its name.

*Changed in 1.1.1:* before that, a single run renamed the table and then renamed it back, which E005 reported. Set `Meta.db_table` in one `makemigrations` run, and rename the class in a second.

A hand-written `DeferredRenameModel` on an ineligible model is reported as [E012](../reference/checks.md#e012) and refuses to run.

### What to watch for

- **Changing a column's type has to wait for the next deploy.** PostgreSQL refuses to change a column that a view uses. [E013](../reference/checks.md#e013) reports it.
- **Old code can't `TRUNCATE` or `COPY` into the table** through the view.
- **A direct `ContentType.objects.get(app_label=..., model=...)` in old code raises `DoesNotExist`.** Only `get_for_model`, `get_by_natural_key`, `get_or_create` and `create` find the renamed row.
- **Permissions keep their old names**, such as `add_gadget`, as with Django's own rename. Grant the new ones in a data migration if you use them.
- **Indexes keep their old names.** If a later model reuses the old table name, its index names could clash with them.
- **Column-level grants and `WITH GRANT OPTION` aren't copied** to the view.
- **On PostgreSQL 14, a table with row-level security can't be renamed this way**, because the view would bypass it. The operation raises an error instead. Upgrade PostgreSQL, or keep the old name with `Meta.db_table`.

## If you answered no to the rename question

Django then writes a removal plus an addition, and the new column or table starts empty. [E014](../reference/checks.md#e014) catches this when both have the same definition. If the migration hasn't been applied anywhere, delete it and run `makemigrations` again.
