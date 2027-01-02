set -o pipefail
cd ~/rag-engine-0.1.0-rc.8
# 브라우저로 화면을 쓰는 동안 서버가 받은 요청을 라우트와 상태 코드로 센다. 주소는 내지 않는다.
docker compose logs --no-log-prefix server </dev/null | python3 -c '
import collections, json, sys
counts = collections.OrderedDict()
for line in sys.stdin:
    try:
        entry = json.loads(line)
    except ValueError:
        continue
    if entry.get("event") != "http_request" or entry.get("time", "") < "2027-01-02T16:00":
        continue
    route = entry.get("route") or entry.get("path") or ""
    if route == "/health":
        continue
    key = (entry.get("method"), route, entry.get("status") or entry.get("status_code"))
    first, last, n = counts.get(key, (entry["time"], entry["time"], 0))
    counts[key] = (first, entry["time"], n + 1)
for (method, route, status), (first, last, n) in counts.items():
    print(first[11:19], last[11:19], n, method, route, status)
'
