#!/usr/bin/env bash
# usage: ./run.sh 2025-03 [extra squad flags]     exit 0 = accepted, 2 = refused (escalated to human), 3 = error
set -e
cd "$(dirname "$0")"
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt; }
exec .venv/bin/python -m squad run --month "$1" "${@:2}"
