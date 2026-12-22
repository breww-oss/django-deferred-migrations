# Deploying

A deploy has three steps, always in this order:

1. `migrate_pre_deploy`, while the old release still serves all traffic.
2. The rollout of the new code, waiting until it completes.
3. `migrate_post_deploy --wait-before-seconds N`, once the old code has gone.

If you have several databases, run both commands for each one with `--database`. Each database has its own queue, so a database router must allow the `deferred_migrations` app on every database you migrate.

## In a CI pipeline

```sh
python manage.py check_deploy_safety        # in the test stage
python manage.py migrate_pre_deploy         # the old release is still serving
# roll out the new release and wait for it to complete
python manage.py migrate_post_deploy --wait-before-seconds 300
```

## With Helm

Run the first phase in a pre-upgrade hook Job and the second in a post-upgrade hook Job, and deploy with `helm upgrade --install --wait`.

```yaml title="templates/migrate-job.yaml"
apiVersion: batch/v1
kind: Job
metadata:
  name: {{ .Release.Name }}-migrate
  annotations:
    "helm.sh/hook": pre-install,pre-upgrade
    "helm.sh/hook-weight": "0"
    "helm.sh/hook-delete-policy": before-hook-creation,hook-succeeded
spec:
  backoffLimit: 5
  template:
    spec:
      restartPolicy: Never
      containers:
        - name: migrate
          image: "{{ .Values.image.repository }}:{{ .Values.image.tag }}"
          args: ["python", "manage.py", "migrate_pre_deploy"]
```

```yaml title="templates/post-deploy-migrate-job.yaml"
apiVersion: batch/v1
kind: Job
metadata:
  name: {{ .Release.Name }}-post-deploy-migrate
  annotations:
    "helm.sh/hook": post-install,post-upgrade
    "helm.sh/hook-weight": "10"
    "helm.sh/hook-delete-policy": before-hook-creation,hook-succeeded
spec:
  backoffLimit: 0
  template:
    spec:
      restartPolicy: Never
      containers:
        - name: post-deploy-migrate
          image: "{{ .Values.image.repository }}:{{ .Values.image.tag }}"
          args: ["python", "manage.py", "migrate_post_deploy", "--wait-before-seconds", "{{ .Values.terminationGracePeriodSeconds }}"]
```

```yaml title="templates/deployment.yaml (every Deployment that serves the app)"
spec:
  template:
    spec:
      terminationGracePeriodSeconds: {{ .Values.terminationGracePeriodSeconds }}
```

Helm's default `--timeout` is five minutes and applies to each hook as well as the rollout. Raise it if a backfill or the wait may take longer.

**Why the Jobs retry differently.** `migrate_pre_deploy` retries lock timeouts itself, but not a database failover, a dropped connection or an evicted pod. `backoffLimit: 5` covers those. The post-deploy Job keeps `backoffLimit: 0` because a failed drop exits 0 and is left for the next deploy, so a restart would mostly repeat the wait.

**Re-running the first phase is safe**, with one condition. Applied migrations are skipped, but an interrupted `atomic = False` migration starts again from its first operation. Any `RunPython` or `RunSQL` you put in one must therefore cope with being run twice. The safety check can't tell you whether it does.

**If the migrate Job needs Secrets or ConfigMaps from the same chart**, a `pre-install` hook runs before they exist. Run it as `post-install` on a first install instead. The post-deploy Job's higher weight keeps it second.

## How long to wait

When `helm upgrade --wait` returns, every old pod has either gone or is terminating, and a terminating pod lives for at most `terminationGracePeriodSeconds`. Pass that value to `--wait-before-seconds`.

With other tools, wait for the rollout to finish, then for the longest time an old process can keep serving. The wait is skipped when there is nothing to run.

!!! warning "Background workers"
    The wait doesn't cover long-running background tasks. A task that started on old code and is still running when its column is dropped may fail. If you have tasks like that, wait until they finish or [keep the column for one more release](../how-it-works/limitations.md#long-running-background-workers).

## What each phase does

`migrate_pre_deploy`:

1. Creates or updates the package's own tables.
2. Runs `check_deploy_safety --unapplied-only`, and stops if it finds anything.
3. Clears out queue rows left by [interrupted migrations](stuck-queue.md#an-interrupted-migration).
4. Runs `migrate` with a [lock timeout and retries](../how-it-works/locking.md).
5. Prints each statement it queued.

It never runs queued drops, not even on a new database. If an earlier rollout failed, processes from that release may still be serving.

`migrate_post_deploy`:

1. Picks the queued rows whose migration is applied and exists in the running code.
2. Exits straight away if there are none.
3. Waits for `--wait-before-seconds`.
4. Runs the rows in order, each in its own transaction, and stops at the first failure.

Two post-deploy runs never overlap. The second one says so and exits 0.

## Connection poolers

Run both commands over a direct connection, or a pooler in session mode. They set `lock_timeout` on the session and hold a session-level advisory lock, and neither works reliably through a pooler in transaction mode.

## Find out when a drop fails

`migrate_post_deploy` prints a failure and **exits 0**, because the new release is already live and the next deploy retries the row. The failed row also holds up every later one, so make sure somebody hears about it. Either pass `--fail-on-error`, or call the runner from your own command and send an alert:

```python title="management/commands/post_deploy.py"
from django.core.management.base import BaseCommand

from deferred_migrations.runner import describe_run_result, run_deferred_operations


class Command(BaseCommand):
    def handle(self, **options):
        result = run_deferred_operations(using="default", wait_before_seconds=300)

        for line in describe_run_result(result):
            self.stdout.write(line)

        if result.failed is not None:
            send_alert(f"Deferred operation {result.failed.pk} failed: {result.failed.last_error}")
```

`send_alert` stands for whatever you use. `result.unknown` lists rows that [may never run](stuck-queue.md#rows-from-another-release), which are worth an alert too if they have been there for weeks. [Fixing a stuck queue](stuck-queue.md) covers what to do next.

## Rolling back

- **Before `migrate_post_deploy` has run, rolling back the code is safe.** Nothing has been dropped, and old code works with the relaxed schema.
- **After it has run, roll forward only.** Old code needs the columns that have been dropped, and redeploying an older commit doesn't bring them back.

If the rollout fails, the post-upgrade hook doesn't run, so nothing is dropped while old pods may still be serving.

On a first install, a failed `post-install` hook leaves the Helm release with no deployed revision, and later `helm upgrade` runs treat that differently from a failed upgrade. A new database normally has an empty queue at that point.

## Plain `migrate`

Django's `migrate` can't tell whether old code is running, so this package changes what it does:

| How it is run | What happens |
|---|---|
| Typed at the command line | Refused, with a message naming the commands to use |
| With `--plan`, `--check`, `--fake` or `--prune` | Allowed: these don't change the schema |
| Called from code, for example by Django's test runner | Runs the migrations and leaves the drops queued. There is no safety check, lock timeout or retry |
| Called from code on a new database, with no `django_migrations` table | Also runs the queued drops, so it ends fully migrated |

To allow it at the command line, for example [to reverse a migration](local-development.md#reverse-a-migration), set [`DEFERRED_MIGRATIONS_ALLOW_COMMAND_LINE_MIGRATE`](../reference/settings.md#deferred_migrations_allow_command_line_migrate).

!!! warning "`migrate --fake` queues nothing"
    Faking a migration records it without running its operations. A faked `DeferredRemoveField` never queues its drop, so the column stays until you drop it yourself.
