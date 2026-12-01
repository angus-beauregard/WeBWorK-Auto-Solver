# WeBWorK Auto-Solver (Milestone 1: navigation + detection)

No Telegram, no model API yet. Read-only: there is no Submit code path.

## Dev
    python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && playwright install chromium
    pytest
    python -m webwork_bot --simulate --once --data-dir /tmp/simdata   # fake site, no network

## Live read-only check (you run it)
    ./install.sh                                   # stores creds in secrets/ (gitignored)
    WEBWORK_CREDS_FILE=secrets/webwork_creds python -m webwork_bot --live-readonly
Result goes to `verify.log` (no secrets). After 3 failed logins the bot writes `data/LOGIN_BLOCKED` and stops.

## Run on CasaOS
    ./install.sh && docker compose up -d --build
Stop: `touch data/STOP`, or `docker compose stop`, or delete `secrets/webwork_creds`.
Notifications (M1) go to `logs/notifications.log`.
