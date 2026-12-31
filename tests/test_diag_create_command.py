"""`rag-engine diag create`(diag-bundle 티켓 05, 명세 "관리 명령", "묶음 폴더가 없거나 쓸 수 없을
때", "예외의 글을 묶음에 싣지 않는다", 스토리 33, 36, 37, 40, 43, 49, 50, 60, 69).

관리 명령을 실제로 실행한다(선례 `tests/test_backup_create_command.py`). 폴더는 진짜이고,
데이터베이스는 아무것도 듣지 않는 포트를 가리켜 닿지 못하는 경우를 만든다. 닿는 경우는 테스트
PostgreSQL로 본다. 표준 출력은 만든 묶음의 이름 한 줄만의 것이고 점검 결과와 진행과 로그는 표준
오류로 간다.
"""

import json
import os
import threading
import time
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from rag_engine.adapters.postgres.diag_activity_reader import PostgresDiagActivityReader
from rag_engine.adapters.postgres.migrate import head_revision
from rag_engine.domain.diag_bundles import DiagFolderError
from rag_engine.domain.entities import JsonValue
from rag_engine.domain.service_reach import ReachResult
from rag_engine.main import main

# 아무것도 듣지 않는 포트. 닿아 보면 연결 거부로 끝난다.
UNREACHABLE_DATABASE = "postgresql+psycopg://rag:SECRET-PASSWORD@127.0.0.1:1/ragdb"
# 임베딩 서버와 리랭커도 아무것도 듣지 않는 포트를 가리키게 할 때 쓴다.
UNREACHABLE_SERVICE = "http://127.0.0.1:1"
NAME_PATTERN = r"rag-engine-diag-\d{8}T\d{6}Z-command\.json"
UNAVAILABLE_TEXT = (
    "진단 묶음을 둘 폴더가 없습니다. compose.yaml을 새 배포 파일 묶음의 것으로 바꾸세요."
    " 이미 바꿨다면 서버가 진단 묶음 볼륨에 쓸 수 있는지 보세요."
)
START_TEXT = "설치를 점검하는 중입니다. 5분까지 걸릴 수 있습니다."
WRITE_FAILED_TEXT = "진단 묶음 파일을 쓰지 못했습니다. 서버의 디스크에 남은 자리가 있는지 보세요."
MARKER = "표지-ZXQ-예외의-글"


@pytest.fixture
def diag_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """묶음 폴더를 가리키는 관리 명령의 환경. 데이터베이스는 닿지 않는 주소이고 백업 폴더는 없는
    경로다(이 명령은 백업 폴더를 보지 않는다)."""
    for name in [name for name in os.environ if name.startswith("RAG_")]:
        monkeypatch.delenv(name)
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    folder = tmp_path / "diag"
    folder.mkdir()
    monkeypatch.setenv("RAG_DATABASE_URL", UNREACHABLE_DATABASE)
    monkeypatch.setenv("RAG_DATA_DIR", "/data")
    monkeypatch.setenv("RAG_BACKUP_DIR", str(tmp_path / "없는-백업-폴더"))
    monkeypatch.setenv("RAG_ALLOWED_HOSTS", "localhost")
    monkeypatch.setenv("RAG_QDRANT_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("RAG_QDRANT_API_KEY", "test-qdrant-key")
    # 아무것도 듣지 않는 포트라 닿아 보면 연결 거부로 끝난다(이름을 푸는 일을 기다리지 않는다).
    monkeypatch.setenv("RAG_DEFAULT_EMBEDDING_URL", UNREACHABLE_SERVICE)
    monkeypatch.setenv("RAG_DIAG_DIR", str(folder))
    return folder


def _run(capfd: pytest.CaptureFixture[str], *arguments: str) -> tuple[int, str, str]:
    """명령을 돌려 종료 코드, 표준 출력, 표준 오류를 낸다."""
    try:
        main(["diag", *arguments])
        code = 0
    except SystemExit as exit_:
        code = exit_.code if isinstance(exit_.code, int) else 1
    captured = capfd.readouterr()
    return code, captured.out, captured.err


def _bundles(folder: Path) -> list[Path]:
    return sorted(folder.glob("rag-engine-diag-*-command.json"))


def _document(path: Path) -> dict[str, JsonValue]:
    loaded: JsonValue = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _log_events(err: str) -> list[Mapping[str, JsonValue]]:
    """표준 오류의 JSON 줄에서 로그 이벤트를 읽는다."""
    events: list[Mapping[str, JsonValue]] = []
    for line in err.splitlines():
        try:
            loaded: JsonValue = json.loads(line)
        except ValueError:
            continue
        if isinstance(loaded, Mapping):
            events.append(loaded)
    return events


@contextmanager
def _health_server(status: int) -> Generator[str]:
    """`/health`에 `status`로 답하는 로컬 서버를 세워 `호스트:포트`를 낸다. 닿아 보는 일이 실제
    소켓으로 도는지 보려는 것이다."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 (표준 라이브러리가 정한 이름)
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            del format, args

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _version_lines(capfd: pytest.CaptureFixture[str]) -> list[str]:
    capfd.readouterr()
    with pytest.raises(SystemExit):
        main(["--version"])
    return capfd.readouterr().out.splitlines()


# ---------------------------------------------------------------- 성공의 모양


def test_데이터베이스에_닿지_못해도_묶음을_쓰고_0으로_끝나며_표준_출력은_이름_한_줄이다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    code, out, err = _run(capfd, "create")

    assert code == 0, f"종료 코드가 {code}이다"
    bundles = _bundles(diag_dir)
    assert len(bundles) == 1
    assert out == bundles[0].name + "\n"
    assert out.count("\n") == 1
    assert START_TEXT in err
    assert (
        "[문제] 데이터베이스 연결: 데이터베이스(127.0.0.1:1)에 연결하지 못했습니다(연결 거부)."
        " `docker compose ps`로 postgres 컨테이너가 떠 있는지 보세요."
    ) in err.splitlines()


def test_명령은_설정의_관리자_페이지_주소로_닿아_보고_분류한_설정을_사실_칸에_싣는다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # 명령이 `RAG_ADMIN_PAGE_URL`과 환경 변수를 묶음을 짓는 유스케이스에 넘기는지 본다(티켓 11의
    # 배선).
    monkeypatch.setenv("RAG_ADMIN_PAGE_URL", UNREACHABLE_SERVICE)
    monkeypatch.setenv("RAG_SOURCES_DIR", "/mnt/sources")

    code, _, _ = _run(capfd, "create")

    assert code == 0
    document = _document(_bundles(diag_dir)[0])
    checks = document["checks"]
    assert isinstance(checks, list)
    admin_page = checks[7]
    assert isinstance(admin_page, dict)
    assert (admin_page["name"], admin_page["status"], admin_page["code"]) == (
        "admin_page",
        "problem",
        "admin_page_unreachable",
    )
    settings = document["settings"]
    assert isinstance(settings, dict)
    values = settings["values"]
    assert isinstance(values, list)
    by_name = {entry["name"]: entry["value"] for entry in values if isinstance(entry, dict)}
    assert by_name["RAG_ADMIN_PAGE_URL"] == "127.0.0.1:1"
    assert by_name["RAG_SOURCES_DIR"] == "/mnt/sources"
    withheld = settings["withheld"]
    assert isinstance(withheld, list)
    assert "RAG_DATABASE_URL" in withheld
    assert "SECRET-PASSWORD" not in json.dumps(document, ensure_ascii=False)


def test_명령은_설정의_Qdrant_주소로_물어_보고_비밀_키를_싣지_않는다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    _, _, err = _run(capfd, "create")

    document = _document(_bundles(diag_dir)[0])
    checks = document["checks"]
    assert isinstance(checks, list)
    qdrant = checks[2]
    assert isinstance(qdrant, dict)
    assert (qdrant["name"], qdrant["status"], qdrant["code"]) == (
        "qdrant",
        "problem",
        "qdrant_unreachable",
    )
    assert qdrant["details"] == {
        "host": "127.0.0.1",
        "port": 1,
        "stage": "refused",
        "version": None,
    }
    assert "test-qdrant-key" not in json.dumps(document, ensure_ascii=False)
    assert "test-qdrant-key" not in err


def test_Qdrant가_키를_받지_않아도_보낸_키를_묶음과_출력에_싣지_않는다(
    diag_dir: Path,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    qdrant_url: str,
) -> None:
    monkeypatch.setenv("RAG_QDRANT_URL", qdrant_url)
    monkeypatch.setenv("RAG_QDRANT_API_KEY", "marker-wrong-qdrant-key")

    _, out, err = _run(capfd, "create")

    written = _bundles(diag_dir)[0].read_text(encoding="utf-8")
    assert "qdrant_bad_key" in written
    assert "marker-wrong-qdrant-key" not in written + out + err


def test_Qdrant의_주소를_읽지_못하는_설치에서도_묶음을_쓴다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RAG_QDRANT_URL", "http://qdrant:abc")

    code, _, _ = _run(capfd, "create")

    assert code == 0
    checks = _document(_bundles(diag_dir)[0])["checks"]
    assert isinstance(checks, list)
    qdrant = checks[2]
    assert isinstance(qdrant, dict)
    assert (qdrant["code"], qdrant["details"]) == (
        "qdrant_unreachable",
        {"host": "", "port": 0, "stage": "other", "version": None},
    )


@pytest.mark.parametrize("content", [None, "PEM이 아닌 글"])
def test_인증서_설정이_깨진_설치에서도_묶음을_쓴다(
    diag_dir: Path,
    capfd: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    content: str | None,
) -> None:
    certificates = tmp_path / "certificates.pem"
    if content is not None:
        certificates.write_text(content, encoding="utf-8")
    monkeypatch.setenv("SSL_CERT_FILE", str(certificates))

    code, _, _ = _run(capfd, "create")

    assert code == 0
    checks = _document(_bundles(diag_dir)[0])["checks"]
    assert isinstance(checks, list)
    qdrant = checks[2]
    assert isinstance(qdrant, dict)
    assert (qdrant["code"], qdrant["details"]) == (
        "qdrant_unreachable",
        {"host": "", "port": 0, "stage": "other", "version": None},
    )


def test_시작_문구가_점검_결과보다_먼저_나온다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    _, _, err = _run(capfd, "create")

    lines = err.splitlines()
    assert lines.index(START_TEXT) < next(i for i, line in enumerate(lines) if "[문제]" in line)


def test_만든_묶음은_점검_결과_아래에_릴리스와_계약_버전을_싣는다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    _run(capfd, "create")
    lines = _version_lines(capfd)

    document = _document(_bundles(diag_dir)[0])

    assert list(document) == [
        "format",
        "created_at",
        "created_via",
        "checks",
        "release",
        "knowledge_bases",
        "sources",
        "search_latency",
        "login_events",
        "settings",
        "job_queue",
    ]
    assert document["format"] == 1
    assert document["created_via"] == "command"
    assert document["release"] == lines
    # 데이터베이스에 닿지 못해 원천을 읽지 않았다.
    assert document["sources"] == {"unavailable": "blocked_by_database"}
    checks = document["checks"]
    assert isinstance(checks, list)
    assert len(checks) == 8
    check = checks[0]
    assert isinstance(check, dict)
    assert check["name"] == "database"
    assert check["status"] == "problem"
    assert check["code"] == "database_unreachable"
    assert check["details"] == {"host": "127.0.0.1", "port": 1, "stage": "refused"}
    blocked = checks[1]
    assert isinstance(blocked, dict)
    assert (blocked["name"], blocked["status"], blocked["code"]) == (
        "migration",
        "unchecked",
        "blocked_by_database",
    )
    assert blocked["details"] == {}
    index = checks[3]
    assert isinstance(index, dict)
    assert (index["name"], index["status"], index["code"]) == (
        "index",
        "unchecked",
        "blocked_by_database",
    )
    sources = checks[6]
    assert isinstance(sources, dict)
    assert (sources["name"], sources["status"], sources["code"]) == (
        "sources",
        "unchecked",
        "blocked_by_database",
    )


def test_데이터베이스에_닿지_못하면_마이그레이션은_막힌_것으로_찍는다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    _, _, err = _run(capfd, "create")

    assert (
        "[확인 못 함] 마이그레이션: 데이터베이스에 연결하지 못해 확인하지 못했습니다."
    ) in err.splitlines()


def test_데이터베이스에_닿지_못하면_설정의_주소로_임베딩_서버에_닿아_보고_리랭커는_쓰지_않음이다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    code, _, err = _run(capfd, "create")

    assert code == 0
    checks = _document(_bundles(diag_dir)[0])["checks"]
    assert isinstance(checks, list)
    embedding, reranker = checks[4], checks[5]
    assert isinstance(embedding, dict)
    assert isinstance(reranker, dict)
    assert embedding["code"] == "embedding_unreachable", f"임베딩 점검의 코드: {embedding['code']}"
    assert (embedding["name"], embedding["status"]) == ("embedding", "problem")
    lines = err.splitlines()
    assert (
        "[문제] 임베딩 서버: 임베딩 서버(127.0.0.1:1)에 닿지 못했습니다(연결 거부)."
        " 모델 폴더 models/embedding/이 비어 임베딩 서버가 다시 뜨기를 되풀이하는지 먼저 보세요."
    ) in lines
    assert "[쓰지 않음] 리랭커: 리랭커는 쓰지 않습니다." in lines
    assert embedding["details"] == {
        "addresses": [
            {
                "host": "127.0.0.1",
                "port": 1,
                "stage": "refused",
                "http_status": None,
                "address_from": "settings",
            }
        ]
    }
    assert (reranker["name"], reranker["status"], reranker["code"]) == (
        "reranker",
        "unused",
        "unused",
    )
    assert reranker["details"] == {}


def test_설정에_임베딩_주소가_있고_그_서버가_답하면_정상으로_찍는다(
    diag_dir: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    with _health_server(200) as address:
        monkeypatch.setenv("RAG_DEFAULT_EMBEDDING_URL", f"http://{address}")
        monkeypatch.setenv("RAG_DEFAULT_RERANKER_URL", f"http://{address}/비밀-경로")
        code, _, err = _run(capfd, "create")

    assert code == 0
    assert "[정상] 임베딩 서버: 정상입니다." in err.splitlines()
    assert "[정상] 리랭커: 정상입니다." in err.splitlines()
    checks = _document(_bundles(diag_dir)[0])["checks"]
    assert isinstance(checks, list)
    host, _, port = address.partition(":")
    expected = {
        "addresses": [
            {
                "host": host,
                "port": int(port),
                "stage": None,
                "http_status": 200,
                "address_from": "settings",
            }
        ]
    }
    for check in checks[4:6]:
        assert isinstance(check, dict)
        assert (check["status"], check["code"]) == ("ok", "ok")
        assert check["details"] == expected


def test_닿은_서버가_정상이_아닌_상태로_답하면_그_상태_코드를_문장과_묶음에_적는다(
    diag_dir: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    with _health_server(503) as address:
        monkeypatch.setenv("RAG_DEFAULT_EMBEDDING_URL", f"http://{address}")
        code, _, err = _run(capfd, "create")

    assert code == 0
    assert (
        f"[문제] 임베딩 서버: 임베딩 서버({address})가 건강 확인에 503로 답했습니다."
        " 모델을 아직 올리는 중일 수 있습니다. 잠시 뒤 다시 생성해 보세요."
    ) in err.splitlines()
    checks = _document(_bundles(diag_dir)[0])["checks"]
    assert isinstance(checks, list)
    embedding = checks[4]
    assert isinstance(embedding, dict)
    details = embedding["details"]
    assert isinstance(details, dict)
    addresses = details["addresses"]
    assert isinstance(addresses, list)
    entry = addresses[0]
    assert isinstance(entry, dict)
    assert (entry["stage"], entry["http_status"]) == ("bad_status", 503)


def test_설정의_주소에_사용자_이름과_비밀번호와_경로가_있어도_호스트와_포트만_싣는다(
    diag_dir: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    secret_url = "http://tei-user:SECRET-PASSWORD@127.0.0.1:1/비밀-경로/v1"
    monkeypatch.setenv("RAG_DEFAULT_EMBEDDING_URL", secret_url)
    monkeypatch.setenv("RAG_DEFAULT_RERANKER_URL", secret_url)

    code, out, err = _run(capfd, "create")

    assert code == 0
    everything = _bundles(diag_dir)[0].read_text(encoding="utf-8") + out + err
    for text in ("SECRET-PASSWORD", "tei-user", "비밀-경로"):
        assert text not in everything
    assert "임베딩 서버(127.0.0.1:1)" in err
    assert "리랭커(127.0.0.1:1)" in err


def test_묶음의_시각과_만든_길은_파일_이름과_같다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    _run(capfd, "create")

    path = _bundles(diag_dir)[0]
    document = _document(path)
    stamp = path.name.removeprefix("rag-engine-diag-").removesuffix("-command.json")
    created_at = document["created_at"]
    assert isinstance(created_at, str)
    compact = created_at.replace("-", "").replace(":", "")
    assert compact == stamp
    assert document["created_via"] == "command"


def test_묶음의_한글은_u_꼴이_아니라_글자_그대로다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    _run(capfd, "create")

    text = _bundles(diag_dir)[0].read_bytes().decode("utf-8")
    assert "데이터베이스" in text
    assert "\\u" not in text


def test_묶음_파일의_권한은_주인만_읽고_쓴다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    _run(capfd, "create")

    mode = _bundles(diag_dir)[0].stat().st_mode & 0o777
    # Windows는 권한 비트를 `0o666`으로 보인다. 그 밖에서는 `0600`이어야 한다.
    expected = 0o666 if os.name == "nt" else 0o600
    assert mode == expected


def test_데이터베이스에_닿으면_정상으로_찍는다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    folder = tmp_path / "diag-ok"
    folder.mkdir()
    monkeypatch.setenv("RAG_DIAG_DIR", str(folder))

    code, out, err = _run(capfd, "create")

    assert code == 0
    assert out == _bundles(folder)[0].name + "\n"
    assert "[정상] 데이터베이스 연결: 정상입니다." in err.splitlines()
    check = _document(_bundles(folder)[0])["checks"]
    assert isinstance(check, list)
    first = check[0]
    assert isinstance(first, dict)
    assert (first["status"], first["code"]) == ("ok", "ok")
    details = first["details"]
    assert isinstance(details, dict)
    assert details["stage"] is None
    assert "[정상] 마이그레이션: 정상입니다." in err.splitlines()
    embedding = check[4]
    assert isinstance(embedding, dict)
    details_of_embedding = embedding["details"]
    assert isinstance(details_of_embedding, dict)
    listed = details_of_embedding["addresses"]
    assert isinstance(listed, list)
    origins = [item["address_from"] for item in listed if isinstance(item, dict)]
    # 연결과 마이그레이션이 정상이라 주소를 지식베이스에서 읽었다(설정으로 물러나지 않았다).
    assert origins == ["knowledge_base"], f"임베딩 점검이 주소를 읽은 곳: {origins}"
    second = check[1]
    assert isinstance(second, dict)
    assert (second["name"], second["status"], second["code"]) == ("migration", "ok", "ok")
    assert second["details"] == {"applied": head_revision(), "expected": head_revision()}


def test_표가_없는_빈_데이터베이스에서는_마이그레이션이_돌지_않았다고_적고_0으로_끝난다(
    command_environment: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    folder = tmp_path / "diag-empty"
    folder.mkdir()
    monkeypatch.setenv("RAG_DIAG_DIR", str(folder))

    code, out, err = _run(capfd, "create")

    assert code == 0, f"종료 코드가 {code}이다"
    assert out == _bundles(folder)[0].name + "\n"
    assert "[정상] 데이터베이스 연결: 정상입니다." in err.splitlines()
    assert (
        "[문제] 마이그레이션: 데이터베이스에 마이그레이션이 적용되지 않았습니다."
        " `docker compose up -d --wait`로 다시 띄워 준비 명령(migrate)이 돌게 하고,"
        " 실패하면 `docker compose logs migrate`를 보세요."
    ) in err.splitlines()
    checks = _document(_bundles(folder)[0])["checks"]
    assert isinstance(checks, list)
    migration = checks[1]
    assert isinstance(migration, dict)
    assert (migration["name"], migration["status"], migration["code"]) == (
        "migration",
        "problem",
        "migration_not_run",
    )
    assert migration["details"] == {"applied": None, "expected": head_revision()}


FACT_KEYS = ["search_latency", "login_events", "job_queue"]


def test_데이터베이스에_닿지_못하면_사실_칸_셋은_그_까닭으로_읽지_못했다고_적는다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    code, _, _ = _run(capfd, "create")

    assert code == 0
    document = _document(_bundles(diag_dir)[0])
    for key in ["knowledge_bases", *FACT_KEYS]:
        assert document[key] == {"unavailable": "blocked_by_database"}, key


def test_표가_없는_빈_데이터베이스에서는_사실_칸_셋이_마이그레이션_때문에_막혔다고_적는다(
    command_environment: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    folder = tmp_path / "diag-facts-empty"
    folder.mkdir()
    monkeypatch.setenv("RAG_DIAG_DIR", str(folder))

    code, _, _ = _run(capfd, "create")

    assert code == 0
    document = _document(_bundles(folder)[0])
    for key in ["knowledge_bases", *FACT_KEYS]:
        assert document[key] == {"unavailable": "blocked_by_migration"}, key


def test_올린_데이터베이스에서는_사실_칸_셋이_빈_기록으로_읽힌다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    folder = tmp_path / "diag-facts-ok"
    folder.mkdir()
    monkeypatch.setenv("RAG_DIAG_DIR", str(folder))

    code, _, _ = _run(capfd, "create")

    assert code == 0
    document = _document(_bundles(folder)[0])
    for key in FACT_KEYS:
        value = document[key]
        assert isinstance(value, dict)
        assert "unavailable" not in value, f"{key}: {value}"
    latency = document["search_latency"]
    assert isinstance(latency, dict)
    hourly = latency["hourly"]
    assert isinstance(hourly, list)
    assert len(hourly) == 168
    queue = document["job_queue"]
    assert isinstance(queue, dict)
    assert queue["oldest_queued_seconds"] is None


def test_데이터베이스_엔진을_만들지_못하는_주소여도_묶음을_쓰고_마이그레이션만_internal_error다(
    command_environment: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    # 닿아 보는 쪽은 받는 `+psycopg` 꼴이지만 엔진을 만드는 쪽은 받지 않는 주소다. 연결 점검은
    # 정상이라 마이그레이션이 읽으려 하고, 그때 엔진 생성이 터진다.
    folder = tmp_path / "diag-bad-scheme"
    folder.mkdir()
    monkeypatch.setenv("RAG_DIAG_DIR", str(folder))
    url = os.environ["RAG_DATABASE_URL"]
    assert url.startswith("postgresql://")
    monkeypatch.setenv("RAG_DATABASE_URL", url.replace("postgresql://", "postgresql+psycopg://", 1))

    code, out, err = _run(capfd, "create")

    assert code == 0, f"종료 코드가 {code}이다"
    assert out == _bundles(folder)[0].name + "\n"
    assert "[정상] 데이터베이스 연결: 정상입니다." in err.splitlines()
    checks = _document(_bundles(folder)[0])["checks"]
    assert isinstance(checks, list)
    migration = checks[1]
    assert isinstance(migration, dict)
    assert (migration["name"], migration["status"], migration["code"]) == (
        "migration",
        "unchecked",
        "internal_error",
    )
    assert migration["details"] == {}
    # 마이그레이션을 확인하지 못했으니 제품의 표를 읽지 않고 색인 점검과 사실 칸이 막힌 것으로
    # 적힌다.
    index = checks[3]
    assert isinstance(index, dict)
    assert (index["name"], index["status"], index["code"]) == (
        "index",
        "unchecked",
        "blocked_by_migration",
    )
    document = _document(_bundles(folder)[0])
    for key in ["knowledge_bases", *FACT_KEYS]:
        assert document[key] == {"unavailable": "blocked_by_migration"}, key
    assert "접속 문자열" not in err  # 예외의 글은 어디에도 싣지 않는다


# ---------------------------------------------------------------- 남길 개수와 임시 파일


def test_묶음이_열_개를_넘으면_낡은_것부터_지워_열_개를_남긴다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    olds = [f"rag-engine-diag-2026120{day}T000000Z-screen.json" for day in range(1, 10)]
    olds.append("rag-engine-diag-20261210T000000Z-command.json")
    for name in olds:
        (diag_dir / name).write_bytes(b"{}")

    code, out, _ = _run(capfd, "create")

    assert code == 0
    remaining = sorted(path.name for path in diag_dir.iterdir())
    assert len(remaining) == 10
    assert olds[0] not in remaining  # 가장 낡은 것
    assert out.strip() in remaining


def test_생성이_시작할_때_낡은_임시_파일만_치운다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    stale = diag_dir / "rag-engine-diag-20261201T000000Z-screen.json.partial"
    fresh = diag_dir / "rag-engine-diag-20261202T000000Z-screen.json.partial"
    foreign = diag_dir / "notes.partial"
    for path in (stale, fresh, foreign):
        path.write_bytes(b"half")
    old = time.time() - 2 * 3600
    os.utime(stale, (old, old))
    os.utime(foreign, (old, old))

    code, _, err = _run(capfd, "create")

    assert code == 0
    assert not stale.exists()
    assert fresh.exists()
    assert foreign.exists()
    removed = [e for e in _log_events(err) if e.get("event") == "diag_partial_removed"]
    assert [event["name"] for event in removed] == [stale.name]


# ---------------------------------------------------------------- 폴더와 설정


def test_묶음_폴더가_없으면_까닭을_알리고_1로_끝나며_표준_출력은_비운다(
    diag_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("RAG_DIAG_DIR", str(tmp_path / "없는-폴더"))

    code, out, err = _run(capfd, "create")

    assert (code, out) == (1, "")
    assert UNAVAILABLE_TEXT in err.splitlines()
    assert START_TEXT not in err
    assert str(tmp_path) not in err


def test_설정_RAG_DIAG_DIR이_없어도_같은_글로_1이다(
    diag_dir: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("RAG_DIAG_DIR")

    code, out, err = _run(capfd, "create")

    assert (code, out) == (1, "")
    assert UNAVAILABLE_TEXT in err.splitlines()


def test_필수_설정이_없으면_설정_오류로_1이고_표준_출력은_비운다(
    diag_dir: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("RAG_DATABASE_URL")

    code, out, err = _run(capfd, "create")

    assert (code, out) == (1, "")
    assert "설정 오류" in err
    assert _bundles(diag_dir) == []


def test_쓰지_못하면_까닭_한_줄과_1이고_표준_출력은_비우며_묶음을_남기지_않는다(
    diag_dir: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    def refuse(*_: object, **__: object) -> None:
        raise DiagFolderError("진단 묶음 폴더에 남은 자리가 없다")

    monkeypatch.setattr(
        "rag_engine.adapters.diag_bundle_folder.LocalDiagBundleFolder.write", refuse
    )

    code, out, err = _run(capfd, "create")

    assert (code, out) == (1, "")
    assert WRITE_FAILED_TEXT in err.splitlines()
    assert "남은 자리가 없다" not in err  # 폴더 오류의 글을 옮기지 않는다
    assert str(diag_dir) not in err
    assert _bundles(diag_dir) == []


def test_틀린_인자는_2로_끝난다(diag_dir: Path, capfd: pytest.CaptureFixture[str]) -> None:
    code, out, err = _run(capfd, "create", "여분")

    assert (code, out) == (2, "")
    assert "error:" in err
    assert _bundles(diag_dir) == []


def test_끊으면_1로_끝나고_표준_출력은_비운다(
    diag_dir: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    def interrupted(coroutine: object) -> int:
        close = getattr(coroutine, "close", None)
        assert callable(close)
        close()  # 돌지 않은 코루틴을 닫아 경고가 나지 않게 한다
        raise KeyboardInterrupt

    monkeypatch.setattr("rag_engine.main.run_in_selector_loop", interrupted)

    code, out, err = _run(capfd, "create")

    assert (code, out) == (1, "")
    assert "끊" in err
    assert _bundles(diag_dir) == []


# ---------------------------------------------------------------- 비밀과 예외의 글


def test_표지를_넣은_예외가_나도_묶음과_출력과_로그에_표지가_없고_점검은_internal_error다(
    diag_dir: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    async def explode(*_: object, **__: object) -> ReachResult:
        raise RuntimeError(f"접속 실패 {MARKER} {UNREACHABLE_DATABASE}")

    monkeypatch.setattr(
        "rag_engine.adapters.service_reach.SocketServiceReach.reach_database", explode
    )

    code, out, err = _run(capfd, "create")

    assert code == 0
    assert out == _bundles(diag_dir)[0].name + "\n"
    bundle_text = _bundles(diag_dir)[0].read_text(encoding="utf-8")
    for text in (bundle_text, out, err):
        assert MARKER not in text
        assert "SECRET-PASSWORD" not in text
    assert (
        "[확인 못 함] 데이터베이스 연결: 점검하다 예상하지 못한 오류가 나 확인하지 못했습니다."
        " `docker compose logs --tail 200 server`를 보세요."
    ) in err.splitlines()
    failed = [e for e in _log_events(err) if e.get("event") == "diag_check_failed"]
    assert [(e["check"], e["error_class"]) for e in failed] == [("database", "RuntimeError")]


def test_사실_칸을_읽다_표지를_넣은_예외가_나도_그_칸만_internal_error이고_로그엔_클래스뿐이다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    folder = tmp_path / "diag-fact-error"
    folder.mkdir()
    monkeypatch.setenv("RAG_DIAG_DIR", str(folder))

    async def explode(*_: object, **__: object) -> object:
        raise RuntimeError(f"읽기 실패 {MARKER} {UNREACHABLE_DATABASE}")

    monkeypatch.setattr(PostgresDiagActivityReader, "read_job_queue", explode)

    code, out, err = _run(capfd, "create")

    assert code == 0
    document = _document(_bundles(folder)[0])
    assert document["job_queue"] == {"unavailable": "internal_error"}
    assert document["search_latency"] != {"unavailable": "internal_error"}
    for text in (_bundles(folder)[0].read_text(encoding="utf-8"), out, err):
        assert MARKER not in text
        assert "SECRET-PASSWORD" not in text
    failed = [e for e in _log_events(err) if e.get("event") == "diag_check_failed"]
    assert [(e["check"], e["error_class"]) for e in failed] == [("job_queue", "RuntimeError")]


def test_묶음과_출력에_접속_주소의_사용자_이름과_비밀번호와_데이터베이스_이름이_없다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    code, out, err = _run(capfd, "create")

    assert code == 0
    everything = _bundles(diag_dir)[0].read_text(encoding="utf-8") + out + err
    assert "SECRET-PASSWORD" not in everything
    assert "ragdb" not in everything


# ---------------------------------------------------------------- 로그


def test_로그에_묶음의_이름과_만든_길과_크기와_점검마다의_상태와_결과_코드를_남긴다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    _, out, err = _run(capfd, "create")

    events = _log_events(err)
    created = [e for e in events if e.get("event") == "diag_bundle_created"]
    assert len(created) == 1
    assert created[0]["bundle"] == out.strip()
    assert created[0]["via"] == "command"
    assert created[0]["size_bytes"] == _bundles(diag_dir)[0].stat().st_size
    duration = created[0]["duration_ms"]
    assert isinstance(duration, int | float)
    assert duration >= 0
    finished = [e for e in events if e.get("event") == "diag_check_finished"]
    assert [(e["check"], e["status"], e["code"]) for e in finished] == [
        ("database", "problem", "database_unreachable"),
        ("migration", "unchecked", "blocked_by_database"),
        ("qdrant", "problem", "qdrant_unreachable"),
        ("index", "unchecked", "blocked_by_database"),
        ("embedding", "problem", "embedding_unreachable"),
        ("reranker", "unused", "unused"),
        ("sources", "unchecked", "blocked_by_database"),
        ("admin_page", "unchecked", "not_configured"),
    ]


def test_로그에_원인_문장과_세부_사실을_남기지_않는다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    _, _, err = _run(capfd, "create")

    for event in _log_events(err):
        if str(event.get("event", "")).startswith("diag_"):
            assert "message" not in event
            assert "details" not in event
            assert "host" not in event
            assert "port" not in event


# ---------------------------------------------------------------- 색인 점검과 지식베이스 칸


def _index_check(folder: Path) -> Mapping[str, JsonValue]:
    checks = _document(_bundles(folder)[0])["checks"]
    assert isinstance(checks, list)
    check = checks[3]
    assert isinstance(check, dict)
    return check


def test_문서를_하나도_넣지_않은_설치는_색인이_문서_없음이고_지식베이스_칸을_싣는다(
    seeded_command_environment: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    folder = tmp_path / "diag-index"
    folder.mkdir()
    monkeypatch.setenv("RAG_DIAG_DIR", str(folder))

    code, _, err = _run(capfd, "create")

    assert code == 0
    assert (
        "[문제] 색인: 설치에 문서가 하나도 없습니다. 문서를 올리거나 원천을 동기화하세요."
    ) in err.splitlines()
    check = _index_check(folder)
    assert (check["name"], check["status"], check["code"]) == ("index", "problem", "no_documents")
    assert check["details"] == {"knowledge_bases": [{"name": "default", "code": "no_documents"}]}
    facts = _document(_bundles(folder)[0])["knowledge_bases"]
    assert isinstance(facts, list)
    entry = facts[0]
    assert isinstance(entry, dict)
    assert (entry["name"], entry["document_count"], entry["chunk_count"]) == ("default", 0, 0)
    assert entry["reindex_reasons"] == []
    assert "http://" not in json.dumps(facts)  # 임베딩 서버의 주소는 싣지 않는다


def test_표가_없는_빈_데이터베이스에서는_색인이_마이그레이션이_막은_것으로_적힌다(
    command_environment: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capfd: pytest.CaptureFixture[str],
) -> None:
    folder = tmp_path / "diag-index-empty"
    folder.mkdir()
    monkeypatch.setenv("RAG_DIAG_DIR", str(folder))

    code, _, err = _run(capfd, "create")

    assert code == 0
    assert (
        "[확인 못 함] 색인: 마이그레이션이 정상으로 확인되지 않아 확인하지 못했습니다."
    ) in err.splitlines()
    assert _index_check(folder)["code"] == "blocked_by_migration"
    assert _document(_bundles(folder)[0])["knowledge_bases"] == {
        "unavailable": "blocked_by_migration"
    }


def test_데이터베이스에_닿지_못하면_색인은_막히고_지식베이스_칸은_읽지_못했다고_적는다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    _, _, err = _run(capfd, "create")

    assert (
        "[확인 못 함] 색인: 데이터베이스에 연결하지 못해 확인하지 못했습니다."
    ) in err.splitlines()
    assert _index_check(diag_dir)["code"] == "blocked_by_database"
    assert _document(_bundles(diag_dir)[0])["knowledge_bases"] == {
        "unavailable": "blocked_by_database"
    }
