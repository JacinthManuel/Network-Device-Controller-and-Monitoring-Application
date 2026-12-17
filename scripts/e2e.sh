#!/usr/bin/env bash
# End-to-end check of the final demonstration against the running Docker Compose stack.
# Safe to re-run. Starts any stopped container, uses a 5 s echo interval while running,
# and restores the default 60 s interval at the end.
set -uo pipefail
cd "$(dirname "$0")/.."

API=${API:-http://localhost:8000}
PASS=0
FAIL=0
TMP=$(mktemp)
REQ=$(mktemp)
trap 'rm -f "$TMP" "$REQ"' EXIT

pass() { PASS=$((PASS + 1)); echo "  PASS  $1"; }
fail() { FAIL=$((FAIL + 1)); echo "  FAIL  $1"; }
step() { echo; echo "== $1"; }
check() {  # check "description" expected actual   (shows the last request and response on failure)
  if [ "$2" = "$3" ]; then
    pass "$1"
  else
    fail "$1 (expected '$2', got '$3')"
    [ -s "$REQ" ] && echo "        last request:  $(head -c 300 "$REQ")"
    [ -s "$TMP" ] && echo "        last response: $(head -c 300 "$TMP")"
  fi
}

jb() {  # jb key=value ...  -> a JSON object built by Python (numbers stay numbers, no shell quoting issues)
  python3 -c '
import sys, json
d = {}
for a in sys.argv[1:]:
    k, v = a.split("=", 1)
    d[k] = int(v) if v.isdigit() else v
print(json.dumps(d))' "$@"
}

req() {  # req METHOD PATH [JSON]  -> prints the HTTP status; request and response bodies are kept for diagnostics
  : > "$TMP"
  printf '%s' "${3:-}" > "$REQ"
  if [ $# -ge 3 ]; then
    curl -s -o "$TMP" -w "%{http_code}" -X "$1" "$API$2" -H 'Content-Type: application/json' --data-binary "$3"
  else
    curl -s -o "$TMP" -w "%{http_code}" -X "$1" "$API$2"
  fi
}
jget() { python3 -c 'import sys,json;print(json.load(open(sys.argv[1])).get(sys.argv[2]))' "$TMP" "$1"; }
dev() {  # dev IP KEY -> a field of the device with that IP (MISSING if not onboarded)
  curl -s "$API/api/devices" | python3 -c 'import sys,json;ip,key=sys.argv[1:3];print(next((d[key] for d in json.load(sys.stdin) if d["ip_address"]==ip),"MISSING"))' "$1" "$2"
}
is_dev()    { [ "$(dev "$1" "$2")" = "$3" ]; }
not_dev()   { [ "$(dev "$1" "$2")" != "$3" ]; }
cycles_ge() { [ "$(curl -s "$API/api/monitor" | python3 -c 'import sys,json;print(json.load(sys.stdin)["cycles"])')" -ge "$1" ]; }
dcx()       { docker compose exec -T "$@"; }
devcli()    { dcx device2 python -m app.cli "$1:50051" "${@:2}"; }
device_has_ssid() {  # device_has_ssid IP SSID: ask the device itself over gRPC
  local out
  out=$(devcli "$1" get 2>&1) || return 1
  [[ "$out" == *"ssid: \"$2\""* ]]
}
history_has() {  # history_has IP EVENT
  local id out
  id=$(dev "$1" id)
  out=$(curl -s "$API/api/devices/$id/history?limit=200")
  python3 -c 'import sys,json;sys.exit(0 if any(h["status"]==sys.argv[1] for h in json.loads(sys.argv[2])) else 1)' "$2" "$out"
}
wait_for() {  # wait_for "description" seconds command...
  local desc=$1 secs=$2; shift 2
  local end=$((SECONDS + secs))
  while [ "$SECONDS" -lt "$end" ]; do
    if "$@" > /dev/null 2>&1; then pass "$desc"; return 0; fi
    sleep 2
  done
  fail "$desc (timed out after ${secs}s)"
  return 1
}

step "1. Launch the stack (5 s echo interval for the test)"
ECHO_INTERVAL_S=5 ECHO_TIMEOUT_S=2 docker compose up -d > /dev/null 2>&1
wait_for "controller answers /healthz" 120 curl -sf "$API/healthz"
for n in 1 2 3 4 5; do
  wait_for "device$n container is healthy" 90 \
    sh -c "[ \"\$(docker inspect -f '{{.State.Health.Status}}' wlan-controller-device$n-1 2>/dev/null)\" = healthy ]"
done

step "2. Onboard devices by IP (including one non-existent IP)"
for n in 11 12 13 14 15; do
  ip="172.28.0.$n"
  if [ "$(dev "$ip" id)" = "MISSING" ]; then
    check "onboard $ip returns 201" "201" "$(req POST /api/devices "$(jb ip_address="$ip")")"
  else
    pass "$ip was already onboarded"
  fi
done
code=$(req POST /api/devices "$(jb ip_address=172.28.0.50)")
case "$code" in
  502|504) pass "non-existent IP 172.28.0.50 fails cleanly ($code, $(jget error))" ;;
  *) fail "non-existent IP returned $code" ;;
esac
check "duplicate IP returns 409" "409" "$(req POST /api/devices "$(jb ip_address=172.28.0.11)")"
check "device_id in the body is rejected with 422" "422" "$(req POST /api/devices "$(jb ip_address=172.28.0.60 device_id=x)")"

step "3. Identity is stored from the device and shows in the controller"
check "172.28.0.11 reports device-001" "device-001" "$(dev 172.28.0.11 device_id)"
check "172.28.0.13 reports device-003" "device-003" "$(dev 172.28.0.13 device_id)"

step "4. Configure SSID and VLAN, and check the device received it over gRPC"
SSID="E2E-$RANDOM"
ID1=$(dev 172.28.0.11 id)
BODY=$(jb name=E2E-AP-1 "ssid=$SSID" vlan_id=20 mac_address=AA:BB:CC:00:00:11 "location=E2E lab" device_type=access_point)
echo "  device-001 database id: [$ID1]   request body: $BODY"
check "PUT config returns 200" "200" "$(req PUT "/api/devices/$ID1/config" "$BODY")"
check "sync status is synced" "synced" "$(jget sync_status)"
wait_for "device-001 reports SSID $SSID over gRPC" 20 device_has_ssid 172.28.0.11 "$SSID"
check "config is in the controller SQLite" "$SSID" "$(dcx controller python -c "import sqlite3,sys;print(sqlite3.connect('/data/controller.db').execute('select ssid from devices where ip_address=?',(sys.argv[1],)).fetchone()[0])" 172.28.0.11 | tr -d '\r')"
check "config is in the device SQLite" "$SSID" "$(dcx device1 python -c "import sqlite3;print(sqlite3.connect('/data/device.db').execute('select ssid from config').fetchone()[0])" | tr -d '\r')"

step "5. Periodic gRPC echo is running"
wait_for "monitor completed at least 2 sweeps" 60 cycles_ge 2
logs=$(docker compose logs device1 2>&1 || true)
if [[ "$logs" == *"method=Echo"* ]]; then pass "device-001 log shows Echo calls"; else fail "no Echo calls in the device-001 log"; fi

step "6. Stop device-003: it must go offline after two failed checks"
docker compose stop device3 > /dev/null 2>&1
wait_for "device-003 is offline" 90 is_dev 172.28.0.13 health offline
check "failed checks counted" "True" "$([ "$(dev 172.28.0.13 consecutive_failures)" -ge 2 ] && echo True || echo False)"
if not_dev 172.28.0.13 sync_status synced; then pass "sync status is no longer 'synced'"; else fail "sync status is still 'synced'"; fi
check "other devices stay online" "online" "$(dev 172.28.0.12 health)"

step "7. Change the config while the device is down"
SSID2="E2E-OFFLINE-$RANDOM"
ID3=$(dev 172.28.0.13 id)
BODY=$(jb "ssid=$SSID2" vlan_id=30)
echo "  device-003 database id: [$ID3]   request body: $BODY"
check "PUT config returns 200" "200" "$(req PUT "/api/devices/$ID3/config" "$BODY")"
check "device is out of sync, desired config kept" "out_of_sync" "$(jget sync_status)"
check "desired SSID is kept on the controller" "$SSID2" "$(jget ssid)"

step "8. Restart device-003: online again and re-synced automatically"
docker compose start device3 > /dev/null 2>&1
wait_for "device-003 is online again" 90 is_dev 172.28.0.13 health online
wait_for "device-003 is synced automatically" 60 is_dev 172.28.0.13 sync_status synced
wait_for "device-003 now runs the pending SSID" 30 device_has_ssid 172.28.0.13 "$SSID2"
for ev in offline online sync_failed auto_resync; do
  if history_has 172.28.0.13 "$ev"; then pass "history contains '$ev'"; else fail "history is missing '$ev'"; fi
done

step "9. Configuration survives a device restart"
docker compose restart device1 > /dev/null 2>&1
wait_for "device-001 still has its SSID after restart" 60 device_has_ssid 172.28.0.11 "$SSID"

step "10. Restore the default 60 s interval"
docker compose up -d controller > /dev/null 2>&1
wait_for "controller healthy again" 90 curl -sf "$API/healthz"
echo "  monitor: $(curl -s "$API/api/monitor")"
echo "  summary: $(curl -s "$API/api/summary")"

echo
echo "RESULT: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
