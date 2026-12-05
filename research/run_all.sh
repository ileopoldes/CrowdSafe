#!/usr/bin/env bash
# Reruns every probe and redraws the figures. About 1 hour 50 minutes on 4 cores.
set -euo pipefail
cd "$(dirname "$0")/probes"
PY="${CLOWDSAFE_ENV:-$HOME/.cache/clowdsafe}/venv/bin/python"
for p in p1_scale p2_door p3_floors p4_scatter p5_pyfds_evac p6_body p7_stairs p8_unfreeze \
         p9_search "p9_search --fresh" p10_occupancy p11_habit plot_results; do
    echo "== $p"
    set -- $p
    "$PY" "$1.py" ${2:-}
done
