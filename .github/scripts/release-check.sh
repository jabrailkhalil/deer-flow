#!/usr/bin/env bash
set -euo pipefail

test "$PWD" = "$DEERFLOW_HOST_DIR/backend"
test "$(git -C "$DEERFLOW_HOST_DIR" rev-parse HEAD)" = "$DEERFLOW_HOST_SHA"
test -f "$DEERFLOW_WHEEL"
probe="$DEERFLOW_EXTENSION_SOURCE/tests/host"
frontend="$DEERFLOW_HOST_DIR/frontend"
logs=$(mktemp -d)

# Only the loopback Gateway and the local Next server use these throwaway keys.
export DEER_FLOW_AUTH_DISABLED=1 SKIP_ENV_VALIDATION=1 NEXT_TELEMETRY_DISABLED=1
export DEER_FLOW_TRUSTED_ORIGINS=http://localhost:3000
export DEER_FLOW_INTERNAL_GATEWAY_BASE_URL=http://127.0.0.1:8001
AUTH_JWT_SECRET=$(openssl rand -hex 32)
BETTER_AUTH_SECRET=$(openssl rand -hex 32)
export AUTH_JWT_SECRET BETTER_AUTH_SECRET

setsid "$DEERFLOW_PYTHON" "$probe/gateway.py" > "$logs/gateway" 2>&1 &
gateway=$!
cd "$frontend"
setsid pnpm exec next dev --hostname 127.0.0.1 --port 3000 > "$logs/frontend" 2>&1 &
viewer=$!
cleanup() {
  kill -- "-$viewer" "-$gateway" 2>/dev/null || true
  wait "$viewer" "$gateway" 2>/dev/null || true
}
trap cleanup EXIT

for _ in {1..100}; do
  if curl --max-time 5 -fs http://127.0.0.1:8001/health >/dev/null &&
     curl --max-time 30 -s http://127.0.0.1:3000/api/plugins >/dev/null; then
    # Resolve Playwright from the pinned host frontend, not a global installation.
    node --input-type=module < "$DEERFLOW_EXTENSION_SOURCE/.github/scripts/view.mjs"
    exit 0
  fi
  kill -0 "$gateway" "$viewer" 2>/dev/null || break
  sleep 2
done
echo "The local Gateway or Next viewer did not start." >&2
exit 1
