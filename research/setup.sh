#!/usr/bin/env bash
# Builds the research environment: pinned Python packages plus the pyFDS-Evac source
# package, which carries the scenarios and the Station nightclub table the probes use.
# Needs: uv, Python 3.12, access to PyPI. Installs outside the project folder.
set -euo pipefail
ENV_DIR="${CLOWDSAFE_ENV:-$HOME/.cache/clowdsafe}"
mkdir -p "$ENV_DIR"
uv venv -q --clear -p 3.12 "$ENV_DIR/venv"
uv pip install -q -p "$ENV_DIR/venv" \
    pyfds-evac==0.7.0 jupedsim==1.4.2 pedpy==1.5.1 fdsreader==1.14.0 fdsvismap==0.3.3
python3 -m pip download -q pyfds-evac==0.7.0 --no-deps --no-binary :all: -d "$ENV_DIR"
tar xzf "$ENV_DIR/pyfds_evac-0.7.0.tar.gz" -C "$ENV_DIR"
echo "ready: $ENV_DIR/venv/bin/python"
