"""설치 안내(`deploy/standalone/README.md`)가 배포 파일 묶음의 다른 파일과 어긋나지 않는지 보는
저장소 상태 시험(release-image 04).

안내는 운영자가 따라 치는 명령과 채울 파일 이름을 적는다. 그 이름과 소유가 compose 파일, 프록시
설정, `.env.example`, 단독 compose 시험과 어긋나면 운영자가 안내대로 하고도 컨테이너가 서지
않는다(예: 키 파일의 그룹이 프록시가 도는 사용자와 다르면 프록시가 시작에서 끝난다). 이 시험은
Docker 없이 그 정합이 깨지지 않는지만 잠근다. 안내의 명령을 실제로 쳐 본 결과는 티켓 Comments에
있다.

agent-os의 `tests/tools/test_deploy_guide.py`(기점 `b74a8adf2`)를 옮기며 뺀 것은 이 저장소에 없는
것들이다. 위젯 테스트 페이지의 개인 키와 설정(`portal/`), 사이트 파일(`site/`), 관리 화면에 닿는 SSH
포트 포워딩, 플러그인·기록 볼륨과 `npx`, `calc` 에이전트, IPv4 레코드(A, AAAA)와 `userland-proxy`의
말, 80번 포트, Engine의 루프백 포트 경고 둘(`DOCKER_INSECURE_NO_IPTABLES_RAW`, 28.0.0 이전
버전)이다. 이 저장소의 단독 compose는 기본 설정에서 루프백에만 여는 포트가 없고 밖에 여는 포트가
프록시의 API 포트와 관리 포트 둘이다. 더한 것은 모델 폴더(소유와 리비전), 리랭커 켜기, 서버 `/tmp`
크기, 프록시 설정을 고친 뒤의 두 명령이다. 안내의 띄우는 명령, 인증서를 만드는 명령, 모델 폴더의
명령이 단독 compose 시험(`tests/standalone/test_standalone_compose.py`)이 치는 것과 같은지도
본다(시험은 안내대로 밟는다고 정했으므로 둘을 대는 검사가 없으면 한쪽만 고친 PR이 지난다).
"""

from __future__ import annotations

import ast
import re
import shlex
import tarfile
from collections.abc import Callable
from pathlib import Path
from typing import Final, NamedTuple
from urllib.parse import parse_qsl, urlsplit

import pytest
from pydantic import BaseModel, Field, JsonValue, TypeAdapter
from tools.release import build_bundle

from rag_engine.adapters.settings import Settings
from rag_engine.domain.evaluation_csv import CSV_MAX_BYTES
from rag_engine.domain.media_types import SUPPORTED_EXTENSIONS

REPO = Path(__file__).resolve().parents[2]
STANDALONE = REPO / "deploy" / "standalone"
GUIDE = STANDALONE / "README.md"
TLS_NOTE = STANDALONE / "tls" / "README.txt"
MODELS_NOTE = STANDALONE / "models" / "README.txt"
SOURCES_NOTE = STANDALONE / "sources" / "README.txt"
STANDALONE_TEST = REPO / "tests" / "standalone" / "test_standalone_compose.py"
WEB_BACKUPS = REPO / "web" / "apps" / "admin" / "format" / "backups.ts"
WEB_DIAGNOSTICS = REPO / "web" / "apps" / "admin" / "format" / "diagnostics.ts"
SERVER_DOCKERFILE = REPO / "deploy" / "images" / "Dockerfile"
LICENSE = REPO / "LICENSE"
# 라이선스 글에 있던 사실이 아닌 문장. 이미지에 함께 든 것 가운데 라이선스 글이 없는 것이 있다.
UNTRUE_LICENSE_SENTENCE = "그 라이선스의 글은 그것과 함께 들어 있습니다."

# 명세 "설치 안내"와 03의 일지가 넘긴 문장에서 안내가 반드시 가져야 할 낱말. 낱말마다 그 낱말이
# 지키는 항목을 적는다.
REQUIRED: dict[str, str] = {
    "28.3.3": "지원하는 Docker Engine의 최소 버전",
    "2.20.2": "지원하는 Docker Compose의 최소 버전",
    "29.9.2": "잰 Docker Engine의 버전",
    "5.6.1": "잰 Docker Compose의 버전",
    "재지 않았": "최소 버전에서는 재지 않았다는 말",
    "Podman": "보증하는 환경 밖",
    "ARM": "보증하는 환경 밖",
    "GPU": "GPU 이미지로 바꾸는 설치는 다루지 않는다는 말",
    "rootless": "rootless 모드는 보증하는 환경이 아니라는 말",
    "32GB": "메모리의 기준",
    "16GB": "메모리의 최소",
    "chmod 600 .env": "환경 변수 파일은 운영자만 읽게 둘 것",
    "openssl rand -hex 24": "데이터베이스 비밀번호를 만드는 명령",
    "openssl req -x509": "자체 서명 인증서를 만드는 명령",
    "클라이언트마다": "자체 서명 인증서를 믿게 하는 방법은 클라이언트마다 다르다는 말",
    "root:101": "프록시 키 파일의 소유",
    "chmod 640": "프록시 키 파일의 권한",
    "mkdir -p models/embedding": "모델 폴더를 만드는 명령",
    "sudo chown -R 10001:10001 models": "모델 폴더의 소유",
    "refs/main": "받은 모델의 리비전을 읽는 자리",
    "5617a9f61b028005a4858fdac845db406aefb181": "시험한 리비전",
    "docker compose up -d --wait --wait-timeout 1800": "띄우기",
    "같은 명령을 다시": "첫 시작이 기다림을 넘겼을 때 같은 명령을 다시 치라는 말",
    "docker compose ps": "컨테이너 상태 확인",
    "rag-engine bootstrap-token": "첫 인증 토큰",
    "rag-engine ingest": "문서 넣기",
    "Authorization: Bearer": "MCP 클라이언트가 토큰을 싣는 머리",
    "--profile reranker": "리랭커를 프로필로 켜는 명령",
    "models/reranker": "리랭커의 모델 폴더",
    "RAG_DEFAULT_RERANKER_URL=http://reranker:80": "리랭커의 끝점",
    "RAG_WORKER_CONCURRENCY": "평가를 쓰는 설치가 둘 이상으로 둘 작업자의 슬롯",
    "서버와 작업자에 같게": "리랭커의 설정이 다르면 작업자가 평가를 실패로 끝낸다는 것",
    "리랭커도 함께 늘": "평가를 동시에 돌려 빨라지려면 리랭커도 늘려야 한다는 것",
    "보관 날수를 줄이": "평가 결과가 차지하는 크기를 줄이는 길",
    "100MB 안팎": "질의 1,000건의 평가 한 번이 차지하는 크기의 어림",
    "docker compose run --rm migrate": "리랭커를 켠 뒤 마이그레이션을 다시 돌리는 명령",
    "11GiB": "리랭커를 켠 설치의 메모리",
    "RAG_SEARCH_TIMEOUT_SECONDS": "리랭커를 켠 설치의 검색 시간 제한",
    "RAG_SEARCH_CANDIDATES": "리랭커를 켠 설치의 후보 수",
    "RAG_MAX_UPLOAD_MB": "올리는 파일의 상한",
    "RAG_ENGINE_SERVER_TMP_SIZE": "상한을 올리는 설치가 함께 올릴 서버 /tmp의 크기",
    "proxy_read_timeout": "검색의 시간 제한을 올리는 설치가 함께 올릴 프록시의 기다림",
    "약 10초": "서버를 다시 시작하는 동안 오류가 나는 시간",
    "docker compose logs server": "서버에 닿지 못한 까닭은 서버 로그에서 찾는다는 말",
    "nginx -t -c": "프록시 설정을 고친 뒤 먼저 문법을 볼 것",
    "nginx -s reload -c": "프록시 설정을 고친 뒤 다시 읽힐 것",
    "rag-engine_postgres": "지우면 안 되는 볼륨",
    "rag-engine_data": "지우면 안 되는 볼륨",
    "docker save": "인터넷이 막힌 곳의 반입",
    "docker load": "인터넷이 막힌 곳의 반입",
    "sha256sum": "인터넷이 막힌 곳의 반입의 해시 대조",
    "docker image inspect": "옮긴 이미지를 파일 층의 목록으로 견주는 것",
    "compose.override.yaml": "반입한 이미지의 로컬 이름을 쓰게 하는 파일",
    "100회": "Docker Hub의 받는 횟수 제한(로그인하지 않은 때)",
    "200회": "Docker Hub의 받는 횟수 제한(무료 개인 계정)",
    "docker login": "받는 횟수 제한에 걸렸을 때 할 일",
    "업그레이드할 때 할 일": "버전을 바꾸기 전에 릴리스 노트의 그 절을 먼저 본다는 것",
    "find proxy -mindepth 1 -delete": "업그레이드가 proxy 폴더 안을 비우는 명령",
    "docker compose stop server worker": "업그레이드가 옛 서버와 작업자를 먼저 멈추는 명령",
    "--remove-orphans": "스키마 단계가 실패했을 때 되돌리는 명령",
    "RAG_ENGINE_VERSION": "업그레이드가 바꾸는 번호의 칸",
    "proxy/. proxy/": "업그레이드가 새 proxy 파일을 비운 폴더 안으로 복사하는 명령",
    "--pull never": "폐쇄망에서 이미지를 받으러 나가지 않게 하는 띄우기 옵션",
    "docker compose ps -a": "끝난 마이그레이션 컨테이너까지 보는 명령",
    "rm -rf proxy.old": "지난 업그레이드의 복사본을 치워 덮어쓰기가 안으로 들어가지 않게 하는 명령",
    "compose.override.yaml.old": "폐쇄망 설치의 되돌리기가 옛 이름을 복원하게 하는 백업",
    "--numeric-owner": "받는 기계와 싣는 기계의 이름이 달라도 소유가 번호로 남게 하는 tar 옵션",
    "1GiB": "서버 /tmp의 기본 상한",
    "RAG_ENGINE_SOURCES_DIR": "서버 기계의 원천 폴더를 정하는 칸",
    "RAG_SOURCES_DIR": "compose가 정하는 컨테이너 안의 원천 폴더 경로",
    "sudo mkdir -p sources/": "원천 폴더를 만드는 명령",
    "/api/v1/admin/sources": "원천을 만들고 동기화하는 관리 API의 경로",
    "sync-records": "동기화 기록을 보는 경로",
    "RAG_SCHEDULE_TIMEZONE": "일정의 시간대",
    "RAG_DELETED_RETENTION_DAYS": "지운 문서와 원천의 보관 기간",
    "RAG_SYNC_RECORD_RETENTION_DAYS": "동기화 기록의 보관 기간",
    "RAG_SOURCE_READ_TIMEOUT_SECONDS": "느린 공유 폴더에서 읽기를 기다리는 한도",
    "docker compose restart server worker": "공유 폴더를 붙인 뒤나 끊겼을 때 다시 띄우는 명령",
    "source_unreadable": "폴더가 비었거나 사라졌거나 끊겼을 때 동기화가 실패하는 사유",
    "nothing_accepted": "문서가 될 파일이 하나도 없을 때 동기화가 실패하는 사유",
    "apply_empty": "빈 목록도 반영하는 옵션",
    "reread": "모두 다시 읽는 옵션",
    "source_deleted": "원천을 지운 뒤 끝나지 않는 동기화의 기록이 닫히는 사유",
    "`hard`": "SMB 공유 폴더를 hard 옵션 없이 붙이라는 말",
    'proxy_set_header Cookie ""': "자기 프록시를 쓰는 설치가 443 쪽에서 Cookie 머리를 지울 것",
    "/api/v1/auth/": "자기 프록시를 쓰는 설치가 443에 열지 않을 로그인 경로",
    "/api/v1/accounts/": "자기 프록시를 쓰는 설치가 443에 열지 않을 계정 경로",
    "RAG_ENGINE_ADMIN_PORT": "관리 포트의 번호를 바꾸는 칸",
    "RAG_ENGINE_ADMIN_BIND=127.0.0.1": "관리 포트를 서버 기계 안에서만 열리게 닫는 칸",
    "rag-engine create-system-admin": "첫 계정을 만드는 명령",
    "rag-engine rotate-signing-key": "서명 키를 바꾸는 명령",
    "experimental.proxyClientMaxBodySize": "중계의 본문 한도가 Next의 실험 기능이라는 말",
    "experimental.proxyTimeout": "중계의 30초 한도가 Next의 실험 기능이라는 말",
    "limit_conn": "관리 포트가 동시에 받는 올리기의 수를 묶는 설정",
    "client_max_body_size": "관리 포트가 받는 본문의 한도",
    "rag-engine backup create": "명령으로 백업을 만드는 명령",
    "rag-engine backup restore": "백업을 복원하는 명령",
    "--yes": "스크립트가 터미널 없이 복원할 때 주는 옵션",
    "dump_failed": "작업자가 만든 백업이 실패한 사유와 까닭을 더 보는 길",
    "set -C; umask 077; cat >": "백업 파일을 넣는 명령(덮어쓰지 않고 주인만 읽게 쓴다)",
    "docker compose cp server:/backups/": "백업을 서버 밖으로 꺼내는 명령",
    "docker compose up -d --wait postgres": "새 서버에서 데이터베이스만 먼저 띄우는 명령",
    "rag-engine_backups": "백업 볼륨의 이름",
    "down -v": "백업 볼륨까지 지우는 명령에 대한 경고",
    "tar czf": "백업 명령이 없던 릴리스에서 올릴 때 볼륨을 떠 두는 명령",
    "tar tzf": "떠 둔 파일을 끝까지 읽어 보는 명령",
    "docker compose config --images": "떠 둔 볼륨 명령이 쓸 데이터베이스 이미지를 읽는 명령",
    "docker compose logs migrate": "올린 뒤 재색인이 필요한지 한 줄을 보는 명령",
    "rag-engine_diag": "진단 묶음 볼륨의 이름",
    "rag-engine diag create": "명령으로 진단 묶음을 만드는 명령",
    "rag-engine diag list": "진단 묶음의 목록을 보는 명령",
    "rag-engine diag delete": "진단 묶음을 지우는 명령",
    "docker compose cp server:/diag/": "진단 묶음을 서버 밖으로 꺼내는 명령",
    "no container found": "서버 컨테이너가 없을 때 꺼내기가 내는 오류",
    "docker compose up --no-start --no-deps server": "서버 컨테이너를 만들기만 하는 명령",
    "docker compose logs --tail 200": "묶음과 함께 보낼 로그를 받는 명령",
    "지식베이스 생성": "그룹과 지식베이스를 화면에서 생성한다는 것",
    "UUID 복사": "그룹과 지식베이스의 UUID를 찾는 곳",
    "처음 설치할 때만": "청킹 값과 최소 점수 값은 처음에만 쓰이고 그 뒤에는 화면에서 고친다는 것",
    '"리랭커 사용"을 켜고 저장': "리랭커를 켠 뒤 화면에서 지식베이스마다 리랭커 사용을 켜는 걸음",
    "재색인을 따로": "임베딩 모델을 바꾸면 지식베이스마다 재색인을 따로 시작해야 한다는 것",
    "맞지 않는 결과": "재색인이 끝날 때까지 검색이 실패하거나 맞지 않는 결과를 낼 수 있다는 것",
    "끝날 때까지 값을 되돌리거나 다시 바꾸지 마십시오": "재색인 중 모델 값 변경 금지",
    "저장 공간이 비는": "지식베이스를 삭제하거나 그룹을 뺀 뒤 공간이 비는 데 시간이 걸린다는 것",
}

# 운영자는 쓰지 않는 저장소 안의 말. 안내와 두 폴더의 설명에 새면 운영자가 뜻을 알 수 없다.
INTERNAL_WORDS = (
    ".scratch",
    "ADR",
    "티켓",
    "docs/",
    "release-image",
    "명세",
    "CLAUDE.md",
    "probes",
    "세션",
    "원칙",
)

# 설치 안내의 `docker compose` 명령이 서비스 이름을 받는 동사와, 그 동사가 값을 받는 옵션.
SERVICE_VERBS = ("exec", "run", "stop", "logs", "restart")
VALUE_OPTIONS = ("-v", "-e", "--user", "-u", "--entrypoint", "-p", "-f", "--profile", "--tail")


def 없는_항목(guide: str) -> list[str]:
    """안내에 없는 필수 낱말과 그 낱말이 지키는 항목."""
    return [f"{word}: {item}" for word, item in REQUIRED.items() if word not in guide]


def 샌_안의_말(text: str) -> list[str]:
    """글에 샌 저장소 안의 말."""
    return [word for word in INTERNAL_WORDS if word in text]


def 안내의_명령(guide: str) -> list[str]:
    """안내의 ```bash 블록에 적힌 명령. 줄 끝의 `\\`로 이어진 줄은 한 명령으로 잇는다."""
    commands: list[str] = []
    for block in re.findall(r"```bash\n(.*?)```", guide, flags=re.DOTALL):
        joined = re.sub(r"\\\n\s*", "", block)
        commands.extend(line.strip() for line in joined.splitlines() if line.strip())
    return commands


def 시험의_노드(name: str) -> ast.expr:
    """단독 compose 시험 파일의 최상위 상수 하나의 값 식. 파일을 불러오지 않고 문법 트리에서
    읽는다."""
    tree = ast.parse(STANDALONE_TEST.read_text(encoding="utf-8"))
    for node in tree.body:
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == name
            and node.value is not None
        ):
            return node.value
    raise AssertionError(f"단독 compose 시험에 상수 {name} 이 없다")


def 글_값(node: ast.expr) -> str:
    """글 상수의 값. 다른 최상위 글 상수의 이름과, 그 이름을 `{이름}`으로 잇는 f-string도 푼다."""
    if isinstance(node, ast.Name):
        return 글_값(시험의_노드(node.id))
    if isinstance(node, ast.JoinedStr):
        parts: list[str] = []
        for part in node.values:
            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                parts.append(part.value)
            else:
                assert isinstance(part, ast.FormattedValue), "글 상수가 아니다"
                assert isinstance(part.value, ast.Name), "글 상수가 아니다"
                parts.append(글_값(시험의_노드(part.value.id)))
        return "".join(parts)
    assert isinstance(node, ast.Constant), "글 상수가 아니다"
    assert isinstance(node.value, str), "글 상수가 아니다"
    return node.value


def 글_튜플(node: ast.expr) -> tuple[str, ...]:
    assert isinstance(node, ast.Tuple), "글의 튜플이 아니다"
    return tuple(글_값(item) for item in node.elts)


def 시험의_명령(name: str) -> tuple[str, ...]:
    return 글_튜플(시험의_노드(name))


def 시험의_명령_여럿(name: str) -> list[tuple[str, ...]]:
    node = 시험의_노드(name)
    assert isinstance(node, ast.Tuple), f"{name} 이 명령의 튜플이 아니다"
    return [글_튜플(item) for item in node.elts]


def 시험의_글(name: str) -> str:
    return 글_값(시험의_노드(name))


def 자체_서명_명령의_틀(tokens: list[str]) -> list[str]:
    """인증서 명령에서 운영자가 이름을 바꾸는 값(기간, 서버 이름, 대체 이름)을 자리 표지로 바꾼
    꼴."""
    shape: list[str] = []
    replace_next = {"-days": "<기간>", "-subj": "<주체>", "-addext": "<대체 이름>"}
    pending: str | None = None
    for token in tokens:
        if pending is not None:
            shape.append(pending)
            pending = None
        elif token in replace_next:
            shape.append(token)
            pending = replace_next[token]
        else:
            shape.append(token)
    return shape


def 명령_어긋남(guide: str) -> list[str]:
    """안내의 명령이 단독 compose 시험이 치는 명령과 다른 곳."""
    commands = 안내의_명령(guide)
    problems: list[str] = []

    up = " ".join(시험의_명령("UP_COMMAND"))
    if up not in commands:
        problems.append(f"띄우는 명령이 시험과 다르다: {up}")

    for folder_command in 시험의_명령_여럿("MODEL_FOLDER_COMMANDS"):
        line = " ".join(folder_command)
        if line not in commands:
            problems.append(f"모델 폴더의 명령이 시험과 다르다: {line}")

    reader = " ".join(시험의_명령("CREATE_READER_TOKEN_COMMAND"))
    if reader not in commands:
        problems.append(f"읽기 토큰의 명령이 시험과 다르다: {reader}")

    certificates = [c for c in commands if c.startswith("openssl req -x509")]
    if len(certificates) != 1:
        problems.append(f"자체 서명 인증서 명령이 하나가 아니다: {len(certificates)}")
    else:
        mine = shlex.split(certificates[0])
        theirs = list(시험의_명령("CERTIFICATE_COMMAND"))
        if 자체_서명_명령의_틀(mine) != 자체_서명_명령의_틀(theirs):
            problems.append(f"인증서 명령이 시험과 다르다: {certificates[0]}")
        options = dict(zip(mine, mine[1:], strict=False))
        days = options.get("-days", "")
        if not days.isdigit() or int(days) <= 0:
            problems.append(f"인증서의 유효 기간이 양의 정수가 아니다: {days!r}")
        subject = options.get("-subj", "")
        names = options.get("-addext", "")
        host = subject.removeprefix("/CN=")
        if not subject.startswith("/CN=") or f"DNS:{host}" not in names:
            problems.append(f"인증서의 서버 이름이 대체 이름에 없다: {subject} {names}")
        for extra in ("DNS:localhost", "IP:127.0.0.1"):
            if extra not in names:
                problems.append(f"인증서의 대체 이름에 {extra} 가 없다: {names}")

    main_config = 시험의_글("PROXY_MAIN_CONFIG")
    for verb in ("nginx -t -c", "nginx -s reload -c"):
        if f"{verb} {main_config}" not in guide:
            problems.append(f"프록시 명령이 주 설정 경로를 주지 않는다: {verb} {main_config}")
    return problems


def compose의_서비스(compose: str) -> set[str]:
    """compose 파일의 서비스 이름."""
    block = re.search(r"^services:\n(.*?)^\S", compose, flags=re.DOTALL | re.MULTILINE)
    assert block is not None, "compose 에 services 가 없다"
    return set(re.findall(r"^  ([a-z]+):\s*$", block.group(1), flags=re.MULTILINE))


def compose의_user(compose: str, service: str) -> str:
    """compose 파일에서 서비스 하나의 `user:` 값. 없으면 빈 글. 값 뒤의 `# 주석`은 값에 넣지
    않는다."""
    block = re.search(rf"^  {service}:\n((?:    .*\n|\n)+)", compose, flags=re.MULTILINE)
    assert block is not None, f"compose 에 서비스 {service} 가 없다"
    user = re.search(
        r'^    user:\s*"?([^"\n#]+?)"?\s*(?:#.*)?$', block.group(1), flags=re.MULTILINE
    )
    return "" if user is None else user.group(1)


def 안내가_부르는_서비스(guide: str) -> set[str]:
    """안내의 `docker compose` 명령이 이름으로 부르는 서비스."""
    called: set[str] = set()
    for command in 안내의_명령(guide):
        tokens = shlex.split(command)
        if tokens[:2] != ["docker", "compose"]:
            continue
        rest = tokens[2:]
        index = 0
        while index < len(rest) and rest[index].startswith("-"):
            index += 2 if rest[index] in VALUE_OPTIONS else 1
        if index >= len(rest) or rest[index] not in SERVICE_VERBS:
            continue
        verb = rest[index]
        words = rest[index + 1 :]
        position = 0
        while position < len(words):
            word = words[position]
            if word.startswith("-"):
                position += 2 if word in VALUE_OPTIONS else 1
                continue
            called.add(word)
            if verb in ("exec", "run"):
                break
            position += 1
    return called


def test_이_저장소의_설치_안내는_넘겨받은_항목을_모두_싣는다() -> None:
    missing = 없는_항목(GUIDE.read_text(encoding="utf-8"))
    assert missing == [], f"안내에 없는 항목: {missing}"


def test_필수_낱말_하나가_빠진_안내를_잡는다() -> None:
    guide = GUIDE.read_text(encoding="utf-8").replace("sha256sum", "")
    missing = 없는_항목(guide)
    assert missing != []
    assert all(entry.startswith("sha256sum:") for entry in missing)


def 볼륨_되돌리기_절(guide: str) -> str:
    """백업 명령이 없던 릴리스에서 올릴 때의 절 가운데 볼륨을 풀어 되돌리는 차례부터."""
    section = guide.split("\n### 백업 명령이 없던 릴리스에서 올릴 때\n", 1)[1]
    return section.split("\n## ", 1)[0].split("\n되돌릴 때의 차례는 ", 1)[1]


# 볼륨을 풀어 넣으면 복원 명령과 달리 아무 글도 찍히지 않아, 되살아나는 것과 할 일을 이 절이 알린다.
VOLUME_ROLLBACK_REQUIRED = (
    "회수한 인증 토큰과 막은 계정은 되살아",
    "다시 회수",
    "다시 막",
    "비밀번호는 다시 바꾸",
    "rag-engine rotate-signing-key",
    "아래 블록을 치기 전에 적어 두십시오",
    "`0.1.0-rc.3`에만 해당합니다",
)


def test_볼륨을_풀어_되돌리는_절은_되살아나는_것과_할_일을_알린다() -> None:
    section = 볼륨_되돌리기_절(GUIDE.read_text(encoding="utf-8"))
    missing = [words for words in VOLUME_ROLLBACK_REQUIRED if words not in section]
    assert missing == [], f"볼륨으로 되돌리는 절에 없는 말: {missing}"
    # 첫 블록의 첫 줄이 서비스를 멈춰, 그 뒤에 읽으면 적을 것을 확인하지 못한다.
    assert section.index("적어 두십시오") < section.index("docker compose stop")


def test_이_저장소의_설치_안내와_두_폴더의_설명은_저장소_안의_말을_쓰지_않는다() -> None:
    for path in (GUIDE, TLS_NOTE, MODELS_NOTE, SOURCES_NOTE):
        leaked = 샌_안의_말(path.read_text(encoding="utf-8"))
        assert leaked == [], f"{path.relative_to(REPO)} 에 샌 저장소 안의 말: {leaked}"


def test_저장소_안의_말이_샌_글을_잡는다() -> None:
    assert 샌_안의_말("자세한 것은 ADR 0020을 본다") == ["ADR"]


def test_안내의_명령은_단독_compose_시험이_치는_명령과_같다() -> None:
    assert 명령_어긋남(GUIDE.read_text(encoding="utf-8")) == []


def test_시험과_다른_명령을_적은_안내를_잡는다() -> None:
    guide = GUIDE.read_text(encoding="utf-8")
    cases = {
        "띄우는 명령": guide.replace("--wait-timeout 1800", "--wait-timeout 600"),
        "모델 폴더": guide.replace("sudo chown -R 10001:10001 models", "sudo chown -R 1000 models"),
        "인증서 옵션": guide.replace("-newkey rsa:2048", "-newkey rsa:4096"),
        "인증서 이름": guide.replace("DNS:localhost", "DNS:otherhost"),
        "프록시 주 설정": guide.replace("nginx -t -c", "nginx -t"),
        "읽기 토큰": guide.replace(
            "create-reader-token <이름>\n", "create-reader-token <이름> --force\n"
        ),
    }
    for label, changed in cases.items():
        assert changed != guide, f"{label}: 바꿀 글이 안내에 없다"
        assert 명령_어긋남(changed) != [], f"{label}: 어긋남을 못 잡았다"


def test_안내의_명령이_하나도_모이지_않으면_실패한다() -> None:
    assert 안내의_명령(GUIDE.read_text(encoding="utf-8")) != []
    assert 안내의_명령("명령 없는 글") == []


def test_안내가_이름으로_부르는_서비스는_모두_compose에_있다() -> None:
    guide = GUIDE.read_text(encoding="utf-8")
    compose = (STANDALONE / "compose.yaml").read_text(encoding="utf-8")
    called = 안내가_부르는_서비스(guide)
    assert {"proxy", "server", "worker", "migrate"} <= called, f"안내가 부르는 서비스: {called}"
    assert called - compose의_서비스(compose) == set()


def test_안내가_모르는_서비스를_부르는_명령을_잡는다() -> None:
    assert 안내가_부르는_서비스("```bash\ndocker compose exec nope nginx -t\n```\n") == {"nope"}
    assert 안내가_부르는_서비스("```bash\ndocker compose stop a b\n```\n") == {"a", "b"}
    run = "```bash\ndocker compose run --rm -v <폴더>:/import:ro worker x\n```\n"
    assert 안내가_부르는_서비스(run) == {"worker"}


class 묶음_파일(NamedTuple):
    """정합을 대는 파일들의 글. 시험이 파일을 읽어 이 값을 만들고, 변이 시험은 한 칸만 바꾼 사본을
    낸다."""

    guide: str
    compose: str
    site: str
    nginx_conf: str
    template: str
    tls_note: str
    models_note: str
    sources_note: str
    bake: str
    web_backups: str
    web_diagnostics: str
    server_dockerfile: str


def 묶음_파일_읽기() -> 묶음_파일:
    def read(path: Path) -> str:
        return path.read_text(encoding="utf-8")

    return 묶음_파일(
        guide=read(GUIDE),
        compose=read(STANDALONE / "compose.yaml"),
        site=read(STANDALONE / "proxy" / "site.conf"),
        nginx_conf=read(STANDALONE / "proxy" / "nginx.conf"),
        template=read(STANDALONE / ".env.example"),
        tls_note=read(TLS_NOTE),
        models_note=read(MODELS_NOTE),
        sources_note=read(SOURCES_NOTE),
        bake=read(REPO / "deploy" / "images" / "docker-bake.hcl"),
        web_backups=read(WEB_BACKUPS),
        web_diagnostics=read(WEB_DIAGNOSTICS),
        server_dockerfile=read(SERVER_DOCKERFILE),
    )


def 인증서_이름_어긋남(files: 묶음_파일) -> list[str]:
    """안내와 인증서 폴더 설명이 적은 인증서와 키의 이름이 프록시 설정이 읽는 이름과 어긋난 곳."""
    problems: list[str] = []
    if "ssl_certificate /etc/nginx/tls/fullchain.pem;" not in files.site:
        problems.append("프록시 설정이 읽는 인증서 이름이 fullchain.pem 이 아니다")
    if "ssl_certificate_key /etc/nginx/tls/privkey.pem;" not in files.site:
        problems.append("프록시 설정이 읽는 키 이름이 privkey.pem 이 아니다")
    if "./tls:/etc/nginx/tls:ro" not in files.compose:
        problems.append("compose 가 tls/ 폴더를 프록시에 얹지 않는다")
    for label, text in (("안내", files.guide), ("tls/README.txt", files.tls_note)):
        for name in ("fullchain.pem", "privkey.pem"):
            if name not in text:
                problems.append(f"{label} 에 {name} 이 없다")
    return problems


def 주_설정_어긋남(files: 묶음_파일) -> list[str]:
    """프록시 주 설정의 경로가 compose 가 프록시에 주는 경로와 어긋난 곳."""
    problems: list[str] = []
    main_config = 시험의_글("PROXY_MAIN_CONFIG")
    if f'"-c", "{main_config}"' not in files.compose:
        problems.append(f"compose 가 프록시에 -c {main_config} 를 주지 않는다")
    if "./proxy:/etc/rag-engine/proxy:ro" not in files.compose:
        problems.append("compose 가 proxy/ 폴더를 읽기 전용으로 얹지 않는다")
    if files.nginx_conf.strip() == "":
        problems.append("proxy/nginx.conf 가 비었다")
    return problems


def 환경_변수_칸_어긋남(files: 묶음_파일) -> list[str]:
    """`.env.example` 의 칸 가운데 안내에 없는 것."""
    names = re.findall(r"^#?\s*([A-Z][A-Z0-9_]*)=", files.template, flags=re.MULTILINE)
    if len(names) < 6:
        return [f".env.example 에서 칸을 거의 못 읽었다: {names}"]
    return [f"안내에 없는 환경 변수 칸: {name}" for name in names if name not in files.guide]


def 소유_어긋남(files: 묶음_파일) -> list[str]:
    """안내가 적은 소유의 uid 와 gid 가 그 컨테이너가 도는 사용자와 어긋난 곳."""
    problems: list[str] = []
    proxy_user = compose의_user(files.compose, "proxy")
    if ":" not in proxy_user:
        return [f"프록시의 user 가 uid:gid 꼴이 아니다: {proxy_user!r}"]
    proxy_gid = proxy_user.split(":")[1]
    if f"sudo chown root:{proxy_gid} tls/privkey.pem" not in files.guide:
        problems.append(f"안내가 키 파일의 그룹을 프록시의 {proxy_gid} 로 주지 않는다")
    if f"root:{proxy_gid}" not in files.tls_note:
        problems.append(f"tls/README.txt 가 키 파일의 그룹 {proxy_gid} 를 적지 않는다")
    for service in ("embedding", "reranker"):
        user = compose의_user(files.compose, service)
        if user == "":
            problems.append(f"{service} 에 user 가 없다")
        elif f"sudo chown -R {user} models" not in files.guide:
            problems.append(f"안내가 {service} 의 소유 {user} 를 모른다")
    if "mkdir -p models/reranker" not in files.guide:
        problems.append("안내가 models/reranker 를 만들지 않는다")
    if "10001:10001" not in files.models_note:
        problems.append("models/README.txt 가 10001:10001 을 적지 않는다")
    return problems


def 리비전_어긋남(files: 묶음_파일) -> list[str]:
    """안내와 모델 폴더 설명이 적은 모델 리비전이 어긋난 곳."""
    problems: list[str] = []
    if REVISION not in files.guide:
        problems.append("안내에 시험한 리비전이 없다")
    for word in (REVISION, "refs/main", "models/embedding", "models/reranker"):
        if word not in files.models_note:
            problems.append(f"models/README.txt 에 {word} 가 없다")
    return problems


def 폴더_설명_어긋남(files: 묶음_파일) -> list[str]:
    """두 폴더 설명이 적어야 할 낱말 가운데 빠진 것."""
    problems: list[str] = []
    models_words = ("내려받", "폐쇄망", "docker compose up -d --wait --wait-timeout 1800")
    for word in models_words:
        if word not in files.models_note:
            problems.append(f"models/README.txt 에 없는 낱말: {word}")
    for word in ("fullchain.pem", "privkey.pem", "root:101", "640"):
        if word not in files.tls_note:
            problems.append(f"tls/README.txt 에 없는 낱말: {word}")
    return problems


# 프록시가 밖에 여는 포트 둘. API 포트는 컨테이너 안의 8443 으로, 관리 포트는 9443 으로 들어간다.
PUBLISHED_PORTS = (
    '"${RAG_ENGINE_API_BIND:-0.0.0.0}:${RAG_ENGINE_API_PORT:-443}:8443"',
    '"${RAG_ENGINE_ADMIN_BIND:-0.0.0.0}:${RAG_ENGINE_ADMIN_PORT:-8443}:9443"',
)


def 고치지_말_것_어긋남(files: 묶음_파일) -> list[str]:
    """안내가 고치지 말라고 한 것을 compose 가 지키지 않는 곳."""
    problems: list[str] = []
    blocks = re.findall(r"^    ports:\n((?:      - .*\n?)+)", files.compose, flags=re.MULTILINE)
    published = [line.strip().removeprefix("- ") for block in blocks for line in block.splitlines()]
    if published != list(PUBLISHED_PORTS):
        problems.append(
            f"compose 가 밖에 여는 포트가 프록시의 API 포트와 관리 포트 둘이 아니다: {published}"
        )
    if "enable_ipv6: false" not in files.compose:
        problems.append("compose 가 안쪽 네트워크의 IPv6 를 끄지 않는다")
    if "고치지" not in files.guide:
        problems.append("안내에 compose 를 고치지 말라는 말이 없다")
    return problems


def 대응표_어긋남(files: 묶음_파일) -> list[str]:
    """서비스와 이미지의 대응표가 compose 의 서비스와 이미지 줄을 모두 싣지 않는 곳."""
    table = [line for line in files.guide.splitlines() if line.startswith("|")]
    if not table:
        return ["안내에 대응표가 없다"]
    text = "\n".join(table)
    services = compose의_서비스(files.compose)
    if not services:
        return ["compose 에서 서비스를 하나도 읽지 못했다"]
    problems = [
        f"대응표에 서비스 {service} 가 없다"
        for service in sorted(services)
        if f"`{service}`" not in text
    ]
    repositories = re.findall(r"\}/(rag-engine-[a-z]+):", files.compose)
    expected_repositories = [
        "rag-engine-admin",
        "rag-engine-server",
        "rag-engine-server",
        "rag-engine-worker",
    ]
    if sorted(repositories) != expected_repositories:
        problems.append(
            "compose 의 우리 이미지가 관리자 페이지 하나, 서버 둘, 작업자 하나가 아니다: "
            f"{repositories}"
        )
    for repository in sorted(set(repositories)):
        if f"<이름공간>/{repository}" not in text:
            problems.append(f"대응표에 이미지 {repository} 가 없다")
        if f"/{repository}:" not in files.bake:
            problems.append(f"bake 설정에 저장소 {repository} 가 없다")
    for image in re.findall(r"^    image: (?!\$)(\S+)", files.compose, flags=re.MULTILINE):
        repository = re.split(r"[:@]", image, maxsplit=1)[0]
        if ("/" in repository or repository == "nginx") and repository not in text:
            problems.append(f"대응표에 바깥 이미지 {repository} 가 없다")
    return problems


SOURCES_MOUNT = "${RAG_ENGINE_SOURCES_DIR:-./sources}:/sources:ro"
SOURCES_ENVIRONMENT = "RAG_SOURCES_DIR: /sources"
# `.env.example` 에 주석 처리한 예시 줄로 두는 원천 쪽 설정 다섯.
SOURCE_EXAMPLE_NAMES = (
    "RAG_ENGINE_SOURCES_DIR",
    "RAG_SCHEDULE_TIMEZONE",
    "RAG_DELETED_RETENTION_DAYS",
    "RAG_SYNC_RECORD_RETENTION_DAYS",
    "RAG_SOURCE_READ_TIMEOUT_SECONDS",
)


def compose의_서비스_블록(compose: str, service: str) -> str:
    """compose 파일에서 서비스 하나의 들여쓴 줄 전부. 없으면 실패한다."""
    block = re.search(rf"^  {service}:\n((?:    .*\n|\n)+)", compose, flags=re.MULTILINE)
    assert block is not None, f"compose 에 서비스 {service} 가 없다"
    return block.group(1)


def 원천_폴더_어긋남(files: 묶음_파일) -> list[str]:
    """서버 기계의 원천 폴더를 붙이는 compose 와 `.env.example`, 안내, 폴더 설명이 어긋난 곳."""
    problems: list[str] = []
    for service in ("server", "worker"):
        if SOURCES_MOUNT not in compose의_서비스_블록(files.compose, service):
            problems.append(f"{service} 가 원천 폴더를 읽기 전용으로 붙이지 않는다")
    if "/sources" in compose의_서비스_블록(files.compose, "migrate"):
        problems.append("마이그레이션 컨테이너에 원천 폴더를 붙였다")
    if SOURCES_ENVIRONMENT not in files.compose:
        problems.append("compose 가 컨테이너 안의 원천 폴더 경로를 정하지 않는다")
    if "rslave" in files.compose or "propagation" in files.compose:
        problems.append("compose 가 전파 설정을 넣었다. 안내가 다시 띄우라고 적는다")
    for name in SOURCE_EXAMPLE_NAMES:
        if f"# {name}=" not in files.template:
            problems.append(f".env.example 에 {name} 의 예시 줄이 없다")
    # 폴더 경로를 뺀 넷은 예시 값이 설정의 기본값이어야 "적지 않으면 이 값"이라는 주석이 맞는다.
    for name in SOURCE_EXAMPLE_NAMES[1:]:
        default = Settings.model_fields[name.removeprefix("RAG_").lower()].default
        if f"# {name}={default}\n" not in files.template:
            problems.append(f".env.example 의 {name} 예시 값이 설정의 기본값 {default} 과 다르다")
    fixed_names = (
        "RAG_BACKUP_DIR",
        "RAG_DATABASE_URL",
        "RAG_DATA_DIR",
        "RAG_DEFAULT_EMBEDDING_URL",
        "RAG_SOURCES_DIR",
    )
    for name in fixed_names:
        if f"`{name}`" not in files.guide:
            problems.append(f"안내가 compose 가 정하는 값으로 {name} 를 적지 않는다")
    for word in ("하위 폴더", "README.md"):
        if word not in files.sources_note:
            problems.append(f"sources/README.txt 에 없는 낱말: {word}")
    return problems


# `.env.example` 에 주석 처리한 예시 줄로 두는 로그인 유지 시간 셋(분).
LOGIN_EXAMPLE_NAMES = (
    "RAG_LOGIN_TOKEN_MINUTES",
    "RAG_LOGIN_IDLE_MINUTES",
    "RAG_LOGIN_TOTAL_MINUTES",
)


def 로그인_유지_시간_어긋남(files: 묶음_파일) -> list[str]:
    """`.env.example` 의 로그인 유지 시간 예시 줄이 서버 설정이 읽는 이름과 기본값에서 어긋난 곳.
    예시 값이 설정의 기본값이어야 "적지 않으면 이 값"이라는 주석이 맞는다."""
    problems: list[str] = []
    for name in LOGIN_EXAMPLE_NAMES:
        field = Settings.model_fields.get(name.removeprefix("RAG_").lower())
        if field is None:
            problems.append(f"서버 설정에 {name} 이 읽는 칸이 없다")
        elif f"# {name}={field.default}\n" not in files.template:
            problems.append(f".env.example 에 {name}={field.default} 예시 줄이 없다")
    return problems


# 443 리스너가 서버로 넘기지 않아야 하는 경로. 로그인(`auth`)과 계정(`accounts`)의 접두 경로와,
# 그 아래 경로 하나씩이다. 빗금 없는 같은 이름도 넘기지 않아야 한다.
CLOSED_ON_443 = (
    "/api/v1/auth",
    "/api/v1/auth/",
    "/api/v1/auth/login",
    "/api/v1/accounts",
    "/api/v1/accounts/",
    "/api/v1/accounts/x",
)
CLOSED_PREFIXES = ("/api/v1/auth", "/api/v1/accounts")


class 위치(NamedTuple):
    """프록시 설정의 `location` 하나. `kind` 는 `=`(정확 일치), `~`와 `~*`(정규식), `^~`(정규식보다
    앞서는 접두), 빈 글(접두)이다."""

    kind: str
    path: str
    body: str

    @property
    def exact(self) -> bool:
        return self.kind == "="


def 주석을_뺀_설정(site: str) -> str:
    """한 줄이 통째로 주석인 줄을 비운다. 꼬리 주석은 이 설정에 없다."""
    return re.sub(r"^\s*#.*$", "", site, flags=re.MULTILINE)


def 서버_블록(site: str) -> list[str]:
    """프록시 설정의 최상위 `server { ... }` 블록들의 안쪽 글. 들여쓰기 없는 `}` 에서 닫힌다."""
    return re.findall(r"^server \{\n(.*?)^\}", 주석을_뺀_설정(site), flags=re.DOTALL | re.MULTILINE)


# 들여쓰기 네 칸의 `location` 에서 같은 들여쓰기의 `}` 까지.
LOCATION_PATTERN = r"^    location\s+(?:(=|~\*|~|\^~)\s+)?(\S+)\s*\{\n(.*?)^    \}\n"


def 위치_목록(block: str) -> list[위치]:
    """서버 블록의 `location` 들."""
    found = re.findall(LOCATION_PATTERN, block, flags=re.DOTALL | re.MULTILINE)
    return [위치(kind, path, body) for kind, path, body in found]


def 고른_위치(locations: list[위치], path: str) -> 위치 | None:
    """nginx 가 요청 경로에 고르는 `location`. 정확히 같은 것이 먼저다. 가장 긴 접두가 `^~` 이면
    그것이고, 아니면 적힌 차례로 처음 맞는 정규식이고, 없으면 가장 긴 접두다."""
    for location in locations:
        if location.exact and location.path == path:
            return location
    prefixes = [x for x in locations if x.kind in ("", "^~") and path.startswith(x.path)]
    longest = max(prefixes, key=lambda x: len(x.path), default=None)
    if longest is not None and longest.kind == "^~":
        return longest
    for location in locations:
        flags = re.IGNORECASE if location.kind == "~*" else 0
        if location.kind in ("~", "~*") and re.search(location.path, path, flags):
            return location
    return longest


def 쿠키와_로그인_경로_어긋남(files: 묶음_파일) -> list[str]:
    """443 으로 오는 요청을 받는 리스너가 Cookie 머리를 지우지 않거나 로그인·계정 경로를 서버로
    넘기는 곳. 서버는 요청이 어느 포트로 왔는지 몰라 이 둘을 프록시의 설정이 지킨다. 443 리스너는
    컨테이너 안의 8443 에서 듣는 `server` 블록이다."""
    blocks = [
        b for b in 서버_블록(files.site) if re.search(r"^\s*listen\s+8443\b", b, re.MULTILINE)
    ]
    if len(blocks) != 1:
        return [f"443 으로 오는 요청을 받는 server 블록이 하나가 아니다: {len(blocks)}"]
    locations = 위치_목록(blocks[0])
    problems: list[str] = []
    forwarded = [x for x in locations if "proxy_pass" in x.body]
    if len(forwarded) < 4:
        problems.append(f"서버로 넘기는 location 을 거의 못 읽었다: {len(forwarded)}")
    server_level = re.sub(LOCATION_PATTERN, "", blocks[0], flags=re.DOTALL | re.MULTILINE)
    if re.search(r'^\s*proxy_set_header\s+Cookie\s+"";\s*$', server_level, re.MULTILINE) is None:
        problems.append('443 리스너가 Cookie 머리를 지우지 않는다(proxy_set_header Cookie "";)')
    for location in locations:
        if "proxy_set_header" in location.body:
            problems.append(
                f"location {location.path} 가 proxy_set_header 를 따로 적어 "
                "server 의 Cookie 줄이 안 물려진다"
            )
    for path in CLOSED_ON_443:
        chosen = 고른_위치(locations, path)
        if chosen is not None and "proxy_pass" in chosen.body:
            problems.append(f"443 이 {path} 를 서버로 넘긴다(location {chosen.path})")
    # 위 표본에 없는 경로(`= /api/v1/auth/logout` 같은 정확 일치)도 막으려고 서버로 넘기는 location
    # 자체가 두 접두 아래에 있는지 본다.
    for location in forwarded:
        if location.path.startswith(CLOSED_PREFIXES):
            problems.append(
                f"443 이 닫아야 할 경로 아래를 넘기는 location 이 있다: {location.path}"
            )
    return problems


# 관리 포트(admin 22). `.env.example` 에 주석 처리한 예시 줄로 두는 칸이다. compose 의
# `${이름:-기본값}` 이 읽는다.
ADMIN_PORT_EXAMPLES = (
    "# RAG_ENGINE_ADMIN_PORT=8443\n",
    "# RAG_ENGINE_ADMIN_BIND=0.0.0.0\n",
)
MAIN_PY = REPO / "src" / "rag_engine" / "main.py"

# API 포트(프로그램이 부르는 포트). 관리 포트와 같은 모양으로 `.env.example` 에 주석 처리한 예시
# 줄을 두고 compose 의 `${이름:-기본값}` 이 읽는다. 예시 값이 compose 의 기본값이어야 "적지 않으면
# 이 값"이라는 주석이 맞는다.
API_PORT_DEFAULTS = (("RAG_ENGINE_API_PORT", "443"), ("RAG_ENGINE_API_BIND", "0.0.0.0"))


def API_포트_어긋남(files: 묶음_파일) -> list[str]:
    """API 포트의 번호와 여는 주소를 바꾸는 두 설정이 compose, `.env.example`, 안내에서 어긋난
    곳."""
    problems: list[str] = []
    for name, default in API_PORT_DEFAULTS:
        if f"# {name}={default}\n" not in files.template:
            problems.append(f".env.example 에 {name}={default} 예시 줄이 없다")
        if f"${{{name}:-{default}}}" not in files.compose:
            problems.append(f"compose 가 {name} 를 기본값 {default} 으로 읽지 않는다")
    for word in ("RAG_ENGINE_API_PORT", "RAG_ENGINE_API_BIND=127.0.0.1"):
        if word not in files.guide:
            problems.append(f"안내에 없는 낱말: {word}")
    return problems


def 관리_명령_이름() -> set[str]:
    """관리 명령(argparse 의 하위 명령)의 이름. `main.py` 의 `add_parser("이름"` 줄에서 읽는다."""
    return set(re.findall(r'add_parser\(\s*"([a-z-]+)"', MAIN_PY.read_text(encoding="utf-8")))


def 관리자_페이지_어긋남(files: 묶음_파일) -> list[str]:
    """관리자 페이지 컨테이너(`admin`)와 관리 포트의 칸이 compose, `.env.example`, 안내, 서버 설정,
    관리 명령과 어긋난 곳."""
    problems: list[str] = []
    admin = compose의_서비스_블록(files.compose, "admin")
    if not re.search(
        r"^    image: \$\{RAG_ENGINE_NAMESPACE:\?[^}]+\}/rag-engine-admin:"
        r"\$\{RAG_ENGINE_VERSION:\?[^}]+\}$",
        admin,
        flags=re.MULTILINE,
    ):
        problems.append("admin 의 이미지가 서버와 같은 두 변수(없으면 멈춤)로 적히지 않았다")
    if "    ports:" in admin:
        problems.append("admin 이 호스트에 포트를 연다")
    if "    volumes:" in admin:
        problems.append("admin 에 볼륨이 있다")
    if "    env_file:" in admin:
        problems.append("admin 이 .env 를 통째로 받는다(데이터베이스 비밀번호가 들어간다)")
    if "    read_only: true" not in admin or "      - /tmp\n" not in admin:
        problems.append("admin 이 읽기 전용 파일 시스템에 /tmp 만 쓸 수 있게 뜨지 않는다")
    env = re.search(r"^    environment:\n((?:      .*\n)+)", admin, flags=re.MULTILINE)
    if env is None or env.group(1).strip() != "RAG_MAX_UPLOAD_MB: ${RAG_MAX_UPLOAD_MB:-100}":
        problems.append("admin 이 넘기는 환경 변수가 RAG_MAX_UPLOAD_MB 하나가 아니다")
    if "    user:" in admin:
        problems.append("우리 이미지 admin 에 user 를 더했다")
    if "/login" not in admin or "healthcheck:" not in admin:
        problems.append("admin 의 건강 확인이 로그인 화면(/login)을 보지 않는다")
    proxy = compose의_서비스_블록(files.compose, "proxy")
    if "admin" in proxy.split("depends_on:", 1)[-1]:
        problems.append(
            "프록시가 admin 의 건강을 기다린다(관리자 페이지 때문에 443 이 늦게 열린다)"
        )
    for line in ADMIN_PORT_EXAMPLES:
        if line not in files.template:
            problems.append(f".env.example 에 예시 줄이 없다: {line.strip()}")
    for name in ("RAG_ENGINE_ADMIN_PORT", "RAG_ENGINE_ADMIN_BIND"):
        if f"${{{name}:-" not in files.compose:
            problems.append(f"compose 가 {name} 를 읽지 않는다")
    default = Settings.model_fields["max_upload_mb"].default
    if f"# RAG_MAX_UPLOAD_MB={default}\n" not in files.template:
        problems.append(f".env.example 에 RAG_MAX_UPLOAD_MB={default} 예시 줄이 없다")
    if f"${{RAG_MAX_UPLOAD_MB:-{default}}}" not in files.compose:
        problems.append(
            f"admin 의 RAG_MAX_UPLOAD_MB 기본값이 서버 설정의 기본값 {default} 과 다르다"
        )
    timing = Settings.model_fields["search_timing_retention_days"].default
    if f"# RAG_SEARCH_TIMING_RETENTION_DAYS={timing}\n" not in files.template:
        problems.append(f".env.example 의 검색 시간 보관 기간 예시 값이 {timing} 이 아니다")
    for word in ("RAG_ENGINE_ADMIN_PORT", "RAG_ENGINE_ADMIN_BIND=127.0.0.1"):
        if word not in files.guide:
            problems.append(f"안내에 없는 낱말: {word}")
    names = 관리_명령_이름()
    used = {
        tokens[tokens.index("rag-engine") + 1]
        for command in 안내의_명령(files.guide)
        for tokens in [shlex.split(command)]
        if "rag-engine" in tokens[:-1]
    }
    if not {"create-system-admin", "rotate-signing-key"} <= used:
        problems.append(f"안내가 첫 계정과 서명 키 명령을 명령 블록에 적지 않았다: {sorted(used)}")
    for command_name in sorted(used - names):
        problems.append(f"안내의 명령 `rag-engine {command_name}` 이 관리 명령에 없다")
    return problems


def 관리_포트_리스너(site: str) -> list[str]:
    """프록시 설정에서 컨테이너 안의 9443 에서 듣는 `server` 블록들의 안쪽 글."""
    return [b for b in 서버_블록(site) if re.search(r"^\s*listen\s+9443\b", b, re.MULTILINE)]


def 관리_포트_리스너_어긋남(files: 묶음_파일) -> list[str]:
    """관리 포트 리스너가 명세 "요청이 닿는 길"과 어긋난 곳. 모든 경로를 관리자 페이지로 넘기고,
    본문의 크기를 막지 않는 자리는 문서를 올리는 경로 하나뿐이다. 1MiB 를 넘겨 받는 자리는 그 밖에
    평가 세트 CSV 를 받는 두 경로뿐이고, 큰 본문을 받는 자리는 동시에 받는 요청을 넷으로 묶는다."""
    blocks = 관리_포트_리스너(files.site)
    if len(blocks) != 1:
        return [f"관리 포트(9443)에서 듣는 server 블록이 하나가 아니다: {len(blocks)}"]
    block = blocks[0]
    problems: list[str] = []
    locations = 위치_목록(block)
    server_level = re.sub(LOCATION_PATTERN, "", block, flags=re.DOTALL | re.MULTILINE)
    required = (
        r"listen\s+9443\s+ssl;",
        r"ssl_certificate\s+/etc/nginx/tls/fullchain\.pem;",
        r"ssl_certificate_key\s+/etc/nginx/tls/privkey\.pem;",
        r"ssl_protocols\s+TLSv1\.2 TLSv1\.3;",
        r'add_header\s+Strict-Transport-Security\s+"max-age=31536000"\s+always;',
        r"proxy_set_header\s+X-Forwarded-For\s+\$remote_addr;",
        r"proxy_set_header\s+X-Forwarded-Proto\s+\$scheme;",
        r"proxy_request_buffering\s+off;",
        r"proxy_max_temp_file_size\s+0;",
        r"client_max_body_size\s+1m;",
        r"client_body_timeout\s+\d+s;",
        r"limit_conn_status\s+503;",
    )
    for pattern in required:
        if re.search(rf"^\s*{pattern}\s*$", server_level, re.MULTILINE) is None:
            problems.append(f"관리 포트 리스너에 줄이 없다: {pattern}")
    if re.search(r"proxy_set_header\s+Cookie", server_level):
        problems.append("관리 포트 리스너가 Cookie 머리를 건드린다(로그인 쿠키가 지워진다)")
    for location in locations:
        if "proxy_set_header" in location.body:
            problems.append(f"location {location.path} 가 proxy_set_header 를 따로 적었다")
    for path in ("/", "/login", "/api/v1/admin/documents", "/_next/static/x.js", "/mcp"):
        chosen = 고른_위치(locations, path)
        if chosen is None or "proxy_pass http://up_admin;" not in chosen.body:
            problems.append(f"관리 포트가 {path} 를 관리자 페이지로 넘기지 않는다")
    unlimited = [x for x in locations if re.search(r"client_max_body_size\s+0;", x.body)]
    if [x.path for x in unlimited] != ["/api/v1/ingest/"]:
        problems.append(
            f"본문의 크기를 막지 않는 location 이 /api/v1/ingest/ 하나가 아니다: "
            f"{[x.path for x in unlimited]}"
        )
    problems.extend(_csv_본문_한도_어긋남(locations))
    zone = re.search(
        r"^limit_conn_zone\s+\$server_port\s+zone=(\w+):\d+k;",
        주석을_뺀_설정(files.site),
        flags=re.MULTILINE,
    )
    if zone is None:
        problems.append("limit_conn_zone 이 리스너의 포트 번호($server_port)를 열쇠로 두지 않는다")
    written = re.findall(r"^\s*location\s", block, flags=re.MULTILINE)
    if len(written) != len(locations):
        problems.append(
            f"읽지 못한 location 이 있다: {len(written)} 가운데 {len(locations)} 을 읽었다"
        )
    large = [x for x in locations if re.search(r"client_max_body_size\s", x.body)]
    if [x.kind for x in large] != ["", "~"]:
        problems.append(
            "본문 한도를 따로 두는 location 이 문서 접두와 CSV 정규식 둘이 아니다: "
            f"{[x.path for x in large]}"
        )
    for location in large:
        limited = re.search(r"^\s*limit_conn\s+(\w+)\s+(\d+);", location.body, re.MULTILINE)
        if limited is None or zone is None or limited.group(1) != zone.group(1):
            problems.append(f"location {location.path} 가 동시에 받는 요청을 묶지 않는다")
        elif limited.group(2) != "4":
            problems.append(f"location {location.path} 가 동시에 받는 요청을 넷으로 묶지 않는다")
    if any(x.exact and x.path == "/api/v1/ingest" for x in locations) is False:
        problems.append("빗금 없는 /api/v1/ingest 를 정확 일치로 따로 받지 않는다")
    elif "proxy_pass" in next(x for x in locations if x.path == "/api/v1/ingest").body:
        problems.append("빗금 없는 /api/v1/ingest 를 관리자 페이지로 넘긴다")
    if not re.search(
        r"^upstream\s+up_admin\s*\{[^}]*server\s+admin:3000\s+resolve;", files.site, re.MULTILINE
    ):
        problems.append("up_admin 의 뒷단이 `server admin:3000 resolve` 가 아니다")
    return problems


# 평가 세트 CSV 를 받는 두 경로와 그 곁의 경로. 한도를 올리는 것은 앞의 둘뿐이다.
CSV_IMPORT_PATHS = (
    "/api/v1/admin/evaluation-sets/imports",
    "/api/v1/admin/evaluation-sets/0199b2c4-0000-7000-8000-000000000000/imports",
)
SMALL_BODY_PATHS = (
    "/api/v1/admin/evaluation-sets",
    "/api/v1/admin/evaluation-sets/0199b2c4-0000-7000-8000-000000000000",
    "/api/v1/admin/evaluation-sets/0199b2c4-0000-7000-8000-000000000000/queries",
    "/api/v1/admin/evaluation-sets/0199b2c4-0000-7000-8000-000000000000/export",
    "/api/v1/admin/evaluation-sets/a/b/imports",
    "/api/v1/admin/evaluation-sets/imports/x",
    "/api/v1/admin/documents",
    "/login",
)


def _csv_본문_한도_어긋남(locations: list[위치]) -> list[str]:
    """평가 세트 CSV 를 받는 두 경로의 본문 한도가 파일 상한에 다른 칸의 1MiB 를 더한 값이 아니거나,
    다른 경로의 한도가 올라간 곳."""
    limit = f"client_max_body_size {CSV_MAX_BYTES // 2**20 + 1}m;"
    problems: list[str] = []
    for path in CSV_IMPORT_PATHS:
        chosen = 고른_위치(locations, path)
        if chosen is None or limit not in chosen.body:
            problems.append(f"관리 포트가 {path} 의 본문을 `{limit}` 로 받지 않는다")
        elif "proxy_pass http://up_admin;" not in chosen.body:
            problems.append(f"관리 포트가 {path} 를 관리자 페이지로 넘기지 않는다")
    for path in SMALL_BODY_PATHS:
        chosen = 고른_위치(locations, path)
        if chosen is not None and "client_max_body_size" in chosen.body:
            problems.append(f"관리 포트가 {path} 의 본문 한도를 따로 올린다")
    return problems


def 공개_포트의_CSV_한도_어긋남(files: 묶음_파일) -> list[str]:
    """API 포트(기본 443)로 오는 평가 세트 CSV 의 두 경로가 받는 동안 본문을 11MiB 로 막지
    않거나, 그 곁의 경로에 한도를 둔 곳. 서버의 크기 판정은 파일을 다 받은 뒤라, 프록시가 막지
    않으면 받는 동안 서버의 /tmp 가 찬다."""
    blocks = [
        b for b in 서버_블록(files.site) if re.search(r"^\s*listen\s+8443\b", b, re.MULTILINE)
    ]
    if len(blocks) != 1:
        return [f"443 으로 오는 요청을 받는 server 블록이 하나가 아니다: {len(blocks)}"]
    locations = 위치_목록(blocks[0])
    limit = f"client_max_body_size {CSV_MAX_BYTES // 2**20 + 1}m;"
    problems: list[str] = []
    for path in CSV_IMPORT_PATHS:
        chosen = 고른_위치(locations, path)
        if chosen is None or limit not in chosen.body:
            problems.append(f"443 이 {path} 의 본문을 `{limit}` 로 막지 않는다")
        elif "proxy_pass http://up_server;" not in chosen.body:
            problems.append(f"443 이 {path} 를 서버로 넘기지 않는다")
    for path in SMALL_BODY_PATHS:
        chosen = 고른_위치(locations, path)
        if chosen is not None and "client_max_body_size" in chosen.body:
            problems.append(f"443 이 {path} 의 본문 한도를 따로 둔다")
    return problems


REVISION = "5617a9f61b028005a4858fdac845db406aefb181"

# 안내가 bash 블록으로 적는 백업과 복원의 명령. 이름은 단독 compose 시험의 최상위 상수다.
BACKUP_GUIDE_COMMANDS = (
    "BACKUP_CREATE_COMMAND",
    "BACKUP_EJECT_COMMAND",
    "BACKUP_PUT_COMMAND",
    "SERVICES_STOP_COMMAND",
    "BACKUP_RESTORE_COMMAND",
    "BACKUP_RESTORE_UNATTENDED_COMMAND",
    "DATABASE_ONLY_UP_COMMAND",
    "ALL_UP_COMMAND",
    "ROTATE_SIGNING_KEY_COMMAND",
)
# 안내가 적어도 되는 `rag-engine backup …` 명령. 이 밖의 꼴은 시험이 치지 않은 명령이다.
BACKUP_ALLOWED_COMMANDS = (
    "BACKUP_CREATE_COMMAND",
    "BACKUP_CREATE_UNATTENDED_COMMAND",
    "BACKUP_LIST_COMMAND",
    "BACKUP_RESTORE_COMMAND",
    "BACKUP_RESTORE_UNATTENDED_COMMAND",
)
# 관리자 페이지의 복원 칸(`restoreCommands`)이 적는 명령과 그것이 같아야 하는 시험의 상수.
WEB_RESTORE_COMMANDS = {
    "eject": "BACKUP_EJECT_COMMAND",
    "stop": "SERVICES_STOP_COMMAND",
    "restore": "BACKUP_RESTORE_COMMAND",
    "start": "ALL_UP_COMMAND",
    "rotate": "ROTATE_SIGNING_KEY_COMMAND",
}


def 안내의_낱말_명령(guide: str) -> list[tuple[str, ...]]:
    """안내의 bash 명령을 낱말로 가른 꼴. 끝의 `< <파일>`(입력 방향 바꾸기)은 셸의 일이라 뗀다."""
    slot = 시험의_글("FILE_NAME_SLOT")
    mark = "@@FILE_NAME@@"  # 자리 표지에 공백이 있어 낱말로 가르기 전에 바꿔 두고 되돌린다
    commands: list[tuple[str, ...]] = []
    for line in 안내의_명령(guide):
        words = shlex.split(line.replace(slot, mark))
        if len(words) >= 2 and words[-2] == "<":
            words = words[:-2]
        commands.append(tuple(word.replace(mark, slot) for word in words))
    return commands


def 화면의_복원_명령(web: str) -> dict[str, str]:
    """`restoreCommands`가 칸마다 적는 명령. 파일 이름 자리(`${name}`)는 안내의 `<파일 이름>`으로
    바꾼다."""
    found = re.findall(r"^\s+(\w+): [`\"](.*)[`\"],$", web, flags=re.MULTILINE)
    return {key: value.replace("${name}", 시험의_글("FILE_NAME_SLOT")) for key, value in found}


def 서버_안의_백업_폴더() -> str:
    """꺼내기 명령의 `server:<폴더>/<파일 이름>`에서 서버 컨테이너 안의 백업 폴더."""
    source = next(
        word for word in 시험의_명령("BACKUP_EJECT_COMMAND") if word.startswith("server:")
    )
    return source.removeprefix("server:").removesuffix("/" + 시험의_글("FILE_NAME_SLOT"))


def 백업_명령_어긋남(files: 묶음_파일) -> list[str]:
    """안내의 백업·꺼내기·넣기·복원 명령이 단독 compose 시험의 명령 상수, 관리자 페이지의 복원 칸,
    compose의 백업 볼륨과 어긋난 곳. 상수를 맞대는 것이지 그 명령을 모두 실행한다는 뜻은 아니다.
    시험이 실제로 밟는 것은 꺼내기, 넣기, 무인 복원, 데이터베이스만 띄우기, 모두 띄우기다."""
    problems: list[str] = []
    commands = 안내의_낱말_명령(files.guide)

    for name in BACKUP_GUIDE_COMMANDS:
        if 시험의_명령(name) not in commands:
            problems.append(f"안내에 시험의 {name} 명령이 없다: {' '.join(시험의_명령(name))}")

    allowed = {시험의_명령(name) for name in BACKUP_ALLOWED_COMMANDS}
    for words in commands:
        for index in range(len(words) - 1):
            if words[index : index + 2] == ("rag-engine", "backup") and words not in allowed:
                problems.append(f"시험에 명령 상수가 없는 백업 명령이다: {' '.join(words)}")
        if words[:3] == ("docker", "compose", "cp") and words not in (
            시험의_명령("BACKUP_EJECT_COMMAND"),
            시험의_명령("DIAG_EJECT_COMMAND"),
        ):
            problems.append(f"안내하지 않는 docker compose cp 명령이다: {' '.join(words)}")

    screen = 화면의_복원_명령(files.web_backups)
    for key, name in WEB_RESTORE_COMMANDS.items():
        if screen.get(key) != " ".join(시험의_명령(name)):
            problems.append(f"복원 칸의 {key} 명령이 시험과 다르다: {screen.get(key)}")

    volume_dir = 서버_안의_백업_폴더()
    server = compose의_서비스_블록(files.compose, "server")
    worker = compose의_서비스_블록(files.compose, "worker")
    if f"RAG_BACKUP_DIR: {volume_dir}\n" not in files.compose:
        problems.append(f"compose 의 RAG_BACKUP_DIR 이 {volume_dir} 가 아니다")
    if not re.search(r"^  backups: \{\}$", files.compose, flags=re.MULTILINE):
        problems.append("compose 에 backups 볼륨이 없다")
    for service, block in (("server", server), ("worker", worker)):
        if f"      - backups:{volume_dir}\n" not in block:
            problems.append(f"compose 의 {service} 가 backups 볼륨을 {volume_dir} 에 붙이지 않는다")
    return problems


DIAG_DIR = "/diag"
DIAG_VOLUME_COMMENT = "진단 묶음을 두는 볼륨. 지워도 설치는 돌지만 만든 묶음을 모두 잃는다."


def 진단_묶음_볼륨_어긋남(files: 묶음_파일) -> list[str]:
    """compose와 서버 이미지의 진단 묶음 볼륨이 어긋난 곳(diag-bundle 01, 스토리 47·48). 서버
    서비스에 볼륨 `diag`가 `/diag`로 붙고 `RAG_DIAG_DIR`이 같은 경로이며, 이미지를 짓는 파일이 그
    폴더를 사용자 번호 10001의 것으로 만들어 두고, 볼륨이 백업 볼륨·데이터 볼륨과 다른 볼륨이다.
    새 볼륨이 이미지에 폴더가 없는 채 붙으면 root의 것(`0:0 755`)이 되어 서버가 쓰지 못한다.
    같은 줄이 `RAG_ADMIN_PAGE_URL`이 `http://admin:3000`인지와 관리자 페이지 서비스가 3000 포트에서
    받는지도 본다. 서버가 점검으로 닿는 주소와 그 서비스의 포트가 어긋나지 않게 하려는 것이다.
    이 시험은 Docker 없이 글을 맞댈 뿐이고, 실제로 파일이 만들어지는지는 티켓이 손으로 본다."""
    problems: list[str] = []
    compose = files.compose
    server = compose의_서비스_블록(compose, "server")

    env = re.search(r"^\s+RAG_DIAG_DIR: (\S+)$", server, flags=re.MULTILINE)
    if env is None:
        problems.append("compose 의 server 가 RAG_DIAG_DIR 을 정하지 않는다")
        return problems
    volume_dir = env.group(1)
    if volume_dir != DIAG_DIR:
        problems.append(f"compose 의 RAG_DIAG_DIR 이 {DIAG_DIR} 가 아니다: {volume_dir}")

    mounts = re.findall(r"^      - ([a-z]+):(/[^:\s]+)\s*$", server, flags=re.MULTILINE)
    sources = {path: source for source, path in mounts}
    if sources.get(volume_dir) != "diag":
        problems.append(f"compose 의 server 가 diag 볼륨을 {volume_dir} 에 붙이지 않는다")
    if len({source for source, _ in mounts}) != len(mounts):
        problems.append("compose 의 server 가 한 볼륨을 두 자리에 붙인다(셋은 서로 다른 볼륨)")
    if not re.search(r"^  diag: \{\}$", compose, flags=re.MULTILINE):
        problems.append("compose 에 diag 볼륨이 없다")
    if DIAG_VOLUME_COMMENT not in compose:
        problems.append("compose 의 볼륨 절에 diag 볼륨의 주석이 없다")
    if len(re.findall(r"^\s+- diag:", compose, flags=re.MULTILINE)) != 1:
        problems.append("diag 볼륨을 서버 서비스 하나에만 붙이지 않았다")
    if len(re.findall(r"^\s+RAG_DIAG_DIR: ", compose, flags=re.MULTILINE)) != 1:
        problems.append("RAG_DIAG_DIR 을 서버 서비스 하나에만 주지 않았다")

    admin_url = "http://admin:3000"
    if f"RAG_ADMIN_PAGE_URL: {admin_url}\n" not in server:
        problems.append(f"compose 의 server 가 RAG_ADMIN_PAGE_URL 을 {admin_url} 로 주지 않는다")
    if len(re.findall(r"^\s+RAG_ADMIN_PAGE_URL: ", compose, flags=re.MULTILINE)) != 1:
        problems.append("RAG_ADMIN_PAGE_URL 을 서버 서비스 하나에만 주지 않았다")
    if "127.0.0.1:3000" not in compose의_서비스_블록(compose, "admin"):
        problems.append("compose 의 admin 서비스가 3000 포트에서 받지 않는다")

    steps = (("mkdir -p", "만들지"), ("chown 10001:10001", "사용자 번호 10001 의 것으로 만들지"))
    for command, label in steps:
        words = [
            word
            for line in re.findall(rf"{command} ([^\n&\\]+)", files.server_dockerfile)
            for word in line.split()
        ]
        if volume_dir not in words:
            problems.append(f"서버 이미지를 짓는 파일이 {volume_dir} 를 {label} 않는다")
    return problems


# 안내가 bash 블록으로 적는 진단 묶음의 명령. 이름은 단독 compose 시험의 최상위 상수다.
DIAG_GUIDE_COMMANDS = (
    "DIAG_CREATE_COMMAND",
    "DIAG_LIST_COMMAND",
    "DIAG_EJECT_COMMAND",
    "DIAG_DELETE_COMMAND",
    "DIAG_CONTAINER_CREATE_COMMAND",
    "CONTAINER_STATUS_COMMAND",
    "CONTAINER_LOGS_COMMAND",
)
# 안내가 적어도 되는 `rag-engine diag …` 명령. 이 밖의 꼴은 시험이 치지 않은 명령이다.
DIAG_ALLOWED_COMMANDS = ("DIAG_CREATE_COMMAND", "DIAG_LIST_COMMAND", "DIAG_DELETE_COMMAND")
# 화면의 명령 상수(`DIAGNOSTIC_COMMANDS`)의 키와, 그 키가 안내와 같아야 하는 시험의 상수.
WEB_DIAGNOSTIC_COMMANDS = {
    "create": "DIAG_CREATE_COMMAND",
    "list": "DIAG_LIST_COMMAND",
    "eject": "DIAG_EJECT_COMMAND",
    "status": "CONTAINER_STATUS_COMMAND",
    "logs": "CONTAINER_LOGS_COMMAND",
}


def 화면의_진단_명령(web: str) -> dict[str, str]:
    """`DIAGNOSTIC_COMMANDS`가 줄마다 `이름: "명령",` 꼴로 적은 명령. 같은 파일의 다른 상수와 섞이지
    않게 그 상수의 중괄호 안만 읽는다."""
    block = re.search(r"export const DIAGNOSTIC_COMMANDS = \{\n(.*?)\n\} as const;", web, re.DOTALL)
    assert block is not None, "화면에 DIAGNOSTIC_COMMANDS 가 없다"
    found = re.findall(r"^\s+(\w+): \"(.*)\",$", block.group(1), flags=re.MULTILINE)
    return dict(found)


def 화면의_로그_주의(web: str) -> str:
    """화면이 넷째 단계 아래에 보이는 `LOG_WARNING`의 글."""
    found = re.search(r"export const LOG_WARNING =\s*\"(.*)\";", web)
    assert found is not None, "화면에 LOG_WARNING 이 없다"
    return found.group(1)


def 진단_명령_어긋남(files: 묶음_파일) -> list[str]:
    """안내 17절의 진단 명령이 단독 compose 시험의 명령 상수와 화면의 명령
    상수(`DIAGNOSTIC_COMMANDS`)와 어긋난 곳(diag-bundle 15, 스토리 73). 셋이 글자 하나까지 같아야
    한다. 꺼내는 명령이 가리키는 서버 안의 폴더가 compose의 묶음 볼륨이 붙는 자리와 같은지, 안내가
    적는 로그 주의가 화면의 글과 같은지도 본다. 상수를 맞대는 것이지 그 명령을 모두 실행한다는 뜻은
    아니다. 시험이 실제로 밟는 것은 만들기, 꺼내기, 서버 컨테이너가 없을 때의 두 단계, 상태와 로그를
    받는 명령이다."""
    problems: list[str] = []
    commands = 안내의_낱말_명령(files.guide)

    for name in DIAG_GUIDE_COMMANDS:
        if 시험의_명령(name) not in commands:
            problems.append(f"안내에 시험의 {name} 명령이 없다: {' '.join(시험의_명령(name))}")

    allowed = {시험의_명령(name) for name in DIAG_ALLOWED_COMMANDS}
    container_create = 시험의_명령("DIAG_CONTAINER_CREATE_COMMAND")
    for words in commands:
        for index in range(len(words) - 1):
            if words[index : index + 2] == ("rag-engine", "diag") and words not in allowed:
                problems.append(f"시험에 명령 상수가 없는 진단 명령이다: {' '.join(words)}")
        if words[:4] == ("docker", "compose", "up", "--no-start") and words != container_create:
            problems.append(f"시험에 명령 상수가 없는 컨테이너 만들기 명령이다: {' '.join(words)}")
        # 꺼내는 명령은 안내에 둘이다(서버 컨테이너가 있을 때와 두 단계). 하나만 어긋나도 잡으려고
        # 백업과 진단 묶음의 꺼내기 말고는 `docker compose cp`를 받지 않는다.
        if words[:3] == ("docker", "compose", "cp") and words not in (
            시험의_명령("BACKUP_EJECT_COMMAND"),
            시험의_명령("DIAG_EJECT_COMMAND"),
        ):
            problems.append(f"시험에 명령 상수가 없는 꺼내기 명령이다: {' '.join(words)}")

    screen = 화면의_진단_명령(files.web_diagnostics)
    for key, name in WEB_DIAGNOSTIC_COMMANDS.items():
        if screen.get(key) != " ".join(시험의_명령(name)):
            problems.append(f"화면의 {key} 명령이 시험과 다르다: {screen.get(key)}")
    if set(screen) != set(WEB_DIAGNOSTIC_COMMANDS):
        problems.append(f"화면의 명령 키가 시험이 맞대는 키와 다르다: {sorted(screen)}")

    slot = 시험의_글("FILE_NAME_SLOT")
    if f'COMMAND_FILE_NAME_SLOT = "{slot}"' not in files.web_diagnostics:
        problems.append(f"화면의 파일 이름 자리가 {slot} 가 아니다")

    source = next(
        (word for word in 시험의_명령("DIAG_EJECT_COMMAND") if word.startswith("server:")), ""
    )
    if source.removeprefix("server:") != f"{DIAG_DIR}/{slot}":
        problems.append(
            f"꺼내는 명령이 compose 의 묶음 볼륨 {DIAG_DIR} 를 가리키지 않는다: {source}"
        )

    warning = 화면의_로그_주의(files.web_diagnostics)
    if warning not in files.guide:
        problems.append(f"안내에 화면의 로그 주의가 없다: {warning}")
    return problems


def 읽기_토큰_명령_어긋남(files: 묶음_파일) -> list[str]:
    """안내의 읽기 토큰 명령 가운데 설치 스크립트에서 잘못 도는 꼴. `-T`가 없으면 표준 출력이
    터미널인 채 표준 입력을 막았을 때 명령이 돌지 않고, 값을 변수에 받는 명령이 표준 입력을
    막지 않으면 `curl … | bash` 설치에서 뒤의 줄이 돌지 않은 채 종료 코드 0으로 끝난다. 안내의
    다른 명령에 있는 `-T`는 세지 않는다."""
    commands = [line for line in 안내의_명령(files.guide) if "create-reader-token" in line]
    if not commands:
        return ["안내의 bash 블록에 create-reader-token 명령이 없다"]
    problems = [f"`-T`가 없다: {line}" for line in commands if "-T" not in line.split()]
    captures = [line for line in commands if "$(" in line]
    if not captures:
        problems.append("토큰을 변수에 받는 명령이 없다")
    problems.extend(
        f"표준 입력을 막지 않는다: {line}" for line in captures if "</dev/null" not in line
    )
    return problems


# 옮긴 이미지를 견주는 값. 이미지의 ID는 Docker가 이미지를 두는 방식이 다르면 같은 이미지에도
# 다르게 보여, 파일 층의 목록을 해시 한 줄로 줄여 견준다.
LAYERS_VALUE = (
    "docker image inspect --format '{{json .RootFS.Layers}}' \"$image\" | sha256sum | cut -d' ' -f1"
)
LAYERS_FILE = "rag-engine-images.layers"


def 옮긴_이미지_견주기_어긋남(files: 묶음_파일) -> list[str]:
    """받는 기계가 값을 적는 명령과 싣는 기계가 견주는 명령이 같은 값을 읽지 않거나, 그 값이
    파일 층의 목록이 아닌 곳."""
    commands = 안내의_명령(files.guide)
    line = f'echo "$({LAYERS_VALUE}) $image"'
    written = f"for image in $IMAGES; do {line}; done > {LAYERS_FILE}"
    compared = (
        f"for image in $(cut -d' ' -f2 {LAYERS_FILE}); do {line}; done"
        f" | diff - {LAYERS_FILE} && echo 같다"
    )
    problems: list[str] = []
    if written not in commands:
        problems.append(f"받는 기계가 파일 층의 목록을 적는 명령이 없다: {written}")
    if compared not in commands:
        problems.append(f"싣는 기계가 같은 값을 견주는 명령이 없다: {compared}")
    problems.extend(
        f"이미지의 ID를 읽는 명령이 남았다: {command}"
        for command in commands
        if "{{.Id}}" in command
    )
    return problems


# 이름이 정합을 대는 쪽이고, 변이 시험이 같은 이름의 검사가 걸리는지 본다.
정합_검사: dict[str, Callable[[묶음_파일], list[str]]] = {
    "인증서 이름": 인증서_이름_어긋남,
    "프록시 주 설정": 주_설정_어긋남,
    "환경 변수 칸": 환경_변수_칸_어긋남,
    "소유": 소유_어긋남,
    "리비전": 리비전_어긋남,
    "폴더 설명": 폴더_설명_어긋남,
    "고치지 말 것": 고치지_말_것_어긋남,
    "대응표": 대응표_어긋남,
    "원천 폴더": 원천_폴더_어긋남,
    "로그인 유지 시간": 로그인_유지_시간_어긋남,
    "443 쿠키와 로그인 경로": 쿠키와_로그인_경로_어긋남,
    "443 CSV 한도": 공개_포트의_CSV_한도_어긋남,
    "관리자 페이지": 관리자_페이지_어긋남,
    "관리 포트 리스너": 관리_포트_리스너_어긋남,
    "API 포트": API_포트_어긋남,
    "백업 명령": 백업_명령_어긋남,
    "진단 묶음 볼륨": 진단_묶음_볼륨_어긋남,
    "진단 명령": 진단_명령_어긋남,
    "읽기 토큰 명령": 읽기_토큰_명령_어긋남,
    "옮긴 이미지 견주기": 옮긴_이미지_견주기_어긋남,
}

# (걸려야 할 검사, 바꿀 칸, 바꿀 글, 바꾼 글). 칸마다 한 글자라도 어긋나면 그 검사가 걸린다.
정합_변이: tuple[tuple[str, str, str, str], ...] = (
    ("인증서 이름", "site", "fullchain.pem", "chain.pem"),
    (
        "443 CSV 한도",
        "site",
        "        client_max_body_size 11m;\n        proxy_pass http://up_server;\n",
        "        proxy_pass http://up_server;\n",
    ),
    (
        "443 CSV 한도",
        "site",
        "        client_max_body_size 11m;\n        proxy_pass http://up_server;\n",
        "        client_max_body_size 1100m;\n        proxy_pass http://up_server;\n",
    ),
    ("프록시 주 설정", "compose", "./proxy:/etc/rag-engine/proxy:ro", "./proxy:/x:ro"),
    ("환경 변수 칸", "guide", "POSTGRES_PASSWORD", "DB_PASSWORD"),
    ("소유", "guide", "sudo chown root:101 tls/privkey.pem", "sudo chown root:100 tls/privkey.pem"),
    ("리비전", "models_note", REVISION, "0" * 40),
    ("소유", "guide", "sudo chown -R 10001:10001 models", "sudo chown -R 10001:10002 models"),
    ("인증서 이름", "site", "privkey.pem", "key.pem"),
    ("인증서 이름", "compose", "./tls:/etc/nginx/tls:ro", "./tls:/x:ro"),
    ("폴더 설명", "tls_note", "640", "600"),
    ("폴더 설명", "models_note", "폐쇄망", "오프라인"),
    ("고치지 말 것", "guide", "고치지", "건드리지"),
    (
        "고치지 말 것",
        "compose",
        '      - "${RAG_ENGINE_API_BIND:-0.0.0.0}:${RAG_ENGINE_API_PORT:-443}:8443"\n',
        '      - "${RAG_ENGINE_API_BIND:-0.0.0.0}:${RAG_ENGINE_API_PORT:-443}:8443"\n'
        '      - "5432:5432"\n',
    ),
    ("고치지 말 것", "compose", "${RAG_ENGINE_API_PORT:-443}", "${RAG_ENGINE_API_PORT:-444}"),
    ("API 포트", "compose", "${RAG_ENGINE_API_PORT:-443}", "443"),
    ("API 포트", "template", "# RAG_ENGINE_API_PORT=443\n", "# API_PORT=443\n"),
    ("API 포트", "template", "# RAG_ENGINE_API_BIND=0.0.0.0\n", "# API_BIND=0.0.0.0\n"),
    ("API 포트", "guide", "RAG_ENGINE_API_PORT", "RAG_ENGINE_PORT"),
    ("API 포트", "guide", "RAG_ENGINE_API_BIND=127.0.0.1", "RAG_ENGINE_API_BIND=lo"),
    ("대응표", "guide", "| `reranker` |", "| `rerank` |"),
    ("원천 폴더", "compose", SOURCES_MOUNT, "${RAG_ENGINE_SOURCES_DIR:-./sources}:/sources"),
    ("원천 폴더", "compose", SOURCES_MOUNT, "./sources:/sources:ro"),
    ("원천 폴더", "compose", SOURCES_ENVIRONMENT, "RAG_SOURCES_DIR: /srv"),
    (
        "원천 폴더",
        "compose",
        '    command: ["rag-engine", "migrate"]\n',
        '    command: ["rag-engine", "migrate"]\n    volumes:\n      - ./sources:/sources:ro\n',
    ),
    ("원천 폴더", "template", "# RAG_ENGINE_SOURCES_DIR=", "# SOURCES_DIR="),
    ("원천 폴더", "template", "# RAG_DELETED_RETENTION_DAYS=30", "# RAG_DELETED_RETENTION_DAYS=31"),
    ("원천 폴더", "template", "# RAG_SCHEDULE_TIMEZONE=", "# SCHEDULE_TIMEZONE="),
    ("원천 폴더", "template", "# RAG_DELETED_RETENTION_DAYS=", "# DELETED_RETENTION_DAYS="),
    ("원천 폴더", "template", "# RAG_SYNC_RECORD_RETENTION_DAYS=", "# SYNC_RETENTION_DAYS="),
    ("원천 폴더", "template", "# RAG_SOURCE_READ_TIMEOUT_SECONDS=", "# READ_TIMEOUT_SECONDS="),
    ("원천 폴더", "guide", "`RAG_SOURCES_DIR`", "`RAG_SOURCE_DIR`"),
    ("원천 폴더", "sources_note", "하위 폴더", "폴더"),
    ("로그인 유지 시간", "template", "# RAG_LOGIN_TOKEN_MINUTES=5", "# RAG_LOGIN_TOKEN_MINUTES=6"),
    ("로그인 유지 시간", "template", "# RAG_LOGIN_IDLE_MINUTES=", "# LOGIN_IDLE_MINUTES="),
    (
        "로그인 유지 시간",
        "template",
        "# RAG_LOGIN_TOTAL_MINUTES=480",
        "# RAG_LOGIN_TOTAL_MINUTES=60",
    ),
    ("환경 변수 칸", "guide", "RAG_LOGIN_IDLE_MINUTES", "RAG_LOGIN_REST_MINUTES"),
    ("443 쿠키와 로그인 경로", "site", '    proxy_set_header Cookie "";\n', ""),
    (
        "443 쿠키와 로그인 경로",
        "site",
        '    proxy_set_header Cookie "";\n',
        '    # proxy_set_header Cookie "";\n',
    ),
    (
        "443 쿠키와 로그인 경로",
        "site",
        "    location = /health {\n",
        "    location /api/v1/auth/ {\n        proxy_pass http://up_server;\n    }\n"
        "    location = /health {\n",
    ),
    (
        "443 쿠키와 로그인 경로",
        "site",
        "    location /api/v1/admin/ {\n",
        "    location /api/v1/ {\n",
    ),
    (
        "443 쿠키와 로그인 경로",
        "site",
        "    location = /health {\n",
        "    location = /api/v1/accounts/x {\n        proxy_pass http://up_server;\n    }\n"
        "    location = /health {\n",
    ),
    (
        "443 쿠키와 로그인 경로",
        "site",
        "    location = /health {\n",
        "    location = /api/v1/auth/logout {\n        proxy_pass http://up_server;\n    }\n"
        "    location = /health {\n",
    ),
    (
        "443 쿠키와 로그인 경로",
        "site",
        "    location = /health {\n",
        "    location = /health {\n        proxy_set_header Host $host;\n",
    ),
    ("관리자 페이지", "compose", "${RAG_MAX_UPLOAD_MB:-100}", "${RAG_MAX_UPLOAD_MB:-50}"),
    ("관리자 페이지", "compose", "/rag-engine-admin:", "/rag-engine-panel:"),
    ("관리자 페이지", "compose", "  admin:\n", "  admin:\n    env_file: .env\n"),
    ("관리자 페이지", "compose", "  admin:\n", '  admin:\n    ports:\n      - "3000:3000"\n'),
    ("관리자 페이지", "compose", "  admin:\n", "  admin:\n    volumes:\n      - data:/data\n"),
    ("관리자 페이지", "compose", "  admin:\n", "  admin:\n    user: root\n"),
    (
        "관리자 페이지",
        "compose",
        "    depends_on:\n      server:\n        condition: service_healthy\n",
        "    depends_on:\n      server:\n        condition: service_healthy\n"
        "      admin:\n        condition: service_healthy\n",
    ),
    ("관리자 페이지", "template", "# RAG_ENGINE_ADMIN_PORT=8443\n", "# ADMIN_PORT=8443\n"),
    ("관리자 페이지", "template", "# RAG_ENGINE_ADMIN_BIND=0.0.0.0\n", "# ADMIN_BIND=0.0.0.0\n"),
    ("관리자 페이지", "template", "# RAG_MAX_UPLOAD_MB=100\n", "# RAG_MAX_UPLOAD_MB=101\n"),
    (
        "관리자 페이지",
        "template",
        "# RAG_SEARCH_TIMING_RETENTION_DAYS=30\n",
        "# RAG_SEARCH_TIMING_RETENTION_DAYS=31\n",
    ),
    ("관리자 페이지", "guide", "rag-engine create-system-admin", "rag-engine create-admin"),
    ("관리자 페이지", "guide", "RAG_ENGINE_ADMIN_BIND=127.0.0.1", "RAG_ENGINE_ADMIN_BIND=lo"),
    ("관리 포트 리스너", "site", "    listen 9443 ssl;\n", "    listen 9444 ssl;\n"),
    (
        "관리 포트 리스너",
        "site",
        "    client_max_body_size 1m;\n",
        "    client_max_body_size 2m;\n",
    ),
    ("관리 포트 리스너", "site", "    proxy_max_temp_file_size 0;\n", ""),
    (
        "관리 포트 리스너",
        "site",
        "    proxy_max_temp_file_size 0;\n",
        '    proxy_max_temp_file_size 0;\n    proxy_set_header Cookie "";\n',
    ),
    ("관리 포트 리스너", "site", "    client_body_timeout 30s;\n", ""),
    ("관리 포트 리스너", "site", "    limit_conn_status 503;\n", ""),
    ("관리 포트 리스너", "site", "        limit_conn admin_upload 4;\n", ""),
    (
        "관리 포트 리스너",
        "site",
        "        limit_conn admin_upload 4;\n",
        "        limit_conn admin_upload 5;\n",
    ),
    (
        "관리 포트 리스너",
        "site",
        "limit_conn_zone $server_port zone=admin_upload:64k;",
        "limit_conn_zone $binary_remote_addr zone=admin_upload:64k;",
    ),
    (
        "관리 포트 리스너",
        "site",
        "    location / {\n        proxy_pass http://up_admin;\n",
        "    location / {\n        return 404;\n",
    ),
    (
        "관리 포트 리스너",
        "site",
        "    location = /api/v1/ingest {\n        # 관리 포트:",
        "    location = /api/v1/ingest {\n        client_max_body_size 0;\n        # 관리 포트:",
    ),
    ("관리 포트 리스너", "site", "server admin:3000 resolve;", "server admin:3001 resolve;"),
    (
        "관리 포트 리스너",
        "site",
        "        client_max_body_size 11m;\n",
        "        client_max_body_size 1m;\n",
    ),
    (
        "관리 포트 리스너",
        "site",
        "location ~ ^/api/v1/admin/evaluation-sets(/[^/]+)?/imports$ {",
        "location ~ ^/api/v1/admin/evaluation-sets {",
    ),
    (
        "관리 포트 리스너",
        "site",
        "evaluation-sets(/[^/]+)?/imports$",
        "evaluation-sets/imports$",
    ),
    (
        "관리 포트 리스너",
        "site",
        "        client_max_body_size 11m;\n        limit_conn admin_upload 4;\n",
        "        client_max_body_size 11m;\n",
    ),
    (
        "관리 포트 리스너",
        "site",
        "    location / {\n        proxy_pass http://up_admin;\n",
        "    location = /api/v1/admin/groups {\n        client_max_body_size 100m;\n"
        "        limit_conn admin_upload 4;\n        proxy_pass http://up_admin;\n    }\n"
        "    location / {\n        proxy_pass http://up_admin;\n",
    ),
    (
        "관리 포트 리스너",
        "site",
        "    location / {\n        proxy_pass http://up_admin;\n",
        "    location ^~ /api/v1/admin/ {\n        proxy_pass http://up_admin;\n    }\n"
        "    location / {\n        proxy_pass http://up_admin;\n",
    ),
    (
        "백업 명령",
        "guide",
        "docker compose cp server:/backups/<파일 이름> ./",
        "docker compose cp server:/backup/<파일 이름> ./",
    ),
    (
        "백업 명령",
        "guide",
        "docker compose cp server:/backups/<파일 이름> ./\n",
        "docker compose cp server:/backups/<파일 이름> ./\n"
        "docker compose cp ./<파일 이름> server:/backups/\n",
    ),
    ("백업 명령", "guide", "set -C; umask 077; cat >", "umask 077; cat >"),
    ("백업 명령", "guide", "backup restore <파일 이름> --yes", "backup restore <파일 이름> -y"),
    ("백업 명령", "guide", "docker compose up -d --wait postgres", "docker compose up -d --wait"),
    (
        "백업 명령",
        "guide",
        "docker compose stop server worker admin",
        "docker compose stop server worker",
    ),
    ("백업 명령", "guide", "rag-engine backup create", "rag-engine backup make"),
    (
        # 필수 명령은 그대로 두고 허용된 꼴 밖의 `rag-engine backup` 명령 한 줄만 더한다.
        "백업 명령",
        "guide",
        "docker compose cp server:/backups/<파일 이름> ./\n",
        "docker compose cp server:/backups/<파일 이름> ./\n"
        "docker compose run --rm --no-deps server rag-engine backup delete <파일 이름>\n",
    ),
    (
        "백업 명령",
        "guide",
        "docker compose exec server rag-engine rotate-signing-key",
        "rag-engine rotate-signing-key",
    ),
    (
        "백업 명령",
        "web_backups",
        "docker compose stop server worker admin",
        "docker compose stop server worker",
    ),
    (
        "백업 명령",
        "web_backups",
        "--no-deps server rag-engine backup restore",
        "server rag-engine backup restore",
    ),
    ("백업 명령", "compose", "      - backups:/backups\n", "      - backups:/bk\n"),
    ("백업 명령", "compose", "  backups: {}\n", ""),
    ("백업 명령", "compose", "RAG_BACKUP_DIR: /backups\n", "RAG_BACKUP_DIR: /bk\n"),
    (
        "관리 포트 리스너",
        "site",
        "    location /api/v1/ingest/ {\n        client_max_body_size 0;\n",
        "    location /api/v1/ingest/ {\n",
    ),
    # 진단 묶음 볼륨. 붙는 자리, 설정, 볼륨 선언, 주석, 이미지의 폴더, 볼륨의 구분,
    # 붙는 서비스의 수를 하나씩 어긋낸다.
    ("진단 묶음 볼륨", "compose", "      - diag:/diag\n", "      - diag:/dg\n"),
    ("진단 묶음 볼륨", "compose", "      - diag:/diag\n", "      - backups:/diag\n"),
    ("진단 묶음 볼륨", "compose", "RAG_DIAG_DIR: /diag\n", "RAG_DIAG_DIR: /dg\n"),
    ("진단 묶음 볼륨", "compose", "  diag: {}\n", ""),
    ("진단 묶음 볼륨", "compose", "지워도 설치는 돌지만", "지우면"),
    (
        "진단 묶음 볼륨",
        "compose",
        "  RAG_SOURCES_DIR: /sources\n",
        "  RAG_SOURCES_DIR: /sources\n  RAG_DIAG_DIR: /diag\n",
    ),
    (
        "진단 묶음 볼륨",
        "compose",
        "    # 임베딩 서버가 건강해질 때도",
        "      - diag:/diag\n    # 임베딩 서버가 건강해질 때도",
    ),
    (
        "진단 묶음 볼륨",
        "compose",
        "RAG_ADMIN_PAGE_URL: http://admin:3000\n",
        "RAG_ADMIN_PAGE_URL: http://admin:3001\n",
    ),
    (
        "진단 묶음 볼륨",
        "server_dockerfile",
        "mkdir -p /data /backups /diag",
        "mkdir -p /data /backups",
    ),
    (
        "진단 묶음 볼륨",
        "server_dockerfile",
        "chown 10001:10001 /data /backups /diag",
        "chown 10001:10001 /data /backups",
    ),
    # 데이터 볼륨 자리에 diag 를 붙여 한 볼륨이 두 자리에 붙게 한다.
    ("진단 묶음 볼륨", "compose", "      - data:/data\n", "      - diag:/data\n"),
    # 관리자 페이지가 받는 포트를 바꾼다(서버가 닿는 주소와 어긋난다).
    ("진단 묶음 볼륨", "compose", "http://127.0.0.1:3000/login", "http://127.0.0.1:3001/login"),
    # 진단 명령. 안내의 명령과 로그 주의, 화면의 명령 상수와 로그 주의를 한 글자씩 어긋낸다.
    ("진단 명령", "guide", "rag-engine diag create", "rag-engine diag make"),
    ("진단 명령", "guide", "rag-engine diag list\n```", "rag-engine diag ls\n```"),
    (
        "진단 명령",
        "guide",
        "docker compose run --rm --no-deps server rag-engine diag delete",
        "docker compose run --rm --no-deps server rag-engine diag remove",
    ),
    (
        "진단 명령",
        "guide",
        "docker compose cp server:/diag/<파일 이름> ./\n```\n\n한 번도",
        "docker compose cp server:/dg/<파일 이름> ./\n```\n\n한 번도",
    ),
    (
        "진단 명령",
        "guide",
        "docker compose up --no-start --no-deps server",
        "docker compose up --no-deps server",
    ),
    (
        "진단 명령",
        "guide",
        "docker compose ps -a\ndocker compose logs --tail 200\n",
        "docker compose ps\ndocker compose logs --tail 200\n",
    ),
    (
        "진단 명령",
        "guide",
        "docker compose ps -a\ndocker compose logs --tail 200\n",
        "docker compose ps -a\ndocker compose logs --tail 100\n",
    ),
    ("진단 명령", "guide", "보내기 전에 훑어보세요.", "보내기 전에 읽어 보세요."),
    (
        # 필수 명령은 그대로 두고 허용된 꼴 밖의 `rag-engine diag` 명령 한 줄만 더한다.
        "진단 명령",
        "guide",
        "rag-engine diag list\n```",
        "rag-engine diag list\ndocker compose run --rm --no-deps server rag-engine diag purge\n```",
    ),
    (
        # 필수 명령은 그대로 두고 허용된 꼴 밖의 `docker compose cp` 한 줄만 더한다.
        "진단 명령",
        "guide",
        "docker compose cp server:/diag/<파일 이름> ./\n```\n\n한 번도",
        "docker compose cp server:/diag/<파일 이름> ./\n"
        "docker compose cp ./<파일 이름> server:/diag/\n```\n\n한 번도",
    ),
    (
        "진단 명령",
        "web_diagnostics",
        "docker compose run --rm --no-deps server rag-engine diag create",
        "docker compose run --rm --no-deps server rag-engine diag make",
    ),
    (
        "진단 명령",
        "web_diagnostics",
        'eject: "docker compose cp server:/diag/<파일 이름> ./"',
        'eject: "docker compose cp server:/dg/<파일 이름> ./"',
    ),
    (
        "진단 명령",
        "web_diagnostics",
        'logs: "docker compose logs --tail 200"',
        'logs: "docker compose logs --tail 100"',
    ),
    (
        "진단 명령",
        "web_diagnostics",
        'status: "docker compose ps -a"',
        'status: "docker compose ps"',
    ),
    ("진단 명령", "web_diagnostics", "보내기 전에 훑어보세요.", "보내기 전에 읽어 보세요."),
    (
        "진단 명령",
        "web_diagnostics",
        'COMMAND_FILE_NAME_SLOT = "<파일 이름>"',
        'COMMAND_FILE_NAME_SLOT = "<이름>"',
    ),
    (
        "읽기 토큰 명령",
        "guide",
        "exec -T server rag-engine create-reader-token",
        "exec server rag-engine create-reader-token",
    ),
    ("읽기 토큰 명령", "guide", "</dev/null", ""),
    ("읽기 토큰 명령", "guide", "rag-engine create-reader-token", "rag-engine read-token"),
    ("읽기 토큰 명령", "guide", "$(docker compose exec -T", "<(docker compose exec -T"),
    # 옮긴 이미지 견주기. 받는 기계의 값만, 싣는 기계의 값만, 두 쪽의 값을 함께 어긋낸다.
    (
        "옮긴 이미지 견주기",
        "guide",
        "in $IMAGES; do echo \"$(docker image inspect --format '{{json .RootFS.Layers}}'",
        "in $IMAGES; do echo \"$(docker image inspect --format '{{json .Config}}'",
    ),
    (
        "옮긴 이미지 견주기",
        "guide",
        "images.layers); do echo \"$(docker image inspect --format '{{json .RootFS.Layers}}'",
        "images.layers); do echo \"$(docker image inspect --format '{{json .Config}}'",
    ),
    (
        "옮긴 이미지 견주기",
        "guide",
        "'{{json .RootFS.Layers}}' \"$image\" | sha256sum | cut -d' ' -f1",
        "'{{.Id}}' \"$image\"",
    ),
    ("옮긴 이미지 견주기", "guide", "done > rag-engine-images.layers", "done > images.txt"),
    ("옮긴 이미지 견주기", "guide", "diff - rag-engine-images.layers", "cat"),
    (
        # 두 명령은 그대로 두고 ID를 읽는 명령 한 줄만 더한다.
        "옮긴 이미지 견주기",
        "guide",
        "docker load -i rag-engine-images.tar\n",
        "docker load -i rag-engine-images.tar\ndocker image inspect --format '{{.Id}}' nginx\n",
    ),
)


def test_이_저장소의_설치_안내는_묶음의_다른_파일과_어긋나지_않는다() -> None:
    files = 묶음_파일_읽기()
    for label, check in 정합_검사.items():
        assert check(files) == [], f"{label}: {check(files)}"


def test_한_칸만_어긋난_안내와_묶음의_파일을_잡는다() -> None:
    files = 묶음_파일_읽기()
    assert set(label for label, *_ in 정합_변이) == set(정합_검사)
    for label, field, old, new in 정합_변이:
        original: str = getattr(files, field)
        assert old in original, f"{label}: 바꿀 글이 {field} 에 없다"
        changed = files._replace(**{field: original.replace(old, new)})
        assert 정합_검사[label](changed) != [], f"{label}: 어긋남을 못 잡았다"


def 바깥_이미지(compose: str) -> list[str]:
    """compose 가 digest 로 고정한 바깥 이미지. 같은 이미지는 한 번만, 나온 차례로 센다."""
    found = re.findall(r"^    image: (\S+@sha256:[0-9a-f]{64})\s*$", compose, flags=re.MULTILINE)
    return list(dict.fromkeys(found))


def 서비스의_바깥_이미지(compose: str) -> dict[str, str]:
    """digest 로 고정한 바깥 이미지를 쓰는 compose 서비스와 그 이미지."""
    pattern = r"^  ([a-z]+):\n(?:    .*\n|\n)*?    image: (\S+@sha256:[0-9a-f]{64})\s*$"
    return dict(re.findall(pattern, compose, flags=re.MULTILINE))


def 폐쇄망_어긋남(guide: str, compose: str) -> list[str]:
    """폐쇄망 절이 적은 로컬 이름이 compose 가 고정한 digest 와 어긋난 곳. 로컬 이름의 태그는
    digest 의 앞 12자이고, `docker tag` 줄과 담는 목록과 `compose.override.yaml` 이 같은 이름을
    써야 한다."""
    problems: list[str] = []
    commands = 안내의_명령(guide)
    override = dict(
        re.findall(r"^  ([a-z]+):\n    image: (rag-engine-offline/\S+)$", guide, flags=re.MULTILINE)
    )
    images = 바깥_이미지(compose)
    if len(images) != 4:
        problems.append(f"바깥 이미지가 넷이 아니다: {len(images)}")
    save_lines = [line for line in commands if line.startswith("IMAGES=")]
    local_names: dict[str, str] = {}
    for image in images:
        digest = image.rsplit("sha256:", 1)[1][:12]
        tagged = [
            line
            for line in commands
            if line.startswith(f"docker tag {image} rag-engine-offline/")
            and line.endswith(f":{digest}")
        ]
        if len(tagged) != 1:
            problems.append(f"digest 앞 12자를 태그로 단 docker tag 줄이 하나가 아니다: {image}")
            continue
        name = tagged[0].rsplit(" ", 1)[1]
        local_names[image] = name
        if not any(name in line for line in save_lines):
            problems.append(f"담는 목록(IMAGES)에 로컬 이름이 없다: {name}")
    outside = 서비스의_바깥_이미지(compose)
    expected = {"proxy", "postgres", "embedding", "reranker", "qdrant"}
    if set(outside) != expected:
        problems.append(f"바깥 이미지를 쓰는 서비스가 {sorted(expected)} 가 아니다")
    if set(override) != expected:
        problems.append(f"안내의 override 가 {sorted(expected)} 를 덮지 않는다: {sorted(override)}")
    for service, image in outside.items():
        name = local_names.get(image, "")
        if override.get(service) != name:
            problems.append(f"compose.override.yaml 의 {service} 가 {name!r} 을 쓰지 않는다")
    return problems


def test_이_저장소의_폐쇄망_절은_compose가_고정한_digest의_로컬_이름을_쓴다() -> None:
    guide = GUIDE.read_text(encoding="utf-8")
    compose = (STANDALONE / "compose.yaml").read_text(encoding="utf-8")
    assert 폐쇄망_어긋남(guide, compose) == []


def test_digest와_다른_로컬_이름을_적은_폐쇄망_절을_잡는다() -> None:
    guide = GUIDE.read_text(encoding="utf-8")
    compose = (STANDALONE / "compose.yaml").read_text(encoding="utf-8")
    first = 바깥_이미지(compose)[0]
    digest = first.rsplit("sha256:", 1)[1][:12]
    assert digest in guide
    broken = guide.replace(f":{digest}", ":000000000000")
    assert 폐쇄망_어긋남(broken, compose) != []
    other_end = "1" if first.endswith("0") else "0"
    assert 폐쇄망_어긋남(guide, compose.replace(first, first[:-1] + other_end)) != []
    swapped = guide.replace(
        "  proxy:\n    image: rag-engine-offline/nginx:583b7f2fce1c",
        "  proxy:\n    image: rag-engine-offline/tei:2538ea1c9640",
    )
    assert swapped != guide
    assert 폐쇄망_어긋남(swapped, compose) != []


def test_배포_파일_묶음에_안내와_두_폴더의_설명이_든다(tmp_path: Path) -> None:
    built = build_bundle(STANDALONE, tmp_path, "0.1.0-rc.1", "njh6803")
    with tarfile.open(built) as archive:
        names = set(archive.getnames())
        root = "rag-engine-0.1.0-rc.1"
        for relative, source in (
            ("README.md", GUIDE),
            ("tls/README.txt", TLS_NOTE),
            ("models/README.txt", MODELS_NOTE),
            ("sources/README.txt", SOURCES_NOTE),
        ):
            assert f"{root}/{relative}" in names, f"묶음에 {relative} 가 없다"
            member = archive.extractfile(f"{root}/{relative}")
            assert member is not None
            assert member.read().decode("utf-8") == source.read_text(encoding="utf-8")
        assert f"{root}/models/embedding" not in names
        assert f"{root}/sources/regulations" not in names


def test_라이선스_글_두_벌은_같고_사실이_아닌_문장이_없다() -> None:
    text = LICENSE.read_text(encoding="utf-8")
    assert (STANDALONE / "LICENSE").read_text(encoding="utf-8") == text
    assert "저마다의 라이선스를 따릅니다." in text
    assert UNTRUE_LICENSE_SENTENCE not in text


# 0.1.0의 소개 글이 드는 파일 형식은 서버가 받는 것과 같아야 한다. 처음 설치하는 운영자가 되는
# 일과 아직 되지 않는 일을 이 글에서 읽는다(release-0-1 티켓 08). "아직 되지 않는 일" 문단은 받지
# 않는 형식을 부르므로 빼고 본다. 아래 이름에 없는 형식은 이 시험이 보지 못한다.
INTRO = REPO / "docs" / "release-notes" / "intro" / "0.1.0.md"
INTRO_NOT_YET: Final = "**아직 되지 않는 일"
DOCUMENT_FORMAT_NAME: Final = re.compile(
    r"(?<![A-Za-z])(?:PDF|DOCX|DOC|HWPX|HWP|XLSX|XLS|PPTX|PPT|TXT|HTML|ODT|RTF)(?![A-Za-z])"
)


def _intro_format_problems(text: str) -> list[str]:
    paragraphs = text.split("\n\n")
    not_yet = [one for one in paragraphs if one.startswith(INTRO_NOT_YET)]
    if len(not_yet) != 1:
        return [f"'{INTRO_NOT_YET}'로 시작하는 문단이 하나가 아니다: {len(not_yet)}개"]
    named = {
        name
        for one in paragraphs
        if one not in not_yet
        for name in DOCUMENT_FORMAT_NAME.findall(one)
    }
    accepted = {extension.removeprefix(".").upper() for extension in SUPPORTED_EXTENSIONS}
    return [f"서버가 받는데 소개 글에 없다: {name}" for name in sorted(accepted - named)] + [
        f"서버가 받지 않는데 소개 글이 든다: {name}" for name in sorted(named - accepted)
    ]


def test_이_저장소의_소개_글이_드는_파일_형식은_서버가_받는_형식과_같다() -> None:
    assert _intro_format_problems(INTRO.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("PDF, DOCX를 받습니다.\n\n**아직 되지 않는 일.** HWP는 안 됩니다.", "없다: HWPX"),
        ("PDF, DOCX, HWPX, XLSX를 받습니다.\n\n**아직 되지 않는 일.** HWP.", "든다: XLSX"),
        ("PDF, DOCX, HWPX, HWP를 받습니다.\n\n**아직 되지 않는 일.** 없습니다.", "든다: HWP"),
        ("PDF, DOCX, HWPX를 받습니다.", "하나가 아니다"),
    ],
)
def test_파일_형식이_어긋난_소개_글을_잡는다(text: str, expected: str) -> None:
    assert any(expected in problem for problem in _intro_format_problems(text))


def test_배포_파일_묶음의_맨_위에_저장소의_라이선스_파일이_그대로_든다(tmp_path: Path) -> None:
    built = build_bundle(STANDALONE, tmp_path, "0.1.0-rc.1", "njh6803")
    with tarfile.open(built) as archive:
        name = "rag-engine-0.1.0-rc.1/LICENSE"
        assert name in archive.getnames(), "묶음에 LICENSE 가 없다"
        member = archive.extractfile(name)
        assert member is not None
        assert member.read() == LICENSE.read_bytes()


# 안내가 보이는 `/api/v1` 요청의 이름. 서버는 받는다고 적히지 않은 이름과 본문을 422로 거절하므로
# (release-0-1 티켓 01), 안내의 요청이 틀리면 따라 친 운영자가 오류를 받는다. 본문과 주소 뒤의
# 이름은 계약 파일에 적힌 것만 본다. 본문의 맨 위 이름까지만 보고 안쪽 객체의 이름은 보지 않는다.
OPENAPI = REPO / "openapi.json"


class _Parameter(BaseModel):
    name: str
    location: str = Field(alias="in")


class _ApiOperation(BaseModel):
    parameters: list[_Parameter] = []
    request_body: dict[str, JsonValue] | None = Field(default=None, alias="requestBody")


class _Schema(BaseModel):
    ref: str | None = Field(default=None, alias="$ref")
    any_of: list[dict[str, JsonValue]] = Field(default=[], alias="anyOf")
    one_of: list[dict[str, JsonValue]] = Field(default=[], alias="oneOf")
    properties: dict[str, JsonValue] = {}


class _Components(BaseModel):
    schemas: dict[str, dict[str, JsonValue]]


class _Contract(BaseModel):
    paths: dict[str, dict[str, _ApiOperation]]
    components: _Components


def _body_names(schema: dict[str, JsonValue], contract: _Contract) -> set[str]:
    """본문 스키마가 받는 맨 위 이름. 둘 가운데 하나를 받는 본문이면 둘의 이름을 합친다."""
    parsed = _Schema.model_validate(schema)
    if parsed.ref is not None:
        return _body_names(contract.components.schemas[parsed.ref.rsplit("/", 1)[-1]], contract)
    names = set(parsed.properties)
    for option in (*parsed.any_of, *parsed.one_of):
        names |= _body_names(option, contract)
    return names


class _ApiRequest(NamedTuple):
    method: str
    path: str
    query: list[str]
    body: list[str] | None


_QUERY_OR_BODY_FLAGS: Final = (
    "-d",
    "--data",
    "--data-raw",
    "--data-binary",
    "--data-urlencode",
    "--json",
)
_FORM_FLAGS: Final = ("-F", "--form", "--form-string")
_METHOD_FLAGS: Final = ("-X", "--request")


def _data_names(item: str) -> list[str]:
    """`-d` 따위의 값이 싣는 이름. JSON 객체면 맨 위 이름이고 아니면 `이름=값&…`의 이름이다.
    파일에서 읽는 값(`@파일`)의 이름은 보지 못한다."""
    if item.startswith("@"):
        return []
    if item.startswith("{"):
        return list(TypeAdapter(dict[str, JsonValue]).validate_json(item))
    return [name for name, _ in parse_qsl(item, keep_blank_values=True)]


def _api_request(command: str) -> _ApiRequest | None:
    """`/api/v1`을 부르는 curl 명령의 메서드, 경로, 주소 뒤의 이름, 본문의 이름. 아니면 `None`.

    못 보는 것: `curl`로 시작하지 않는 명령, 산문 속의 요청, 옵션에 값을 붙여 쓴 꼴(`-d'{}'`,
    `--json={}`), 파일에서 읽는 본문의 이름."""
    words = shlex.split(command)
    urls = [
        word for word in words if word.startswith(("https://", "http://")) and "/api/v1/" in word
    ]
    if not words or words[0] != "curl" or not urls:
        return None
    url = urlsplit(urls[0])
    pairs = list(zip(words, words[1:], strict=False))
    data = [(flag, value) for flag, value in pairs if flag in _QUERY_OR_BODY_FLAGS]
    form = [value for flag, value in pairs if flag in _FORM_FLAGS]
    methods = [value for flag, value in pairs if flag in _METHOD_FLAGS]
    query = [name for name, _ in parse_qsl(url.query, keep_blank_values=True)]
    if "-G" in words or "--get" in words:
        # `--data-urlencode`는 값의 `&`를 글자로 싣고, 나머지는 `&`에서 다음 이름이 시작한다.
        for flag, value in data:
            if flag == "--data-urlencode":
                query.append(value.split("=", 1)[0])
            else:
                query += _data_names(value)
        data = []
    body = None
    if data or form:
        body = [name for _, item in data for name in _data_names(item)]
        body += [item.split("=", 1)[0] for item in form]
    method = methods[0] if methods else ("POST" if body is not None else "GET")
    return _ApiRequest(method.lower(), url.path, query, body)


def _find_operation(contract: _Contract, request: _ApiRequest) -> _ApiOperation | None:
    """글자 그대로 맞는 경로를 먼저 찾고, 없으면 `{이름}` 자리가 있는 경로를 찾는다."""
    for path, item in sorted(contract.paths.items(), key=lambda entry: entry[0].count("{")):
        pattern = re.sub(r"\\\{[^/]+?\\\}", "[^/]+", re.escape(path))
        if re.fullmatch(pattern, request.path) and request.method in item:
            return item[request.method]
    return None


def 안내의_API_요청_어긋남(guide: str, contract_text: str) -> list[str]:
    """안내의 `/api/v1` 요청 가운데 계약과 어긋난 것."""
    contract = _Contract.model_validate_json(contract_text)
    requests = [found for line in 안내의_명령(guide) if (found := _api_request(line))]
    if not requests:
        return ["안내의 bash 블록에 /api/v1 요청이 없다"]
    problems: list[str] = []
    for request in requests:
        label = f"{request.method.upper()} {request.path}"
        operation = _find_operation(contract, request)
        if operation is None:
            problems.append(f"계약에 없는 요청: {label}")
            continue
        accepted = {item.name for item in operation.parameters if item.location == "query"}
        problems += [
            f"{label}: 주소 뒤에서 받지 않는 이름 {name}"
            for name in request.query
            if name not in accepted
        ]
        if request.body is None:
            continue
        if operation.request_body is None:
            problems.append(f"{label}: 본문을 받지 않는 요청에 본문을 싣는다")
            continue
        content = TypeAdapter(dict[str, dict[str, dict[str, JsonValue]]]).validate_python(
            operation.request_body["content"]
        )
        names: set[str] = set()
        for media in content.values():
            names |= _body_names(media["schema"], contract)
        problems += [
            f"{label}: 본문에서 받지 않는 이름 {name}" for name in request.body if name not in names
        ]
    return problems


def test_이_저장소의_설치_안내의_API_요청은_계약이_받는_이름만_쓴다() -> None:
    guide = GUIDE.read_text(encoding="utf-8")

    assert 안내의_API_요청_어긋남(guide, OPENAPI.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        (
            'documents?source=default"',
            'documents?sorce=default"',
            "주소 뒤에서 받지 않는 이름 sorce",
        ),
        ('{"apply_empty":true}', '{"aply_empty":true}', "본문에서 받지 않는 이름 aply_empty"),
        (
            "sources/regulations/check \\\n",
            "sources/regulations/check -d '{}' \\\n",
            "본문을 받지 않는 요청에 본문을 싣는다",
        ),
        ("sources/regulations/restore", "sources/regulations/revive", "계약에 없는 요청"),
    ],
    ids=["query-name", "body-name", "body-on-bodyless", "unknown-path"],
)
def test_계약과_어긋난_API_요청을_적은_안내를_잡는다(old: str, new: str, expected: str) -> None:
    guide = GUIDE.read_text(encoding="utf-8")
    assert old in guide, old

    problems = 안내의_API_요청_어긋남(
        guide.replace(old, new, 1), OPENAPI.read_text(encoding="utf-8")
    )

    assert any(expected in problem for problem in problems), problems


def test_API_요청이_하나도_모이지_않으면_실패한다() -> None:
    problems = 안내의_API_요청_어긋남("```bash\nls\n```\n", OPENAPI.read_text(encoding="utf-8"))

    assert problems == ["안내의 bash 블록에 /api/v1 요청이 없다"]


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        (
            "curl https://h/api/v1/ingest/documents -F file=@a.pdf -F grop=x",
            "본문에서 받지 않는 이름 grop",
        ),
        (
            """curl https://h/api/v1/admin/sources --data-raw '{"nmae":"x"}'""",
            "본문에서 받지 않는 이름 nmae",
        ),
        (
            "curl -X DELETE https://h/api/v1/admin/tokens/1 --json '{}'",
            "본문을 받지 않는 요청에 본문을 싣는다",
        ),
        ("curl http://127.0.0.1:8000/api/v1/admin/documents?zz=1", "주소 뒤에서 받지 않는 이름 zz"),
        (
            "curl -G https://h/api/v1/admin/documents -d 'source=default&zz=1'",
            "주소 뒤에서 받지 않는 이름 zz",
        ),
    ],
    ids=["form-name", "data-raw", "json-on-bodyless", "plain-http", "get-joined-data"],
)
def test_다른_꼴로_적은_어긋난_API_요청도_잡는다(command: str, expected: str) -> None:
    guide = f"```bash\n{command}\n```\n"

    problems = 안내의_API_요청_어긋남(guide, OPENAPI.read_text(encoding="utf-8"))

    assert any(expected in problem for problem in problems), problems


@pytest.mark.parametrize(
    "command",
    [
        "TOKEN=$(curl https://h/api/v1/admin/documents?zz=1)",
        "curl https://h/api/v1/admin/sources -d'{\"nmae\":1}'",
        "curl https://h/api/v1/admin/sources --data @body.json",
    ],
    ids=["not-starting-with-curl", "attached-value", "body-from-file"],
)
def test_못_보는_API_요청의_꼴은_지나간다(command: str) -> None:
    guide = f"```bash\ncurl https://h/api/v1/admin/documents\n{command}\n```\n"

    assert 안내의_API_요청_어긋남(guide, OPENAPI.read_text(encoding="utf-8")) == []
