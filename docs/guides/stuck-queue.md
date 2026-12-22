# Fixing a stuck queue

Queued drops run in order, and the run stops at the first one that fails, because later drops may depend on it. The failed row is tried again on the next run.

## See what is in the queue

```sh
python manage.py migrate_post_deploy --dry-run
```

This runs nothing. Each line says what would happen:

| Line starts with | Meaning |
|---|---|
| `Would run row 7` | It will run next time |
| `Blocking row 7` | It failed last time, and will be tried again. The last error is in brackets |
| `Skipped row 7` | You skipped it. It never runs |
| `Blocked row 7` | It is waiting for a trigger or view drop on the same table |
| `Left alone row 7` | [Another release](#rows-from-another-release) queued it |

The rows are in the `deferred_migrations_deferredoperation` table, including the exact `sql`, `attempts` and `last_error`.

## Fix the cause and try again

Most failures are caused by something else in the database that still uses the column or table, such as a view you created by hand. Remove it, then run `migrate_post_deploy` again. You don't need to reset the row.

A lock timeout usually needs nothing. The next deploy tries again.

## Skip a drop that can never succeed

If you decide to keep the column or table, skip its row and say why:

```sh
python manage.py deferred_migrations_resolve 42 --skip --reason "A reporting view still uses this column"
```

Later rows can then run. To undo it:

```sh
python manage.py deferred_migrations_resolve 42 --unskip
```

The command refuses while `migrate_post_deploy` is running. Wait for it to finish.

A skipped drop still holds its name, so you can't [add a column or table with that name](removing.md#add-the-same-name-again).

**You can't skip a trigger drop.** If the trigger stayed, a later drop could remove a column it reads, and every write to the table would then fail. It should only ever fail for a passing reason, so let it retry.

**You can't skip a view drop either.** The view left by a model rename uses every column, so it would block all other drops on the table. If it is stuck, drop the view by hand and run `migrate_post_deploy` again.

## Rows from another release

A row only runs if its migration is applied and exists in the running code. Otherwise a different release queued it and may still need the column, so it is left alone. You see this after redeploying an older commit, or after switching branches locally.

It usually sorts itself out when the newer release is deployed again. If the migration is never coming back:

- skip a column or table drop with `deferred_migrations_resolve <id> --skip --reason "..."`;
- for a trigger or view drop, follow the instructions in the message. Until it is cleared, it blocks other drops on the same table.

To get an alert for rows that have waited for weeks, use `result.unknown` and each row's `created_at` from [the runner](deploying.md#find-out-when-a-drop-fails).

## An interrupted migration

A migration with `atomic = False` commits as it goes, but Django records it only at the end. If it is interrupted, **run `migrate_pre_deploy` again**. It clears the rows that the unfinished migration queued, then runs it again from the start.

Don't revert the code instead. The migration was never recorded, so nothing reverses the work it already did:

- foreign keys that a removal dropped stay dropped;
- relaxed columns stay nullable, or keep the default they were given;
- its queued drops stay, and are reported as `Left alone` on every run.

If you must revert, restore the constraints and columns by hand, then skip each of its drops.
