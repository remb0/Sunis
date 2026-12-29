#!/usr/bin/env bash
# GitHub-hosted Ubuntu x86_64. Installeer uitsluitend het geverifieerde uv-wheel.
set -euo pipefail
python -m pip install --only-binary=:all: --require-hashes -r /dev/stdin <<'REQ'
uv==0.14.0 --hash=sha256:db600d1278ae358b79cad74f956e1e147a9d234303dbf67c2749bb9f0446bb66
REQ
uv pip install --python "$(command -v python)" -r "$1"
python -m pip check
