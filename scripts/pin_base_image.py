"""Keep the Python base image pinned by digest in docker/Dockerfile.* (DRG-205).

    python scripts/pin_base_image.py            # rewrite the pins if the tag has moved
    python scripts/pin_base_image.py --check    # exit 1 when the pins are stale

The base image is looked up by tag on Docker Hub; its current manifest digest replaces
the value on the ``ARG PYTHON_BASE=`` line of every Dockerfile in ``docker/``. When the
CI rebuild runs it reads ``changed=`` and ``digest=`` from ``GITHUB_OUTPUT``.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

IMAGE = "library/python"
TAG = "3.12-slim"
DOCKERFILE_GLOB = "Dockerfile.*"
PIN_RE = re.compile(r"^(ARG PYTHON_BASE=python:3\.12-slim@)(sha256:[0-9a-f]{64})$", re.M)
ACCEPT = ", ".join(
    [
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.v2+json",
    ]
)


def current_digest() -> str:
    """Manifest digest the tag points at right now (multi-arch index digest)."""
    token_url = (
        "https://auth.docker.io/token?service=registry.docker.io"
        f"&scope=repository:{IMAGE}:pull"
    )
    with urllib.request.urlopen(token_url, timeout=30) as resp:
        token = json.load(resp)["token"]
    req = urllib.request.Request(
        f"https://registry-1.docker.io/v2/{IMAGE}/manifests/{TAG}",
        method="HEAD",
        headers={"Authorization": f"Bearer {token}", "Accept": ACCEPT},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        digest = resp.headers.get("Docker-Content-Digest", "")
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise RuntimeError(f"no digest returned for {IMAGE}:{TAG}")
    return digest


def pinned_digests(docker_dir: Path) -> dict[str, str]:
    out = {}
    for path in sorted(docker_dir.glob(DOCKERFILE_GLOB)):
        match = PIN_RE.search(path.read_text(encoding="utf-8"))
        if match is None:
            raise RuntimeError(f"{path.name}: no PYTHON_BASE digest pin found")
        out[path.name] = match.group(2)
    return out


def write_outputs(changed: bool, digest: str) -> None:
    target = os.getenv("GITHUB_OUTPUT")
    if not target:
        return
    with open(target, "a", encoding="utf-8") as fh:
        fh.write(f"changed={'true' if changed else 'false'}\n")
        fh.write(f"digest={digest}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="report only; do not rewrite")
    parser.add_argument("--docker-dir", type=Path, default=Path("docker"))
    args = parser.parse_args()

    latest = current_digest()
    pins = pinned_digests(args.docker_dir)
    stale = {name: d for name, d in pins.items() if d != latest}
    print(f"latest {TAG} digest: {latest}")
    for name, d in pins.items():
        print(f"  {name}: {'stale' if name in stale else 'current'} ({d})")

    write_outputs(bool(stale), latest)
    if not stale:
        return 0
    if args.check:
        return 1
    for path in args.docker_dir.glob(DOCKERFILE_GLOB):
        text = path.read_text(encoding="utf-8")
        path.write_text(PIN_RE.sub(lambda m: m.group(1) + latest, text, count=1), encoding="utf-8")
    print(f"rewrote {len(stale)} pin(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
