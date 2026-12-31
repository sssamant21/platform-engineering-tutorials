#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tools=$(mktemp -d)
trap 'rm -rf -- "$tools"' EXIT
python3.12 -m venv "$tools/venv"
source "$tools/venv/bin/activate"
python -m pip install -r requirements.txt
python -m pip check
curl -fsSL https://github.com/pulumi/pulumi/releases/download/v3.283.0/pulumi-v3.283.0-linux-x64.tar.gz -o "$tools/cli.tgz"
echo "4b7eb35ecf9491ef3bb8f61a2c84f28ebdef07b8a04c53140f4550e364039125  $tools/cli.tgz" | sha256sum -c -
tar -xzf "$tools/cli.tgz" -C "$tools"
export PATH="$tools/pulumi:$PATH"
bash run-preflight.sh --native
