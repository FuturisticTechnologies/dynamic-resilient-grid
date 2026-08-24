"""Write the data status file from a release workflow (DRG-211).

The deploy workflow records maintenance before it changes the apps and ok after, so the
dashboard banner and /health say what is happening. The file is then uploaded to the
artifact share by the workflow.

    python scripts/write_status.py --state maintenance --message "Deploying release"
    python scripts/write_status.py --state ok --path status.json
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from drg.status import STATES, write_status


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--state", required=True, choices=STATES)
    parser.add_argument("--message", default="")
    parser.add_argument("--path", type=Path, default=Path("status.json"))
    args = parser.parse_args()

    status = write_status(args.path, args.state, args.message)
    print(f"{args.path}: {status.state} at {status.updated_at}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
