set -e -o pipefail
set -v
# 싣는 기계처럼 만든다: 설치 폴더와 Docker 의 저장 폴더(containerd 포함)를 비운다. 옮길 파일(~/transfer)은 둔다.
cd ~/rag-engine-0.1.0-rc.8
docker compose down -v --remove-orphans </dev/null
cd ~
sudo rm -rf ~/rag-engine-0.1.0-rc.8
sudo systemctl stop docker docker.socket containerd
sudo rm -rf /var/lib/docker /var/lib/containerd
sudo systemctl start containerd docker
docker image ls -a </dev/null
docker volume ls </dev/null
docker ps -a </dev/null
docker info --format 'Storage driver: {{.Driver}} {{json .DriverStatus}}' </dev/null
ls ~
df -h /
