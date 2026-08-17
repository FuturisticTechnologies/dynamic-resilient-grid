#!/usr/bin/env bash
# First-start set-up for the DRG dev container (DRG-210). Runs once when the container
# is created. Installs the same tools as CI, builds synthetic data and runs the tests.
set -euo pipefail

cd "$(dirname "$0")/.."

python -m pip install --upgrade pip
pip install -r requirements.txt -r requirements-dev.txt
pip install --no-deps -e .

# never work with licensed smart-meter data in a dev container: the same check
# runs in CI and fails the build (DRG-168)
python scripts/check_licensed_data.py --all

# synthetic data, no network: the calibrated fallback runs when no LCL extract is present
python -m drg.cli ingest --offline

# the first test run proves the environment works; a new user sees it pass
# before writing any code
MPLBACKEND=Agg python -m pytest tests -q
echo "DRG dev container ready: run 'pytest tests -q' to repeat the test run."
