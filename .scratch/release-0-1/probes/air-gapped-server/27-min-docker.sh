set -e -o pipefail
set -v
# Docker 29 설치를 걷고 저장 폴더를 비운 뒤, 옮겨 둔 파일로 Engine 28.3.3 과 Compose 2.20.2 를 깐다(인터넷 없음).
sudo du -sxh /var/lib/containerd /var/lib/docker
cd ~/rag-engine-0.1.0-rc.8
docker compose down -v --remove-orphans </dev/null
cd ~
sudo rm -rf ~/rag-engine-0.1.0-rc.8
sudo systemctl stop docker docker.socket containerd
sudo rm -rf /var/lib/docker /var/lib/containerd
sudo apt-get remove -y -qq docker-compose-plugin </dev/null
cd ~/transfer/docker-min
sudo DEBIAN_FRONTEND=noninteractive dpkg --force-confdef --force-confnew -i containerd.io_*.deb docker-ce-cli_*.deb docker-ce_*.deb </dev/null
sudo mkdir -p /usr/local/lib/docker/cli-plugins
sudo install -m 755 docker-compose-linux-x86_64 /usr/local/lib/docker/cli-plugins/docker-compose
sudo systemctl daemon-reload
sudo systemctl restart containerd docker
docker version --format 'Engine {{.Server.Version}}, CLI {{.Client.Version}}' </dev/null
docker compose version </dev/null
containerd --version
docker info --format 'Storage driver: {{.Driver}} {{json .DriverStatus}}' </dev/null
docker image ls -a </dev/null
docker volume ls </dev/null
