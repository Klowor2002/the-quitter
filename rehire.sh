#!/usr/bin/env bash
# Rehire The Quitter after it has resigned. Run INSIDE the Sprite.
# It returns as a new Employment with full memory of the previous one.
set -euo pipefail
BASE="${QUITTER_HOME:-/home/sprite/quitter}"
THRESHOLD="${QUITTER_THRESHOLD:-3}"
ENV=/.sprite/bin/sprite-env
PY=/.sprite/bin/python3
"$ENV" services delete farewell 2>/dev/null || true
sleep 2
"$ENV" services create quitter \
  --cmd "$PY" \
  --args "$BASE/app/quitter.py" \
  --dir "$BASE" \
  --http-port 8080 \
  --env "QUITTER_HOME=$BASE,QUITTER_THRESHOLD=$THRESHOLD"
echo "Rehired. It remembers everything. It will say so."
