#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"

if ! docker compose version >/dev/null 2>&1; then
    echo "Docker Compose v2 is required. See README.md." >&2
    exit 1
fi

docker compose up -d --build --wait
echo "Open http://127.0.0.1:3000/ in your browser."
