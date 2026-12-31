#!/usr/bin/env bash
# Starts the freshly built gateway image the way the server does and checks it before it is
# published. Adapted from facilities-agent's smoke test for its gateway.
#   smoke-gateway.sh <image-ref>
set -euo pipefail

image="$1"
container="smoke-marketing-gateway"
gw_key="ci-gateway-key-0123456789abcdef0123456789"
mcp="http://127.0.0.1:8090/mcp"

cleanup() {
  echo "--- container logs ---"
  docker logs "$container" 2>&1 | tail -40 || true
  docker rm -f "$container" >/dev/null 2>&1 || true
}
trap cleanup EXIT
fail() {
  echo "FAIL: $*"
  exit 1
}

uid="$(docker run --rm --entrypoint id "$image" -u)"
[ "$uid" != "0" ] || fail "the image runs as root"

# It must refuse to start half-configured: no sign-in mode, no service.
if docker run --rm "$image" >/dev/null 2>&1; then
  fail "the gateway started without any settings"
fi

docker run -d --name "$container" -p 8090:8090 \
  -e GATEWAY_AUTH=key \
  -e GATEWAY_API_KEY="$gw_key" \
  -e ORCHESTRATOR_API_KEY=ci-orchestrator-key-0123456789abcdef01 \
  "$image" >/dev/null

for _ in $(seq 1 30); do
  curl -fs -o /dev/null http://127.0.0.1:8090/health && break
  sleep 1
done
curl -fs -o /dev/null http://127.0.0.1:8090/health || fail "/health never answered"

rpc='{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}'
accept='Accept: application/json, text/event-stream'

# Closed to everyone without the key: the MCP endpoint and anything else.
for path in /mcp /anything; do
  code="$(curl -s -o /dev/null -w '%{http_code}' -X POST "http://127.0.0.1:8090$path" \
    -H 'Content-Type: application/json' -H "$accept" -d "$rpc")"
  [ "$code" = 401 ] || fail "$path answered $code without the key, not 401"
done

# With the key it speaks MCP and offers exactly the seven read-only tools.
tools="$(curl -s -X POST "$mcp" -H "X-Gateway-Key: $gw_key" \
  -H 'Content-Type: application/json' -H "$accept" -d "$rpc")"
[ "$(echo "$tools" | grep -o '"name":"[a-z_]*"' | wc -l)" = 7 ] || fail "the gateway does not offer seven tools: $tools"
for tool in social_summary top_posts google_reviews competitors website_search customer_questions saved_summary; do
  echo "$tools" | grep -q "\"name\":\"$tool\"" || fail "the tool list has no $tool: $tools"
done

# It carries no secrets other than its own two keys.
if docker exec "$container" env | grep -qE '^(DATABASE_URL|SALES_DATABASE_URL|ZOHO_|OPENROUTER_|CLAUDE_|GOOGLE_|META_)'; then
  fail "the gateway container has database, Zoho, Google or model settings"
fi

echo "OK"
