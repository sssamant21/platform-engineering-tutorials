#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
tools=$(mktemp -d)
trap 'rm -rf -- "$tools"' EXIT
python3.12 -m venv "$tools/venv"
source "$tools/venv/bin/activate"
python -m pip install -r requirements.txt
python -m pip check
bash run-preflight.sh --native
