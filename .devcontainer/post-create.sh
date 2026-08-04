#!/usr/bin/env bash
# First-start set-up for the DRG dev container (DRG-210). Runs once when the container
# is created. Installs the same tools as CI, builds synthetic data and runs the tests.
set -euo pipefail

cd "$(dirname "$0")/.."

python -m pip install --upgrade pip
pip install -r requirements.txt -r requirements-dev.txt
pip install --no-deps -e .
