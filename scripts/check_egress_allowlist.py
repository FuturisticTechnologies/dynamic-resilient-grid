"""Check the DRG outbound allow-list against the hosts the code calls (DRG-238).

Fails (exit 1) when code or config calls an https host that the allow-list does
not cover, so a new external source cannot ship without an allow-list entry.
Warns (exit 0) about 'app' entries that nothing calls, so stale entries get
reviewed rather than accumulating.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWLIST = ROOT / "infra" / "azure" / "egress-allowlist.json"
SCAN_DIRS = ["src", "configs"]
URL = re.compile(r"https?://([A-Za-z0-9.-]+)")


def covered(host: str, fqdn: str) -> bool:
    if fqdn.startswith("*."):
        return host.endswith(fqdn[1:]) and host != fqdn[2:]
    return host == fqdn


def hosts_used() -> dict[str, list[str]]:
    used: dict[str, list[str]] = {}
    for name in SCAN_DIRS:
        for path in (ROOT / name).rglob("*"):
            if not path.is_file() or path.suffix not in {".py", ".yaml", ".yml", ".json", ".toml"}:
                continue
            for line_no, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                for match in URL.finditer(line):
                    used.setdefault(match.group(1).lower(), []).append(f"{path.relative_to(ROOT)}:{line_no}")
    return used


def main() -> int:
    data = json.loads(ALLOWLIST.read_text(encoding="utf-8"))
    entries = data["allow"]
    ignored = {item["host"].lower() for item in data.get("ignored_hosts", [])}
    used = {h: where for h, where in hosts_used().items() if h not in ignored}

    failures = []
    for host, where in sorted(used.items()):
        if not any(covered(host, e["fqdn"]) for e in entries):
            failures.append(f"{host} is called at {', '.join(where)} but is not in egress-allowlist.json")

    for entry in entries:
        if entry.get("source") != "app":
            continue  # platform and build entries are not referenced from src/configs
        if not any(covered(host, entry["fqdn"]) for host in used):
            print(f"warning: allow-list entry {entry['fqdn']} is not called by src/ or configs/; review or remove it")

    for line in failures:
        print(f"error: {line}")
    if failures:
        print("Add the host to infra/azure/egress-allowlist.json in the same change (DRG-238).")
        return 1
    print(f"OK: {len(used)} external host(s) are covered by the allow-list.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
