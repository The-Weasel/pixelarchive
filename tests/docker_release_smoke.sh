#!/usr/bin/env bash
# Real Docker verification on the release runner. Never run on live data.
set -euo pipefail
: "${IMAGE:?Set IMAGE to the locally built release image}"
WORK="$(mktemp -d)"
trap 'docker logs pixelarchive-ci-fresh 2>/dev/null || true; docker logs pixelarchive-ci-upgrade 2>/dev/null || true; docker rm -f pixelarchive-ci-fresh pixelarchive-ci-upgrade >/dev/null 2>&1 || true; sudo rm -rf -- "$WORK"' EXIT

# Use the exact candidate CA template, even before the old public XML is updated.
read -r -a CA_ARGS <<< "$(python3 -c 'import xml.etree.ElementTree as ET; print(ET.parse("tests/fixtures/pixelarchive-3.6.2.xml.txt").getroot().findtext("ExtraParams"))')"
COMMON=(--read-only --tmpfs /tmp --cap-drop=ALL --security-opt=no-new-privileges:true)
AUTH=(-e APP_USER=ciadmin -e APP_PASSWORD=fixture-test-password -e APP_LANGUAGE=en)
wait_health() {
  local url="$1"
  for i in {1..35}; do
    if curl -kfsS "$url/health" > "$WORK/health.json"; then
      python3 -c 'import json,sys; assert json.load(open(sys.argv[1]))=={"ok":True,"version":"3.6.2"}' "$WORK/health.json"
      return
    fi
    sleep 2
  done
  return 1
}
assert_user() {
  local status
  status="$(docker exec "$1" cat /proc/1/status)"
  grep -E '^Uid:[[:space:]]+10001[[:space:]]+10001[[:space:]]+10001[[:space:]]+10001$' <<< "$status"
  grep -E '^Gid:[[:space:]]+10001[[:space:]]+10001[[:space:]]+10001[[:space:]]+10001$' <<< "$status"
  grep -E '^CapEff:[[:space:]]+0+$' <<< "$status"
}
login() {
  curl -kfsS -c "$WORK/cookie" -H 'Content-Type: application/json' --data '{"username":"ciadmin","password":"fixture-test-password"}' "$1/api/login"
}
# Scenario 1: a freshly created Unraid directory (99:100), without
# manual repair to the image's UID. Verify the app fixes it and drops root.
mkdir "$WORK/fresh"
sudo chown 99:100 "$WORK/fresh"
sudo chmod 755 "$WORK/fresh"
docker run -d --name pixelarchive-ci-fresh "${CA_ARGS[@]}" -p 127.0.0.1:18443:8443 -v "$WORK/fresh:/data" "${AUTH[@]}" "$IMAGE"
wait_health https://127.0.0.1:18443
assert_user pixelarchive-ci-fresh
login https://127.0.0.1:18443
curl -kfsS -b "$WORK/cookie" https://127.0.0.1:18443/api/games | python3 -c 'import json,sys; assert json.load(sys.stdin)==[]'
curl -kfsS -b "$WORK/cookie" https://127.0.0.1:18443/api/settings | python3 -c 'import json,sys; assert json.load(sys.stdin)["language"]=="en"'
curl -kfsS -b "$WORK/cookie" https://127.0.0.1:18443/api/storage | python3 -c 'import json,sys; assert json.load(sys.stdin)["container_path"]=="/data/data"'
sudo test -f "$WORK/fresh/data/pixelarchive.sqlite3"
sudo test -f "$WORK/fresh/data/tls/server.key"
sudo test ! -f "$WORK/fresh/pixelarchive.sqlite3"
test "$(sudo stat -c '%u:%g' "$WORK/fresh/data")" = 10001:10001
docker restart pixelarchive-ci-fresh
wait_health https://127.0.0.1:18443
assert_user pixelarchive-ci-fresh
docker rm -f pixelarchive-ci-fresh

# Scenario 2: simulate a writable 3.6.1 root-level layout using the
# unchanged old application schema and old unprivileged template flags.
mkdir "$WORK/legacy"
sudo chown 10001:10001 "$WORK/legacy"
sudo chmod 700 "$WORK/legacy"
docker run --rm "${COMMON[@]}" -v "$WORK/legacy:/data" "${AUTH[@]}" -e DATA_DIR=/data --entrypoint python "$IMAGE" -c '
import app, tls_server
app.init()
with app.db() as con:
    con.execute("INSERT INTO games(title,platform,status,notes,created_at,updated_at) VALUES (?,?,?,?,?,?)",("Legacy fixture","NES","owned","preserved","old","old"))
tls_server.cert_paths(app.DATA)
'
# The previous CA configuration has no CHOWN or SETUID capabilities.
docker run -d --name pixelarchive-ci-upgrade "${COMMON[@]}" -p 127.0.0.1:18443:8443 -v "$WORK/legacy:/data" "${AUTH[@]}" "$IMAGE"
wait_health https://127.0.0.1:18443
assert_user pixelarchive-ci-upgrade
login https://127.0.0.1:18443
curl -kfsS -b "$WORK/cookie" https://127.0.0.1:18443/api/games | python3 -c 'import json,sys; rows=json.load(sys.stdin); assert len(rows)==1 and rows[0]["title"]=="Legacy fixture" and rows[0]["notes"]=="preserved"'
sudo test -f "$WORK/legacy/pixelarchive.sqlite3"
sudo test -f "$WORK/legacy/data/pixelarchive.sqlite3"
sudo cmp "$WORK/legacy/tls/server.key" "$WORK/legacy/data/tls/server.key"
sudo cmp "$WORK/legacy/tls/server.crt" "$WORK/legacy/data/tls/server.crt"
docker restart pixelarchive-ci-upgrade
wait_health https://127.0.0.1:18443
login https://127.0.0.1:18443
curl -kfsS -b "$WORK/cookie" https://127.0.0.1:18443/api/games | python3 -c 'import json,sys; assert json.load(sys.stdin)[0]["title"]=="Legacy fixture"'
echo "Docker fresh Unraid installation and legacy upgrade passed."
