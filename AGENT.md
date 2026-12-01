# AGENT.md: WeBWorK Auto-Solver (runtime agent spec)

Describes how the *bot itself* behaves. Source of truth for scope: PRD.md. Open decisions: QUESTIONS.md.

## Target
- WeBWorK course: https://gauss.vaniercollege.qc.ca/webwork2/NYBpc
- Credentials: NEVER in the repo. Read from Docker secret `/run/secrets/webwork_creds` (chmod 600). See SECRETS section in CLAUDE.md.

## Loop
1. Scheduler fires (daily time + light poll + Telegram trigger).
2. Worker logs in (Playwright, headless Chromium, ARM64). Reuse session cookies; re-login on expiry.
3. List open assignments; diff against SQLite; new ones -> Telegram "started" (question count, due date).
4. Per question: read attempts remaining, type (numeric/formula/MC/text), shown randomized values.
5. Solve by attempt budget:
   - Multi-attempt: cheap model + Python check -> Preview -> submit -> read per-part score -> retry with feedback. Two cheap failures -> escalate to strong model BEFORE spending another attempt.
   - Single/low-attempt: strong model + verification pass + Python recompute -> Preview -> submit once. Never guess.
6. Partial credit: retry only wrong parts.
7. Cache solution *methods*, never answers (values are per-student random).
8. Finish: Telegram "complete" with score and attempts used.

## Schedule & scope (see QUESTIONS.md "Decided")
Nightly 22:00 America/Montreal + poll every 2h; solve all open assignments immediately on detection. Telegram: single chat-ID allowlist.

## Hard-question policy
Up to 3 distinct angles (cheap -> strong -> strong alternative interpretation), within per-question token cap and attempts left. Then skip, continue, one "help needed" message. Never loop.

## Calibration (`--calibrate`)
Read-only pass over past assignments: collect answer-format hints, Preview renderings, revealed correct answers if shown. Store in `format_notes` and feed into solver prompts. Never submit on closed assignments.

## Stop conditions (halt assignment + notify)
Attempts exhausted; API monthly cap or per-assignment token limit hit; low confidence after escalation; repeated login failure; selector/layout breakage.

## Safety rules
- `/stop` (Telegram), container stop, or deleting the secret file halts everything.
- Login backoff; stop after N failures (no account lockout).
- Redact passwords, cookies, API keys in all logs.
- Non-root, no exposed ports, no guesses on low-attempt questions.

## Modules (planned)
- `selectors.py`: ALL WeBWorK DOM selectors/parsers (single fix point)
- `auth.py`, `assignments.py`, `solver.py`, `budget.py`, `notify.py`, `scheduler.py`, `db.py`
- `--simulate` mode: fake WeBWorK pages + mocked model/Telegram, no network.

## Models / budget
Defined in QUESTIONS.md answers -> config.yaml (model ids, monthly cap, per-assignment token cap).

## Current build status (2026-12-01)
Built and tested (20 tests, `--simulate`, plus live read-only against the real site):
login/session reuse/backoff, set + problem parsing (MathQuill + MathJax aware), Preview (free), `--calibrate`
(read-only, closed sets only -> data/ANSWER_FORMATS.md + format_notes), Telegram notifier + allowlist + /stop /resume /status
(activates only when secrets/telegram_token + telegram_chat_id exist), Anthropic solver (stdlib HTTP; only when secrets/anthropic_key exists),
assignment loop (3 angles, spend caps, low-attempt confidence guard, preview before submit).
Submission lives ONLY in `submit.py` and is OFF unless env `WEBWORK_ALLOW_SUBMIT=1`; default is dry-run ("would submit ...").
Real-site facts: attempts are often unlimited; inputs are MathQuill (set hidden input value directly); closed sets show accepted answers.
Never verified live (needs your go-ahead): the submit result page layout (score is re-read from the problem page, which is verified).
