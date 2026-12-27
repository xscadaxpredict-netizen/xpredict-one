# Production deployment — Ubuntu on EC2

First deployment of Xpredict One to a single EC2 instance: Nginx, Gunicorn,
Celery, MySQL and Redis on one box.

**Target used when writing this:** t3a.small (2 vCPU, 2 GiB), Ubuntu, 27 GB gp3,
security group open on 22 / 80 / 443.

Replace `app.example.com` throughout with your real hostname.

---

## What is unproven, before you start

Two things in this stack have never run anywhere, and this deployment is the
first time they will. Knowing which they are is the difference between a
confusing afternoon and a ten-minute fix.

- **Redis and the Celery broker round trip.** Development sets
  `CELERY_TASK_ALWAYS_EAGER`, so provisioning has only ever run inline. Step 12
  proves it deliberately rather than discovering it at the first signup.
- **`config/settings/prod.py` itself.** The dev settings are exercised by 402
  tests; the production ones are exercised by nothing. They now refuse to start
  when something critical is missing, which turns the usual class of silent
  misconfiguration into a message naming the variable.

## Prerequisites

- A domain, with an **A record already pointing at the instance's public IP**.
  Certbot verifies over HTTP, so DNS must resolve *before* step 13 — check with
  `dig +short app.example.com`.
- SSH access as `ubuntu`.
- The repository is public, so the box needs no git credentials.

---

## 1. Check what you actually have

```bash
lsb_release -a && python3 --version && free -h && df -h / && nproc
```

**Python must be 3.12 or newer** (`requires-python = ">=3.12"`). Ubuntu 24.04
ships 3.12 and is the assumption here. On 22.04 the system Python is 3.10 and
this will not run — either use a 24.04 image, or add deadsnakes and use
`python3.12` explicitly everywhere below.

## 2. Swap — do this before installing anything

2 GiB with no swap is the single most likely cause of a mysterious outage on
this box: MySQL, three Gunicorn workers, two Celery processes, Redis and Nginx
together will approach the limit, and the kernel kills the largest process,
which is MySQL — taking every tenant database offline.

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
```

```bash
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

Swap is a safety net, not headroom — if it is being used constantly, the
instance is too small.

## 3. System packages

```bash
sudo apt update && sudo apt upgrade -y
```

```bash
sudo apt install -y python3-venv python3-dev build-essential pkg-config default-libmysqlclient-dev mysql-server redis-server nginx git
```

`build-essential`, `pkg-config`, `python3-dev` and `default-libmysqlclient-dev`
are there for **mysqlclient**, which is a C extension and fails to build
without them. The error it gives is about `mysql_config` and does not mention
any of these by name.

## 4. The application user

```bash
sudo adduser --system --group --home /srv/xpredict --shell /usr/sbin/nologin xpredict
```

A system user with no login shell: the services run as it, nobody logs in as
it. `--group` creates the matching `xpredict` group that the systemd units and
the Gunicorn socket permissions refer to.

## 5. The code

```bash
sudo -u xpredict git clone https://github.com/xscadaxpredict-netizen/xpredict-one.git /srv/xpredict
```

```bash
cd /srv/xpredict && sudo -u xpredict git log --oneline -1
```

Confirm it is the commit you intend to deploy.

## 6. Python environment

```bash
sudo -u xpredict python3 -m venv /srv/xpredict/backend/.venv
```

```bash
sudo -u xpredict /srv/xpredict/backend/.venv/bin/pip install --upgrade pip
```

```bash
sudo -u xpredict /srv/xpredict/backend/.venv/bin/pip install -r /srv/xpredict/backend/requirements.lock.txt
```

The lock file is the same one development uses, so the server runs exactly the
versions the tests ran against. It also pulls the dev tooling (pytest, ruff,
mypy) — about 40 MB of things production does not need. Tolerated for now
because having one lock file means there is no second file to drift.

## 7. MySQL

```bash
sudo cp /srv/xpredict/deploy/mysql-xpredict.cnf /etc/mysql/mysql.conf.d/zz-xpredict.cnf && sudo systemctl restart mysql
```

```bash
sudo mysql -e "SELECT @@innodb_buffer_pool_size/1024/1024 AS buffer_pool_mb, @@max_connections, @@bind_address;"
```

Expect 512, 100, 127.0.0.1. If the buffer pool still reads 128, the config file
is not being loaded — check the filename ends in `.cnf` and lives in
`/etc/mysql/mysql.conf.d/`.

Now the database and user. **Generate a real password first** and keep it; you
will paste it into `.env` in step 9.

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

```bash
sudo sed "s/__SET_A_REAL_PASSWORD__/PASTE_THE_PASSWORD_HERE/" /srv/xpredict/backend/scripts/create_prod_db.sql | sudo mysql
```

> The grant is a **pattern grant** on `` `xpredict\_%` ``, which is what lets the
> application create a database per organisation (C1) without being able to
> touch anything else on the server — including `mysql` itself.

## 8. Redis

Ubuntu's default already binds to loopback. Confirm rather than assume:

```bash
sudo systemctl enable --now redis-server && redis-cli ping && sudo ss -lntp | grep 6379
```

`PONG`, and a listen address of `127.0.0.1` only. If it shows `0.0.0.0`, stop
and fix `bind` in `/etc/redis/redis.conf` — an open Redis is remotely
exploitable and will be found within hours.

## 9. Configuration

```bash
sudo -u xpredict cp /srv/xpredict/backend/.env.production.example /srv/xpredict/backend/.env
```

```bash
sudo -u xpredict python3 -c "import secrets; print(secrets.token_urlsafe(64))"
```

```bash
sudo -u xpredict nano /srv/xpredict/backend/.env
```

Fill in `DJANGO_SECRET_KEY`, `MYSQL_PASSWORD`, and set `DJANGO_ALLOWED_HOSTS`
and `FRONTEND_BASE_URL` to your domain. Then lock it down:

```bash
sudo chmod 600 /srv/xpredict/backend/.env && sudo chown xpredict:xpredict /srv/xpredict/backend/.env
```

**`prod.py` refuses to start if any of the four required values is missing or
still at its development default.** That check is the point: the secret key and
the MySQL password both have committed, public defaults that work silently.

## 10. Migrate and collect static

```bash
cd /srv/xpredict/backend && sudo -u xpredict ./.venv/bin/python manage.py migrate --settings=config.settings.prod
```

```bash
cd /srv/xpredict/backend && sudo -u xpredict ./.venv/bin/python manage.py collectstatic --noinput --settings=config.settings.prod
```

**The upload directory, which nothing creates for you.** `MEDIA_ROOT` is
`backend/media` and Django only makes it on the first upload --- as whichever
user Gunicorn runs as. Creating it now, owned correctly, is the difference
between an upload working and a 500 nobody expects:

```bash
sudo -u xpredict mkdir -p /srv/xpredict/backend/media && sudo chown xpredict:xpredict /srv/xpredict/backend/media && sudo chmod 755 /srv/xpredict/backend/media
```

`755` and not `750`: **Nginx serves this directory by alias** (see step 13), and
`www-data` has to be able to read it. Group-only would give you files that
upload fine and 403 on the way back out.

**The PRIVATE folder (Q48, 2026-12-08)** -- service reports' signatures and
photos. It sits OUTSIDE `backend/media` on purpose: `/media/` is public by
address, and these files are handed out only after Django has checked who is
asking. Put `PRIVATE_MEDIA_ROOT=/srv/xpredict/private_media` in `.env`, then:

```bash
sudo mkdir -p /srv/xpredict/private_media && sudo chown xpredict:www-data /srv/xpredict/private_media && sudo chmod 750 /srv/xpredict/private_media
```

`750` with the `www-data` GROUP: Nginx sends these files too (through
`X-Accel-Redirect` to the `internal` `/_private/` location, step 13), so it must
be able to read them -- but nobody else on the box should. The backup archives
it as `private_media.tar.gz`.

**`Applying … OK` does not mean tables were created.** Django prints it whether
it built them or the router refused every operation. Check:

```bash
sudo mysql -e "SELECT COUNT(*) AS tables_in_control FROM information_schema.tables WHERE table_schema='xpredict_control';"
```

Expect **23**. A much smaller number means the router refused the migration and
you have an empty database that reports success.

Then confirm the catalogue seeded (C44 — permissions are rows):

```bash
cd /srv/xpredict/backend && sudo -u xpredict ./.venv/bin/python manage.py shell --settings=config.settings.prod -c "from core.permissions.models import Permission, Role; print(Permission.objects.count(), 'permissions,', Role.objects.count(), 'roles')"
```

Expect **55 permissions, 9 roles**. It was 48 until the DMS modules landed;
seven more came with `permissions/0004` (C67). If you see 48, the new migration
has not run.

## 11. The frontend

**Build it on your laptop, not on the box.** A Vite build wants more memory
than is comfortable here while MySQL is running, and building on the server
would mean installing Node and its toolchain on a machine that otherwise needs
neither.

On your machine:

```bash
npm run build -w web --prefix frontend
```

Then copy the output up (adjust the key and host):

```bash
scp -i your-key.pem -r frontend/apps/web/dist/* ubuntu@app.example.com:/tmp/frontend-dist/
```

On the box:

```bash
sudo mkdir -p /srv/xpredict/frontend && sudo cp -r /tmp/frontend-dist/* /srv/xpredict/frontend/ && sudo chown -R xpredict:xpredict /srv/xpredict/frontend
```

## 12. The services — and proving Celery actually works

```bash
sudo cp /srv/xpredict/deploy/xpredict-gunicorn.service /srv/xpredict/deploy/xpredict-celery.service /etc/systemd/system/ && sudo systemctl daemon-reload
```

```bash
sudo systemctl enable --now xpredict-gunicorn xpredict-celery && sudo systemctl status xpredict-gunicorn xpredict-celery --no-pager
```

Both `active (running)`. If Gunicorn exited immediately, read the reason —
`prod.py` names the missing variable:

```bash
sudo journalctl -u xpredict-gunicorn -n 40 --no-pager
```

First prove the services really loaded `prod.py`. Silence means `dev`, and dev
on a production box is quiet rather than broken — which is the worst kind:

```bash
sudo -u xpredict /srv/xpredict/backend/.venv/bin/python -c "
import os, django
os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings.prod'
django.setup()
from django.conf import settings
print('settings :', settings.SETTINGS_MODULE)
print('debug    :', settings.DEBUG)
print('hosts    :', settings.ALLOWED_HOSTS)
print('csrf     :', settings.CSRF_TRUSTED_ORIGINS)
print('eager    :', settings.CELERY_TASK_ALWAYS_EAGER)
"
```

Expect `config.settings.prod`, `False`, your domain in both lists, and
`eager: False`. If this printed at all, the four required variables are set —
`prod.py` would have refused to import otherwise.

And confirm systemd is passing it too, rather than relying on the file being
right:

```bash
systemctl show xpredict-gunicorn -p Environment && systemctl show xpredict-celery -p Environment
```

**Now prove the broker round trip**, because nothing has ever exercised it:

```bash
cd /srv/xpredict/backend && sudo -u xpredict ./.venv/bin/python -c "
import django, os
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings.prod')
django.setup()
from config.celery import debug_task
r = debug_task.delay()
print('queued:', r.id)
print('result:', r.get(timeout=20))
"
```

A result means Django published to Redis, the worker received it and the
result came back. A timeout means the worker is not consuming — check
`journalctl -u xpredict-celery`. **Do not continue past this step on a
timeout:** signup would appear to succeed and the organisation would never get
a database.

## 13. Nginx and TLS

```bash
sudo cp /srv/xpredict/deploy/nginx-xpredict.conf /etc/nginx/sites-available/xpredict
```

```bash
sudo sed -i 's/app\.example\.com/YOUR_REAL_DOMAIN/g' /etc/nginx/sites-available/xpredict
```

```bash
sudo ln -sf /etc/nginx/sites-available/xpredict /etc/nginx/sites-enabled/xpredict && sudo rm -f /etc/nginx/sites-enabled/default && sudo nginx -t && sudo systemctl reload nginx
```

Confirm DNS resolves to this instance before continuing:

```bash
dig +short YOUR_REAL_DOMAIN
```

```bash
sudo apt install -y certbot python3-certbot-nginx
```

```bash
sudo certbot --nginx -d YOUR_REAL_DOMAIN
```

Certbot edits the site file in place, adding the certificate directives and the
port-80 redirect. Renewal is installed as a systemd timer automatically:

```bash
systemctl list-timers certbot.timer --no-pager && sudo certbot renew --dry-run
```

> **If every request now redirects forever**, Nginx is not sending
> `X-Forwarded-Proto`. `prod.py` decides whether a request is secure from that
> header alone, so without it Django believes every request is plain HTTP and
> `SECURE_SSL_REDIRECT` sends it back to the URL it just received. The header is
> in the proxy blocks of the shipped config — check certbot did not disturb them.

**Prove `/media/` is actually served, because the failure mode is a 200.**
Without the `/media/` block, that path falls through to the SPA's
`try_files … /index.html` and every uploaded file comes back as HTML with a
**200 status** — broken images everywhere and nothing in any log. This check
exists because that is what the shipped config did until it was fixed:

```bash
sudo -u xpredict sh -c 'echo served-from-media > /srv/xpredict/backend/media/_probe.txt'
```

```bash
curl -sS -D- -o/dev/null https://YOUR_REAL_DOMAIN/media/_probe.txt | head -1 && curl -sS https://YOUR_REAL_DOMAIN/media/_probe.txt
```

Expect `200` and the words `served-from-media`. **If you get HTML back, the
`/media/` location is missing or misordered** — the body is the answer here, not
the status code, which is 200 either way.

Check the headers while you are there:

```bash
curl -sSI https://YOUR_REAL_DOMAIN/media/_probe.txt | grep -i "x-frame-options\|cache-control\|content-type-options"
```

Expect `X-Frame-Options: SAMEORIGIN` and `Cache-Control: private`. Django's own
`X_FRAME_OPTIONS` does **not** apply here — Nginx serves this by alias, so
Django is not in the request — which is why the header is set in the Nginx
block. Then remove the probe:

```bash
sudo -u xpredict rm /srv/xpredict/backend/media/_probe.txt
```

> **These files are readable by anyone who has the URL.** That is what the
> application already assumes — the serializers hand out `FileField.url` and the
> frontend fetches it with no credentials — and the public service-report sign
> links depend on it. But `upload_to` carries no tenant segment, so every
> organisation's uploads share one directory tree and a forwarded link is enough
> to read a customer's signed report. **Q48** is whether that is acceptable
> before real customers are on this box.

## 14. Backups

```bash
sudo cp /srv/xpredict/deploy/backup-databases.sh /usr/local/bin/xpredict-backup && sudo chmod +x /usr/local/bin/xpredict-backup
```

```bash
sudo cp /srv/xpredict/deploy/xpredict-backup.service /srv/xpredict/deploy/xpredict-backup.timer /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now xpredict-backup.timer
```

Run it once by hand rather than trusting the schedule:

```bash
sudo systemctl start xpredict-backup && sudo ls -lh /var/backups/xpredict/*/
```

You should see `xpredict_control.sql.gz` and a `MANIFEST`, plus one file per
organisation once any exist.

> **These backups sit on the same volume as the database.** That protects
> against a bad migration and nothing else — not instance failure, not a
> deleted volume. Shipping them to S3 is the next step and needs an IAM role
> and a bucket decision, so it is deliberately not scripted here.

## 14b. The scheduled maintenance run

Once a day at **00:30 India time** a timer makes the work order and an
unassigned appointment of every Scheduled Maintenance visit due in the next two
days, for every organisation (the owner, 2026-12-08). Rehearse it first -- it
makes nothing with `--plan`:

```bash
cd /srv/xpredict/backend && sudo -u xpredict .venv/bin/python manage.py make_due_maintenance --plan --settings=config.settings.prod
```

```bash
sudo cp /srv/xpredict/deploy/xpredict-maintenance.service /srv/xpredict/deploy/xpredict-maintenance.timer /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now xpredict-maintenance.timer
```

Check that systemd read the India time zone, and when it runs next:

```bash
systemd-analyze calendar "*-*-* 00:30:00 Asia/Kolkata" && systemctl list-timers xpredict-maintenance.timer
```

What a run made, and what it skipped and why:

```bash
journalctl -u xpredict-maintenance.service --since today
```

> **A skipped visit is not a failure** -- an item made inactive, a closed
> territory, a responsible person who left. It is printed with the reason and
> tried again the next day while its date is still ahead; once the date has
> passed the schedule shows it as **Missed**.

## 15. First real use

Mint an activation code — signup is gated by one, single-use, and one code
founds one organisation (C14):

```bash
cd /srv/xpredict/backend && sudo -u xpredict ./.venv/bin/python manage.py mint_activation_codes --settings=config.settings.prod --label "First production organisation"
```

Then, in a browser on your domain: sign up, and watch the workspace finish
provisioning. That exercises the whole chain — signup, the Celery task, a real
`CREATE DATABASE`, the tenant migration, and the launcher refusing to open an
app until the workspace is ready (C50).

Confirm the tenant database exists:

```bash
sudo mysql -e "SHOW DATABASES LIKE 'xpredict\\_%';"
```

---

## Deploying an update

```bash
cd /srv/xpredict && sudo -u xpredict git pull --ff-only
```

```bash
cd /srv/xpredict/backend && sudo -u xpredict ./.venv/bin/pip install -r requirements.lock.txt && sudo -u xpredict ./.venv/bin/python manage.py migrate --settings=config.settings.prod && sudo -u xpredict ./.venv/bin/python manage.py collectstatic --noinput --settings=config.settings.prod
```

If any tenant app gained a migration, roll it out to the customers too —
`migrate` above did not:

```bash
cd /srv/xpredict/backend && sudo -u xpredict ./.venv/bin/python manage.py migrate_all_tenants --settings=config.settings.prod
```

```bash
sudo systemctl reload xpredict-gunicorn && sudo systemctl restart xpredict-celery
```

`reload` on Gunicorn finishes in-flight requests before swapping workers;
`restart` on Celery because a worker cannot reload its own code.

Rebuild and re-upload the frontend (step 11) when it changed.

> **EVERY `manage.py` COMMAND ON THIS SERVER NEEDS `--settings=config.settings.prod`.**
> Without it you get **dev settings on the production box**: `manage.py` runs
> `os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")` before
> any settings module is imported, and `.env` is only read from inside `base.py`
> — by which time the choice has been made. Putting the variable in `.env` looks
> like it works and does nothing. Gunicorn and Celery are unaffected: systemd
> sets a real environment variable before the process starts.

> **`migrate` ONLY TOUCHES THE CONTROL DATABASE.** The router confines it
> there. Every organisation's own database (C1) is migrated in two places and
> neither is that command: `provision_tenant` when the organisation is created,
> and `migrate_all_tenants` afterwards.
>
> So when a tenant app gains a migration, the deploy needs a second step:
>
> ```bash
> cd /srv/xpredict/backend && sudo -u xpredict ./.venv/bin/python manage.py migrate_all_tenants --plan --settings=config.settings.prod
> ```
>
> ```bash
> cd /srv/xpredict/backend && sudo -u xpredict ./.venv/bin/python manage.py migrate_all_tenants --settings=config.settings.prod
> ```
>
> Run `--plan` first: it reports which organisations are behind without
> touching anything, so "12 of 30 need work" is known before you start. The
> real run **stops at the first failure** — MySQL cannot roll back DDL, so
> carrying on past a broken migration would leave every database half-applied
> instead of one. Re-running skips organisations already done.
>
> **While no tenant app has migrations it prints exactly that and does
> nothing**, which is the honest answer rather than a success that implies work.

---

## The December 2026 release: once, by hand, BEFORE merging it into `main`

`.github/workflows/deploy.yml` deploys by itself on every push to `main`, and it runs the
database changes straight away. This release needs things on the server which it does not do.

**0. Look first.** Where the live site serves its screens from, and that the server's copy of the
code is clean (a changed file there would stop the `git pull`):

```bash
grep -nE "server_name|root " /etc/nginx/sites-available/xpredict; cd /srv/xpredict && sudo git status --short | head; sudo git log --oneline -1; df -h / | tail -1; free -m | head -3
```

The workflow builds the screens into `/srv/xpredict/frontend/apps/web/dist`. **If `root` says
anything else, the deploy updates the server and the screens stay old**: point `root` there.

**1. The private folder, the setting that names it, and the services that use it** (service
reports' signatures and photos):

```bash
sudo mkdir -p /srv/xpredict/private_media && sudo chown xpredict:www-data /srv/xpredict/private_media && sudo chmod 750 /srv/xpredict/private_media
```

```bash
sudo grep -q '^PRIVATE_MEDIA_ROOT=' /srv/xpredict/backend/.env || printf '\nPRIVATE_MEDIA_ROOT=/srv/xpredict/private_media\n' | sudo tee -a /srv/xpredict/backend/.env
```

**2. The databases, started fresh** -- only where nothing in them is wanted. About twenty of this
release's steps stop on purpose at old data they cannot convert; an empty database has none. Take
the backup first, whatever you think is in there:

```bash
sudo bash /srv/xpredict/deploy/backup-databases.sh && sudo sh -c 'ls -lh /var/backups/xpredict/*/'
```

```bash
sudo systemctl stop xpredict-gunicorn xpredict-celery
```

See what will go, then remove it:

```bash
sudo mysql -N -e "SHOW DATABASES LIKE 'xpredict\\_%'"
```

```bash
sudo mysql -N -e "SHOW DATABASES LIKE 'xpredict\\_%'" | while read -r db; do sudo mysql -e "DROP DATABASE \`$db\`"; done
```

```bash
sudo mysql -e "CREATE DATABASE xpredict_control CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci"
```

The user and its grant stay: the grant is by name pattern. **Start the app again before the merge**,
or the deploy's last step fails (`reload` refuses a service that is not running):

```bash
sudo systemctl start xpredict-gunicorn xpredict-celery
```

> **The order matters.** On 2026-12-24 the merge came first: the deploy ran on the old data and
> stopped at `organizations/0031`, half way. Steps 1 and 2 were then done on the half-changed
> database, and the rest of `deploy.yml` by hand: `migrate` as `xpredict`, the build of the screens
> as `ubuntu` (it owns `node_modules`, so `sudo -u xpredict npm ci` is refused).

**3. Merge the pull request** and watch the "Production Deployment" run on GitHub.

**4. After it is green:** the service file (its new `ReadWritePaths`), the daily maintenance
timer (step 14b), and the `/_private/` block of `deploy/nginx-xpredict.conf` in the live site's
file -- by a small script, because certbot has edited that file and copying over it would lose the
certificate:

```bash
sudo cp /srv/xpredict/deploy/xpredict-gunicorn.service /srv/xpredict/deploy/xpredict-maintenance.service /srv/xpredict/deploy/xpredict-maintenance.timer /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl restart xpredict-gunicorn xpredict-celery && sudo systemctl enable --now xpredict-maintenance.timer
```

The nightly backup (step 14). **It had never been switched on when this was written**, so check:
`systemctl list-timers xpredict-backup.timer` must name a next run.

```bash
sudo install -m 755 /srv/xpredict/deploy/backup-databases.sh /usr/local/bin/xpredict-backup && sudo cp /srv/xpredict/deploy/xpredict-backup.service /srv/xpredict/deploy/xpredict-backup.timer /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now xpredict-backup.timer
```

```bash
sudo python3 /srv/xpredict/deploy/add-private-files-to-nginx.py && sudo nginx -t && sudo systemctl reload nginx
```

**5. A new activation code, then sign up** (step 15). Everybody who could sign in before is gone
with the old database.

---

## When something is wrong

| Symptom | Cause |
|---|---|
| Gunicorn exits at once | A required variable is missing. `journalctl -u xpredict-gunicorn` names it. |
| Every request 400 | `DJANGO_ALLOWED_HOSTS` does not include the hostname being used. |
| Infinite redirect | Nginx is not sending `X-Forwarded-Proto`. |
| Sign-in appears to work, then you are signed out | No TLS, or `FRONTEND_BASE_URL` is `http://`. The auth cookie is `Secure`, so the browser silently discards it. |
| 502 from Nginx | Gunicorn is down, or `/run/xpredict/gunicorn.sock` is not readable by `www-data`. |
| "Show link" fails for an admin | `FRONTEND_BASE_URL` is empty. `invitation_link()` raises rather than building a relative URL (C56). |
| Signup succeeds, workspace never ready | The Celery worker is not consuming. Repair with `manage.py reprovision_tenant <slug>` (C50) once the worker is fixed. |
| 500 on login or signup | The cache is unreachable. DRF keeps throttle history in Redis, so an unreachable cache is a 500, not "no rate limiting". |
| MySQL dead, services flapping | Out of memory. Check `free -h` and that swap from step 2 is active. |

Logs:

```bash
sudo journalctl -u xpredict-gunicorn -u xpredict-celery -u nginx -u mysql --since "15 min ago" --no-pager
```

---

## What this deployment does not have

Stated plainly, because each is a real gap rather than an oversight:

- **No CI.** Seven gates are run by hand on a laptop. Nothing stops an
  untested commit being deployed.
- **No off-instance backups.** See step 14.
- **No monitoring or error reporting.** Nothing notices a stuck provision or a
  500 except somebody looking (Q33, Phase 7).
- **No staging environment.** This is the first and only deployment target.
- **No zero-downtime deploy.** `reload` is graceful for in-flight requests, but
  a migration that changes a column is applied while the old code is serving.
- **Tenant migrations are not proven end to end.** `migrate_all_tenants` is
  tested, and the DMS modules now give it 19 migrations across five apps to
  apply — so the first real run on this box is the first time it has ever
  applied anything anywhere. Use `--plan` first. (A fresh instance has no
  organisations yet, so this bites an EXISTING deployment, not the first one.)
- **Uploaded files are public to anyone with the URL (Q48).** The serializers
  hand out `FileField.url` and the frontend fetches it with no credentials, and
  the public sign links need exactly that — but `upload_to` has no tenant
  segment, so every organisation's files share one tree and a forwarded link
  reads a customer's signed service report. The fix is an authorised endpoint
  plus `X-Accel-Redirect` to an `internal;` `/media/`, and it is a decision
  rather than a patch: it changes the download path in the frontend too.
- **Uploads are backed up, but only onto the same volume.** `media.tar.gz`
  joins the database dumps in step 14 — which still does not leave the
  instance.
