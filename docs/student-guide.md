# Student guide

Use the HTTPS course link from your teacher and the student ID and password
you normally enter in WeBWorK. Each link is a separate class. Classes you
took previously stay available through the connector as long as your
WeBWorK account still has access.

## Set up your first class

1. Download the project from GitHub. For Docker, use Docker Compose v2 on a
   Linux host, a Raspberry Pi, or Docker Desktop with a POSIX shell.
2. In [config.yaml](../config.yaml), replace `base_url` with your teacher's
   course link. Set `timezone` to your course's time zone. If you use scheduled
   reviews or solves, adjust the `schedule` block there too.
3. Run `./install.sh` as your regular user. Enter your WeBWorK username and
   password when prompted. The installer saves them locally in
   `secrets/webwork_creds`. To change the login later, edit that file. The
   first line is the username and the second line is the password. Recreate
   the container after changing the file.

If you installed the Python runtime on macOS or Linux, you can check the
login and navigation from the project folder:

```sh
WEBWORK_CREDS_FILE=secrets/webwork_creds .venv/bin/python -m webwork_bot --live-readonly
```

The command writes `verify.log`. For a local review cycle, use `--once`
instead of `--live-readonly` with `WEBWORK_ALLOW_SUBMIT=0`. Review notifications are written to
`logs/notifications.log`.

## Choose a mode

Set the following variables in the project folder's `.env` file. Keep the
`WEBWORK_UID` and `WEBWORK_GID` lines created by the installer.

| Mode | `WEBWORK_MCP_READ_ONLY` | `WEBWORK_AUTO_SOLVE` | `WEBWORK_ALLOW_SUBMIT` |
| --- | --- | --- | --- |
| **Data only.** Read coursework and grades in Claude. | `1` | `0` | `0` |
| **Review.** Generate and preview candidate answers. | `0` | `0` | `0` |
| **Solve.** Preview and submit eligible answers where course rules allow automation. | `0` | `1` | `1` |

Data-only mode requires the MCP setup below. It runs no solver or scheduled
scans. Review mode is the default without MCP. For review or solving without
Claude, start with `docker compose up -d --build`.

In solve mode, submissions require an open problem with explicitly unlimited
attempts, a candidate for every answer field, and a successful WeBWorK
Preview. The automatic solver caps graded attempts at two per problem.
Scheduled runs and solve commands use the default course from `base_url`.

## Connect Claude

For students who want to do the homework themselves, use the **Data only**
settings above. On the Docker host, install and sign in to Tailscale, then
run these commands from the project folder:

```sh
(umask 077; test -s secrets/mcp_token || python3 -c 'import secrets; print(secrets.token_urlsafe(32))' > secrets/mcp_token)
docker compose -f docker-compose.yml -f docker-compose.mcp.yml up -d --build
tailscale funnel --bg --https=443 --set-path=/webwork-mcp http://127.0.0.1:18765/mcp
```

The token command requires Python 3 on the host. Funnel may prompt you to
enable HTTPS and Funnel for your tailnet. [Tailscale Funnel setup](https://tailscale.com/docs/reference/tailscale-cli/funnel) Use the hostname printed by
Funnel to compose your connector URL:

```text
https://<your-funnel-hostname>/webwork-mcp/<your-mcp-token>
```

Replace the final placeholder with the value in `secrets/mcp_token`. In
Claude, open **Customize → Connectors → Add custom connector**, paste the
URL, and choose **No sign in**. The full URL grants access to the connector.
Keep it private. Funnel serves the HTTPS route on port 443 and Docker binds
the local proxy target to the host's loopback interface. [Claude connector setup](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)

| Tool | What it returns |
| --- | --- |
| `list_courses` | Configured class names and links |
| `list_assignments` | Assignment links, deadlines, and availability |
| `list_problems` | Problem links, recorded scores, and attempt counts |
| `get_problem` | Problem text, math, answer fields, prior entries, and available graphs |
| `get_grades` | The official WeBWorK grade table, including scores and points possible |

Try asking **“What’s unfinished in calculus?”** or **“Use my WeBWorK scores
and syllabus weights to estimate my grade.”** WeBWorK provides the recorded
scores. Claude can use your syllabus or another connector for course weights
and projected grades.

With solve mode enabled, `start_homework` queues a run. The local solver
tries eligible problems first. Claude can retrieve a missed problem using
`homework_status` and pass its answer back through `answer_homework`. The
bot previews it before submitting. Keep the conversation active for these
handoffs. The bot waits up to ten minutes for each answer, and restarts clear
the in-progress run state. Coursework reads can be busy while a run is active.

## Add, switch, or remove classes

Create `data/courses.json` in the project folder on the Docker host. Use
your own short names and the links your teachers provided:

```json
{
  "calculus-current": "https://school.example/webwork2/current-section/",
  "calculus-previous": "https://school.example/webwork2/previous-section/"
}
```

Ask Claude to list your courses or name the class in your request. The
course tools use the names from this file. Omitting a name selects the
default course. Add, edit, or remove entries whenever you need to. The
connector reads the file on each request. All classes use the same student
credentials and keep separate session and login backoff state. Only add
course links you trust with those credentials.

To change the default course, edit `base_url` in `config.yaml` and rebuild
the container. If you want to keep the previous default accessible, add
its link to `data/courses.json` first.

## Operate and update

- View recent logs with `docker compose logs --tail=50 bot`. Stop the bot
  with `docker compose stop`.
- Rebuild after updating the code or `config.yaml`. Repeat the same Compose
  command you used to start the service, including both `-f` flags for MCP.
  Keep `data/` and `secrets/` when upgrading.
- For Telegram, put the bot token in `secrets/telegram_token` and the
  numeric chat ID in `secrets/telegram_chat_id`, then recreate the bot. Use
  a private chat because notifications can include coursework. Commands
  include `/status`, `/scan`, `/stop`, and `/resume`.
- Keep `.env`, `secrets/`, `data/`, `logs/`, and `verify.log` private. These
  may contain credentials, session cookies, or coursework. Never share the
  full connector URL.
