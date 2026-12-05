# QUESTIONS.md

> Historical planning notes. See the [student guide](docs/student-guide.md) for current behavior.

## Decided
- Login: direct gauss login (no Omnivox SSO). Course URL in AGENT.md.
- Live testing: 1-2 read-only logins in M1; nothing submitted.
- Telegram: NEW bot; single chat-ID allowlist (all others ignored).
- Volume: ~2-4 assignments/month. Scope: ALL currently open assignments.
- Budget: $5/month API cap. User has a Claude subscription, but the bot needs a SEPARATE pay-as-you-go API key (user will create it, $5 limit at provider). Models: haiku-5-5 (cheap), sonnet-5-5 (strong).
- Policy: user confirmed acceptable-use is fine.
- Schedule: nightly 22:00 America/Montreal check + poll every 2h; solve IMMEDIATELY on detection. No overnight pause required, but no solving 23:00-07:00 unless a deadline is < 6h away.
- Deploy: docker-compose.yml + install.sh (creates gitignored secrets/ chmod 600, prompts for tokens) + README. Non-root, no ports, read-only FS where possible.
- Fallback on hard question: try different angles (up to 3 distinct approaches: cheap -> strong -> strong w/ alternative interpretation), bounded by per-question token cap and attempts left. Then skip that question, continue the rest, send one "help needed" message. Never loop or burn the cap.
- Caps: monthly $5 hard stop; per-assignment ~$1; per-question ~$0.15 (configurable in config.yaml).
- "Training" idea (assumption, adopted): learn answer formats from PAST assignments READ-ONLY: scrape question text, answer-format hints, Preview rendering, and the revealed correct answers (if WeBWorK shows them after due date). Build a persistent `format_notes` table (how to enter fractions, sqrt, intervals, units, MC letters). NO submissions on closed assignments. Done as a one-off "calibration" command, `--calibrate`.

## Open
- ANSWERED: closed sets show your accepted answers in the inputs (used by --calibrate). 10 formats learned.
- Telegram chat ID: user supplies at install (can message bot, install.sh captures it).

## Update
- Telegram deferred to M2; API key supplied later (M3). Build navigation/detection first.

## Remaining for you (no code needed)
- Put telegram_token + telegram_chat_id in secrets/ when ready (empty files = Telegram off).
- Put anthropic_key in secrets/ (empty = no solving; bot only detects).
- Set WEBWORK_ALLOW_SUBMIT=1 in docker-compose.yml to let it submit. Until then it dry-runs and only Previews.
