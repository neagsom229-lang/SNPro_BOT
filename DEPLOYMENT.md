# Deployment Guide (Render)

## 1) What this service is

- One Render **web service** (Docker) running the Telegram bot webhook server.
- Endpoints:
  - `POST /telegram/webhook` (Telegram updates, secret-header verified)
  - `GET /healthz` (health check)

## 2) Render setup

1. Push this `SNPro_BOT` project to a Git repo.
2. In Render, create a **New + > Blueprint** (uses `render.yaml`) or create a **Web Service** manually.
3. If manual:
   - Environment: Docker
   - Health Check Path: `/healthz`
   - Plan: Free (or paid)

### Environment variables (Render)

Set these in Render dashboard (do not commit real values):

- `BOT_MODE=webhook`
- `TELEGRAM_BOT_TOKEN=<your bot token>`
- `TELEGRAM_WEBHOOK_SECRET=<long random secret>`
- `PUBLIC_BASE_URL=https://<your-service>.onrender.com`
- `ALLOWED_USER_IDS=<your telegram numeric id>` (recommended)
- `MAX_ACTIVE_JOBS_PER_USER=2`
- `RATE_LIMIT_PER_MINUTE=10`
- `DATA_DIR=/var/data/data` (if using persistent disk)
- `TMP_DIR=/var/data/tmp` (if using persistent disk)
- `LOG_LEVEL=INFO`

The app registers the Telegram webhook on startup.

## 3) What is lost on restart (important)

### Render free web service (no persistent disk)
- Lost on restart/redeploy/sleep wake: SQLite DB (`data/`), temp job files (`tmp/`), in-progress jobs, bot user/language/job history stored in SQLite.
- Any job running during restart is lost.
- Local filesystem is ephemeral.

### Free plan sleep
- Render free web services sleep after ~15 minutes without inbound traffic.
- While asleep, Telegram webhook deliveries may fail until the service wakes.
- Fix: use an external monitor to ping `/healthz` every 10 minutes (below).

### How to keep data
- Use a Render plan with a **persistent disk** and mount it (e.g. `/var/data`).
- Set `DATA_DIR=/var/data/data` and `TMP_DIR=/var/data/tmp`.
- For stronger durability, move to managed Postgres in a future phase.

## 4) Keep-awake monitor (external) — call /healthz every 10 minutes

The app does **not** ping itself. Configure an external monitor:

### UptimeRobot
1. Go to https://uptimerobot.com and sign in/create account.
2. Click **Add New Monitor**.
3. Monitor Type: **HTTP(s)**.
4. Friendly Name: `SNPro BOT health`.
5. URL: `https://<your-service>.onrender.com/healthz`
6. Monitoring Interval: **10 minutes** (5 min also works).
7. Click **Create Monitor**.

### cron-job.org
1. Go to https://cron-job.org and sign in/create account.
2. Click **Create cronjob**.
3. Title: `SNPro BOT health`.
4. URL: `https://<your-service>.onrender.com/healthz`
5. Execution schedule: every **10 minutes**.
6. Save/enable the job.

## 5) Local development

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# set TELEGRAM_BOT_TOKEN, BOT_MODE=polling
python -m app.main
```

## 6) Security checklist

- Never commit `.env` or tokens.
- Keep `TELEGRAM_WEBHOOK_SECRET` private and set on Render.
- Set `ALLOWED_USER_IDS` to your Telegram numeric ID(s).
- Bot is private-chat only; webhook rejects bad secret.
- Temp job files are stored per job and cleaned after completion/failure.
