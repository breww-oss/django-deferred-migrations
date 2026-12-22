# Checks

`check_deploy_safety` reads your migration files in dependency order and works out the models before and after each operation. It needs no database. Each finding names the migration, the operation's position in it (counting from 0) and the rule:

```text
sales.0220_remove_invoice_legacy_ref[0] deferred_migrations.E001: RemoveField('invoice', 'legacy_ref') drops the column while old code still reads it. Use DeferredRemoveField with the same arguments. (see https://breww-oss.github.io/django-deferred-migrations/reference/checks/#e001)
```

It exits 1 if it finds anything. `migrate_pre_deploy` runs the same checks on the migrations it is about to apply, and stops before applying any of them. The package's own migrations are applied first, so its tables may be created even if the check fails.

You can [suppress a rule](../guides/adopting.md#suppressions) for one migration, or [move the baseline](../guides/adopting.md#baselines) past old ones.

## Summary

E0xx rules protect old code. E1xx rules are about locks and safe re-runs. The last two columns show which tools fix a rule for you.

| Rule | Reports | `makemigrations` | `fix_deploy_safety` |
|---|---|---|---|
| [E001](#e001) | `RemoveField` | Yes | Yes |
| [E002](#e002) | `DeleteModel` | Yes | Yes |
| [E003](#e003) | A `NOT NULL` column with no database default | | |
| [E004](#e004) | An existing column made `NOT NULL` | | |
| [E005](#e005) | A renamed table or column | If eligible | |
| [E006](#e006) | A column type change that rewrites the table | | |
| [E007](#e007) | Trigger operations set up wrongly | | |
| [E008](#e008) | A missing dependency on `deferred_migrations` | Yes | Mostly |
| [E009](#e009) | An invalid suppression | | |
| [E010](#e010) | A baseline naming a missing migration | | |
| [E011](#e011) | Removal of a field that a generated field uses | | |
| [E012](#e012) | `DeferredRenameModel` on an ineligible model | | |
| [E013](#e013) | A type change on a model renamed in the same deploy | | |
| [E014](#e014) | A rename written as a removal and an addition | | |
| [E015](#e015) | A deferred operation inside `SeparateDatabaseAndState` | | |
| [E101](#e101) | `AddIndex` on an existing table | Yes | |
| [E102](#e102) | A field change that builds an index or constraint | `AddField` only | |
| [E103](#e103) | A constraint added to an existing table | `AddConstraint` only | |
| [E104](#e104) | `AddField` that rewrites the table | | |
| [E105](#e105) | A concurrent operation in an atomic migration | Never writes one | |
| [E106](#e106) | A non-atomic migration that can't be re-run | Never writes one | |
| [E107](#e107) | Foreign key drops that can deadlock | If safe to move | If all can be re-run |

`makemigrations` leaves an operation as it is when it [can't move it safely](../guides/generating-migrations.md#why-it-sometimes-writes-two-migrations).

An "existing" model or table below is one that existed before the migration started. Proxy, unmanaged and swapped-out models have no table of their own, so removals and renames on them aren't reported.

## Rules that protect old code

### E001: field removed { #e001 }

**Reports** a plain `RemoveField`, including one in the `database_operations` of a `SeparateDatabaseAndState`.

It isn't reported if a later `AddField` in the same atomic migration puts back the same column with the same type. Two `GeneratedField`s count as the same type.

**Why:** old code still selects the column.

**Fix:** use `DeferredRemoveField` with the same arguments. It can't go inside `SeparateDatabaseAndState`, so take the removal out of the wrapper first. See [Remove a field](../guides/removing.md#remove-a-field).

### E002: model deleted { #e002 }

**Reports** a plain `DeleteModel`, including one in the `database_operations` of a `SeparateDatabaseAndState`.

**Why:** old code still uses the table.

**Fix:** use `DeferredDeleteModel`, outside any wrapper. See [Delete a model](../guides/removing.md#delete-a-model).

### E003: `NOT NULL` column without a database default { #e003 }

**Reports:**

- an `AddField` on an existing model with `null=False` and no `db_default`;
- an `AlterField` that removes the `db_default` from a field that is `NOT NULL` afterwards.

Generated fields, many-to-many fields and the target of an `InstallColumnSync` with a constant default aren't reported.

**Why:** old code's inserts leave the column out, so they fail.

**Fix:** add a constant `db_default`, or `null=True`. See [Add a `NOT NULL` column](../guides/changing-columns.md#add-a-not-null-column).

### E004: existing column made `NOT NULL` { #e004 }

**Reports** an `AlterField` from `null=True` to `null=False`.

**Why:** old code may still write NULL, and a plain `SET NOT NULL` scans the whole table while blocking reads and writes.

**Fix:** `InstallNotNullFill`, then `BackfillNotNull` and `SetNotNull`. See [Make an existing column `NOT NULL`](../guides/changing-columns.md#make-an-existing-column-not-null).

### E005: table or column renamed { #e005 }

**Reports** any operation that changes a name in the database: a table, a column, an automatic many-to-many table, or that table's columns. `RenameField`, `RenameModel`, `AlterField` and `AlterModelTable` can all do this.

A rename inside `SeparateDatabaseAndState` isn't detected.

**Why:** old code uses the old name.

**Fix:** if the migration hasn't been applied anywhere, delete it and run `makemigrations` interactively. If the rename isn't eligible, the message says how to keep the old name, or that you can't. See [Renaming fields and models](../guides/renaming.md).

### E006: column type changed { #e006 }

**Reports** an `AlterField` that changes the column's type. These changes are safe and aren't reported:

- a longer or unlimited `varchar`;
- a `numeric` with more digits and the same number of decimal places;
- a text type changed to `text`, though [E102](#e102) reports it if the column is indexed.

Foreign keys and generated fields aren't compared.

**Why:** the change rewrites the table while blocking reads and writes, or old code can't use the new type.

**Fix:** `InstallColumnSync`, then `BackfillColumnSync`. See [Change a column's type](../guides/changing-columns.md#change-a-columns-type).

### E007: trigger operations set up wrongly { #e007 }

**Reports:**

- `InstallColumnSync` or `InstallNotNullFill` in a non-atomic migration;
- `BackfillColumnSync`, `BackfillNotNull` or `SetNotNull` in an atomic migration;
- a backfill or `SetNotNull` with no matching install in an earlier migration of the same app;
- an install with no backfill after it;
- a backfill whose SQL differs from its install's;
- `SetNotNull` before its backfill;
- a sync target with a `db_default`;
- a `NOT NULL` sync target that has a nullable source, or wasn't added in the same migration with a constant default;
- `SetNotNull` on a sync target without a fill trigger, unless the sync is `"{from}"` and its source is `NOT NULL`.

**Why:** the trigger must be committed before the backfill starts, or rows written in between are missed. Different SQL in the two would give different values.

**Fix:** install in an atomic migration. Backfill in a later `atomic = False` migration of the same app, with exactly the same SQL. See [Changing columns](../guides/changing-columns.md).

### E008: missing dependency { #e008 }

**Reports** a migration that uses an operation that needs the package's tables, but doesn't depend on them. Those are all the package's operations except `SetNotNull`, `AddIndexConcurrently`, `AddConstraintConcurrently` and `RemoveConstraintIfExists`.

**Why:** the tables may not exist yet.

**Fix:** add `("deferred_migrations", "0001_initial")` to `dependencies`, or `("deferred_migrations", "0002_modelrename")` if it uses `DeferredRenameModel`. `fix_deploy_safety` adds the first but leaves the second to you.

### E009: invalid suppression { #e009 }

**Reports** a `deploy_safety_allowed` entry with an empty reason or an unknown rule ID. It can't be suppressed.

**Fix:** give a reason a reviewer can check. See [Suppressions](../guides/adopting.md#suppressions).

### E010: baseline names a missing migration { #e010 }

**Reports** a `deferred_migrations_baseline.txt` that names a migration that doesn't exist. None of the app's migrations are checked until it is fixed.

**Fix:** name an existing migration, usually the squashed one that replaced it. See [Baselines](../guides/adopting.md#baselines).

### E011: field used by a generated field { #e011 }

**Reports** a `DeferredRemoveField` for a field that a `GeneratedField` on the same model still uses.

**Why:** the queued drop would fail and hold up the queue.

**Fix:** change or remove the generated field first, in an earlier migration or earlier in the same one.

### E012: model can't be renamed this way { #e012 }

**Reports** a `DeferredRenameModel` on a model that sets `Meta.db_table`, is unmanaged or a proxy, or is part of an automatic many-to-many table.

**Why:** the view that keeps the old name working can't cover these.

**Fix:** see [Which models are eligible](../guides/renaming.md#which-models-are-eligible).

### E013: type change on a renamed model { #e013 }

**Reports** an `AlterField` that changes a column's type on a model that a `DeferredRenameModel` renamed in the same deploy.

Only `migrate_pre_deploy` and `check_deploy_safety --unapplied-only` report it, because only they know which migrations are in this deploy. A normal CI run doesn't.

**Why:** PostgreSQL refuses to change a column that a view uses, so the migration would fail.

**Fix:** ship the type change in the next deploy.

### E014: rename that would lose data { #e014 }

**Reports**, within one migration:

- a field removed and a differently named field added to the same model with an identical definition;
- a model deleted and a differently named one created with identical fields.

**Why:** this is what answering "no" to Django's rename question produces. If it was really a rename, the new column or table starts empty and the old data is dropped.

**Fix:** if the migration hasn't been applied anywhere, delete it, run `makemigrations` interactively and answer yes. If the two really are unrelated, [suppress it](../guides/adopting.md#suppressions) and say so.

### E015: deferred operation in the wrong place { #e015 }

**Reports** `DeferredRemoveField`, `DeferredDeleteModel`, `DeferredRenameModel`, `InstallColumnSync` or `InstallNotNullFill` in the `database_operations` of a `SeparateDatabaseAndState`.

**Why:** these queue a drop under their position in the migration. Nested, they raise `ImproperlyConfigured` when the migration runs, so the deploy fails.

**Fix:** move the operation to the top level of the migration, and remove any counterpart from `state_operations`. At the top level it changes the state itself.

*New in 1.1.1.* Before that, the check passed and `migrate_pre_deploy` failed.

## Rules about locks and re-runs

### E101: index blocks writes { #e101 }

**Reports** `AddIndex` on an existing model.

**Why:** a plain `CREATE INDEX` blocks writes until it finishes.

**Fix:** `AddIndexConcurrently` from `deferred_migrations.operations`, in an `atomic = False` migration. See [Add an index](../guides/indexes-constraints.md#add-an-index).

### E102: field change builds an index or constraint { #e102 }

**Reports** an `AddField` on an existing model whose field is indexed, unique, or a foreign key with a constraint. Also an `AlterField` that:

- adds `unique=True`;
- adds `db_index=True`;
- adds a foreign key constraint;
- makes the field the primary key;
- changes an indexed text column to `text`, which rebuilds its index.

**Why:** building the index or checking the constraint blocks writes.

**Fix:** `AddFieldConcurrently` for a new field. For an existing one, see [Make an existing field unique](../guides/indexes-constraints.md#make-an-existing-field-unique), [Add a foreign key constraint](../guides/indexes-constraints.md#add-a-foreign-key-constraint-to-an-existing-field) and [Other changes](../guides/indexes-constraints.md#other-changes-to-an-existing-field).

### E103: constraint blocks writes { #e103 }

**Reports** `AddConstraint` on an existing model, or an `AlterUniqueTogether` or `AlterIndexTogether` that adds an entry. Django's `AddConstraintNotValid` isn't reported.

**Why:** the constraint is checked, or its index built, while writes are blocked.

**Fix:** `AddConstraintConcurrently`. See [Add a unique or check constraint](../guides/indexes-constraints.md#add-a-unique-or-check-constraint).

### E104: table rewritten { #e104 }

**Reports** an `AddField` on an existing model with:

- a `db_default` that isn't a plain value, `Value(...)` or `Now()`, for example `RandomUUID()`;
- a stored `GeneratedField` (`db_persist=True`).

**Why:** PostgreSQL has to rewrite the whole table while blocking reads and writes.

**Fix:** see [Add a computed default](../guides/changing-columns.md#add-a-computed-default). For a generated column on a small table, [suppress it](../guides/adopting.md#suppressions).

### E105: concurrent operation in a transaction { #e105 }

**Reports** `AddIndexConcurrently` (Django's or this package's), `RemoveIndexConcurrently`, `AddFieldConcurrently` or `AddConstraintConcurrently` in an atomic migration.

**Why:** these operations refuse to run in a transaction, so the deploy would fail.

**Fix:** set `atomic = False` on the migration.

### E106: migration can't be re-run { #e106 }

**Reports** an operation in an `atomic = False` migration that isn't known to be safe to run twice. These are accepted:

- from this package: `AddIndexConcurrently`, `AddFieldConcurrently`, `AddConstraintConcurrently`, `BackfillColumnSync`, `BackfillNotNull`, `SetNotNull`, `DeferredRemoveField`, `DeferredDeleteModel` and `RemoveConstraintIfExists`;
- from Django: `RemoveIndexConcurrently`, `ValidateConstraint`, `AlterModelOptions`, `AlterModelManagers`, `RunSQL` and `RunPython`;
- `SeparateDatabaseAndState`, if all its database operations are accepted.

`RunSQL` and `RunPython` are taken on trust, because the check can't read them. Make sure yours can run twice.

**Why:** Django records a non-atomic migration only when it finishes, so an interrupted one runs again from the start.

**Fix:** move the operation to an atomic migration, or use the package's version of it. For `RemoveConstraint`, that is `RemoveConstraintIfExists`.

### E107: foreign key drops can deadlock { #e107 }

*New in 1.1.*

**Reports** a `DeferredRemoveField` or `DeferredDeleteModel` in an atomic migration that:

- drops more than one foreign key, as any automatic many-to-many removal does;
- drops one foreign key in a migration that also makes any other schema change.

Operations that run no SQL don't count, such as an `AlterField` that only changes `help_text` or `choices`.

**Why:** see [Foreign keys and deadlocks](../guides/removing.md#foreign-keys-and-deadlocks). Retrying often meets the same requests in the same order, so it can fail every time.

**Fix:** set `atomic = False`, and use `RemoveConstraintIfExists` for any `RemoveConstraint`. If something else in the migration can't be re-run, move the removals, and anything after them that depends on them, to their own `atomic = False` migration.

## What isn't checked

- The contents of `RunSQL` and `RunPython`.
- Renames nested in `SeparateDatabaseAndState`.
- An `AlterField` that makes Django [recreate a foreign key](../guides/indexes-constraints.md#make-a-foreign-key-nullable).
- Whether [anything else in the database](../guides/removing.md#delete-a-model) depends on what you are dropping.

## System checks

These two are ordinary Django system checks, shown by `manage.py check`, `runserver` and `makemigrations`. The package's deploy commands skip system checks, so they don't show them.

### W001 { #w001 }

Another app above `deferred_migrations` in `INSTALLED_APPS` ships its own `makemigrations`, so new migrations aren't made safe. Move `deferred_migrations` above it.

### W002 { #w002 }

Another app above `deferred_migrations` ships its own `migrate`, so nothing stops you typing `migrate` at the command line and leaving drops queued. Move `deferred_migrations` above it.
