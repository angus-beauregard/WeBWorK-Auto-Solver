#!/bin/sh
# Creates secrets/ (chmod 700) and webwork_creds (chmod 600). Prompts for WeBWorK credentials only.
set -eu
umask 077
mkdir -p secrets data logs
printf 'WeBWorK username: '; read -r U
printf 'WeBWorK password: '; stty -echo; read -r P; stty echo; echo
printf '%s\n%s\n' "$U" "$P" > secrets/webwork_creds
chmod 600 secrets/webwork_creds; chmod 700 secrets
# container user "bot" must read the secret; adjust if needed:
echo "Done. Next: ./.venv/bin/python -m webwork_bot --live-readonly  (or: docker compose up -d --build)"
