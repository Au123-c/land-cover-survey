#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"

if ! docker compose version >/dev/null 2>&1; then
    echo "Docker Compose v2 is required. See README.md." >&2
    exit 1
fi

mode=${1:-}
if [ "$#" -gt 1 ] || { [ -n "$mode" ] && [ "$mode" != '--models' ] && [ "$mode" != '--b18000' ]; }; then
    printf 'Usage: bash start.sh [--models|--b18000]\n' >&2
    exit 2
fi

if [ "$(docker info --format '{{.OSType}}')" != 'linux' ]; then
    echo 'Start the Docker engine in Linux-container mode and try again.' >&2
    exit 1
fi

if [ ! -f .env ]; then
    if ! command -v openssl >/dev/null 2>&1; then
        echo 'Install OpenSSL to generate the local .env, or fill in the three secrets in a copy of .env.example.' >&2
        exit 1
    fi
    umask 077
    temporary=$(mktemp "${PWD}/.env.XXXXXX")
    trap 'rm -f -- "$temporary"' EXIT
    db_password=$(openssl rand -hex 32)
    jwt_secret=$(openssl rand -hex 32)
    internal_token=$(openssl rand -hex 32)
    sed -e "s/^DB_PASSWORD=.*/DB_PASSWORD=$db_password/" \
        -e "s/^JWT_SECRET=.*/JWT_SECRET=$jwt_secret/" \
        -e "s/^INTERNAL_TOKEN=.*/INTERNAL_TOKEN=$internal_token/" .env.example > "$temporary"
    if ln "$temporary" .env; then
        echo 'Local Docker configuration saved to .env.'
    elif [ ! -f .env ]; then
        echo 'Unable to create the local .env.' >&2
        exit 1
    fi
fi

if [ "$mode" = '--models' ]; then
    if [ ! -s models/hrnet-w32-loveda.onnx ] || [ ! -s models/unetformer-loveda.onnx ] || [ ! -s models/hd-net-whu.onnx ]; then
        docker compose -f compose.models.yml run --build --rm prepare-models
    fi
    if [ ! -s models/hrnet-w32-loveda.onnx ] || [ ! -s models/unetformer-loveda.onnx ] || [ ! -s models/hd-net-whu.onnx ]; then
        echo "Model setup did not produce the required ONNX files." >&2
        exit 1
    fi
    export MODEL_VARIANT=hrnet
fi

if [ "$mode" = '--b18000' ]; then
    model=models/b18000-ema.onnx
    if ! command -v openssl >/dev/null 2>&1; then
        echo 'Install OpenSSL to check the B18000 model SHA-256.' >&2
        exit 1
    fi
    if [ ! -f "$model" ] ||
        [ "$(openssl dgst -sha256 -r "$model" | cut -d' ' -f1)" != '09b54256b7f6d84e6231e1f566a71e8732f78cf902a26c0426662bd2a55b8e0c' ]; then
        echo 'Download the B18000 ONNX release asset from README.md to models/b18000-ema.onnx. The model is missing or its SHA-256 is wrong.' >&2
        exit 1
    fi
    export MODEL_VARIANT=hrnet
fi

docker compose config --quiet
docker compose up -d --build --wait
echo "Open http://127.0.0.1:3000/ in your browser."
