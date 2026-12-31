#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 capstone_gate.py fixtures/safe.json policy.json
rc=0
python3 capstone_gate.py fixtures/unsafe.json policy.json || rc=$?
[[ $rc == 1 ]] || { echo "Expected explicit policy denial" >&2; exit 1; }
python3 -m unittest -v test_capstone_gate.py test_delivery.py test_dr.py
python3 -m py_compile capstone_gate.py delivery.py dr.py game_day.py restore_lab.py test_*.py
python3 restore_lab.py
python3 game_day.py
echo 'PASS local checks only'
