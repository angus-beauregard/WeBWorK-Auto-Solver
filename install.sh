#!/bin/sh
set -eu
cd "$(dirname "$0")"
umask 077
mkdir -p secrets data logs
chmod 700 secrets

if [ ! -s secrets/webwork_creds ]; then
    printf 'WeBWorK username: '
    IFS= read -r username
    terminal_state=$(stty -g)
    trap 'stty "$terminal_state"' EXIT
    trap 'exit 1' HUP INT TERM
    printf 'WeBWorK password: '
    stty -echo
    IFS= read -r password
    stty "$terminal_state"
    trap - EXIT HUP INT TERM
    printf '\n'
    if [ -z "$username" ] || [ -z "$password" ]; then
        printf 'Both credentials are required.\n' >&2
        exit 1
    fi
    printf '%s\n%s\n' "$username" "$password" > secrets/webwork_creds
fi

for file in telegram_token telegram_chat_id; do
    [ -f "secrets/$file" ] || : > "secrets/$file"
done
chmod 600 secrets/webwork_creds secrets/telegram_token secrets/telegram_chat_id

if [ ! -e .env ]; then
    if [ "$(id -u)" -eq 0 ]; then
        printf 'Run setup as the non-root account that will run Compose.\n' >&2
        exit 1
    fi
    printf 'WEBWORK_UID=%s\nWEBWORK_GID=%s\n' "$(id -u)" "$(id -g)" > .env
fi
printf 'Setup complete. Start the service with docker compose up -d --build\n'
