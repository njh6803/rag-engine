"""단독 compose 시험. 운영자가 설치 안내대로 하는 일을 그대로 밟는다(release-image 03).

배포 파일 묶음을 풀고, `.env`를 채우고, 자체 서명 인증서를 만들고, 모델 폴더를 두고,
`docker compose up -d --wait --wait-timeout 1800`을 친다. 그 뒤 첫 인증 토큰을 내고, 표본 문서를
넣고, 공식 MCP SDK 클라이언트로 443에 접속해 검색한다. 진짜 임베딩 서버(묶음의 TEI 이미지)로 띄운다.
가짜로 바꾸면 compose의 `embedding` 서비스를 시험이 고쳐 써야 해, 운영자가 받는 compose와 시험하는
compose가 갈린다. 관리자 페이지는 관리 포트(8443)로 닿고, 시험은 첫 계정을 안내의 명령으로 만들어
로그인한다(admin 22).

기본 수집에서 뺀다(`pyproject.toml`의 `norecursedirs`). 이미지와 임베딩 서버를 띄우는 데 몇 분이
걸리고 호스트의 443, 8443, 9443이 비어 있어야 해서다. 경로를 주어 칠 때만 모인다.

    uv run pytest tests/standalone -q

시작할 때 443, 8443, 9443이 비었는지 본다. 차 있으면 까닭을 적고 실패한다(건너뛰지 않는다. 원칙 I).

입력은 환경 변수 다섯이다. 08의 릴리스 워크플로가 같은 이름으로 부른다.

- `RAG_STANDALONE_NAMESPACE`, `RAG_STANDALONE_VERSION`: 이미지 이름공간과 번호. 둘 다 있으면 그
  이미지를 쓴다 (릴리스 워크플로가 방금 지은 이미지). 하나라도 없으면
  `deploy/images/docker-bake.hcl`로 직접 짓는다(이름공간 `rag-engine-test`, 번호 `0.1.0-rc.1`).
- `RAG_STANDALONE_BUNDLE`: 배포 파일 묶음(`rag-engine-<번호>.tar.gz`)의 경로. 없으면
  `tools/release.py bundle`로 `deploy/standalone/`에서 짓는다.
- `RAG_STANDALONE_MODELS`: 임베딩 모델이 이미 든 폴더(TEI의 `/data` 자리, `models--BAAI--bge-m3`가
  든 폴더). 있으면 묶음 안의 `models/embedding/`으로 복사한다. 없으면 빈 폴더를 만들고 임베딩 서버의
  첫 시작이 모델을 내려받는다.
- `RAG_STANDALONE_LOGS`: 컨테이너 로그를 남길 폴더. 없으면 pytest의 임시 폴더에만 남긴다.

운영자와 다르게 하는 일은 셋이다. 앞의 둘은 리눅스에서만 소유를 바꾸는 일이다.

1. 모델 폴더를 uid 10001에게 주는 `sudo chown -R 10001:10001 models` 대신 같은 일을 하는
   컨테이너(`chown`만 한다)를 쓴다. 러너에서 `sudo`를 시험이 칠 까닭이 없어서다. Windows의 Docker
   Desktop은 바인드 마운트의 소유를 흉내 내므로 이 단계를 건너뛴다. 이 단계의 소유 문제는 리눅스
   러너에서 처음 드러난다.
2. 인증서의 키 파일을 `root:101`, `0640`으로 두는 것도 같은 컨테이너로 한다(프록시가 uid 101로 돌아
   키를 읽는다). Windows에서는 건너뛴다.
3. `.env`의 `RAG_ENGINE_NAMESPACE`와 `RAG_ENGINE_VERSION`을 시험이 받은 이미지 이름공간과 번호로
   덮어쓴다. 운영자는 이 두 칸을 고치지 않는다(`.env.example`에 묶음을 만든 릴리스의 값이 이미
   적혀 있다). 시험은 러너에 싣는 시험용 이미지로 띄워야 해서 고친다. 묶음의 바이트는 그대로다.

끝나면 로그를 남기고 이 시험이 띄운 프로젝트만 볼륨째 내린다. 리눅스에서는 컨테이너가 바꾼 소유를
되돌려 pytest가 임시 폴더를 지울 수 있게 한다.

시험은 앞 시험이 만든 상태에 기댄다. 파일에 적힌 차례로 돈다. 가운데에는 백업과 복원 장면이 있다.
백업을 만들어 꺼내 두고 `docker compose down -v`로 볼륨을 모두 지운 뒤, 설치 안내의 "새 서버에
복원하는 차례"를 글자 그대로 밟아 되살린다(모델 폴더와 `.env`와 인증서는 호스트 폴더라 남는다).
뒤의 시험은 복원해 되살린 스택에서 돈다. 그 뒤에는 검색 사본(Qdrant)의 장면 넷(ADR 0046의 수락
장면)이 있다. 문서 셋을 올리고, Qdrant를 멈춘 채 올렸다가 다시 띄우고, Qdrant의 볼륨을 지우고,
색인하는 도중의 작업자를 강제로 끈다. 멈추거나 지운 것은 `finally`에서 되돌린다.

끝쪽에는 서버를 죽이거나 다시 만들거나 멈추는 시험이 모여 있다. 다시 만들거나 멈추는 시험은
`finally`에서 되돌리고, 죽이는 시험은 재시작 정책이 서버를 되살린다. 그 뒤에 `.env`에 API 포트를
9443, 여는 주소를 127.0.0.1로 적어 다시 띄우고, 안내의 명령으로 읽기 토큰을 받아 그 주소에서
검색하는 장면이 있다. 끝나면(도중에 실패해도) `.env`를 되돌리고 다시 띄운다. 브라우저 시험은
되살아난 스택에서 브라우저로 관리 포트를 밟는다. 그 시험에는 Node 24와 corepack으로 켠 pnpm과
Playwright의 Chromium이 든다.

브라우저 시험 앞에는 일부러 깨뜨린 설치의 장면 넷(진단 묶음, diag-bundle 15)이 있다. 원천 폴더를
지우고, `.env`의 임베딩 모델 이름을 바꾸고, `admin`과 `postgres`를 멈춘 채 묶음을 만들어 꺼내 점검
결과를 본 뒤, 장면마다 되돌린다. 되돌린 스택에서 브라우저 시험이 도므로 되돌림이 틀리면 거기서
드러난다. 브라우저 시험 뒤의 장면 셋(마이그레이션을 돌리지 않음, 문서를 하나도 넣지 않음, 임베딩
모델 파일 없음)은 같은 설치 폴더에서 프로젝트 이름만 달리한 둘째 설치에서 돈다. 호스트의 443과
8443을 비우려고 주 스택의 `proxy`만 멈추고, 둘째 설치를 내린 뒤 다시 켠다.
"""

import asyncio
import contextlib
import http.client
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tarfile
import threading
import time
import warnings
from collections.abc import Generator, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Final

import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.types import TextContent
from pydantic import BaseModel, TypeAdapter
from tests.support.docx_files import docx_bytes

ROOT: Final = Path(__file__).resolve().parents[2]

NAMESPACE_ENV: Final = "RAG_STANDALONE_NAMESPACE"
VERSION_ENV: Final = "RAG_STANDALONE_VERSION"
BUNDLE_ENV: Final = "RAG_STANDALONE_BUNDLE"
MODELS_ENV: Final = "RAG_STANDALONE_MODELS"
LOGS_ENV: Final = "RAG_STANDALONE_LOGS"
DEFAULT_NAMESPACE: Final = "rag-engine-test"
DEFAULT_VERSION: Final = "0.1.0-rc.1"

# 설치 안내(04)가 같은 명령을 적는다. 04의 정합 시험이 이 상수와 안내를 맞대어 본다. 띄우는 명령과
# 인증서 명령은 시험이 그대로 친다(띄우는 명령은 프로젝트 이름 `-p`와 작업 폴더를 더해서). 모델 폴더
# 명령은 안내용 기록일 뿐 시험이 치지 않는다. `mkdir`은 파이썬으로 하고 `sudo chown`은 모듈
# 독스트링의 "운영자와 다르게 하는 일" 1처럼 컨테이너로 한다.
UP_COMMAND: Final = ("docker", "compose", "up", "-d", "--wait", "--wait-timeout", "1800")
CERTIFICATE_COMMAND: Final = (
    "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "7",
    "-keyout", "tls/privkey.pem", "-out", "tls/fullchain.pem",
    "-subj", "/CN=rag.example.test",
    "-addext", "subjectAltName=DNS:rag.example.test,DNS:localhost,IP:127.0.0.1",
)  # fmt: skip
MODEL_FOLDER_COMMANDS: Final = (
    ("mkdir", "-p", "models/embedding"),
    ("sudo", "chown", "-R", "10001:10001", "models"),
)
# 설치 안내 16절의 "백업과 복원" 명령이다. 설치 안내 시험(tests/tools/test_deploy_guide.py)이 이
# 상수들과 안내와 화면의 복원 칸(web/apps/admin/format/backups.ts)을 같은 글자로 맞대어 본다.
# 장면은 `<파일 이름>` 자리를 실제 백업 이름으로 바꾸고 프로젝트 이름(`-p`)을 더해 친다. 넣기
# 명령은 호스트의 백업 파일을 표준 입력으로 받는다.
FILE_NAME_SLOT: Final = "<파일 이름>"
BACKUP_CREATE_COMMAND: Final = (
    "docker", "compose", "run", "--rm", "--no-deps", "server", "rag-engine", "backup", "create",
)  # fmt: skip
# 스크립트가 터미널 없이 부르는 꼴(`-T`). 안내가 본문에서 적는다.
BACKUP_CREATE_UNATTENDED_COMMAND: Final = (
    "docker", "compose", "run", "--rm", "--no-deps", "-T", "server",
    "rag-engine", "backup", "create",
)  # fmt: skip
BACKUP_LIST_COMMAND: Final = (
    "docker", "compose", "run", "--rm", "--no-deps", "-T", "server",
    "rag-engine", "backup", "list",
)  # fmt: skip
BACKUP_EJECT_COMMAND: Final = ("docker", "compose", "cp", f"server:/backups/{FILE_NAME_SLOT}", "./")
BACKUP_PUT_COMMAND: Final = (
    "docker", "compose", "run", "--rm", "--no-deps", "-T", "--entrypoint", "sh", "server", "-c",
    f"set -C; umask 077; cat > /backups/{FILE_NAME_SLOT}",
)  # fmt: skip
SERVICES_STOP_COMMAND: Final = ("docker", "compose", "stop", "server", "worker", "admin")
BACKUP_RESTORE_COMMAND: Final = (
    "docker", "compose", "run", "--rm", "--no-deps", "server", "rag-engine", "backup", "restore",
    FILE_NAME_SLOT,
)  # fmt: skip
BACKUP_RESTORE_UNATTENDED_COMMAND: Final = (
    "docker", "compose", "run", "--rm", "--no-deps", "-T", "server",
    "rag-engine", "backup", "restore", FILE_NAME_SLOT, "--yes",
)  # fmt: skip
DATABASE_ONLY_UP_COMMAND: Final = ("docker", "compose", "up", "-d", "--wait", "postgres")
ALL_UP_COMMAND: Final = ("docker", "compose", "up", "-d", "--wait")
ROTATE_SIGNING_KEY_COMMAND: Final = (
    "docker", "compose", "exec", "server", "rag-engine", "rotate-signing-key",
)  # fmt: skip
# 설치 안내 5절의 "검색만 하는 토큰" 명령이다. 설치 안내 시험이 같은 글자를 안내에서 찾고, 장면은
# `<이름>` 자리를 제가 지은 이름으로 바꿔 친다.
TOKEN_NAME_SLOT: Final = "<이름>"
CREATE_READER_TOKEN_COMMAND: Final = (
    "docker", "compose", "exec", "-T", "server", "rag-engine", "create-reader-token",
    TOKEN_NAME_SLOT,
)  # fmt: skip
# 설치 안내 17절 "문제가 생겼을 때"의 명령이다. 설치 안내 시험(tests/tools/test_deploy_guide.py)이
# 이 상수들과 안내와 화면의 명령 상수(web/apps/admin/format/diagnostics.ts의
# `DIAGNOSTIC_COMMANDS`)를 같은 글자로 맞대어 본다. 일곱 장면은 이 명령을 터미널 없이 치려고 `run`
# 뒤에 `-T`를 더하고 (`unattended`), 프로젝트 이름(`-p`)을 더해 쳐서 묶음을 만들고 꺼낸다. 서버
# 컨테이너가 없을 때의 두 단계는 `DIAG_CONTAINER_CREATE_COMMAND` 뒤에 `DIAG_EJECT_COMMAND`를 친다.
# 장면이 치는 것은 만들기, 목록, 꺼내기, 컨테이너 만들기다. `DIAG_DELETE_COMMAND`와
# `CONTAINER_STATUS_COMMAND`, `CONTAINER_LOGS_COMMAND`는 안내와 글자를 맞대는 데만 쓰고 장면은 치지
# 않는다(지우는 명령의 동작은 `tests/test_diag_list_delete_command.py`가 본다).
DIAG_DIR: Final = "/diag"
DIAG_CREATE_COMMAND: Final = (
    "docker", "compose", "run", "--rm", "--no-deps", "server", "rag-engine", "diag", "create",
)  # fmt: skip
DIAG_LIST_COMMAND: Final = (
    "docker", "compose", "run", "--rm", "--no-deps", "server", "rag-engine", "diag", "list",
)  # fmt: skip
DIAG_EJECT_COMMAND: Final = ("docker", "compose", "cp", f"server:{DIAG_DIR}/{FILE_NAME_SLOT}", "./")
DIAG_DELETE_COMMAND: Final = (
    "docker", "compose", "run", "--rm", "--no-deps", "server", "rag-engine", "diag", "delete",
    FILE_NAME_SLOT,
)  # fmt: skip
DIAG_CONTAINER_CREATE_COMMAND: Final = (
    "docker", "compose", "up", "--no-start", "--no-deps", "server",
)  # fmt: skip
CONTAINER_STATUS_COMMAND: Final = ("docker", "compose", "ps", "-a")
CONTAINER_LOGS_COMMAND: Final = ("docker", "compose", "logs", "--tail", "200")
# 프록시 컨테이너 안의 주 설정. compose의 `proxy` 서비스가 `command`의 `-c`로 주는 경로다. 설치
# 안내의 `nginx -t -c`와 `nginx -s reload -c`가 같은 경로를 쓴다.
PROXY_MAIN_CONFIG: Final = "/etc/rag-engine/proxy/nginx.conf"

HOST_NAME: Final = "rag.example.test"
OTHER_HOST: Final = "other.example.test"
PUBLISHED_PORT: Final = 443
# 관리 포트의 호스트 번호. `.env`에 적지 않으면 compose가 쓰는 기본값이다(admin 22).
ADMIN_PORT: Final = 8443
# API 포트를 옮겨 닫는 장면이 `.env`에 적는 번호와 여는 주소(api-port-and-reader-token 04).
CUSTOM_API_PORT: Final = 9443
LOOPBACK: Final = "127.0.0.1"
ALL_ADDRESSES: Final = "0.0.0.0"
PROJECT_PREFIX: Final = "rag-engine-e2e-"
# 이 서비스들의 1번 프로세스는 root가 아니어야 한다(PostgreSQL 이미지는 시작 뒤 사용자를 바꾸는 제
# 방식이 있어 뺀다).
NON_ROOT_SERVICES: Final = ("proxy", "server", "worker", "admin", "embedding", "qdrant")
# 시험이 안내의 명령(`rag-engine create-system-admin`)으로 만드는 첫 계정. 비밀번호는 시험마다 새로
# 지어 스택에 담는다(8자 이상 128자 이하, 영문 대문자·숫자·특수문자를 각 1자 이상 든다).
ADMIN_NAME: Final = "e2e-admin"
REQUIRED_VALUES: Final = (
    "RAG_ENGINE_NAMESPACE",
    "RAG_ENGINE_VERSION",
    "RAG_ALLOWED_HOSTS",
    "POSTGRES_PASSWORD",
    "QDRANT_API_KEY",
)
SAMPLE_DIR: Final = ROOT / "tests" / "fixtures"
QUERY: Final = "연차휴가"
EXPECTED: Final = "연차휴가는 입사 일 년 뒤부터 발생한다"
SAMPLE_PDF: Final = "small_text.pdf"
# 서버 기계의 원천 폴더(설치 폴더의 sources/) 아래에 두는 폴더와 파일, 그 폴더로 만드는 원천의 이름.
SOURCE_FOLDER: Final = "regulations"
SOURCE_FILE: Final = "leave.pdf"
SOURCE_NAME: Final = "regulations"
# 브라우저 시험(admin 23)이 화면에서 골라 원천으로 만드는 빈 폴더. 원천의 이름은 그 시험이 정한다.
BROWSER_FOLDER: Final = "browser-manuals"
# 브라우저로 밟는 장면(`web/apps/admin/e2e/installed/`)의 제한 시간. 장면 둘이 각각 Playwright의
# 시험 상한(`playwright.installed.config.ts`의 `timeout`, 1200초)까지 갈 수 있으므로 둘을 더한
# 2400초에 Playwright의 시작과 끝 정리 300초를 얹었다. Playwright가 먼저 실패를 알리고
# `browser.log`에 남게 하려고 이 값이 그 합보다 크다. 재지 않은 상한이다.
BROWSER_SECONDS: Final = 2700.0
# 기다리는 상한이다. 개발 PC에서 손으로 띄운 같은 묶음의 스택에서 동기화 기록은 1초 안에
# 끝났다(손으로 본 값). 검색에 나오기까지는 임베딩 서버의 상태에 따라 달라 따로 재지 않았다. 둘 다
# CI의 느린 러너를 넉넉히 덮으려는 값이다.
SYNC_SECONDS: Final = 120.0
INDEX_SECONDS: Final = 600.0
# 15초는 명세가 운영자에게 약속한 수치다(티켓 03, 명세 "단독 compose"). 그래서
# .claude/rules/tests.md의 "홀로 돌린 시간의 넉넉한 배수" 규칙을 따르지 못한다. 서버 프로세스를
# 죽이는 시험에서 개발 PC의 손으로 본 값이 8.0초와 9.5초였고(커밋하지 않은 임시 출력), 깨뜨린
# 사본으로 전체를 느리게 돌린 실행에서 19.2초가 나온 적이 있다(티켓 Comments의 "회복 시간"). 서버
# 컨테이너를 지우고 다시 만드는 시험의 값은 티켓에 적지 않았다. 러너에서 흔들리면 이 수치를 시험이
# 아니라 명세에서 다시 정한다.
RECOVERY_SECONDS: Final = 15.0

COMPOSE_TIMEOUT: Final = 300.0
UP_TIMEOUT: Final = 2100.0  # 띄우는 명령의 기다림(1800초)보다 길다
HTTP_TIMEOUT: Final = 60.0
# 서버가 멈춘 동안 프록시는 뒷단을 기다리다 nginx 기본 60초(`proxy_connect_timeout`과
# `proxy_read_timeout`의 기본값이고 설정이 정하지 않는다)에 504를 낸다. 어느 쪽이 먼저 걸리는지는
# 가리지 않았다. 러너의 DNS가 멈춘 서버 이름을 늦게 실패시키면(추정) 그 60초를 다 쓴다. 클라이언트
# 제한이 같은 60초면 504가 닿기 전에 끊겨 상태 코드를 못 받는다(첫 릴리스의 첫 시도: 504 60.026초,
# 제한 60.0초). 그래서 이 경우만 프록시의 시간보다 길게 기다린다.
STOPPED_SERVER_TIMEOUT: Final = 90.0


# ------------------------------ 도우미 ------------------------------


@dataclass
class Stack:
    """시험이 띄운 단독 compose 하나."""

    project: str
    directory: Path
    namespace: str
    version: str
    # 실패 출력에 실리지 않게 repr에서 뺀다.
    token: str = field(repr=False)
    # 띄우는 명령이 돌아온 직후 첫 /health의 상태 코드(연결 오류면 None)와 걸린 초
    first_health: tuple[int | None, float]
    # 안내의 명령으로 만든 첫 운영자 계정의 비밀번호(이름은 `ADMIN_NAME`)
    admin_password: str = ""

    def image(self, target: str) -> str:
        return f"{self.namespace}/rag-engine-{target}:{self.version}"


class CommandFailed(subprocess.CalledProcessError):
    """종료 코드가 0이 아닌 명령. 메시지에 stdout과 stderr를 싣는다.

    기본 `CalledProcessError`는 명령과 종료 코드만 적는다. 첫 릴리스에서 `docker compose up`이 이
    예외로 실패했을 때 까닭(compose의 오류 문구)이 stderr에만 있어 로그에서 읽을 수 없었다.
    """

    def __str__(self) -> str:
        return f"{super().__str__()}\n--- stdout ---\n{self.stdout}\n--- stderr ---\n{self.stderr}"


def run(
    args: Sequence[str],
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    check: bool = True,
    timeout: float = COMPOSE_TIMEOUT,
    stdin: str | None = None,
) -> subprocess.CompletedProcess[str]:
    done = subprocess.run(
        list(args),
        cwd=cwd,
        env=None if env is None else dict(env),
        check=False,
        timeout=timeout,
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and done.returncode != 0:
        raise CommandFailed(done.returncode, list(args), done.stdout, done.stderr)
    return done


def env_values(namespace: str, version: str, password: str) -> dict[str, str]:
    """`.env`에서 시험이 채울 칸 다섯.

    호스트 이름과 비밀번호는 운영자가 채우는 칸이다. 이미지 이름공간과 번호는 운영자가 고치지 않는
    칸(`.env.example`에 묶음을 만든 릴리스의 값이 이미 적혀 있다)인데, 시험은 받은 값으로 덮어쓴다.
    올릴 묶음의 이름공간(`njh6803` 등)과 릴리스 워크플로가 러너에 싣는 시험용 이미지의 이름공간
    (`rag-engine-release-test`)이 다르면, 덮어쓰지 않은 `.env`로 띄운 compose는 러너에 없는
    이미지를 레지스트리에서 받으려 한다. 이 PC에서 같은 입력으로 되풀이하자 `docker compose up`이
    `manifest for njh6803/rag-engine-server:0.1.0-rc.1 not found`로 멈췄다(티켓 Comments).
    묶음의 바이트는 그대로다.
    """
    return {
        "RAG_ENGINE_NAMESPACE": namespace,
        "RAG_ENGINE_VERSION": version,
        "RAG_ALLOWED_HOSTS": f"localhost,{HOST_NAME}",
        "POSTGRES_PASSWORD": password,
        # 데이터베이스 비밀번호와 다른 값이면 된다. 보이는 ASCII 글자만 쓴다.
        "QDRANT_API_KEY": f"qdrant-{password}",
    }


def write_env(directory: Path, namespace: str, version: str, password: str) -> None:
    """묶음 폴더의 `.env.example`을 채워 `.env`로 쓴다. `stack` 픽스처가 이 함수로 쓴다.

    픽스처가 이 함수를 부르는지는 Docker로 띄우는 이 시험만 알 수 있다. Docker 없이 도는
    `tests/tools/test_standalone_env.py`는 이 함수가 채우는 값까지만 본다.
    """
    env_file = directory / ".env"
    env_file.write_text(
        fill_env(
            (directory / ".env.example").read_text(encoding="utf-8"),
            env_values(namespace, version, password),
        ),
        encoding="utf-8",
    )
    env_file.chmod(0o600)


def clean_environment() -> dict[str, str]:
    """compose가 아래 값을 자기 `.env`가 아니라 이 셸에서 받지 않게 한다. 이 시험이 보는 값 다섯과
    `COMPOSE_`로 시작하는 변수를 벗긴다. 원천 폴더(`RAG_ENGINE_SOURCES_DIR`)와 API 포트의 설정
    둘(`RAG_ENGINE_API_PORT`, `RAG_ENGINE_API_BIND`)도 벗긴다. 셸에 그 값이 있으면 compose가
    `.env`보다 먼저 써서, 시험이 만든 표본 폴더가 아니라 다른 폴더를 읽고 시험이 고른 번호와
    주소가 아닌 곳에 연다."""
    return {
        name: value
        for name, value in os.environ.items()
        if name not in REQUIRED_VALUES
        and name != "RAG_ENGINE_SERVER_TMP_SIZE"
        and name != "RAG_ENGINE_SOURCES_DIR"
        and name != "RAG_ENGINE_API_PORT"
        and name != "RAG_ENGINE_API_BIND"
        and not name.startswith("COMPOSE_")
    }


def compose(
    stack: Stack,
    *args: str,
    check: bool = True,
    timeout: float = COMPOSE_TIMEOUT,
    stdin: str | None = None,
) -> subprocess.CompletedProcess[str]:
    return run(
        ["docker", "compose", "-p", stack.project, *args],
        cwd=stack.directory,
        env=clean_environment(),
        check=check,
        timeout=timeout,
        stdin=stdin,
    )


_OBJECT: Final = TypeAdapter(dict[str, object])
_OBJECTS: Final = TypeAdapter(list[dict[str, object]])


def json_object(text: str) -> dict[str, object]:
    return _OBJECT.validate_json(text)


def json_objects(text: str) -> list[dict[str, object]]:
    """`docker compose ps --format json`의 출력. 버전에 따라 줄마다 객체 하나거나 배열 하나다."""
    text = text.strip()
    if not text:
        return []
    if text.startswith("["):
        return _OBJECTS.validate_json(text)
    return [json_object(line) for line in text.splitlines() if line.strip()]


def ensure_port_free() -> None:
    """호스트의 443, 관리 포트(8443), 장면이 옮겨 여는 9443에 이미 듣는 것이 있으면 실패한다. 단독
    compose는 프록시를 0.0.0.0:443과 0.0.0.0:8443(`.env`에 번호를 적지 않았을 때)에 연다."""
    for port in (PUBLISHED_PORT, ADMIN_PORT, CUSTOM_API_PORT):
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=2):
                occupied = True
        except OSError:
            occupied = False
        if occupied:
            pytest.fail(
                f"호스트의 {port} 번 포트에 이미 듣는 것이 있다. 단독 compose 시험은 프록시를"
                f" {PUBLISHED_PORT} 번, {ADMIN_PORT} 번, {CUSTOM_API_PORT} 번 포트에 연다."
                " 그 프로그램이나 컨테이너를 멈춘 뒤 다시 친다"
            )


def tidy_images() -> tuple[str, str]:
    """이미지의 이름공간과 번호. 환경 변수 둘이 있으면 그것이고, 없으면 bake 설정으로 직접
    짓는다."""
    namespace = os.environ.get(NAMESPACE_ENV)
    version = os.environ.get(VERSION_ENV)
    if namespace and version:
        return namespace, version
    revision = run(["git", "-C", str(ROOT), "rev-parse", "HEAD"]).stdout.strip()
    run(
        ["docker", "buildx", "bake", "-f", "deploy/images/docker-bake.hcl", "--load"],
        cwd=ROOT,
        env=os.environ
        | {
            "NAMESPACE": DEFAULT_NAMESPACE,
            "TAG": DEFAULT_VERSION,
            "VERSION": DEFAULT_VERSION,
            "REVISION": revision,
        },
        timeout=1800,
    )
    return DEFAULT_NAMESPACE, DEFAULT_VERSION


def unpack_bundle(work: Path, namespace: str, version: str) -> Path:
    """배포 파일 묶음을 풀어 묶음 폴더(`rag-engine-<번호>/`)를 돌려준다. 환경 변수의 묶음이 있으면
    그것이고, 없으면 묶음을 짓는 도구로 짓는다."""
    given = os.environ.get(BUNDLE_ENV)
    if given:
        archive = Path(given)
    else:
        built = run(
            [
                sys.executable, "tools/release.py", "bundle",
                "--number", version, "--namespace", namespace, "--out", str(work),
            ],
            cwd=ROOT,
        )  # fmt: skip
        archive = Path(built.stdout.strip().splitlines()[-1])
    target = work / "unpacked"
    target.mkdir()
    with tarfile.open(archive) as bundle:
        bundle.extractall(target, filter="data")
    folders = [entry for entry in target.iterdir() if entry.is_dir()]
    assert len(folders) == 1, [entry.name for entry in target.iterdir()]
    return folders[0]


def fill_env(example: str, values: Mapping[str, str]) -> str:
    """`.env.example`에서 이름이 같은 줄(주석 아닌 줄)의 값을 채운다. 없는 이름이 있으면
    실패한다."""
    lines: list[str] = []
    seen: set[str] = set()
    for line in example.splitlines():
        name, separator, _ = line.partition("=")
        if separator and name in values:
            lines.append(f"{name}={values[name]}")
            seen.add(name)
        else:
            lines.append(line)
    assert seen == set(values), f".env.example에 없는 칸: {sorted(set(values) - seen)}"
    return "\n".join(lines) + "\n"


def own(
    stack_directory: Path, namespace: str, version: str, paths: Sequence[str], owner: str
) -> None:
    """리눅스에서 컨테이너(`chown`만 한다)로 소유를 바꾼다. Windows는 건너뛴다(바인드 마운트의
    소유를 흉내 낸다)."""
    if sys.platform != "linux":
        return
    run(
        [
            "docker", "run", "--rm", "--user", "0", "--entrypoint", "chown",
            "-v", f"{stack_directory}:/work", f"{namespace}/rag-engine-server:{version}",
            "-R", owner, *[f"/work/{path}" for path in paths],
        ]
    )  # fmt: skip


def refuse_existing(project: str) -> None:
    """이 이름의 컨테이너나 볼륨이 이미 있으면 다시 쓰지 않고 실패한다."""
    containers = run(
        ["docker", "ps", "-aq", "--filter", f"label=com.docker.compose.project={project}"]
    ).stdout.strip()
    volumes = run(["docker", "volume", "ls", "-q", "--filter", f"name={project}_"]).stdout.strip()
    assert not containers and not volumes, f"프로젝트 이름 {project}이 이미 쓰이고 있다"


def request(
    method: str,
    path: str,
    *,
    host: str = HOST_NAME,
    headers: Mapping[str, str] | None = None,
    body: bytes | None = None,
    cafile: Path,
    timeout: float = HTTP_TIMEOUT,
    port: int = PUBLISHED_PORT,
) -> tuple[int, dict[str, str], bytes]:
    """프록시의 443(`port`를 주면 그 포트)으로 raw 요청 하나. Host 머리를 직접 정한다."""
    connection = http.client.HTTPSConnection(
        "127.0.0.1",
        port,
        context=ssl.create_default_context(cafile=str(cafile)),
        timeout=timeout,
    )
    try:
        connection.request(method, path, body=body, headers={"Host": host, **(headers or {})})
        response = connection.getresponse()
        return (
            response.status,
            {name.lower(): value for name, value in response.getheaders()},
            response.read(),
        )
    finally:
        connection.close()


def get(
    stack: Stack,
    path: str,
    *,
    host: str = HOST_NAME,
    headers: Mapping[str, str] | None = None,
    timeout: float = HTTP_TIMEOUT,
    port: int = PUBLISHED_PORT,
) -> int:
    status, _, _ = request(
        "GET",
        path,
        host=host,
        headers=headers,
        cafile=stack.directory / "tls" / "fullchain.pem",
        timeout=timeout,
        port=port,
    )
    return status


def bearer(stack: Stack) -> dict[str, str]:
    return {"Authorization": f"Bearer {stack.token}"}


def until_ready(stack: Stack, limit: float, *, port: int = PUBLISHED_PORT) -> float | None:
    """프록시를 지나 `/health`가 200이 될 때까지 0.5초마다 묻는다. 처음 200까지의 초를 돌려주고,
    제한 안에 200이 없으면 None을 돌려준다. 제한은 다음 물음을 시작할지만 정하므로, 마지막 물음이
    제한을 넘긴 뒤에 200을 받으면 제한보다 큰 값이 돌아올 수 있다. 제한 안에 돌아와야 하는 단언은
    호출하는 쪽이 그 값을 제한과 다시 견주고, 결국 돌아오기만 보는 단언은 견주지 않는다."""
    started = time.monotonic()
    while time.monotonic() - started < limit:
        try:
            if get(stack, "/health", port=port) == 200:
                return round(time.monotonic() - started, 1)
        except OSError:
            pass
        time.sleep(0.5)
    return None


def issue_token(stack_directory: Path, project: str) -> str:
    done = run(
        [
            "docker",
            "compose",
            "-p",
            project,
            "exec",
            "-T",
            "server",
            "rag-engine",
            "bootstrap-token",
        ],
        cwd=stack_directory,
        env=clean_environment(),
    )
    # 로그는 JSON 줄이다. 토큰은 JSON이 아닌 마지막 줄이다.
    lines = [line for line in done.stdout.splitlines() if line.strip() and not line.startswith("{")]
    assert lines, done.stdout + done.stderr
    return lines[-1].strip()


def create_first_account(stack: Stack) -> str:
    """설치 안내 5절의 명령(`rag-engine create-system-admin <계정 이름>`)으로 첫 운영자 계정을
    만들고 비밀번호를 돌려준다. 비밀번호는 표준 입력 한 줄로 넘긴다(터미널이 아니라서 묻지
    않는다)."""
    password = "Aa1!" + secrets.token_hex(12)
    compose(
        stack, "exec", "-T", "server", "rag-engine", "create-system-admin", ADMIN_NAME,
        stdin=password + "\n",
    )  # fmt: skip
    return password


def admin_request(
    stack: Stack,
    method: str,
    path: str,
    *,
    headers: Mapping[str, str] | None = None,
    body: bytes | None = None,
    timeout: float = HTTP_TIMEOUT,
) -> tuple[int, dict[str, str], bytes]:
    """관리 포트(8443)로 raw 요청 하나."""
    return request(
        method,
        path,
        headers=headers,
        body=body,
        cafile=stack.directory / "tls" / "fullchain.pem",
        timeout=timeout,
        port=ADMIN_PORT,
    )


def log_in(stack: Stack) -> str:
    """관리 포트로 첫 계정이 로그인해 쿠키 머리 값(`이름=값; 이름=값`)을 돌려준다."""
    connection = http.client.HTTPSConnection(
        "127.0.0.1",
        ADMIN_PORT,
        context=ssl.create_default_context(cafile=str(stack.directory / "tls" / "fullchain.pem")),
        timeout=HTTP_TIMEOUT,
    )
    try:
        connection.request(
            "POST",
            "/api/v1/auth/login",
            body=json.dumps({"name": ADMIN_NAME, "password": stack.admin_password}).encode(),
            headers={"Host": HOST_NAME, "Content-Type": "application/json"},
        )
        response = connection.getresponse()
        response.read()
        status = response.status
        lines = response.headers.get_all("Set-Cookie") or []
    finally:
        connection.close()
    assert status == 204, status
    pairs = [line.split(";")[0] for line in lines]
    assert {pair.partition("=")[0] for pair in pairs} == {"__Host-rag_at", "__Host-rag_rt"}, lines
    return "; ".join(pairs)


def service_logs(stack: Stack, service: str) -> str:
    return compose(stack, "logs", "--no-color", "--no-log-prefix", service).stdout


async def call_search(
    stack: Stack, query: str, *, port: int
) -> tuple[str, str, list[str], dict[str, object] | str]:
    """공식 MCP SDK 클라이언트로 API 포트에 접속해 검색한다. 서버 정보의 이름과 번호, 도구 목록,
    검색 결과를 돌려준다. 도구가 오류로 답하면 결과 자리는 오류의 글이다."""
    cafile = stack.directory / "tls" / "fullchain.pem"
    url = f"https://localhost:{port}/mcp"
    async with httpx2.AsyncClient(
        headers=bearer(stack), verify=ssl.create_default_context(cafile=str(cafile))
    ) as http_client:
        async with Client(streamable_http_client(url, http_client=http_client)) as client:
            info = client.server_info
            assert info is not None
            tools = sorted(tool.name for tool in (await client.list_tools()).tools)
            result = await client.call_tool("search", {"query": query})
    if result.is_error is True:
        message = " ".join(block.text for block in result.content if isinstance(block, TextContent))
        return info.name, info.version, tools, message
    content = result.structured_content
    assert content is not None
    payload: dict[str, object] = dict(content)
    return info.name, info.version, tools, payload


async def search(
    stack: Stack, *, port: int = PUBLISHED_PORT
) -> tuple[str, str, list[str], dict[str, object]]:
    """`QUERY`로 검색한다(`port`를 주지 않으면 443). 도구가 오류로 답하면 실패한다."""
    name, version, tools, payload = await call_search(stack, QUERY, port=port)
    assert not isinstance(payload, str), f"검색이 오류로 답했다: {payload}"
    return name, version, tools, payload


def multipart(
    filename: str, data: bytes, content_type: str = "application/pdf"
) -> tuple[bytes, str]:
    boundary = "e2e-" + secrets.token_hex(8)
    head = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n"
    ).encode()
    return head + data + f"\r\n--{boundary}--\r\n".encode(), boundary


def container_fact(stack: Stack, service: str, template: str) -> str:
    container = compose(stack, "ps", "-q", service).stdout.strip()
    return run(["docker", "inspect", "-f", template, container]).stdout.strip()


ADDRESS: Final = "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"
RESTART_COUNT: Final = "{{.RestartCount}}"


# ------------------------------ 한 번 띄우는 스택 ------------------------------


@pytest.fixture(scope="module")
def stack(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Stack]:
    ensure_port_free()
    namespace, version = tidy_images()
    work = tmp_path_factory.mktemp("standalone")
    directory = unpack_bundle(work, namespace, version)
    project = PROJECT_PREFIX + secrets.token_hex(4)
    refuse_existing(project)
    built: Stack | None = None
    try:
        password = secrets.token_hex(24)
        write_env(directory, namespace, version, password)

        (directory / "tls").mkdir(exist_ok=True)
        run(list(CERTIFICATE_COMMAND), cwd=directory)
        own(directory, namespace, version, ["tls/privkey.pem"], "0:101")
        if sys.platform == "linux":
            run(["docker", "run", "--rm", "--user", "0", "--entrypoint", "chmod",
                 "-v", f"{directory}:/work", f"{namespace}/rag-engine-server:{version}",
                 "0640", "/work/tls/privkey.pem"])  # fmt: skip

        models = directory / "models" / "embedding"
        given = os.environ.get(MODELS_ENV)
        if given:
            shutil.copytree(given, models, symlinks=True)
        else:
            models.mkdir(parents=True)
        own(directory, namespace, version, ["models"], "10001:10001")

        # 운영자가 설치 폴더의 sources/ 아래에 원천 폴더를 만들고 문서를 둔다(안내 6절).
        # 서버와 작업자가 uid 10001로 읽으므로 폴더와 파일을 모두에게 읽히게 둔다.
        source_folder = directory / "sources" / SOURCE_FOLDER
        source_folder.mkdir(parents=True)
        source_file = source_folder / SOURCE_FILE
        shutil.copyfile(SAMPLE_DIR / SAMPLE_PDF, source_file)
        source_folder.chmod(0o755)
        source_file.chmod(0o644)
        # 브라우저 시험이 화면에서 골라 원천으로 만드는 빈 폴더. 문서가 없어 동기화가 임베딩 서버를
        # 기다리지 않는다.
        browser_folder = directory / "sources" / BROWSER_FOLDER
        browser_folder.mkdir()
        browser_folder.chmod(0o755)

        built = Stack(project, directory, namespace, version, "", (None, 0.0))
        run(
            [*UP_COMMAND[:2], "-p", project, *UP_COMMAND[2:]],
            cwd=directory,
            env=clean_environment(),
            timeout=UP_TIMEOUT,
        )
        started = time.monotonic()
        try:
            first: int | None = get(built, "/health")
        except OSError:
            first = None
        built.first_health = (first, round(time.monotonic() - started, 2))
        built.token = issue_token(directory, project)
        built.admin_password = create_first_account(built)
        ingested = compose(
            built, "run", "--rm", "--no-deps", "-T",
            "-v", f"{SAMPLE_DIR}:/sample:ro",
            "worker", "rag-engine", "ingest", "/sample", "--wait", "--timeout", "600",
            timeout=900,
        )  # fmt: skip
        assert any("\t" in line for line in ingested.stdout.splitlines()), ingested.stdout
        yield built
    finally:
        try:
            if built is not None:
                save_logs(built, tmp_path_factory)
        finally:
            # 로그를 남기다 실패해도 아래 정리는 반드시 돈다. 컨테이너와 볼륨이 남으면 다음 실행의
            # 443을 막는다.
            run(
                ["docker", "compose", "-p", project, "down", "-v", "--remove-orphans"],
                cwd=directory,
                env=clean_environment(),
                check=False,
            )
            leftovers = run(
                ["docker", "ps", "-aq", "--filter", f"name={project}-holder"], check=False
            ).stdout.split()
            if leftovers:
                run(["docker", "rm", "-f", *leftovers], check=False)
            own(
                directory,
                namespace,
                version,
                ["."],
                f"{os.getuid()}:{os.getgid()}" if sys.platform == "linux" else "",
            )


def save_logs(stack: Stack, tmp_path_factory: pytest.TempPathFactory) -> None:
    """컨테이너 로그를 파일로 남긴다. 실패한 실행을 되짚는 자리다."""
    folders = [tmp_path_factory.mktemp("logs")]
    given = os.environ.get(LOGS_ENV)
    if given:
        folders.append(Path(given))
    logs = compose(stack, "logs", "--no-color", "--timestamps", check=False).stdout
    for folder in folders:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "compose.log").write_text(logs, encoding="utf-8")


# ------------------------------ 띄우는 순간 ------------------------------


def test_빈_필수_값이면_compose_config가_종료_1이고_그_값의_이름을_적는다(stack: Stack) -> None:
    template = (stack.directory / ".env").read_text(encoding="utf-8")
    values = env_values(stack.namespace, stack.version, "x" * 8)
    for name in REQUIRED_VALUES:
        # 이름 하나만 비운 .env. 나머지 넷은 채워 둔다.
        empty = tmpfile(stack, {**values, name: ""}, template)
        done = run(
            ["docker", "compose", "-p", stack.project, "--env-file", str(empty), "config"],
            cwd=stack.directory,
            env=clean_environment(),
            check=False,
        )
        assert done.returncode == 1, (name, done.stdout, done.stderr)
        assert name in done.stderr, (name, done.stderr)


def tmpfile(stack: Stack, values: Mapping[str, str], template: str) -> Path:
    target = stack.directory / f".env.{secrets.token_hex(3)}"
    lines = [
        f"{line.partition('=')[0]}={values[line.partition('=')[0]]}"
        if line.partition("=")[0] in values and "=" in line
        else line
        for line in template.splitlines()
    ]
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def test_리랭커_프로필의_config가_종료_0이다(stack: Stack) -> None:
    done = compose(stack, "--profile", "reranker", "config", check=False)

    assert done.returncode == 0, done.stderr
    assert "reranker" in done.stdout


def test_띄우는_명령이_돌아온_직후의_첫_health가_502_없이_200이다(stack: Stack) -> None:
    status, seconds = stack.first_health

    assert status == 200, (status, seconds)


def test_띄우는_명령은_프록시가_TLS로_답한_뒤에_돌아온다(stack: Stack) -> None:
    # 프록시에 건강 검사가 없으면 `up --wait`는 컨테이너가 떴다는 것만 보고 돌아와, 위 시험이
    # nginx가 포트를 여는 속도에 기대게 된다.
    health = {
        str(service["Service"]): service.get("Health")
        for service in json_objects(compose(stack, "ps", "--format", "json").stdout)
    }

    assert health.get("proxy") == "healthy", health


def test_호스트에_열린_포트는_프록시의_443과_관리_포트_둘이다(stack: Stack) -> None:
    published: set[tuple[str, int]] = set()
    for service in json_objects(compose(stack, "ps", "--format", "json").stdout):
        publishers = service.get("Publishers")
        for publisher in _OBJECTS.validate_python(publishers or []):
            port = publisher.get("PublishedPort")
            if isinstance(port, int) and port:
                published.add((str(service["Service"]), port))

    assert published == {("proxy", PUBLISHED_PORT), ("proxy", ADMIN_PORT)}


def test_서버_작업자_프록시_관리자_페이지_임베딩_서버_Qdrant의_1번_프로세스는_root가_아니다(
    stack: Stack,
) -> None:
    for service in NON_ROOT_SERVICES:
        status = compose(
            stack, "exec", "-T", service, "grep", "-E", "^Uid", "/proc/1/status"
        ).stdout
        real_uid = int(status.split()[1])
        assert real_uid != 0, (service, status)


def test_새로_설치하면_컨테이너_일곱이_뜬다(stack: Stack) -> None:
    services = {
        str(service["Service"])
        for service in json_objects(compose(stack, "ps", "--format", "json").stdout)
    }

    assert services == {"proxy", "postgres", "embedding", "qdrant", "server", "admin", "worker"}


def test_비밀_키_칸을_비우면_뜨지_않고_어느_칸인지_말한다(stack: Stack) -> None:
    template = (stack.directory / ".env").read_text(encoding="utf-8")
    values = env_values(stack.namespace, stack.version, "x" * 8)
    empty = tmpfile(stack, {**values, "QDRANT_API_KEY": ""}, template)

    done = run(
        ["docker", "compose", "-p", stack.project, "--env-file", str(empty), "config"],
        cwd=stack.directory,
        env=clean_environment(),
        check=False,
    )

    assert done.returncode == 1, done.stdout
    assert ".env 에 QDRANT_API_KEY 가 없다" in done.stderr, done.stderr


def test_Qdrant는_읽기_전용_루트로_뜨고_포트를_밖에_열지_않는다(
    stack: Stack,
) -> None:
    container = compose(stack, "ps", "-q", "qdrant").stdout.strip()
    facts = run(
        [
            "docker",
            "inspect",
            "-f",
            "{{.HostConfig.ReadonlyRootfs}} {{json .HostConfig.PortBindings}}",
            container,
        ]
    ).stdout.strip()
    touch = compose(stack, "exec", "-T", "qdrant", "bash", "-c", "touch /probe", check=False)

    assert facts in ("true {}", "true null"), facts
    assert touch.returncode != 0
    assert "Read-only file system" in touch.stderr, touch.stderr


# 서버 컨테이너에서 Qdrant에 키 없이 묻는다. 서버와 Qdrant는 같은 안쪽 네트워크에 있다.
UNAUTHORIZED_PROBE: Final = (
    "import urllib.error, urllib.request\n"
    "try:\n"
    "    urllib.request.urlopen('http://qdrant:6333/collections', timeout=10)\n"
    "except urllib.error.HTTPError as error:\n"
    "    print(error.code)\n"
    "else:\n"
    "    print('OPEN')\n"
)


def test_안쪽_네트워크에서_키_없이_물으면_401이고_Qdrant는_통계를_보내지_않는다(
    stack: Stack,
) -> None:
    answer = compose(stack, "exec", "-T", "server", "python", "-c", UNAUTHORIZED_PROBE).stdout

    assert answer.strip() == "401", answer
    assert "Telemetry reporting disabled" in service_logs(stack, "qdrant")


def test_우리_이미지_셋의_번호가_넘긴_번호와_같다(stack: Stack) -> None:
    for target in ("server", "worker"):
        out = run(["docker", "run", "--rm", stack.image(target), "rag-engine", "--version"]).stdout
        assert out.splitlines()[0] == f"rag-engine {stack.version}", (target, out)
    # 관리자 페이지 이미지는 앱이 자기 번호를 내지 않아 이미지 라벨이 번호를 든다.
    label = run(
        [
            "docker", "image", "inspect", "-f",
            '{{index .Config.Labels "org.opencontainers.image.version"}}', stack.image("admin"),
        ]
    ).stdout.strip()  # fmt: skip
    assert label == stack.version, label


# ------------------------------ 검색 ------------------------------


async def test_MCP_검색_결과에_표본_문서의_문장이_들고_서버_정보의_번호가_넘긴_번호와_같다(
    stack: Stack,
) -> None:
    name, version, tools, found = await search(stack)

    assert (name, version) == ("rag-engine", stack.version)
    assert "search" in tools
    results = found["results"]
    assert isinstance(results, list) and results
    # 표본 폴더에 `three_articles.pdf`(admin 18)도 있어 같은 낱말이 든 그 문서가 첫 결과가 될 수
    # 있다. 첫 결과만 보지 않고 결과 가운데 표본 문서(`small_text.pdf`)의 문장이 든 것이 있는지
    # 본다.
    texts = [str(item["text"]) for item in _OBJECTS.validate_python(results)]
    assert any(EXPECTED in text for text in texts), texts


def test_허용하지_않은_이름의_MCP는_421_토큰_없으면_401이다(stack: Stack) -> None:
    initialize = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "e2e", "version": "0"},
            },
        }
    ).encode()
    headers = bearer(stack) | {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    cafile = stack.directory / "tls" / "fullchain.pem"

    allowed, answer_headers, _ = request(
        "POST", "/mcp", host=HOST_NAME, headers=headers, body=initialize, cafile=cafile
    )
    other, _, _ = request(
        "POST", "/mcp", host=OTHER_HOST, headers=headers, body=initialize, cafile=cafile
    )
    no_token, _, _ = request(
        "POST", "/mcp", headers={"Content-Type": "application/json"}, body=b"{}", cafile=cafile
    )

    assert (allowed, other, no_token) == (200, 421, 401)
    assert answer_headers["strict-transport-security"] == "max-age=31536000"


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/docs",
        "/openapi.json",
        "/redoc",
        "/mcp/",
        "/api/v1/other",
        "/api/v1/ingest",
        "/api/v1/admin",
    ],
)
def test_허용_목록_밖_경로는_301_없이_404이다(stack: Stack, path: str) -> None:
    assert get(stack, path, headers=bearer(stack)) == 404


def test_nginx_t_c와_nginx_s_reload_c가_종료_코드_0이다(stack: Stack) -> None:
    checked = compose(
        stack, "exec", "-T", "proxy", "nginx", "-t", "-c", PROXY_MAIN_CONFIG, check=False
    )
    reloaded = compose(
        stack, "exec", "-T", "proxy", "nginx", "-s", "reload", "-c", PROXY_MAIN_CONFIG, check=False
    )

    assert checked.returncode == 0, checked.stderr
    assert reloaded.returncode == 0, reloaded.stderr
    assert until_ready(stack, 30) is not None


# ------------------------------ TLS ------------------------------


def handshake(cafile: Path, port: int, version: ssl.TLSVersion) -> str | None:
    """보안 수준을 낮춘(`SECLEVEL=0`) 클라이언트가 `version` 하나만 내밀어 손을 맺은 버전. 거부되면
    None.

    수준을 낮추지 않으면 OpenSSL 3 클라이언트가 스스로 1.1을 거부해 서버의 설정과 상관없이 이 확인을
    지난다.
    """
    context = ssl.create_default_context(cafile=str(cafile))
    context.set_ciphers("DEFAULT:@SECLEVEL=0")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        context.minimum_version = version
        context.maximum_version = version
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=10) as raw:
            with context.wrap_socket(raw, server_hostname="localhost") as secured:
                return secured.version()
    except (ssl.SSLError, OSError):
        return None


def serve_only(directory: Path, version: ssl.TLSVersion) -> tuple[int, Path, threading.Thread]:
    """대조군. `version` 하나만 받는 서버를 루프백에 띄워 한 번 받는다. 이 클라이언트가 그 버전을
    실제로 내밀 수 있다는 것을 보인다. 못 내밀면 프록시가 거부해도 서버의 설정과 상관없다.

    인증서는 `directory`에 새로 만든다. 스택의 키(`tls/privkey.pem`)는 리눅스에서 `root:101`,
    `0640`이라 시험을 돌리는 사용자가 읽지 못한다. 돌려주는 경로가 이 서버의 인증서다.
    """
    certificate = directory / "control-cert.pem"
    key = directory / "control-key.pem"
    run(
        [
            "openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1",
            "-keyout", str(key), "-out", str(certificate), "-subj", "/CN=localhost",
            "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1",
        ]
    )  # fmt: skip
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.set_ciphers("DEFAULT:@SECLEVEL=0")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        context.minimum_version = version
        context.maximum_version = version
    context.load_cert_chain(str(certificate), str(key))
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    listener.settimeout(15)
    port = listener.getsockname()[1]
    assert isinstance(port, int)

    def accept() -> None:
        try:
            connection, _ = listener.accept()
            with context.wrap_socket(connection, server_side=True):
                pass
        except (ssl.SSLError, OSError):
            pass
        finally:
            listener.close()

    thread = threading.Thread(target=accept, daemon=True)
    thread.start()
    return port, certificate, thread


def test_TLS_1_1만_내밀면_맺지_못하고_1_2와_1_3은_맺는다(stack: Stack, tmp_path: Path) -> None:
    cafile = stack.directory / "tls" / "fullchain.pem"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        old = ssl.TLSVersion.TLSv1_1
    port, control_certificate, thread = serve_only(tmp_path, old)
    control = handshake(control_certificate, port, old)
    thread.join(timeout=20)

    assert control is not None, (
        "대조군: 이 클라이언트가 TLS 1.1을 내밀지 못한다. 확인이 서버와 상관없이 지난다"
    )
    # nginx 쪽 OpenSSL도 기본 보안 수준에서 1.1을 스스로 거절해, `ssl_protocols`에 1.1을 넣은
    # 사본으로도 아래 손 맺기가 거부된다(깨뜨린 사본으로 봤다). 그래서 설정이 정한 버전 목록을 실행
    # 중인 프록시에서 직접 읽어 맞댄다.
    effective = compose(stack, "exec", "-T", "proxy", "nginx", "-T", "-c", PROXY_MAIN_CONFIG)
    protocols = [
        line.strip()
        for line in effective.stdout.splitlines()
        if line.strip().startswith("ssl_protocols")
    ]
    # 리스너가 둘(443과 관리 포트)이라 줄도 둘이다. 둘 다 같은 버전만 받는다.
    assert protocols == ["ssl_protocols TLSv1.2 TLSv1.3;"] * 2, protocols
    for port in (PUBLISHED_PORT, ADMIN_PORT):
        assert handshake(cafile, port, old) is None, port
        assert handshake(cafile, port, ssl.TLSVersion.TLSv1_2) == "TLSv1.2", port
        assert handshake(cafile, port, ssl.TLSVersion.TLSv1_3) == "TLSv1.3", port


# ------------------------------ 올리기와 로그 ------------------------------


def test_2MB_올리기가_202이다(stack: Stack) -> None:
    body, boundary = multipart("big2.pdf", b"%PDF-1.4\n" + b"0" * (2 * 1024 * 1024))
    status, _, _ = request(
        "POST",
        "/api/v1/ingest/documents",
        headers=bearer(stack) | {"Content-Type": f"multipart/form-data; boundary={boundary}"},
        body=body,
        cafile=stack.directory / "tls" / "fullchain.pem",
    )

    assert status == 202


def marked_get(stack: Stack, *, timeout: float = HTTP_TIMEOUT) -> tuple[str, int | None]:
    """질의 문자열에 표지를 실은 GET. 표지와 받은 상태 코드를 돌려준다. 연결 오류는 None이다."""
    marker = "e2e-key-" + secrets.token_hex(6)
    try:
        status = get(
            stack,
            f"/api/v1/admin/documents?key={marker}&limit=1",
            headers=bearer(stack),
            timeout=timeout,
        )
    except OSError:
        status = None
    return marker, status


def test_질의_문자열의_표지가_프록시_로그에_남지_않는다(stack: Stack) -> None:
    marker, status = marked_get(stack)
    time.sleep(1)

    assert status == 200
    assert marker not in service_logs(stack, "proxy")
    assert "/api/v1/admin/documents" in service_logs(stack, "proxy")  # 요청 자체는 로그에 남았다


async def test_임베딩_서버와_PostgreSQL의_로그에_질의와_표본_문서의_글이_없다(stack: Stack) -> None:
    await search(stack)  # 이 시험을 홀로 돌려도 질의가 임베딩 서버를 지난다
    marker = "표지문장" + secrets.token_hex(4)
    script = (
        "import json, sys, urllib.error, urllib.request\n"
        "body = json.dumps({'inputs': [sys.argv[1]], 'normalize': sys.argv[1]},"
        " ensure_ascii=False).encode()\n"
        "request = urllib.request.Request('http://embedding:80/embed', data=body,"
        " headers={'Content-Type': 'application/json'})\n"
        "try:\n"
        "    print(urllib.request.urlopen(request, timeout=30).status)\n"
        "except urllib.error.HTTPError as error:\n"
        "    print(error.code)\n"
    )
    rejected = compose(stack, "exec", "-T", "server", "python", "-c", script, marker)

    # 꼴이 틀린 본문은 거절된다. 거절되지 않은 요청으로 초록이 되지 않게 먼저 본다.
    assert rejected.stdout.strip() == "422", rejected.stdout + rejected.stderr
    needles = (
        QUERY,
        EXPECTED,
        QUERY.encode("unicode_escape").decode(),
        marker,
        marker.encode("unicode_escape").decode(),
    )
    for service in ("embedding", "postgres"):
        log = service_logs(stack, service)
        assert log.strip(), f"{service}의 로그가 비어 있다. 없다는 단언이 빈 로그로 초록이 된다"
        assert [needle for needle in needles if needle in log] == [], service
    for service in ("server", "worker", "proxy"):
        assert stack.token not in service_logs(stack, service), service


# ------------------------------ 관리 포트(관리자 페이지) ------------------------------


def login_body() -> bytes:
    return json.dumps({"name": ADMIN_NAME, "password": "아무-비밀번호-1A!"}).encode()


def test_443으로_보낸_로그인은_404이다(stack: Stack) -> None:
    status, _, _ = request(
        "POST",
        "/api/v1/auth/login",
        headers={"Content-Type": "application/json"},
        body=login_body(),
        cafile=stack.directory / "tls" / "fullchain.pem",
    )

    assert status == 404


def test_관리_포트의_로그인_쿠키로_443의_관리_API를_부르면_401이다(stack: Stack) -> None:
    cookie = log_in(stack)
    path = "/api/v1/admin/documents?limit=1"
    cafile = stack.directory / "tls" / "fullchain.pem"

    on_admin_port, _, _ = admin_request(stack, "GET", path, headers={"Cookie": cookie})
    on_443, _, _ = request("GET", path, headers={"Cookie": cookie}, cafile=cafile)

    # 대조군: 같은 쿠키가 관리 포트에서는 통한다. 443이 쿠키를 지워 401이 된다.
    assert (on_admin_port, on_443) == (200, 401)


@pytest.mark.parametrize("path", ["/mcp", "/health"])
def test_관리_포트의_서버_경로는_404이다(stack: Stack, path: str) -> None:
    status, _, _ = admin_request(stack, "GET", path, headers=bearer(stack))

    assert status == 404


def test_관리_포트의_로그인_경로에_1MiB를_넘는_본문을_보내면_413이다(stack: Stack) -> None:
    body = b"0" * (2 * 1024 * 1024)
    status, _, _ = admin_request(
        stack, "POST", "/api/v1/auth/login", headers={"Content-Type": "application/json"}, body=body
    )

    assert status == 413


def open_partial_upload(stack: Stack, cookie: str) -> ssl.SSLSocket:
    """본문을 다 보내지 않은 올리기 요청 하나를 관리 포트에 열어 두고 그 연결을 돌려준다. 서버가
    본문을 기다리도록 로그인 쿠키를 싣고 multipart의 첫 조각만 보낸다."""
    boundary = "e2e-" + secrets.token_hex(8)
    head = (
        "POST /api/v1/ingest/documents HTTP/1.1\r\n"
        f"Host: {HOST_NAME}\r\nCookie: {cookie}\r\n"
        f"Content-Type: multipart/form-data; boundary={boundary}\r\n"
        "Content-Length: 50000000\r\nConnection: close\r\n\r\n"
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="slow.pdf"\r\n'
        "Content-Type: application/pdf\r\n\r\n%PDF-1.4\n"
    )
    context = ssl.create_default_context(cafile=str(stack.directory / "tls" / "fullchain.pem"))
    raw = socket.create_connection(("127.0.0.1", ADMIN_PORT), timeout=10)
    secured = context.wrap_socket(raw, server_hostname="127.0.0.1")
    secured.sendall(head.encode())
    return secured


def small_upload(stack: Stack, cookie: str) -> int:
    body, boundary = multipart("small.pdf", b"%PDF-1.4\n" + b"0" * 1024)
    status, _, _ = admin_request(
        stack,
        "POST",
        "/api/v1/ingest/documents",
        headers={"Cookie": cookie, "Content-Type": f"multipart/form-data; boundary={boundary}"},
        body=body,
    )
    return status


def test_본문을_다_보내지_않은_올리기_넷을_열어_둔_채_다섯째를_보내면_503이다(stack: Stack) -> None:
    cookie = log_in(stack)
    held: list[ssl.SSLSocket] = []
    try:
        for _ in range(4):
            held.append(open_partial_upload(stack, cookie))
        time.sleep(2)
        for connection in held:
            # 대조군: 넷이 모두 본문을 기다리는 중이다. 이미 답을 받았으면(401 등) 자리가 비어
            # 다섯째가 503이 아니고, 이 시험은 아무것도 보지 못한 채 초록이 될 수 있다.
            connection.settimeout(0.5)
            with pytest.raises(TimeoutError):
                connection.recv(1)
        fifth = small_upload(stack, cookie)
    finally:
        for connection in held:
            connection.close()

    assert fifth == 503
    # 열어 둔 넷을 닫으면 자리가 비어 같은 요청이 받아들여진다.
    deadline = time.monotonic() + 30
    status = 503
    while status == 503 and time.monotonic() < deadline:
        time.sleep(1)
        status = small_upload(stack, cookie)
    assert status == 202, status


def test_로그인과_올리기_뒤에도_관리자_페이지_로그에_비밀번호와_쿠키_값과_파일_내용이_없다(
    stack: Stack,
) -> None:
    cookie = log_in(stack)
    marker = "파일표지" + secrets.token_hex(6)
    body, boundary = multipart("admin-log.pdf", b"%PDF-1.4\n" + marker.encode())
    uploaded, _, _ = admin_request(
        stack,
        "POST",
        "/api/v1/ingest/documents",
        headers={"Cookie": cookie, "Content-Type": f"multipart/form-data; boundary={boundary}"},
        body=body,
    )
    time.sleep(1)
    log = service_logs(stack, "admin")
    cookie_values = [pair.partition("=")[2] for pair in cookie.split("; ")]

    assert uploaded == 202
    assert log.strip(), "admin의 로그가 비어 있다. 없다는 단언이 빈 로그로 초록이 된다"
    needles = [stack.admin_password, marker, *cookie_values]
    assert all(len(needle) >= 8 for needle in needles)  # 짧은 값은 로그와 우연히 겹친다
    assert [needle for needle in needles if needle in log] == []


def test_설치_안내의_서명_키_명령이_종료_0이고_바꾼_뒤에도_로그인과_요청이_된다(
    stack: Stack,
) -> None:
    done = compose(stack, "exec", "-T", "server", "rag-engine", "rotate-signing-key")
    # 도는 서버는 키를 다시 읽으면 길어야 10초 안에 새 키를 쓴다(안내 5절).
    time.sleep(12)
    cookie = log_in(stack)
    status, _, _ = admin_request(
        stack, "GET", "/api/v1/admin/documents?limit=1", headers={"Cookie": cookie}
    )

    assert "서명 키를 바꿨다" in done.stdout, done.stdout
    assert status == 200


# ------------------------------ 서버 폴더의 문서 ------------------------------


class ComposeConfig(BaseModel):
    """`docker compose config --format json`에서 서비스의 볼륨만 읽는다."""

    services: dict[str, dict[str, object]]


def source_mounts(stack: Stack) -> dict[str, dict[str, dict[str, object]]]:
    """서비스마다 컨테이너 안 경로(`target`)로 찾는 볼륨. compose가 풀어 쓴 모양이다."""
    config = ComposeConfig.model_validate_json(compose(stack, "config", "--format", "json").stdout)
    return {
        name: {
            str(volume["target"]): volume
            for volume in _OBJECTS.validate_python(service.get("volumes", []))
        }
        for name, service in config.services.items()
    }


def sync_record(stack: Stack, record_id: str) -> dict[str, object]:
    """원천의 동기화 기록 하나. 끝(`succeeded`나 `failed`)날 때까지 0.5초마다 묻는다."""
    started = time.monotonic()
    while True:
        status, _, body = request(
            "GET",
            f"/api/v1/admin/sources/{SOURCE_NAME}/sync-records/{record_id}",
            headers=bearer(stack),
            cafile=stack.directory / "tls" / "fullchain.pem",
        )
        assert status == 200, body
        record = json_object(body.decode("utf-8"))
        if record["status"] in ("succeeded", "failed"):
            return record
        assert time.monotonic() - started < SYNC_SECONDS, record
        time.sleep(0.5)


def found_in_source(found: dict[str, object]) -> bool:
    """검색 결과에 새 원천의 문서(키가 SOURCE_FILE)의 조각이 있는지."""
    results = found["results"]
    assert isinstance(results, list)
    return any(
        item.get("source") == SOURCE_NAME and item.get("key") == SOURCE_FILE
        for item in _OBJECTS.validate_python(results)
    )


WRITE_PROBE: Final = (
    "import errno\n"
    "try:\n"
    "    open('/sources/write-probe', 'w').close()\n"
    "except OSError as error:\n"
    "    print(errno.errorcode.get(error.errno or 0, str(error.errno)))\n"
    "else:\n"
    "    print('WROTE')\n"
)


async def test_서버_폴더의_문서를_동기화하면_검색에_나오고_컨테이너는_그_폴더에_쓰지_못한다(
    stack: Stack,
) -> None:
    # 서버 폴더(설치 폴더의 sources/) 아래 하위 폴더를 원천으로 만들고 지금 동기화한다.
    # 문서를 넣은 것은 운영자가 서버 기계에서 한 일이고, 컨테이너는 그 폴더를 읽기만 한다.
    cafile = stack.directory / "tls" / "fullchain.pem"
    json_headers = bearer(stack) | {"Content-Type": "application/json"}
    created, _, created_body = request(
        "POST",
        "/api/v1/admin/sources",
        headers=json_headers,
        body=json.dumps(
            {
                "name": SOURCE_NAME,
                "kind": "pull",
                "connector": "server_path",
                "config": {"folder": SOURCE_FOLDER},
            }
        ).encode(),
        cafile=cafile,
    )
    assert created == 201, created_body

    accepted, _, accepted_body = request(
        "POST",
        f"/api/v1/admin/sources/{SOURCE_NAME}/sync",
        headers=json_headers,
        body=b"{}",
        cafile=cafile,
    )
    assert accepted == 202, accepted_body
    record = sync_record(stack, str(json_object(accepted_body.decode("utf-8"))["sync_record_id"]))

    assert record["status"] == "succeeded", record
    # 부모 폴더 바로 아래의 README.txt는 어느 원천에도 들지 않으므로 목록은 파일 하나다.
    assert (record["listed"], record["added"]) == (1, 1), record

    # 색인은 동기화가 끝난 뒤 작업자가 따로 돈다. 새 원천의 문서가 검색에 나올 때까지 기다린다.
    started = time.monotonic()
    while True:
        _, _, _, found = await search(stack)
        if found_in_source(found):
            break
        assert time.monotonic() - started < INDEX_SECONDS, "새 원천의 문서가 검색에 나오지 않는다"
        await asyncio.sleep(2)

    mounts = source_mounts(stack)
    for service in ("server", "worker"):
        mount = mounts[service]["/sources"]
        assert mount["read_only"] is True, (service, mount)
        assert Path(str(mount["source"])).resolve() == (stack.directory / "sources").resolve()
        written = compose(stack, "exec", "-T", service, "python", "-c", WRITE_PROBE)
        assert written.stdout.strip() == "EROFS", (service, written.stdout, written.stderr)
    assert "/sources" not in mounts["migrate"]
    assert not (stack.directory / "sources" / "write-probe").exists()


# ------------------------------ 백업과 복원(볼륨을 모두 지운다) ------------------------------

BACKUP_SCHEDULE_NAME: Final = "daily"
# 일정이 있는 가져오는 원천. 복원이 이 원천을 일시 중지로 돌린다. 문서가 없는 빈 폴더라 동기화가
# 임베딩 서버를 기다리지 않는다.
SCHEDULED_SOURCE_NAME: Final = "scheduled-manuals"
SCHEDULED_FOLDER: Final = "scheduled-manuals"
OPERATOR_ONLY_MODE: Final = "600"
SERVER_UID: Final = "10001"
# 도구를 띄우는 명령의 앞머리(`RAG_PG_TOOLS_PREFIX`, 낱말의 JSON 목록)에 `false`를 주면 `pg_dump`가
# 뜨지 않아 백업이 실패한다. 백업을 일부러 실패시키는 길이다(티켓 16의 Comments).
FAILING_TOOLS_PREFIX: Final = '["false"]'


def backup_args(stack: Stack, template: Sequence[str], name: str = "") -> list[str]:
    """안내의 명령(`template`)에서 `<파일 이름>` 자리를 `name`으로 바꾸고 프로젝트 이름을 더한다."""
    words = [word.replace(FILE_NAME_SLOT, name) for word in template]
    return [*words[:2], "-p", stack.project, *words[2:]]


def backup_run(
    stack: Stack,
    template: Sequence[str],
    name: str = "",
    *,
    check: bool = True,
    timeout: float = COMPOSE_TIMEOUT,
) -> subprocess.CompletedProcess[str]:
    return run(
        backup_args(stack, template, name),
        cwd=stack.directory,
        env=clean_environment(),
        check=check,
        timeout=timeout,
    )


def put_backup(stack: Stack, name: str, source: Path) -> None:
    """안내의 넣기 명령을 친다. 꺼내 둔 파일이 표준 입력으로 들어간다."""
    args = backup_args(stack, BACKUP_PUT_COMMAND, name)
    with source.open("rb") as stream:
        done = subprocess.run(
            args,
            cwd=stack.directory,
            env=clean_environment(),
            stdin=stream,
            capture_output=True,
            check=False,
            timeout=COMPOSE_TIMEOUT,
        )
    if done.returncode != 0:
        raise CommandFailed(
            done.returncode,
            args,
            done.stdout.decode("utf-8", errors="replace"),
            done.stderr.decode("utf-8", errors="replace"),
        )


def backup_folder_modes(stack: Stack) -> dict[str, str]:
    """서버 컨테이너의 `/backups`에 있는 백업 파일과 실패 기록의 모드. 컨테이너 안에서 `stat`으로
    본다."""
    done = compose(stack, "exec", "-T", "server", "sh", "-c", "stat -c '%a %n' /backups/*")
    modes: dict[str, str] = {}
    for line in done.stdout.splitlines():
        mode, _, path = line.strip().partition(" ")
        name = path.rsplit("/", 1)[-1]
        if name.endswith((".backup", ".failed.json")):
            modes[name] = mode
    return modes


async def indexed_chunks(stack: Stack) -> list[tuple[str, str]]:
    """같은 질의(`QUERY`)에 나온 조각의 (조각 식별자, 글)을 순위 순으로."""
    _, _, _, found = await search(stack)
    results = found["results"]
    assert isinstance(results, list)
    return [
        (str(item["chunk_id"]), str(item["text"])) for item in _OBJECTS.validate_python(results)
    ]


def prepare_scheduled_source_and_backup_schedule(stack: Stack) -> None:
    """복원이 손대는 것을 미리 만든다. 일정이 있는 가져오는 원천과 켜진 백업 예약이다."""
    folder = stack.directory / "sources" / SCHEDULED_FOLDER
    folder.mkdir()
    folder.chmod(0o755)
    cafile = stack.directory / "tls" / "fullchain.pem"
    created, _, created_body = request(
        "POST",
        "/api/v1/admin/sources",
        headers=bearer(stack) | {"Content-Type": "application/json"},
        body=json.dumps(
            {
                "name": SCHEDULED_SOURCE_NAME,
                "kind": "pull",
                "connector": "server_path",
                "config": {"folder": SCHEDULED_FOLDER},
                "schedule": "0 3 * * *",
            }
        ).encode(),
        cafile=cafile,
    )
    assert created == 201, created_body
    # 백업 예약은 시스템 관리자의 쿠키 요청에만 열린다.
    scheduled, _, scheduled_body = admin_request(
        stack,
        "POST",
        "/api/v1/admin/backup-schedules",
        headers={"Cookie": log_in(stack), "Content-Type": "application/json"},
        body=json.dumps(
            {"name": BACKUP_SCHEDULE_NAME, "schedule": "0 3 * * *", "retention": 7}
        ).encode(),
    )
    assert scheduled == 201, scheduled_body


async def test_새_서버에_복원하는_차례를_안내_그대로_밟으면_같은_질의에_같은_조각이_나온다(
    stack: Stack,
) -> None:
    # 1. 문서가 든 설치에서 질의의 결과를 적어 두고, 복원이 손댈 원천과 예약을 만든다.
    before = await indexed_chunks(stack)
    assert any(EXPECTED in text for _, text in before), before
    # 예약(매일 03:00)이 시험 도중에 걸리면 작업자가 `daily` 백업을 넣고, 아래의 `backup create`가
    # 그 대기 작업을 대신 맡아 이름이 `-daily.backup`이 된다. 작업자를 멈춘 채로 예약을 만든다.
    compose(stack, "stop", "worker")
    prepare_scheduled_source_and_backup_schedule(stack)

    # 2. 백업 하나를 일부러 실패시킨다. 실패 기록이 남고 표준 출력은 비며 종료 코드가 1이다.
    failing = [*BACKUP_CREATE_UNATTENDED_COMMAND]
    failing[failing.index("server") : failing.index("server")] = [
        "-e",
        f"RAG_PG_TOOLS_PREFIX={FAILING_TOOLS_PREFIX}",
    ]
    failed = backup_run(stack, failing, check=False)
    assert (failed.returncode, failed.stdout) == (1, ""), failed

    # 3. 안내의 명령으로 백업을 만들고 서버 밖으로 꺼낸다. 표준 출력은 이름 한 줄뿐이다.
    created = backup_run(stack, BACKUP_CREATE_UNATTENDED_COMMAND)
    name = created.stdout.strip()
    assert re.fullmatch(r"rag-engine-\d{8}T\d{6}Z-command\.backup", name), created.stdout
    listed = backup_run(stack, BACKUP_LIST_COMMAND)
    assert f"{name}\t" in listed.stdout and "complete" in listed.stdout, listed.stdout
    modes = backup_folder_modes(stack)
    assert name in modes and any(key.endswith(".failed.json") for key in modes), modes
    assert set(modes.values()) == {OPERATOR_ONLY_MODE}, modes
    backup_run(stack, BACKUP_EJECT_COMMAND, name)
    ejected = stack.directory / name
    assert ejected.is_file() and ejected.stat().st_size > 0

    # 4. 볼륨을 모두 지운다. 서버 기계가 사라진 것과 같다. 설치 폴더의 파일(`.env`, `tls/`,
    # `models/`, `sources/`)과 꺼낸 백업만 남는다.
    compose(stack, "down", "-v", "--remove-orphans", timeout=UP_TIMEOUT)
    left = run(
        ["docker", "volume", "ls", "-q", "--filter", f"name={stack.project}_"]
    ).stdout.strip()
    assert left == "", left

    # 5. 여기서부터 안내의 "새 서버에 복원하는 차례"를 글자 그대로 밟는다. 데이터베이스를 띄우기
    # 전에 복원 명령을 치면 데이터베이스를 먼저 띄우라는 글과 종료 코드 1이 나온다.
    early = backup_run(stack, BACKUP_RESTORE_UNATTENDED_COMMAND, name, check=False)
    assert early.returncode == 1, early
    assert " ".join(DATABASE_ONLY_UP_COMMAND[1:]) in early.stderr, early.stderr

    backup_run(stack, DATABASE_ONLY_UP_COMMAND, timeout=UP_TIMEOUT)
    put_backup(stack, name, ejected)
    mode_and_owner = backup_run(
        stack,
        ("docker", "compose", "run", "--rm", "--no-deps", "-T", "--entrypoint", "stat", "server",
         "-c", "%a %u", f"/backups/{FILE_NAME_SLOT}"),
        name,
    )  # fmt: skip
    assert mode_and_owner.stdout.strip() == f"{OPERATOR_ONLY_MODE} {SERVER_UID}", mode_and_owner

    restored = backup_run(stack, BACKUP_RESTORE_UNATTENDED_COMMAND, name, timeout=UP_TIMEOUT)
    checklist = restored.stdout
    assert "확인할 것:" in checklist, restored
    assert SCHEDULED_SOURCE_NAME in checklist and BACKUP_SCHEDULE_NAME in checklist, checklist
    assert " ".join(ROTATE_SIGNING_KEY_COMMAND[1:]) in checklist, checklist

    backup_run(stack, ALL_UP_COMMAND, timeout=UP_TIMEOUT)
    assert until_ready(stack, 120) is not None

    # 6. 같은 질의에 같은 조각이 나오고, 백업하기 전에 만든 계정으로 로그인이 되며, 복원이 원천을
    # 멈추고 예약을 꺼 두었다. 백업에는 검색 사본이 없어 작업자가 채울 때까지 검색이 오류로 답한다.
    with timed("백업을 복원한 뒤 검색 사본을 채움"):
        assert await first_answer(stack, COPY_FILL_SECONDS) == before
    cookie = log_in(stack)
    status, _, body = admin_request(
        stack, "GET", "/api/v1/admin/backup-schedules", headers={"Cookie": cookie}
    )
    assert status == 200, body
    schedules = _OBJECTS.validate_python(json_object(body.decode("utf-8"))["backup_schedules"])
    assert {item["name"]: item["enabled"] for item in schedules} == {BACKUP_SCHEDULE_NAME: False}
    status, _, body = request(
        "GET",
        f"/api/v1/admin/sources/{SCHEDULED_SOURCE_NAME}",
        headers=bearer(stack),
        cafile=stack.directory / "tls" / "fullchain.pem",
    )
    assert status == 200, body
    assert json_object(body.decode("utf-8"))["paused"] is True


# ------------------------------ 검색 사본(Qdrant)의 장면 ------------------------------
#
# ADR 0046의 수락 장면 가운데 컨테이너를 모두 띄워야 보이는 것이다. 복원해 되살린 스택에서 돈다.

# 사본을 채우거나 밀린 것을 반영하기를 기다리는 상한. 작업자는 5초마다 밀린 표시를 훑고 1분마다
# 컬렉션의 목록을 견주므로 그 둘에 느린 러너의 몫을 얹었다.
COPY_FILL_SECONDS: Final = 300.0
DOCX_CONTENT_TYPE: Final = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
# 작업자를 강제로 끄는 장면이 `.env`에 적는 작업 담당 기록의 기한(초). 기본값(600초)이면 꺼진
# 작업자의 작업을 다른 작업자가 10분 뒤에야 되찾는다.
SHORT_LEASE_SECONDS: Final = 30
# 작업자를 끄는 장면의 문서. 문단 하나가 조각 하나 안팎이라 임베딩에 수십 초가 걸려, 작업이 도는
# 동안 끌 수 있다(조각 수는 장면이 본다).
LONG_DOCUMENT_PARAGRAPHS: Final = 80
LONG_DOCUMENT_MINIMUM_CHUNKS: Final = 20


async def answer(stack: Stack, query: str) -> list[tuple[str, str]] | None:
    """`query`에 나온 조각의 (조각 식별자, 글)을 순위 순으로 낸다. 도구가 오류로 답하면 None이다."""
    _, _, _, found = await call_search(stack, query, port=PUBLISHED_PORT)
    if isinstance(found, str):
        return None
    return [
        (str(item["chunk_id"]), str(item["text"]))
        for item in _OBJECTS.validate_python(found["results"])
    ]


async def first_answer(stack: Stack, limit: float) -> list[tuple[str, str]]:
    """`QUERY`의 검색이 처음으로 오류 없이 답할 때의 조각. 사본을 덜 채운 지식베이스의 검색은
    오류이므로, 오류가 아닌 첫 답이 곧 다 채운 뒤의 답이다. 덜 찬 채 답하면 앞의 결과와 달라진다."""
    started = time.monotonic()
    while True:
        found = await answer(stack, QUERY)
        if found is not None:
            return found
        assert time.monotonic() - started < limit, "검색이 오류로만 답한다"
        await asyncio.sleep(2)


async def until_found(stack: Stack, query: str, sentence: str, limit: float) -> None:
    """`query`의 결과에 `sentence`가 든 조각이 나올 때까지 묻는다. 오류 답은 다시 묻는다."""
    started = time.monotonic()
    while True:
        found = await answer(stack, query)
        if found is not None and any(sentence in text for _, text in found):
            return
        assert time.monotonic() - started < limit, (sentence, found)
        await asyncio.sleep(2)


def upload_docx(stack: Stack, key: str, *paragraphs: str) -> str:
    """수집 API로 DOCX 하나를 올리고 색인 작업의 식별자를 낸다."""
    # 제목이 파일 이름과 같으면 뒤의 브라우저 장면이 결과 카드에서 같은 글을 둘 찾는다.
    heading = key.removesuffix(".docx") + " 문서"
    body, boundary = multipart(key, docx_bytes(heading, *paragraphs), DOCX_CONTENT_TYPE)
    status, _, answered = request(
        "POST",
        "/api/v1/ingest/documents",
        headers=bearer(stack) | {"Content-Type": f"multipart/form-data; boundary={boundary}"},
        body=body,
        cafile=stack.directory / "tls" / "fullchain.pem",
    )
    assert status == 202, answered
    return str(json_object(answered.decode("utf-8"))["job_id"])


def admin_json(stack: Stack, path: str) -> dict[str, object]:
    """443의 관리 API를 인증 토큰으로 읽는다."""
    status, _, body = request(
        "GET", path, headers=bearer(stack), cafile=stack.directory / "tls" / "fullchain.pem"
    )
    assert status == 200, (path, status, body)
    return json_object(body.decode("utf-8"))


def overall_status(stack: Stack, key: str) -> str:
    listed = admin_json(stack, f"/api/v1/admin/documents?key={key}")
    documents = _OBJECTS.validate_python(listed["documents"])
    assert len(documents) == 1, documents
    return str(documents[0]["overall_status"])


def job_status(stack: Stack, job_id: str) -> str:
    found = admin_json(stack, f"/api/v1/admin/jobs/{job_id}")["job"]
    return str(_OBJECT.validate_python(found)["status"])


def search_test_cause(stack: Stack, query: str) -> str:
    """관리 API의 검색 시험이 503에 싣는 까닭. MCP 도구의 오류에는 까닭이 실리지 않는다."""
    listed = admin_json(stack, "/api/v1/admin/knowledge-bases")
    knowledge_bases = _OBJECTS.validate_python(listed["knowledge_bases"])
    assert len(knowledge_bases) == 1, knowledge_bases
    body = json.dumps({"query": query, "knowledge_base": str(knowledge_bases[0]["id"])})
    status, _, answered = request(
        "POST",
        "/api/v1/admin/search",
        headers={**bearer(stack), "Content-Type": "application/json"},
        body=body.encode("utf-8"),
        cafile=stack.directory / "tls" / "fullchain.pem",
    )
    assert status == 503, (status, answered)
    return str(json_object(answered.decode("utf-8"))["cause"])


async def until_nothing_waits(stack: Stack, limit: float) -> None:
    """'대기'나 '수집 중'인 문서가 없을 때까지 기다린다. 검색 사본에 밀린 것이 남아 있으면 그 문서는
    '수집 중'이라, 이 뒤의 검색 결과는 반영이 끝난 것이다."""
    path = "/api/v1/admin/documents?overall_status=waiting&overall_status=ingesting&limit=1"
    started = time.monotonic()
    while (total := admin_json(stack, path)["total"]) != 0:
        assert time.monotonic() - started < limit, total
        await asyncio.sleep(2)


async def until_job(stack: Stack, job_id: str, expected: str, limit: float) -> None:
    started = time.monotonic()
    while (status := job_status(stack, job_id)) != expected:
        assert status != "failed", admin_json(stack, f"/api/v1/admin/jobs/{job_id}")
        assert time.monotonic() - started < limit, (job_id, status)
        await asyncio.sleep(0.5)


async def until_status(stack: Stack, key: str, expected: str, limit: float) -> None:
    started = time.monotonic()
    while (status := overall_status(stack, key)) != expected:
        assert time.monotonic() - started < limit, (key, status)
        await asyncio.sleep(1)


def marked_sentence(topic: str) -> tuple[str, str, str]:
    """장면의 문서 하나를 (파일 이름, 문장, 질의)로 낸다. 다른 문서와 겹치지 않는 번호를 넣는다."""
    code = secrets.token_hex(3)
    return (
        f"e2e-{code}.docx",
        f"{topic} 규정 번호 {code}는 매달 첫째 월요일에 담당자가 확인한다",
        f"{topic} 규정 번호 {code}",
    )


async def test_문서_셋을_올리면_검색에_나온다(stack: Stack) -> None:
    documents = [marked_sentence(topic) for topic in ("소방 점검", "차량 관리", "사무용품 신청")]
    with timed("문서 셋을 올리면 검색에 나온다"):
        for key, sentence, _ in documents:
            upload_docx(stack, key, sentence)
        for _, sentence, query in documents:
            await until_found(stack, query, sentence, INDEX_SECONDS)


async def test_Qdrant를_멈추고_올린_문서는_수집_중이다가_다시_띄우면_저절로_검색에_나온다(
    stack: Stack,
) -> None:
    key, sentence, query = marked_sentence("지게차 점검")
    with timed("Qdrant를 멈추고 올렸다가 다시 띄움"):
        compose(stack, "stop", "qdrant")
        try:
            job_id = upload_docx(stack, key, sentence)
            # 작업은 성공으로 끝나고 사본에는 아직 없다. 그래야 뒤의 검색이 작업의 재시도가 아니라
            # 작업자의 반영 반복이 넣은 것을 본다.
            await until_job(stack, job_id, "succeeded", INDEX_SECONDS)
            stopped_status = overall_status(stack, key)
            _, _, _, stopped_answer = await call_search(stack, query, port=PUBLISHED_PORT)
            stopped_cause = search_test_cause(stack, query)
        finally:
            compose(stack, "start", "qdrant")
        assert stopped_status == "ingesting"
        assert isinstance(stopped_answer, str), stopped_answer
        assert json_object(stopped_answer)["code"] == "search_unavailable", stopped_answer
        assert stopped_cause == "qdrant_unreachable"
        await until_found(stack, query, sentence, COPY_FILL_SECONDS)
        await until_status(stack, key, "indexed", COPY_FILL_SECONDS)


async def test_Qdrant의_자료를_지우고_다시_띄우면_저절로_채우고_같은_조각이_나온다(
    stack: Stack,
) -> None:
    # 밀린 반영이 남은 채 적으면 다시 채운 뒤에는 그 문서가 더 나와 달라진다.
    await until_nothing_waits(stack, COPY_FILL_SECONDS)
    before = await first_answer(stack, COPY_FILL_SECONDS)
    assert before
    with timed("Qdrant의 자료를 지우고 다시 채움"):
        compose(stack, "rm", "-sf", "qdrant")
        try:
            run(["docker", "volume", "rm", f"{stack.project}_qdrant"])
        finally:
            compose(stack, "up", "-d", "--wait", "--no-deps", "qdrant", timeout=UP_TIMEOUT)
        # 사본을 다시 채우면 점수가 같은 조각의 차례 따위가 달라질 수 있어(ADR 0046의 수락 장면 5)
        # 같은 조각이 나오는지만 본다.
        after = await first_answer(stack, COPY_FILL_SECONDS)
        assert sorted(after) == sorted(before)


# 조각 표와 검색 사본의 조각을 견주는 프로브. 서버 컨테이너에서 제품의 코드를 쓰지 않고 읽는다.
COPY_COMPARE_PROBE: Final = """\
import hashlib, json, os, sys, urllib.request
import psycopg

with psycopg.connect(os.environ["RAG_DATABASE_URL"]) as connection:
    database = connection.execute("SELECT current_database()").fetchone()[0]
    marks = connection.execute("SELECT count(*) FROM search_copy_marks").fetchone()[0]
    copies = connection.execute(
        "SELECT v.id, c.copy_id FROM index_versions v JOIN search_copies c"
        " ON c.index_version_id = v.id WHERE v.status = 'current'"
    ).fetchall()
    prefix = "rag_" + hashlib.sha256(database.encode()).hexdigest()[:8] + "_"
    missing, extra, total = 0, 0, 0
    for version_id, copy_id in copies:
        rows = connection.execute(
            "SELECT id, document_id FROM chunks WHERE index_version_id = %s", (version_id,)
        ).fetchall()
        stored = {(str(chunk), str(document)) for chunk, document in rows}
        url = f"{os.environ['RAG_QDRANT_URL']}/collections/{prefix}{copy_id.hex}/points/scroll"
        copied, offset = set(), None
        while True:
            body = {"limit": 1000, "with_payload": True, "with_vector": False}
            if offset is not None:
                body["offset"] = offset
            asked = urllib.request.Request(
                url,
                data=json.dumps(body).encode(),
                headers={
                    "api-key": os.environ["RAG_QDRANT_API_KEY"],
                    "Content-Type": "application/json",
                },
            )
            result = json.load(urllib.request.urlopen(asked, timeout=60))["result"]
            copied |= {(p["id"], p["payload"]["document"]) for p in result["points"]}
            offset = result["next_page_offset"]
            if offset is None:
                break
        missing += len(stored - copied)
        extra += len(copied - stored)
        total += len(stored)
    long_document = connection.execute(
        "SELECT count(*) FROM chunks c JOIN documents d ON d.id = c.document_id"
        " JOIN index_versions v ON v.id = c.index_version_id"
        " WHERE d.key = %s AND v.status = 'current'",
        (sys.argv[1],),
    ).fetchone()[0]
print(
    json.dumps(
        {
            "marks": marks,
            "missing": missing,
            "extra": extra,
            "chunks": total,
            "long_document": long_document,
        }
    )
)
"""


def copy_difference(stack: Stack, key: str) -> dict[str, int]:
    """조각 표와 사본의 차이와, 파일 이름이 `key`인 문서의 조각 수."""
    done = compose(stack, "exec", "-T", "server", "python", "-c", COPY_COMPARE_PROBE, key)
    return TypeAdapter(dict[str, int]).validate_json(done.stdout)


async def test_색인_도중_작업자를_강제로_꺼도_다시_뜬_뒤_조각_표와_사본이_같다(
    stack: Stack,
) -> None:
    key, sentence, query = marked_sentence("보일러 정비")
    # 문단마다 글이 달라야 조각이 저마다 다르다.
    paragraphs = [
        f"{index}번째 항목. " + " ".join(f"점검{index}-{word}" for word in range(60))
        for index in range(LONG_DOCUMENT_PARAGRAPHS)
    ]
    env_file = stack.directory / ".env"
    original = env_file.read_text(encoding="utf-8")
    with timed("색인 도중 작업자를 강제로 끔"):
        try:
            env_file.write_text(
                f"{original}\nRAG_JOB_LEASE_SECONDS={SHORT_LEASE_SECONDS}\n", encoding="utf-8"
            )
            compose(stack, "up", "-d", "--no-deps", "worker", timeout=UP_TIMEOUT)
            job_id = upload_docx(stack, key, sentence, *paragraphs)
            await until_job(stack, job_id, "running", INDEX_SECONDS)
            await asyncio.sleep(3)
            compose(stack, "kill", "worker")
            status_after_kill = job_status(stack, job_id)
            compose(stack, "up", "-d", "--no-deps", "worker", timeout=UP_TIMEOUT)
            await until_job(stack, job_id, "succeeded", INDEX_SECONDS)
            await until_status(stack, key, "indexed", COPY_FILL_SECONDS)
        finally:
            env_file.write_text(original, encoding="utf-8")
            compose(stack, "up", "-d", "--no-deps", "worker", timeout=UP_TIMEOUT)
    difference = copy_difference(stack, key)

    # 대조군: 끈 때에 작업이 끝나 있지 않았다. 끝난 뒤에 껐으면 아무것도 보지 못한다.
    assert status_after_kill == "running", status_after_kill
    # 긴 문서의 조각만 센다. 조각이 몇 개뿐이면 작업이 도는 동안 끌 틈이 없다.
    assert difference["long_document"] >= LONG_DOCUMENT_MINIMUM_CHUNKS, difference
    mismatched = (difference["marks"], difference["missing"], difference["extra"])
    assert mismatched == (0, 0, 0), difference
    await until_found(stack, query, sentence, COPY_FILL_SECONDS)


# ------------------------------ 되살아나는 것(서버를 건드린다) ------------------------------


def test_서버_프로세스를_죽이면_컨테이너가_다시_떠_15초_안에_200이다(stack: Stack) -> None:
    before = int(container_fact(stack, "server", RESTART_COUNT))
    # 컨테이너 안에서 1번 프로세스(tini)를 뺀 모든 프로세스를 죽인다. `docker kill`은 사람이 멈춘
    # 것으로 남아 재시작 정책이 돌지 않는다.
    compose(
        stack, "exec", "-T", "server", "python", "-c",
        "import os, signal; os.kill(-1, signal.SIGKILL)", check=False,
    )  # fmt: skip
    seconds = until_ready(stack, RECOVERY_SECONDS)

    # 재시작 정책이 실제로 다시 띄웠다.
    assert int(container_fact(stack, "server", RESTART_COUNT)) > before
    assert seconds is not None and seconds <= RECOVERY_SECONDS, seconds


def occupy(stack: Stack, address: str, names: list[str]) -> bool:
    """서버가 비운 주소를 다른 컨테이너가 차지하게 한다. 띄운 컨테이너의 이름을 `names`에 더하고, 그
    주소를 받은 컨테이너가 있으면 참이다. 비운 주소가 여럿이면 하나만 띄운 컨테이너가 다른 주소를
    받으므로 옛 주소를 받은 컨테이너가 나올 때까지 여덟 개까지 띄운다."""
    for index in range(8):
        name = f"{stack.project}-holder-{index}"
        run(
            ["docker", "run", "-d", "--rm", "--name", name, "--network", f"{stack.project}_default",
             stack.image("server"), "sleep", "300"]
        )  # fmt: skip
        names.append(name)
        if run(["docker", "inspect", "-f", ADDRESS, name]).stdout.strip() == address:
            return True
    return False


def test_옛_주소를_다른_컨테이너가_차지한_채_서버_컨테이너를_다시_만들어도_15초_안에_200이다(
    stack: Stack,
) -> None:
    # 옛 주소가 비어 있으면 새 컨테이너가 같은 주소를 받을 수 있어, 이름을 시작할 때만 푸는 설정도
    # 이 확인을 지난다. 그래서 옛 주소를 차지하게 한다.
    old = container_fact(stack, "server", ADDRESS)
    compose(stack, "rm", "-sf", "server")
    holders: list[str] = []
    try:
        taken = occupy(stack, old, holders)
        compose(stack, "up", "-d", "--no-deps", "--wait", "server")
        seconds = until_ready(stack, RECOVERY_SECONDS)
        moved = container_fact(stack, "server", ADDRESS) != old
    finally:
        if holders:
            run(["docker", "rm", "-f", *holders], check=False)
        # 도우미를 띄우다 실패해 서버를 올리지 못한 채 끝나도 뒤의 시험이 서버가 있는 스택에서 돈다.
        # 정상 경로에서는 이미 떠 있어 아무것도 바꾸지 않는다.
        compose(stack, "up", "-d", "--no-deps", "--wait", "server", check=False)

    assert taken, "대조군: 옛 주소를 다른 컨테이너가 차지하지 못했다"
    assert moved
    assert seconds is not None and seconds <= RECOVERY_SECONDS, seconds


def test_서버가_멈춘_동안에도_질의_문자열의_표지가_프록시_로그에_남지_않는다(stack: Stack) -> None:
    compose(stack, "stop", "server")
    try:
        time.sleep(8)  # 서버의 이름이 DNS에서 빠질 때까지 기다린다
        marker, status = marked_get(stack, timeout=STOPPED_SERVER_TIMEOUT)
        time.sleep(1)
        log = service_logs(stack, "proxy")
    finally:
        compose(stack, "start", "server")
        assert until_ready(stack, 60) is not None

    assert status in (502, 503, 504), status  # 서버가 멈춘 동안의 요청이 실제로 오류가 됐다
    assert marker not in log


def test_서버가_멈춘_동안에도_질의_문자열의_표지가_관리자_페이지_로그에_남지_않는다(
    stack: Stack,
) -> None:
    cookie = log_in(stack)
    compose(stack, "stop", "server")
    try:
        time.sleep(8)  # 서버의 이름이 DNS에서 빠질 때까지 기다린다
        marker = "e2e-key-" + secrets.token_hex(6)
        try:
            status: int | None = admin_request(
                stack,
                "GET",
                f"/api/v1/admin/documents?key={marker}&limit=1",
                headers={"Cookie": cookie},
                timeout=STOPPED_SERVER_TIMEOUT,
            )[0]
        except OSError:
            status = None
        time.sleep(1)
        log = service_logs(stack, "admin")
    finally:
        compose(stack, "start", "server")
        assert until_ready(stack, 60) is not None

    assert status in (500, 502, 503, 504), status  # 서버가 멈춘 동안의 요청이 실제로 오류가 됐다
    assert "Failed to proxy" in log  # 중계 실패 줄이 남았다. 그 줄에서 질의 문자열을 지웠다
    assert marker not in log


# ------------------------------ API 포트의 번호와 여는 주소, 읽기 토큰 -------------------------


def refused(port: int) -> bool:
    """서버 기계의 그 번호에 붙으면 거부되는가. 거부가 아닌 오류는 그대로 올린다."""
    try:
        with socket.create_connection((LOOPBACK, port), timeout=5):
            return False
    except ConnectionRefusedError:
        return True


_PORTS: Final = TypeAdapter(dict[str, list[dict[str, str]] | None])


def proxy_bindings(stack: Stack) -> dict[str, list[tuple[str, str]]]:
    """docker가 프록시 컨테이너에 열어 둔 포트. 컨테이너 안의 번호마다 호스트의 (여는 주소, 번호)를
    적는다. 호스트에 열지 않은 번호는 뺀다."""
    answer = container_fact(stack, "proxy", "{{json .NetworkSettings.Ports}}")
    return {
        inner: sorted((binding["HostIp"], binding["HostPort"]) for binding in bindings)
        for inner, bindings in _PORTS.validate_json(answer).items()
        if bindings
    }


def issue_reader_token(stack: Stack, name: str) -> str:
    """설치 안내의 명령으로 읽기 토큰을 만든다. 표준 출력은 토큰 한 줄뿐이어야 한다. 토큰은 실패
    글과 로그에 싣지 않는다."""
    command = [name if part == TOKEN_NAME_SLOT else part for part in CREATE_READER_TOKEN_COMMAND]
    done = backup_run(stack, command, check=False)
    code, lines = done.returncode, done.stdout.splitlines()
    count = len(lines)
    if code != 0 or count != 1:
        pytest.fail(
            f"읽기 토큰을 받지 못했다. 종료 코드 {code}, 표준 출력 {count}줄\n{done.stderr}"
        )
    return lines[0]


async def test_API_포트를_9443으로_닫아_적으면_443은_거부되고_읽기_토큰으로_거기서_검색된다(
    stack: Stack,
) -> None:
    env_file = stack.directory / ".env"
    original = env_file.read_text(encoding="utf-8")
    name = "e2e-reader-" + secrets.token_hex(3)
    with timed("API 포트를 옮겨 닫음"):
        try:
            # 원본 끝에 개행이 없어도 앞 줄에 붙지 않도록 줄을 먼저 바꾼다.
            env_file.write_text(
                f"{original}\nRAG_ENGINE_API_PORT={CUSTOM_API_PORT}\n"
                f"RAG_ENGINE_API_BIND={LOOPBACK}\n",
                encoding="utf-8",
            )
            backup_run(stack, ALL_UP_COMMAND, timeout=UP_TIMEOUT)
            assert until_ready(stack, 120, port=CUSTOM_API_PORT) is not None
            health = get(stack, "/health", host="localhost", port=CUSTOM_API_PORT)
            old_port_refused = refused(PUBLISHED_PORT)
            bindings = proxy_bindings(stack)
            reader = replace(stack, token=issue_reader_token(stack, name))
            _, _, _, found = await search(reader, port=CUSTOM_API_PORT)
            # 다시 띄우면 서버 컨테이너가 새로 생기므로 로그는 되돌리기 전에 본다.
            logs = {
                service: service_logs(reader, service) for service in ("server", "worker", "proxy")
            }
            # 실패 글에 로그와 토큰이 실리지 않게 서비스 이름만 남긴다.
            silent = [service for service, log in logs.items() if not log.strip()]
            leaked = [service for service, log in logs.items() if reader.token in log]
            del logs
        finally:
            env_file.write_text(original, encoding="utf-8")
            backup_run(stack, ALL_UP_COMMAND, timeout=UP_TIMEOUT)
        assert until_ready(stack, 120) is not None
        restored_bindings = proxy_bindings(stack)

    assert health == 200
    assert old_port_refused
    # 열쇠는 컨테이너 안에서 듣는 번호다. 8443이 API 포트, 9443이 관리 포트다(compose.yaml).
    assert bindings == {
        "8443/tcp": [(LOOPBACK, str(CUSTOM_API_PORT))],
        "9443/tcp": [(ALL_ADDRESSES, str(ADMIN_PORT))],
    }
    results = _OBJECTS.validate_python(found["results"])
    assert any(EXPECTED in str(item["text"]) for item in results), results
    assert silent == [], "로그가 비면 토큰이 없다는 단언이 헛되이 통과한다"
    assert leaked == []
    # 두 설정을 지우면 다시 모든 주소의 443에서 열린다.
    assert restored_bindings == {
        "8443/tcp": [(ALL_ADDRESSES, str(PUBLISHED_PORT))],
        "9443/tcp": [(ALL_ADDRESSES, str(ADMIN_PORT))],
    }


# ------------------------------ 일부러 깨뜨린 설치의 장면(진단 묶음) ------------------------------
#
# 장면마다 묶음을 만들어 안내의 `docker compose cp`로 꺼내고, 꺼낸 묶음의 `checks`에서 기대한 점검의
# 상태와 결과 코드를 본다(명세 "단독 compose 시험"). 갈래와 원인 문장은 보지 않는다. 문장은 단위
# 시험이 본다. 사실 칸은 "색인 버전이 설정과 다름" 하나에서만 본다.
#
# 어느 쪽으로 되돌리나(티켓 15의 정함). 이미 떠 있는 스택에서 되돌릴 수 있는 장면 넷은 이 스택에서
# 깨뜨리고 장면 안의 `finally`로 되돌린다. 브라우저 시험이 그 뒤에 돌므로 되돌림이 틀리면 거기서
# 드러난다. 되돌릴 수 없는 것(마이그레이션을 돌리기 전, 문서를 넣기 전, 모델 폴더가 쓸 수 없는 채로
# 처음 뜨는 것)은 브라우저 시험 뒤에 둘째 설치(프로젝트 이름만 다른 같은 폴더)로 보인다.

BUNDLE_NAME_PATTERN: Final = r"rag-engine-diag-\d{8}T\d{6}Z-(screen|command)\.json"
DIAGNOSTIC_CREATE_PATH: Final = "/api/v1/admin/diagnostic-bundles"
# 명령은 이 시간까지 점검을 기다린다(300초). 그 한도에 닿아도 돌아오게 여유를 둔다.
DIAG_COMMAND_SECONDS: Final = 360.0
# 원천 폴더 장면이 만드는 원천과 그 폴더. 폴더는 장면이 만들고 지우고 다시 만든다.
VANISHING_FOLDER: Final = "vanishing-manuals"
# 색인 버전 장면이 `.env`에 더하는 임베딩 모델 이름. 임베딩 서버가 올린 모델(`BAAI/bge-m3`)과
# 다르다.
RENAMED_EMBEDDING_MODEL: Final = "e2e/renamed-embedding-model"


@contextlib.contextmanager
def timed(scene: str) -> Generator[None]:
    """장면이 걸린 초를 표준 오류에 한 줄로 남긴다. CI 시간 한도를 셀 때 읽는다(티켓 15)."""
    started = time.monotonic()
    try:
        yield
    finally:
        print(
            f"SCENE-SECONDS {scene} {time.monotonic() - started:.1f}", file=sys.stderr, flush=True
        )


def unattended(template: Sequence[str]) -> list[str]:
    """안내의 `run` 명령에 터미널 없이 치는 `-T`를 더한다(`run`이 아닌 명령은 그대로)."""
    words = list(template)
    if words[2:3] == ["run"]:
        words.insert(words.index("--no-deps") + 1, "-T")
    return words


def secrets_of(stack: Stack) -> list[str]:
    """꺼낸 묶음에 글로 들어 있으면 안 되는 이 실행의 비밀. 데이터베이스 비밀번호와 인증 토큰과 첫
    계정의 비밀번호다."""
    env = (stack.directory / ".env").read_text(encoding="utf-8")
    password = next(
        (
            line.partition("=")[2]
            for line in env.splitlines()
            if line.startswith("POSTGRES_PASSWORD=")
        ),
        "",
    )
    # 둘째 설치는 인증 토큰을 발급하지 않아 `stack.token`이 빈 문자열이고, 그 설치의 묶음에서는 이
    # 비밀을 거를 수 없다(아래 `if value`가 뺀다). 토큰은 주 스택의 장면에서만 본다.
    found = [password, stack.token, stack.admin_password]
    assert found[0], "`.env`에 데이터베이스 비밀번호가 없다"
    return [value for value in found if value]


def eject_bundle(stack: Stack, name: str) -> dict[str, object]:
    """안내의 `docker compose cp`로 묶음을 꺼내 읽는다. 이 실행의 비밀이 글로 들어 있지 않은지도
    본다(명세 "단독 compose 시험")."""
    backup_run(stack, DIAG_EJECT_COMMAND, name)
    text = (stack.directory / name).read_text(encoding="utf-8")
    for secret in secrets_of(stack):
        assert secret not in text, f"꺼낸 묶음 {name}에 비밀이 글로 들어 있다"
    return json_object(text)


def create_by_command(stack: Stack) -> str:
    """안내의 명령으로 묶음을 만들고 `diag list`에도 나오는지 본 뒤 그 이름을 낸다. 표준 출력은 이름
    한 줄이다."""
    created = backup_run(stack, unattended(DIAG_CREATE_COMMAND), timeout=DIAG_COMMAND_SECONDS)
    name = created.stdout.strip()
    assert re.fullmatch(BUNDLE_NAME_PATTERN, name) and name.endswith("-command.json"), created
    listed = backup_run(stack, unattended(DIAG_LIST_COMMAND))
    assert name in listed.stdout, listed.stdout
    return name


def bundle_by_command(stack: Stack) -> dict[str, object]:
    """안내의 명령으로 묶음을 만들어 꺼낸다. 서버 컨테이너가 있는 설치의 꺼내기다."""
    bundle = eject_bundle(stack, create_by_command(stack))
    assert bundle["created_via"] == "command", bundle
    return bundle


def bundle_by_command_in_two_steps(stack: Stack) -> dict[str, object]:
    """서버 컨테이너가 없는 설치의 꺼내기. 첫 `cp`가 `no container found`로 실패하는 것을 보고,
    `docker compose up --no-start --no-deps server`로 컨테이너만 만든 뒤 다시 꺼낸다(명세 "꺼내는
    길")."""
    name = create_by_command(stack)
    early = backup_run(stack, DIAG_EJECT_COMMAND, name, check=False)
    assert early.returncode != 0 and "no container found" in early.stderr, early
    backup_run(stack, DIAG_CONTAINER_CREATE_COMMAND)
    bundle = eject_bundle(stack, name)
    assert bundle["created_via"] == "command", bundle
    return bundle


def bundle_by_screen(stack: Stack) -> dict[str, object]:
    """관리 포트로 로그인해 생성 경로를 부르고(화면의 경로), 만든 묶음을 안내의 명령으로 꺼낸다."""
    status, _, body = admin_request(
        stack,
        "POST",
        DIAGNOSTIC_CREATE_PATH,
        headers={"Cookie": log_in(stack)},
        timeout=60,
    )
    assert status == 201, body
    created = json_object(body.decode("utf-8"))
    name = str(created["name"])
    assert re.fullmatch(BUNDLE_NAME_PATTERN, name) and created["created_via"] == "screen", created
    bundle = eject_bundle(stack, name)
    assert bundle["created_via"] == "screen", bundle
    return bundle


def read_checks(bundle: Mapping[str, object]) -> dict[str, tuple[str, str]]:
    """점검 이름마다 (상태, 결과 코드)."""
    return {
        str(check["name"]): (str(check["status"]), str(check["code"]))
        for check in _OBJECTS.validate_python(bundle["checks"])
    }


def test_장면_원천_폴더_없음_원천_폴더가_source_unreadable이다(stack: Stack) -> None:
    # 서버 경로 원천을 만든 뒤 서버 기계에서 그 폴더를 지운다. 화면의 경로로 묶음을 만든다.
    folder = stack.directory / "sources" / VANISHING_FOLDER
    folder.mkdir()
    folder.chmod(0o755)
    created, _, body = request(
        "POST",
        "/api/v1/admin/sources",
        headers=bearer(stack) | {"Content-Type": "application/json"},
        body=json.dumps(
            {
                "name": VANISHING_FOLDER,
                "kind": "pull",
                "connector": "server_path",
                "config": {"folder": VANISHING_FOLDER},
            }
        ).encode(),
        cafile=stack.directory / "tls" / "fullchain.pem",
    )
    assert created == 201, body
    try:
        shutil.rmtree(folder)
        with timed("원천 폴더 없음"):
            checks = read_checks(bundle_by_screen(stack))
    finally:
        # 폴더를 다시 만들어 원천이 읽히게 한다. 원천은 남아도 뒤의 시험에 해가 없다.
        folder.mkdir(exist_ok=True)
        folder.chmod(0o755)

    assert checks["sources"] == ("problem", "source_unreadable"), checks
    assert checks["database"] == ("ok", "ok"), checks


def test_장면_색인_버전이_설정과_다름_색인이_reindex_needed이고_까닭에_embedding_changed가_있다(
    stack: Stack,
) -> None:
    # 문서가 든 설치에서 `.env`의 임베딩 모델 이름을 바꾸고 다시 띄운다. 이름이 임베딩 서버가 올린
    # 모델과 달라도 서버와 준비 명령이 뜨는지는 이 장면이 처음 돌려 본다(티켓 15).
    env_file = stack.directory / ".env"
    original = env_file.read_text(encoding="utf-8")
    try:
        # 원본 끝에 개행이 없어도 앞 줄에 붙지 않도록 줄을 먼저 바꾼다.
        env_file.write_text(
            original + f"\nRAG_DEFAULT_EMBEDDING_MODEL={RENAMED_EMBEDDING_MODEL}\n",
            encoding="utf-8",
        )
        backup_run(stack, ALL_UP_COMMAND, timeout=UP_TIMEOUT)
        assert until_ready(stack, 120) is not None
        migrate_log = service_logs(stack, "migrate")
        with timed("색인 버전이 설정과 다름"):
            bundle = bundle_by_screen(stack)
    finally:
        env_file.write_text(original, encoding="utf-8")
        backup_run(stack, ALL_UP_COMMAND, timeout=UP_TIMEOUT)
    assert until_ready(stack, 120) is not None
    # 되돌린 준비 명령은 임베딩 모델을 설정 값으로 되돌리고 재색인이 필요하다고 하지 않는다.
    assert "재색인 필요" not in service_logs(stack, "migrate")

    assert "재색인 필요" in migrate_log and "embedding_changed" in migrate_log, migrate_log
    assert read_checks(bundle)["index"] == ("problem", "reindex_needed")
    facts = _OBJECTS.validate_python(bundle["knowledge_bases"])
    needed = [fact for fact in facts if fact["reindex_needed"] is True]
    assert needed, facts
    assert all("embedding_changed" in _as_list(fact["reindex_reasons"]) for fact in needed), needed


_LIST: Final = TypeAdapter(list[object])


def _as_list(value: object) -> list[object]:
    return _LIST.validate_python(value)


def test_장면_관리자_페이지_컨테이너_꺼짐_관리자_페이지가_admin_page_unreachable이다(
    stack: Stack,
) -> None:
    try:
        compose(stack, "stop", "admin")
        with timed("관리자 페이지 컨테이너 꺼짐"):
            checks = read_checks(bundle_by_command(stack))
    finally:
        compose(stack, "up", "-d", "--wait", "--no-deps", "admin", timeout=UP_TIMEOUT)

    assert checks["admin_page"] == ("problem", "admin_page_unreachable"), checks
    assert checks["database"] == ("ok", "ok"), checks


def test_장면_데이터베이스_꺼짐_연결이_database_unreachable이고_셋이_blocked_by_database이다(
    stack: Stack,
) -> None:
    try:
        compose(stack, "stop", "postgres")
        with timed("데이터베이스 꺼짐"):
            checks = read_checks(bundle_by_command(stack))
    finally:
        backup_run(stack, DATABASE_ONLY_UP_COMMAND, timeout=UP_TIMEOUT)
        assert until_ready(stack, 120) is not None

    assert checks["database"] == ("problem", "database_unreachable"), checks
    for name in ("migration", "index", "sources"):
        assert checks[name] == ("unchecked", "blocked_by_database"), (name, checks)


# ------------------------------ 브라우저로 밟는 수락 장면 ------------------------------


def _as_text(value: object) -> str:
    """시간 초과로 끊긴 자식의 출력은 문자열이거나 바이트이거나 없다. 글로 바꾼다."""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, str):
        return value
    return ""


def _keep_browser_logs(output: str) -> None:
    """브라우저 시험의 출력과, 실패 때 Playwright가 남긴 trace 폴더를 로그 폴더로 옮긴다."""
    given = os.environ.get(LOGS_ENV)
    if not given:
        return
    logs = Path(given)
    logs.mkdir(parents=True, exist_ok=True)
    (logs / "browser.log").write_text(output, encoding="utf-8")
    results = ROOT / "web" / "apps" / "admin" / "test-results-installed"
    if results.is_dir():
        shutil.copytree(results, logs / "browser-results", dirs_exist_ok=True)


def test_관리_포트로_연_브라우저가_수락_장면을_밟고_상한보다_조금_작은_파일을_올려_문서가_된다(
    stack: Stack,
) -> None:
    # 스택의 마지막에 돈다. 앞의 시험이 서버를 멈췄다 되살린 뒤라 먼저 200을 본다. 볼륨을 지웠다
    # 복원한 스택이므로 로그인할 계정은 복원이 되살린 것이다. 큰 파일의 수집이
    # 작업자를 오래 쥐어도 뒤에 도는 시험이 없다. 브라우저로 밟는 장면은
    # `web/apps/admin/e2e/installed/`에 있고, 값은 환경 변수로 넘긴다(그 폴더의 env.ts).
    assert until_ready(stack, 60) is not None
    pnpm = shutil.which("pnpm")
    assert pnpm is not None, (
        "pnpm이 없다. Node 24와 corepack으로 켠 pnpm이 있어야 브라우저 시험이 돈다"
    )
    env = {
        **os.environ,
        "RAG_INSTALLED_ORIGIN": f"https://{HOST_NAME}:{ADMIN_PORT}",
        "RAG_INSTALLED_MCP_URL": f"https://127.0.0.1:{PUBLISHED_PORT}/mcp",
        "RAG_INSTALLED_CA": str(stack.directory / "tls" / "fullchain.pem"),
        "RAG_INSTALLED_ACCOUNT": ADMIN_NAME,
        "RAG_INSTALLED_PASSWORD": stack.admin_password,
        "RAG_INSTALLED_FOLDER": BROWSER_FOLDER,
    }
    try:
        done = run(
            [pnpm, "--filter", "@rag-engine/admin", "exec", "playwright", "test",
             "--config", "playwright.installed.config.ts"],
            cwd=ROOT / "web",
            env=env,
            check=False,
            timeout=BROWSER_SECONDS,
        )  # fmt: skip
    except subprocess.TimeoutExpired as expired:
        partial = _as_text(expired.stdout) + _as_text(expired.stderr)
        _keep_browser_logs(partial)
        pytest.fail(
            f"브라우저 시험이 {BROWSER_SECONDS:.0f}초 안에 끝나지 않았다\n{partial[-6000:]}"
        )
    output = done.stdout + done.stderr
    _keep_browser_logs(output)

    # 실패하면 Playwright의 출력 끝(실패한 걸음과 오류)을 싣는다. 계정 비밀번호는 시험마다 새로
    # 만드는 일회용이라 출력에 실려도 스택과 함께 쓸모가 없어진다.
    assert done.returncode == 0, output[-6000:]


# ------------------------------ 둘째 설치의 장면(진단 묶음) ------------------------------
#
# 같은 설치 폴더에서 프로젝트 이름만 달리해 새로 띄운 설치다. 볼륨이 새것이라 마이그레이션을 돌리기
# 전과 문서를 넣기 전의 상태를 만들 수 있다. 장면의 차례가 상태를 잇는다. 마이그레이션을 돌리지
# 않음 → 문서를 하나도 넣지 않음 → 임베딩 모델 파일 없음이다. 뒤 장면은 앞 장면이 만든 상태를 멱등
# 명령(`second_up`)으로 다시 갖추므로 혼자 돌려도 된다. 둘째 설치의 프록시가 호스트의 443과 8443을
# 써야 해서 `second` 픽스처가 주 스택의 프록시를 멈추고 끝나면 다시 켠다. 브라우저 시험 뒤에 돌므로
# 주 스택의 프록시가 멈춘 채 도는 시험은 없다.

BROKEN_MODELS_FILE: Final = "compose.broken-models.yaml"
# 임베딩 서버의 모델 폴더(`/data`) 자리에 새 이름 있는 볼륨을 붙인다. 새 볼륨은 root 소유라 사용자
# 번호 10001인 임베딩 서버가 쓰지 못한다(release-image 프로브 `standalone/run_download_out.txt`).
# 묶음의 compose는 고치지 않고 덧씌우는 파일만 더한다.
BROKEN_MODELS_OVERRIDE: Final = """\
services:
  embedding:
    volumes:
      - broken-models:/data
volumes:
  broken-models:
"""
SECOND_UP_COMMAND: Final = ("docker", "compose", "up", "-d", "--wait", "server", "admin", "proxy")
EMBEDDING_DOWN_SECONDS: Final = 120.0


def second_compose(second: Stack, *args: str, timeout: float = COMPOSE_TIMEOUT) -> None:
    """둘째 설치에 덧씌우는 파일까지 얹어 compose를 친다."""
    run(
        ["docker", "compose", "-p", second.project, "-f", "compose.yaml", "-f", BROKEN_MODELS_FILE,
         *args],
        cwd=second.directory,
        env=clean_environment(),
        timeout=timeout,
    )  # fmt: skip


@pytest.fixture(scope="module")
def second(stack: Stack) -> Iterator[Stack]:
    project = PROJECT_PREFIX + "b-" + secrets.token_hex(4)
    refuse_existing(project)
    (stack.directory / BROKEN_MODELS_FILE).write_text(BROKEN_MODELS_OVERRIDE, encoding="utf-8")
    built = Stack(project, stack.directory, stack.namespace, stack.version, "", (None, 0.0))
    try:
        compose(stack, "stop", "proxy")
        yield built
    finally:
        try:
            second_compose(built, "down", "-v", "--remove-orphans", timeout=UP_TIMEOUT)
        finally:
            try:
                leftovers = run(
                    ["docker", "volume", "ls", "-q", "--filter", f"name={project}_"], check=False
                ).stdout.split()
                if leftovers:
                    run(["docker", "volume", "rm", "-f", *leftovers], check=False)
            finally:
                # 둘째 설치가 443을 쥐고 남아 주 프록시가 못 뜨면 조용히 꺼진 채 두지 않고 실패로
                # 드러낸다.
                compose(stack, "start", "proxy")


def second_up(second: Stack) -> None:
    """둘째 설치의 서버, 관리자 페이지, 프록시를 띄우고 첫 계정을 만든다. 이미 떠 있으면 아무것도
    바꾸지 않는다. 서버가 기다리는 마이그레이션과 데이터베이스가 함께 뜬다. 임베딩 서버와 작업자는
    띄우지 않는다."""
    backup_run(second, SECOND_UP_COMMAND, timeout=UP_TIMEOUT)
    assert until_ready(second, 120) is not None
    if not second.admin_password:
        second.admin_password = create_first_account(second)


def test_장면_마이그레이션을_돌리지_않음_색인과_원천_폴더가_blocked_by_migration이다(
    second: Stack,
) -> None:
    # 새 프로젝트에서 `postgres`만 띄운다. 서버 컨테이너가 없어 꺼내기는 두 단계다.
    with timed("마이그레이션을 돌리지 않음"):
        backup_run(
            second, ("docker", "compose", "up", "-d", "--wait", "postgres"), timeout=UP_TIMEOUT
        )
        checks = read_checks(bundle_by_command_in_two_steps(second))

    assert checks["database"] == ("ok", "ok"), checks
    assert checks["migration"] == ("problem", "migration_not_run"), checks
    for name in ("index", "sources"):
        assert checks[name] == ("unchecked", "blocked_by_migration"), (name, checks)


def test_장면_문서를_하나도_넣지_않음_색인이_no_documents이다(second: Stack) -> None:
    # 띄우기만 하고 문서를 넣지 않는다. 화면의 경로로 만든다.
    second_up(second)
    with timed("문서를 하나도 넣지 않음"):
        checks = read_checks(bundle_by_screen(second))

    assert checks["migration"] == ("ok", "ok"), checks
    assert checks["index"] == ("problem", "no_documents"), checks


def test_장면_임베딩_모델_파일_없음_임베딩_서버가_embedding_unreachable이다(second: Stack) -> None:
    # 모델 폴더 자리에 사용자 번호 10001이 쓸 수 없는 빈 볼륨을 붙여 임베딩 서버만 띄운다. 기다리지
    # 않는다. 건강해지지 않기 때문이다. 작업자는 띄우지 않는다.
    second_up(second)
    second_compose(second, "up", "-d", "--no-deps", "embedding", timeout=UP_TIMEOUT)
    started = time.monotonic()
    while time.monotonic() - started < EMBEDDING_DOWN_SECONDS:
        states = {
            str(service["Service"]): str(service.get("State"))
            for service in json_objects(compose(second, "ps", "-a", "--format", "json").stdout)
        }
        if states.get("embedding") in ("exited", "restarting"):
            break
        time.sleep(2)
    with timed("임베딩 모델 파일 없음"):
        checks = read_checks(bundle_by_screen(second))

    assert checks["embedding"] == ("problem", "embedding_unreachable"), checks
