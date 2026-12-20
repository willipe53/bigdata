#!/bin/sh
# Health checks for the BIGDATA Mac backups. Run on BIGDATA as root.
set -eu

fail=0
ok() { printf 'ok: %s\n' "$1"; }
bad() { printf 'FAIL: %s\n' "$1"; fail=1; }

if zpool status -x tank | grep -qx "pool 'tank' is healthy"; then
  ok "tank healthy"
else
  bad "tank is not healthy"
fi

cap=$(zpool list -H -o capacity tank | tr -d '%')
if [ "$cap" -lt 80 ]; then
  ok "tank capacity ${cap}%"
else
  bad "tank capacity ${cap}%"
fi

ref=$(zfs get -H -o value refreservation tank/reserved)
case "$ref" in
  100G|107374182400) ok "tank/reserved refreservation $ref" ;;
  *) bad "tank/reserved refreservation is $ref" ;;
esac

if systemctl is-active --quiet rest-server; then
  ok "rest-server active"
else
  bad "rest-server is not active"
fi

secrets=/root/phase3-secrets
http_pass=$(awk '/^rest-server HTTP willipe /{print $4}' "$secrets")
if [ -z "$http_pass" ]; then
  bad "willipe HTTP password missing from $secrets"
else
  set +e
  RESTIC_PASSWORD_FILE=/root/restic-pass-willipe \
    RESTIC_REST_USERNAME=willipe \
    RESTIC_REST_PASSWORD="$http_pass" \
    restic -r rest:http://127.0.0.1:8000/willipe/ forget --keep-last 1 \
    >/tmp/verify-forget.out 2>&1
  rc=$?
  set -e
  if [ "$rc" -eq 0 ]; then
    bad "forget through rest-server succeeded"
  else
    ok "forget through rest-server rejected (exit $rc)"
  fi
  rm -f /tmp/verify-forget.out
fi
unset http_pass

now=$(date +%s)
limit=$((24 * 3600))
for repo in willipe jen; do
  ts=$(RESTIC_PASSWORD_FILE=/root/restic-pass-$repo \
    restic -r /tank/backups/$repo snapshots --latest 1 --json \
    | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d[0]["time"] if d else "")')
  if [ -z "$ts" ]; then
    bad "no snapshot in $repo"
    continue
  fi
  epoch=$(date -d "$ts" +%s)
  age=$((now - epoch))
  if [ "$age" -lt "$limit" ]; then
    ok "$repo snapshot age ${age}s"
  else
    bad "$repo snapshot is older than 24h ($ts)"
  fi
done

if systemctl is-active --quiet smbd; then
  ok "smbd active"
else
  bad "smbd is not active"
fi

parm=$(testparm -s 2>/dev/null || true)
if printf '%s\n' "$parm" | grep -q '/mnt/raid'; then
  bad "Samba still exports /mnt/raid"
else
  ok "Samba does not export /mnt/raid"
fi
if printf '%s\n' "$parm" | grep -q '^\[homes\]'; then
  bad "Samba still exports homes"
else
  ok "Samba does not export homes"
fi
for share in scratch spinner boot tank; do
  if printf '%s\n' "$parm" | grep -q "^\[$share\]"; then
    ok "samba share $share"
  else
    bad "samba share $share is missing"
  fi
done

if [ "$fail" -ne 0 ]; then
  exit 1
fi
printf 'verify.sh passed\n'
