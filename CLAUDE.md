# Contributor notes

The [student guide](docs/student-guide.md) documents the current user
workflow. [AGENT.md](AGENT.md) describes the runtime components.

- Use a feature branch and run the offline test suite before publishing
  changes. Use `--simulate` for local workflow checks.
- Keep changes to WeBWorK selectors in `webwork_bot/selectors.py` where
  practical. Use simulated data for fixtures.
- Preserve login backoff, submission checks, and data-only behavior. Request
  permission before live login checks or submissions against a real course.
- Keep secrets, session files, logs, and student coursework out of commits.
