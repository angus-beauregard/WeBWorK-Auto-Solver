# Runtime architecture

See the [student guide](docs/student-guide.md) for setup, modes, and usage.

- `auth.py`, `navigation.py`, and `selectors.py` handle course login, page
  navigation, and parsing. Browser sessions and login backoff live under
  the local data directory.
- `scheduler.py` coordinates scheduled and requested runs. `assignment.py`,
  `auto_solve.py`, and `submit.py` handle problem eligibility, Preview,
  submission, and the persistent graded-attempt limit.
- `mcp_server.py` handles connector requests and Claude answer handoffs.
  `mcp_data.py` reads the configured courses and coursework. In data-only
  mode the daemon registers the read tools and starts no solver loop.
- `local_math.py` and the math modules produce local candidates. The
  standard solver uses SymPy. Claude handoffs go through the connector
  conversation.
- `db.py` persists assignment and attempt state. `telegram.py` handles
  optional notifications and allowlisted bot commands.

Use simulated coursework for development and tests. Store credentials,
connector tokens, session cookies, coursework, and runtime logs in their
local ignored directories.
