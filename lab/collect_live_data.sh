#!/usr/bin/env bash
# Collects REAL operational data from the running A4H lab container and runs
# all toolkit checks against it. Results go to data/live/<timestamp>/.
#
#   ./lab/collect_live_data.sh            # container name defaults to a4h
#   A4H_ADM_PW='...' ./lab/collect_live_data.sh
set -euo pipefail

CONTAINER="${CONTAINER:-a4h}"
SID="${SID:-A4H}"
NR="${NR:-00}"
HOST="${HOST:-localhost}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/data/live/$(date +%Y%m%d_%H%M%S)"
SIDADM="$(echo "$SID" | tr '[:upper:]' '[:lower:]')adm"
mkdir -p "$OUT"

echo ">> 1/5 sapcontrol inside the container (reference output)"
for fn in GetProcessList GetSystemInstanceList GetVersionInfo ABAPGetWPTable GetQueueStatistic; do
  docker exec "$CONTAINER" su - "$SIDADM" -c "sapcontrol -nr $NR -function $fn" \
    > "$OUT/sapcontrol_$fn.txt" 2>&1 || true
done

echo ">> 2/5 raw SOAP responses via port 5${NR}13"
export SAPCONTROL_PASSWORD="${A4H_ADM_PW:-}"
USER_OPT=()
[[ -n "${A4H_ADM_PW:-}" ]] && USER_OPT=(--user "$SIDADM")
python3 -m sapbasis capture --host "$HOST" --nr "$NR" "${USER_OPT[@]}" --out "$OUT/soap" || true

echo ">> 3/5 health check"
python3 -m sapbasis health --host "$HOST" --nr "$NR" "${USER_OPT[@]}" -f html -o "$OUT/health.html" || true
python3 -m sapbasis health --host "$HOST" --nr "$NR" "${USER_OPT[@]}" -f json -o "$OUT/health.json" || true

echo ">> 4/5 work directory + triage"
docker cp "$CONTAINER:/usr/sap/$SID/D$NR/work" "$OUT/work" >/dev/null
python3 -m sapbasis triage "$OUT/work" -f html -o "$OUT/triage.html" || true

echo ">> 5/5 OS facts of the container"
docker exec "$CONTAINER" bash -c 'cat /etc/os-release; uname -a; free -g; df -h /usr/sap /hana 2>/dev/null; sysctl kernel.sem kernel.shmmni vm.max_map_count' \
  > "$OUT/os_facts.txt" 2>&1 || true

echo
echo "Done. Results: $OUT"
echo "Review before committing - traces can contain hostnames, IPs and user names."
