# WeBWorK Auto-Solver

The local SymPy solver recognizes algebra, trigonometry, limits, continuity,
derivatives, integrals, sequences and series, separable differential equations,
related rates, and optimization. It runs without a model API key. It can extract
slopes and equations from supported straight-line graphs. Other graph problems
and unrecognized prompts are left for manual review.

The default cycle reports candidates for review. To enable automatic submissions,
set both `WEBWORK_AUTO_SOLVE=1` and `WEBWORK_ALLOW_SUBMIT=1`. The bot only
submits complete candidates on open questions with explicitly unlimited attempts
after WeBWorK Preview. It makes at most two distinct graded attempts per question
and sends the full prompt and link when it needs help. Telegram commands include
`/status`, `/scan`, `/stop`, and `/resume`.

## Local setup

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m playwright install chromium
.venv/bin/pip install -r requirements-dev.txt && .venv/bin/python -m pytest -q
.venv/bin/python -m webwork_bot --simulate --once
```

With credentials in `secrets/webwork_creds`, run a live candidate review cycle.

```sh
WEBWORK_CREDS_FILE=secrets/webwork_creds .venv/bin/python -m webwork_bot --once
```

Use `--live-readonly` for a navigation check that writes `verify.log`.
Local notifications are written to `logs/notifications.log`. Set
`secrets/telegram_token` and `secrets/telegram_chat_id` to also deliver them to Telegram.
Simulations use their own state and local logs.

## Run on CasaOS

Use `./install.sh` to create the credential and optional Telegram files on a new
installation, then `docker compose up -d --build` for the scheduled review cycle.
Use `touch data/STOP` or `docker compose stop` to stop the cycle.

## Schedule, pacing and commands
- Daily check at a stable random minute in 05:00–06:00 (`schedule` in `config.yaml`; `poll_hours: 0` means no other polling).
- Each graded submission waits a fixed random time (`pacing.min_seconds`–`max_seconds`) first.
- Telegram: `/scan` run now (paced), `/fast` run now with no delays (same checks and attempt caps), `/status`, `/stop`, `/resume`.
- Alerts: one message when an assignment reaches 100%, one per question that needs help. A new `SOLVER_REVISION` re-opens earlier help alerts after a deploy.
