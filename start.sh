#!/usr/bin/env bash
# Starts ClowdSafe and opens it in the browser. The first start installs what it needs (about 100 MB, once).
set -euo pipefail
cd "$(dirname "$0")"
APP="${CLOWDSAFE_APP_ENV:-$HOME/.cache/clowdsafe/app}"
PORT="${CLOWDSAFE_PORT:-8760}"
URL="http://127.0.0.1:$PORT"
if ! "$APP/bin/python" -c "import jupedsim, fastapi, uvicorn, shapely" 2>/dev/null; then
    echo "First start: installing…"
    if command -v uv >/dev/null; then
        uv venv -q --clear -p 3.12 "$APP" && uv pip install -q -p "$APP" -r requirements.txt
    else
        python3 -m venv --clear "$APP" && "$APP/bin/pip" install -q -r requirements.txt
    fi
fi
show() { (command -v taiga-browser >/dev/null && taiga-browser "$URL" || xdg-open "$URL" || echo "Open $URL in your browser.") >/dev/null 2>&1 & }
if curl -fs "$URL/api/about" 2>/dev/null | grep -q '"cores"'; then
    echo "ClowdSafe is already running at $URL"
    show
    exit 0
fi
(for _ in $(seq 50); do curl -fs "$URL/api/about" >/dev/null 2>&1 && { show; break; }; sleep 0.2; done) &
exec "$APP/bin/python" -m clowdsafe.server --port "$PORT"
