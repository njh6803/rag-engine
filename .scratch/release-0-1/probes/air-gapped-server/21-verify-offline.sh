set -x
# 확인 표 1: 바깥 주소로 거는 접속과 이름 풀이가 모두 실패해야 한다.
curl -sS --max-time 10 -o /dev/null https://checkip.amazonaws.com; echo "name-https exit=$?"
curl -sS --max-time 10 -o /dev/null https://1.1.1.1; echo "ip-https exit=$?"
curl -sS --max-time 10 -o /dev/null http://93.184.215.14; echo "ip-http exit=$?"
getent hosts registry-1.docker.io; echo "getent exit=$?"
getent hosts huggingface.co; echo "getent exit=$?"
timeout 10 nslookup ghcr.io 169.254.169.253; echo "nslookup-amazon-dns exit=$?"
timeout 10 nslookup ghcr.io "${VPC_DNS:?VPC 대역의 둘째 주소}"; echo "nslookup-vpc-dns exit=$?"
timeout 60 docker pull nginx:alpine; echo "docker-pull exit=$?"
