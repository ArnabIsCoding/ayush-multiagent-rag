#!/usr/bin/env sh
set -eu
trap 'docker compose down --volumes --remove-orphans' EXIT
docker compose --profile test up --build --abort-on-container-exit --exit-code-from tester tester
