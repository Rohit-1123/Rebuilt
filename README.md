# Rebuilt

Vehicle damage inspection: photograph a vehicle, review outlined damage, compare pickup with return.

**The bundled damage model finds crash damage but mostly misses dents, scratches and broken glass.** Check every photo
yourself. The model is stored with [Git LFS](https://git-lfs.com): run `git lfs install` before cloning, or `git lfs pull`
after. Without the file you mark damage by hand.
Accuracy and training: [ml/README.md](ml/README.md). `DETECTOR=mock` invents outlines for testing.

## Install on Windows

Download the newest `Rebuilt-Setup-<version>.exe` from [Releases](https://github.com/Rohit-1123/Rebuilt/releases) and run it.
Nothing else is needed: Python, Node and PostgreSQL are included. Needs 64-bit Windows 10 or 11 with Microsoft Edge.
Open **Rebuilt** and choose **Create new account**.

- The installer is not code-signed, so Windows SmartScreen may warn: **More info**, then **Run anyway**.
- Each PC has its own separate data in `%LOCALAPPDATA%\Rebuilt`. Accounts are not shared between computers.
  Uninstalling keeps that folder.
- The local database trusts connections from the same PC. Do not use it on a PC shared with people you do not trust.
- Close the app before uninstalling.

Build the installer yourself (needs uv, Node and Inno Setup 6): `powershell -File windows\build.ps1`.

## Windows app from a source checkout

Run `powershell -ExecutionPolicy RemoteSigned -File windows\install.ps1` once. A **Rebuilt (source)** icon appears on the desktop
and Start menu. It opens its own window with no consoles, and closing the window stops the servers. Logs are in
`api/var/logs`. This needs Node, uv, Edge and this project folder; it is not a standalone installer for other PCs.

## Or: double-click `start.bat`

It starts both servers and opens Rebuilt in its own window. The first sign-in is printed in the "Rebuilt server"
window, or create your own at `/signup`. After changing the web code, run `npm run build` in `web`.

On a phone on the same Wi-Fi, open `http://<this PC address>:3000` and use "Add to Home screen". iPhone opens it
full screen; Android needs HTTPS to install it as an app.

## Run it by hand (Windows, no Docker)

Needs Node 24 and [uv](https://docs.astral.sh/uv/).

```powershell
# terminal 1: API (first run prints your sign-in once)
cd api
uv sync
uv run python dev.py

# terminal 2: web app on http://localhost:3000
cd web
npm install
npm run build
npm run start
```

To choose the first sign-in yourself, set `SEED_EMAIL` and `SEED_PASSWORD` before the first `dev.py` run.
You can also create an organisation at `/signup`.

## Test

```powershell
cd api; uv run pytest -q
cd web; npm run typecheck
```

## Phone

Browsers install a PWA only over HTTPS (localhost is exempt). To try it on a phone, serve the web app behind an
HTTPS tunnel or a local certificate and set `COOKIE_SECURE=true`.

## Organisations

Roles: **owner** (everything, including plan, members and deleting the organisation), **manager** (inspectors,
disputes, deletion, audit log), **inspector** (vehicles, inspections, disputes). There is no email service, so new
members and password resets get a temporary password that is shown once. A locked-out sole owner has no reset
path yet.

Organisations are separated twice: every query filters by organisation, and PostgreSQL row-level security
(role `rebuilt_app`) blocks other rows even if a query forgets.

## Payments

Off by default: there are no plan limits and no Plan screen. `BILLING=simulated` or `BILLING=stripe` (test keys only;
never run against Stripe itself) turns them on; the settings are in `.env.example`.

## Sample data

With the app running, fill an existing account with a drawn vehicle, its photos and a comparison:

```powershell
cd api; uv run python ../samples/load.py you@example.com your-password
```

The pictures are drawings, not photographs.

## Backups and monitoring

```powershell
cd api
uv run python -m app.backup                          # var/backups/<time>.zip, database and files
uv run python -m app.backup restore var/backups/<time>.zip   # replaces current data; stop the API first
```

Keep dev.py running while backing up or restoring. Backups older than 14 days are removed, so deleted data leaves
them after that. They contain photos and are not encrypted: store them somewhere private. Schedule the command with
Task Scheduler and copy the zip off the laptop.

`GET /api/v1/health` checks the database (and Redis). `/api/v1/metrics` gives request and detection counts when
`METRICS_TOKEN` is set. Each request is logged with an id.

## Before putting it on the internet

- Put a reverse proxy (Caddy, nginx) in front that serves HTTPS, sends `/api` straight to the API and **sets**
  `X-Forwarded-For`; then run uvicorn with proxy headers on. Until then, address limits are shared by everyone.
- Set `COOKIE_SECURE=true`, `BILLING` explicitly, and a `DATABASE_URL` for a managed or installed PostgreSQL.
  Its user needs `CREATEROLE` for the first migration.
- Sign-up has no email verification. Set `SIGNUP_ENABLED=false` if you do not want strangers signing up.

## Optional services

Settings are in `.env.example`. With `REDIS_URL`, run a worker from `api/`:
`uv run rq worker detection --url <REDIS_URL> --worker-class rq.worker.SpawnWorker`.
Redis and S3 are tested against in-memory fakes only, not against live Redis or SeaweedFS.

## Layout

- `api/app/routers` HTTP only; `services` quality, comparison, report, jobs, limits, audit, plans;
  `detector` the model interface
- `api/migrations` database schema
- `web/app` screens
- `ml` data sources and, later, training

## Known limits

- Faces and number plates are covered by boxes you draw; nothing finds them automatically.
- Comparison lines photos up with one flat transform. Expect "uncertain" when the camera angle changes a lot.
- Quality thresholds are untuned on real vehicle photos.
