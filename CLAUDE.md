# CLAUDE.md: WeBWorK Auto-Solver (build instructions)

Global rules in ~/.claude/CLAUDE.md apply. Project specifics:

## Read order
PRD.md -> AGENT.md -> QUESTIONS.md. Build ONE milestone at a time (PRD section 11).

## Workflow
- Branch `claude/<task>`; never commit to main; commit after each passing build/test.
- After each milestone: run pytest, verify against acceptance criteria, report briefly.
- Ambiguity -> append to QUESTIONS.md, continue unblocked work, stop at next checkpoint.
- Long output to files, short chat answers.

## Stack
Python 3.12, venv, pytest, Playwright (Chromium, ARM64), SQLite, python-telegram-bot, Anthropic SDK, Docker Compose (CasaOS, Raspberry Pi 4).
Every entry point supports `--simulate` (fixture HTML + mocked model/Telegram). Hardware/live checks: write a script logging to `verify.log` and ask the user to run it.

## SECRETS (hard rules)
- Never write credentials, cookies, or API keys into any file in the repo, logs, tests, or commits.
- Use `secrets/` (gitignored) + Docker secrets; ship `secrets.example/` with placeholders only.
- The user's WeBWorK login was shared in chat; the user must place it in `secrets/webwork_creds` themselves (or approve you writing it there, gitignored).
- Live login against the real site: only on explicit user go-ahead, minimal attempts, with backoff.

## Config defaults
Models claude-haiku-5-5 / claude-sonnet-5-5; caps $5/month, ~$1/assignment, ~$0.15/question in config.yaml. Timezone America/Montreal. Deliver docker-compose.yml, install.sh, README.md, .gitignore (secrets/, *.db, logs).

## Milestone 0 (before M1)
Scaffold repo (git init, branch claude/m1), venv, pytest, config, `--simulate` fixtures.
Add `--calibrate` command in M2.

## Milestones (REVISED; overrides PRD s11 order)
No Telegram and no API key exist yet. Notifier = interface with Console/File backend (`logs/notifications.log`); Solver = interface with a Fake/NoOp backend. `/stop` for now = stop file `data/STOP` plus container stop.
1. Login, navigation tools, assignment detection: login, list assignments, open one, parse questions (type, attempts remaining/used, current score, randomized values, answer-field names), Preview (never Submit) tool, session reuse, login backoff, SQLite state, scheduler, container, heartbeat to log, `--simulate` fixtures, `--live-readonly` check script. Single selectors module.
2. Telegram: notifier backend, chat-ID allowlist, `/stop`, heartbeat message.
3. Solver: model API (key supplied later), Preview + Python verification, `--calibrate`.
4. Full assignment loop, attempt budgeting, stop conditions, spend caps.
5. Hardening.
Milestone 1 work must NOT require Telegram token or API key.

## Do not
Submit guesses on low-attempt questions; retry endlessly; log secrets; expose ports; run as root.
