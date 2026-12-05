# PRD: WeBWorK Auto-Solver

> Historical planning notes. See the [student guide](docs/student-guide.md) for current behavior.

## 1. Overview
A containerized bot on a Raspberry Pi 4 (CasaOS) that logs into WeBWorK daily, detects new open assignments, solves each question with an AI model, checks the result in the browser, retries when needed, and notifies you via Telegram when work is done or it needs help.

## 2. Goals
- Complete every open WeBWorK assignment to 100% without manual input.
- Minimize wasted attempts, especially on one-attempt questions.
- Run unattended indefinitely until you revoke access.
- Send you a clear status message for each assignment.

## 3. Non-goals
- Generating practice questions or exporting them for NotebookLM (you handle this).
- Writing explanations or study notes.
- Working with any system other than WeBWorK and the Omnivox login.

## 4. Key constraints
- **Pay-as-you-go API key required.** Subscriptions can't power the bot. Budget a monthly spending cap at the API provider.
- **The Pi container can't use your Claude connectors.** cegep-mcp and cegep-pi only exist in this chat session. The bot needs its own Python code to check for new assignments, either by scraping or by calling the same underlying endpoints the MCP server uses.

## 5. Solving strategy by attempt budget
WeBWorK reports attempts per question, so the bot reads the budget before solving.

**Pre-check (free, no attempts used):**
- Read the attempts remaining and the question's type (numeric, formula, multiple choice, text).
- Use WeBWorK's **Preview** button to check how the answer renders and confirm the format before submitting. Preview doesn't count as an attempt.

**Multi-attempt questions:**
1. Solve with a lightweight model (e.g., Haiku-class), with Python for numeric and symbolic checks.
2. Submit, read the correct/incorrect result and the per-part score.
3. If incorrect, send the model the question, the previous answer, and the feedback, then retry with a different interpretation.

**Single or low-attempt questions:**
1. Solve with a stronger model (Sonnet-class) and a verification pass. For numeric answers, recompute with Python.
2. Preview to confirm formatting.
3. Submit once. Don't guess.
4. If the question remains unsolved or the attempts run out, stop and notify you.

**Escalation:** If the lightweight model fails twice on a question, escalate to the stronger model before using another attempt.

**Parameterized questions:** WeBWorK randomizes values per student. The bot must solve from the values shown on each attempt and cache solution methods, not answers.

**Partial credit:** Track per-question percentage. Retry only the parts that are wrong when possible.

**Stop conditions:** Halt the assignment and notify you if the attempts run out, the API budget cap is reached, or confidence stays low after escalation.

## 6. Architecture
Docker Compose on CasaOS with three services:
- **Scheduler:** Runs a daily check at a set time. Also runs a light poll so a Telegram or Omnivox notification can trigger an immediate check.
- **Solver worker:** Headless Chromium (Playwright, which supports ARM64) for logging in and reading or submitting answers. Calls the model API and runs Python for checks.
- **State store:** SQLite on a persistent volume. Tracks assignments, questions, attempts, scores, and API spend.

**Notifications:** Telegram, reusing your existing Omnivox bot if practical.

## 7. Security
- Credentials are stored in a Docker secret file, `chmod 600`, owned by the bot user. They never appear in the image, logs, or version control.
- The container runs as a non-root user with no exposed ports.
- Session cookies are stored only on the encrypted volume. The bot re-logs in when a session expires.
- Login throttling: after a failed login, back off. Stop after a few failures so the account doesn't get locked, then notify you.
- Log redaction: passwords, cookies, and API keys are never logged.
- The API key is scoped to the bot and has a spending cap.

## 8. Long-term operation ("works forever until revoked")
- **Revocation:** You can stop it by sending a Telegram `/stop` command, stopping the container, or deleting the secret file. Any of these halts all activity.
- **Health checks:** A daily heartbeat message to Telegram. Silence means something is wrong.
- **Breakage alerts:** If WeBWorK's layout changes or login fails repeatedly, the bot pauses and notifies you instead of retrying endlessly.
- **Updates:** Selectors and parsers live in one module so fixes are isolated.

## 9. Notifications
- Assignment started (with question count and due date).
- Assignment complete, with score and attempts used.
- Help needed (unsolved questions, attempts exhausted, budget reached, login failure).
- Daily heartbeat.

## 10. Risks
- **Acceptable use:** Your teacher's permission for AI doesn't necessarily cover automated access. Check the college's IT policy before deploying. An account lock or disciplinary issue would outweigh the time saved.
- **Model errors:** Some questions will still be wrong. The bot should flag them, not submit guesses.
- **Cost overruns:** Enforce the API cap and a per-assignment token limit.
- **Platform changes:** Omnivox or WeBWorK updates may break scraping.

## 11. Milestones
1. Login and assignment detection, with the Pi container running and heartbeat messages.
2. Single-question solver with Preview-based checks and Python verification.
3. Full assignment loop with attempt budgeting and stop conditions.
4. Telegram notifications and the `/stop` command.
5. Hardening: secrets, throttling, and budget limits.

## Open items before building
- Confirm the college's acceptable-use policy allows this.
- Set the API monthly spending cap.
- Decide whether to reuse your existing Omnivox Telegram bot or create a new one.
- Tell me your preferred daily check time and whether it should pause overnight.w