# WeBWorK Auto-Solver

A Python tool that reads WeBWorK assignments and generates candidate answers
locally with SymPy. It supports common calculus, algebra, trigonometry, and
straight-line graph problems. Unrecognized prompts are flagged for manual review.
Playwright drives Chromium, SQLite tracks progress, and Telegram is optional.

## Install from a release

Download **Source code (zip)** from the [latest GitHub release](https://github.com/angus-beauregard/WeBWorK-Auto-Solver/releases/latest),
extract it, and open a terminal in the extracted folder. While the repository
is private, downloads require a GitHub account with access.

Install Python 3.12, then run these commands from the extracted folder on macOS
or Linux. The offline demo requires no course credentials or model API key.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m playwright install --only-shell chromium
.venv/bin/python -m webwork_bot --simulate --once
```

For a server with Docker Compose v2, use the [Docker setup](#run-on-a-host-with-docker-compose).

![Offline calculus exercise showing the numeric and formula answers in the preview table](docs/images/offline-preview.png)

The bot filled a simulated calculus exercise and opened the answer preview.
The preview leaves the attempt count at zero.

On Linux, use `playwright install --with-deps --only-shell chromium` if the host
needs browser libraries. Install `requirements-dev.txt` and run
`.venv/bin/python -m pytest -q` to verify the test suite.

## Connect a course

1. Set `base_url` in `config.yaml` to the HTTPS URL for a course you are
   authorized to automate. Set the schedule and time zone there too.
2. Run `./install.sh` as your regular user. It prompts for a username and
   password, creates private local files, and records the host UID and GID for
   Docker Compose.
3. Verify login and navigation, then run a candidate review cycle.

```sh
export WEBWORK_CREDS_FILE=secrets/webwork_creds
.venv/bin/python -m webwork_bot --live-readonly
.venv/bin/python -m webwork_bot --once
```

Candidate and help notifications go to `logs/notifications.log`. The navigation
check writes `verify.log`.

## Run on a host with Docker Compose

After setting the course URL and running `./install.sh`, start the scheduled
service. Use Docker Compose v2 on a Linux host, including CasaOS, or Docker
Desktop.

```sh
docker compose up -d --build
docker compose logs --tail=50 bot
```

Rebuild after editing `config.yaml`. Keep the `data` directory on upgrades
to preserve session, login backoff, and attempt history. Use
`docker compose stop` to stop the service. A `data/STOP` file also pauses work.

For Telegram, put your bot token and numeric chat ID in the corresponding
files under `secrets/`, then recreate the container. Use a private chat because
help notifications can include course prompts and links. Commands include
`/status`, `/scan`, `/stop`, and `/resume`.

## Review and submission

Review mode is the default. Keep both `WEBWORK_AUTO_SOLVE` and
`WEBWORK_ALLOW_SUBMIT` set to `0` for review. If your course permits automated
grading attempts, setting both to `1` enables submission. In Compose, put
those settings in `.env` and recreate the container. The bot requires a
complete candidate, an open question with explicitly unlimited attempts, and
a WeBWorK Preview before submission. It caps graded attempts at two per question.

Treat `secrets/`, `data/`, `logs/`, and `verify.log` as private. They can
contain credentials, reusable session cookies, or course content. Compose
runs the service as a non-root user with a read-only root filesystem and
publishes no ports.
