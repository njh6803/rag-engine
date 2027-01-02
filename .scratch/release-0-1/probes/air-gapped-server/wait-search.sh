# 서버에서 돈다. 검색 사본이 채워질 때까지(최대 5분) 10초마다 검색하고 마지막 결과를 찍는다.
# 쓰는 법: bash wait-search.sh <설치 폴더>
for attempt in $(seq 1 30); do
  out=$(python3 ~/steps/search.py "$1" ~/secrets/admin-token)
  if ! echo "$out" | grep -q '오류:'; then break; fi
  echo "시도 $attempt: 아직 오류"
  echo "$out" | grep -m1 '오류:'
  sleep 10
done
echo "attempts=$attempt"
echo "$out"
