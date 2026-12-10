# SNPro BOT (separate project)

A standalone Telegram bot for SNPro tools. This project is **separate** from `SNPro_System` and does **not** depend on it at runtime.

## What this skeleton includes (Phase 2)

- Telegram bot (aiogram 3) with:
  - `/start` and `/help`
  - `/tools` (menu placeholder; tools connected in next phases)
  - `/status`, `/history`, `/cancel` (job records in SQLite)
  - `/language` (English / Khmer)
- Webhook server: `POST /telegram/webhook` (secret-header verified) and `GET /healthz`
- Local development mode: polling
- SQLite storage for users/jobs and duplicate update tracking
- Basic tests (webhook auth, healthz, dedupe, access control)

## Safety / design rules

- Secrets are read from environment variables only (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET`). They are never logged.
- Webhook requests must include the correct `X-Telegram-Bot-Api-Secret-Token` header.
- Private chats only.
- Optional allowlist via `ALLOWED_USER_IDS` (comma-separated Telegram user IDs). Empty = allow any private chat user.
- Each user sees only their own jobs.
- File processing must run outside the webhook request (background job worker) and files are streamed to disk (enforced as tools are added).
- Telegram limits (enforced when tools are added): download 20 MB, upload 50 MB.

## Local development (polling)

1. Create a virtualenv and install deps:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Copy env file and set values:
   ```powershell
   Copy-Item .env.example .env
   # edit .env: set TELEGRAM_BOT_TOKEN, keep BOT_MODE=polling
   ```
3. Run:
   ```powershell
   python -m app.main
   ```
4. Open Telegram and send `/start` to your bot.

## Webhook mode (production / Render)

Set environment variables:
- `BOT_MODE=webhook`
- `TELEGRAM_BOT_TOKEN=...`
- `TELEGRAM_WEBHOOK_SECRET=...` (long random secret)
- `PUBLIC_BASE_URL=https://<your-service>.onrender.com`
- `ALLOWED_USER_IDS=...` (recommended)

The app registers the webhook on startup and serves:
- `POST /telegram/webhook`
- `GET /healthz`

## Render deployment (single web service)

This repo includes `Dockerfile` and `render.yaml` for a single Render **web service**.

### What is lost on restart (important)

- **Render free web services do not have persistent disk.** On restart/redeploy/sleep wake, local files may be lost.
- Lost on restart: SQLite DB (`data/`), temp job files (`tmp/`), in-progress jobs, bot job history/users/language settings stored in SQLite.
- Also: free services sleep after ~15 minutes without inbound traffic, so Telegram webhooks may fail while the service is asleep.

### How to keep data

- Use a Render plan with a **persistent disk** and mount it (e.g. `/var/data`).
- Set `DATA_DIR=/var/data/data` and `TMP_DIR=/var/data/tmp` so SQLite and temp files live on the disk.
- For stronger durability later, move jobs/users to managed Postgres (future phase).

### Keep-awake (external monitor)

Set an external monitor to call the health endpoint every 10 minutes (the app does **not** ping itself):

**UptimeRobot**
1. Create an account at https://uptimerobot.com.
2. Add New Monitor.
3. Monitor Type: `HTTP(s)`.
4. URL: `https://<your-service>.onrender.com/healthz`
5. Monitoring Interval: `10 minutes` (or 5 minutes).
6. Save.

**cron-job.org**
1. Create an account at https://cron-job.org.
2. Create Cronjob.
3. URL: `https://<your-service>.onrender.com/healthz`
4. Schedule: every 10 minutes.
5. Save.

## Tests

```powershell
.\.venv\Scripts\python -m pytest -q
```

## Project structure

See `app/` for bot, web, db, jobs, tools, and i18n modules.
