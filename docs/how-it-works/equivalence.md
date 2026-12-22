# Equivalence with Django

Once both phases have run, the database should be the same as if you had used Django's own migrations. The test suite checks this.

## What is compared

It generates each migration twice, once with Django's `makemigrations` and once with this package's, or with Django's followed by `fix_deploy_safety`. It applies them to two separate databases and compares columns, types, nullability, defaults, collations, comments, indexes, constraints, sequences, triggers, functions, views, rows and content types.

This covers removing a field, deleting a model, renaming either, and the concurrent index, constraint and field operations, across text, numeric, date, UUID, JSON, `db_default` and generated columns.

Each case is compared:

- after `migrate_post_deploy`;
- after old code has kept reading and writing between the phases;
- after new code has written rows that rely on database defaults;
- after a deploy is rolled back before its `migrate_post_deploy`;
- after every migration is reversed.

Making a column `NOT NULL` and changing a column's type have no single Django operation that works on a table with data. They are compared with the safe migrations a careful developer would write by hand.

## What is different on purpose

- **Between the phases**, the schema isn't what Django would give you. That is what lets old code keep running.
- **Column order** isn't compared. PostgreSQL gives it no meaning.
- **Timing and locks** aren't compared here. Separate tests cover them.
- **A `NOT NULL` backfill** changes existing rows, and reversing doesn't change them back.

## Why the queue stores SQL

A queued drop is stored as the exact SQL to run, generated when the migration was applied. Working it out later would mean running newer code against an older intention. The timeout and retries are applied when it runs, so improvements to those still reach rows that are already queued.
