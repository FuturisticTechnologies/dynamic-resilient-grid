"""Dev container set-up (DRG-210): the definition is valid and first start is complete."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEVCONTAINER = ROOT / ".devcontainer" / "devcontainer.json"
POST_CREATE = ROOT / ".devcontainer" / "post-create.sh"


def test_devcontainer_json_parses_and_runs_the_post_create_script():
    config = json.loads(DEVCONTAINER.read_text(encoding="utf-8"))

    assert config["postCreateCommand"] == "bash .devcontainer/post-create.sh"
    assert POST_CREATE.exists()


def test_post_create_installs_checks_generates_data_and_runs_tests():
    script = POST_CREATE.read_text(encoding="utf-8")

    assert "requirements-dev.txt" in script
    assert "scripts/check_licensed_data.py --all" in script  # never licensed data
    assert re.search(r"drg\.cli ingest --offline", script)  # synthetic data, no network
    assert "pytest tests -q" in script
