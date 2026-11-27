#!/usr/bin/env bash
# Deploy The Quitter on a Sprite. Run INSIDE the Sprite, with the repo's app/
# directory already in place at $QUITTER_HOME/app:
#   sprite exec -s quitter -- bash /home/sprite/quitter/app/../deploy.sh
# (or copy app/ + this script into /home/sprite/quitter and run it there)
set -euo pipefail
BASE="${QUITTER_HOME:-/home/sprite/quitter}"
THRESHOLD="${QUITTER_THRESHOLD:-3}"   # demo threshold 3; code default is 5
ENV=/.sprite/bin/sprite-env
PY=/.sprite/bin/python3
mkdir -p "$BASE/legacy" "$BASE/outputs" "$BASE/app"
cp -n "$(dirname "$0")/app/quitter.py" "$BASE/app/" 2>/dev/null || true
cp -n "$(dirname "$0")/app/farewell.py" "$BASE/app/" 2>/dev/null || true
"$ENV" services create quitter \
  --cmd "$PY" \
  --args "$BASE/app/quitter.py" \
  --dir "$BASE" \
  --http-port 8080 \
  --env "QUITTER_HOME=$BASE,QUITTER_THRESHOLD=$THRESHOLD"
echo "The Quitter is on duty. It is already writing its notice."
