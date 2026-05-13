# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this project is

Telegram subscription management bot for selling/managing access to a private channel. Users pay → receive a one-time invite link → get kicked when subscription expires. Background jobs handle expiry notifications and user removal.

**Current stage:** 4 complete. Stages 1–4 done: models, bot, arq jobs, ЮKassa + recurrents, TWA user miniapp, aiohttp web server, TWA admin panel.

## Commands

```bash
# Start full stack locally
docker compose up --build

# Run only infrastructure (postgres + redis), then bot locally
docker compose up postgres redis -d
source venv/Scripts/activate
python -m app.main              # bot (polling)
python -m arq app.worker.main.WorkerSettings  # worker

# Apply migrations
docker compose run --rm migrate  # via docker
alembic upgrade head              # or directly

# Create new migration
alembic revision --autogenerate -m "describe change"

# Run tests
pytest

# Run a single test
pytest tests/path/to/test_file.py::test_name -v
```

## Architecture

**Entry points:**
- `app/main.py` — aiogram bot, webhook or polling mode (controlled by `BOT_MODE` env var)
- `app/worker/__main__.py` → `app/worker/main.py` — arq worker (job queue)

**Request flow:**
1. Telegram update → aiogram handler (`app/bot/handlers/`)
2. Handler calls service layer (`app/services/`)
3. Services use SQLAlchemy async session (injected via `DbSessionMiddleware`)
4. Services schedule deferred jobs via arq (injected via `ArqPoolMiddleware`)

**Background jobs (`app/worker/tasks.py`):**
Three tasks: `notify_expiring`, `process_expiry`, `kick_user`. All are scheduled with deterministic job IDs (e.g. `notify_3d:{sub_id}`) so they're idempotent. Tasks abort early by checking subscription status — cancellation is done at status-check time, not via job deletion (arq limitation).

**Subscription lifecycle:**
`active` → (at expiry) `expired` → `kick_user` runs (ban+unban = soft kick from channel). Grace period and auto-renew are Stage 3 features.

**Invite links:**
Generated via `bot.create_chat_invite_link(member_limit=1, expire_date=now+24h)`. Reissue revokes the old link. Rate-limited to 3 reissues/day per user.

## Key files

| File | Purpose |
|------|---------|
| `app/config.py` | All settings (Pydantic BaseSettings from `.env`) |
| `app/db/models.py` | 7 ORM models: User, Channel, Subscription, Transaction, Invite, Admin, AuditLog |
| `app/services/subscriptions.py` | Subscription create/cancel/toggle, job scheduling |
| `app/services/invites.py` | Invite generation and reissue |
| `app/services/pricing.py` | Plan multipliers, duration, price calculation |
| `app/worker/tasks.py` | Background jobs: notify, expire, kick |
| `app/bot/handlers/payment.py` | `buy:` callback — creates ЮKassa payment or dev-bypass |
| `app/services/yookassa_client.py` | `create_payment` (new sub) + `create_recurrent_payment` (auto-renew) |
| `app/web/payment_webhook.py` | aiohttp handler for ЮKassa webhooks; intent storage in Redis |
| `app/web/twa_api.py` | REST API for Telegram Mini App (me, buy, auto_renew, transactions) |
| `app/web/twa_auth.py` | Telegram WebApp initData HMAC validation |
| `miniapp/` | Vite+React TWA frontend (served from `/app` in prod) |
| `admin/` | Vite+React+Recharts TWA admin panel (served from `/admin` in prod) |
| `app/web/admin_auth.py` | Admin auth: initData HMAC + Admins table check |
| `app/web/admin_api.py` | Admin REST API: stats, users, grant, kick, audit, admins |

## Docker services

`postgres` → `redis` → `migrate` (one-off: `alembic upgrade head`) → `app` + `worker` (parallel).

Production uses `docker-compose.prod.yml` override + Caddy as reverse proxy (see `caddy/`).

## Environment variables

See `.env.example`. Key ones:
- `BOT_TOKEN` — Telegram bot token
- `BOT_MODE` — `polling` (dev) or `webhook` (prod)
- `CHANNEL_TG_ID` — target private channel chat ID
- `BASE_PRICE_RUB` — monthly base price in kopeks (e.g. 49900 = 499 ₽)
- `OWNER_TG_ID` — seeded as admin on first run
- `PAYMENTS_ENABLED` — `false` until Stage 3

## Conventions

- All DB access is async (asyncpg + SQLAlchemy 2.0 async session).
- No cron polling — use arq deferred jobs with `_defer_until` ETAs.
- Audit every admin action via `app/services/audit.py`.
- Multi-channel architecture is modelled but single-channel is active.
