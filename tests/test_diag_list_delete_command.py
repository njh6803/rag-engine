"""`rag-engine diag list`와 `rag-engine diag delete <이름>`(diag-bundle 티켓 04, 명세 "관리 명령",
"묶음 폴더가 없거나 쓸 수 없을 때", 스토리 38~40, 43).

관리 명령을 실제로 실행한다(선례 `tests/test_backup_list_delete_command.py`). 폴더는 진짜이고, 두
명령은 데이터베이스를 보지 않으므로 이 시험은 테스트 PostgreSQL 없이 돌고 데이터베이스 주소는
아무것도 듣지 않는 포트를 가리킨다. 표준 출력은 `list`가 찍는 줄만의 것이다.
"""

import json
import os
from collections.abc import Mapping
from pathlib import Path

import pytest

from rag_engine.domain.entities import JsonValue
from rag_engine.main import main

SCREEN_NEW = "rag-engine-diag-20261213T012005Z-screen.json"
COMMAND_MID = "rag-engine-diag-20261212T080000Z-command.json"
SCREEN_OLD = "rag-engine-diag-20261201T000000Z-screen.json"
UNAVAILABLE_TEXT = (
    "진단 묶음을 둘 폴더가 없습니다. compose.yaml을 새 배포 파일 묶음의 것으로 바꾸세요."
    " 이미 바꿨다면 서버가 진단 묶음 볼륨에 쓸 수 있는지 보세요."
)
# 아무것도 듣지 않는 포트. 데이터베이스에 붙으려 하면 실패해 시험이 드러낸다.
UNREACHABLE_DATABASE = "postgresql+psycopg://rag:secret@127.0.0.1:1/rag"


@pytest.fixture
def diag_dir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """묶음 폴더를 가리키는 관리 명령의 환경. 데이터베이스는 닿지 않는 주소이고 백업 폴더는 없는
    경로다(두 명령은 백업 폴더도 보지 않는다)."""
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
    monkeypatch.setenv("RAG_DEFAULT_EMBEDDING_URL", "http://tei:80")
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


def _names(folder: Path) -> list[str]:
    return sorted(path.name for path in folder.iterdir())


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


# ---------------------------------------------------------------- list


def test_list는_줄마다_이름과_바이트_수를_탭으로_갈라_최근_것부터_찍는다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    (diag_dir / SCREEN_OLD).write_bytes(b"x" * 3)
    (diag_dir / SCREEN_NEW).write_bytes(b"y" * 11)
    (diag_dir / COMMAND_MID).write_bytes(b"z" * 7)

    code, out, _ = _run(capfd, "list")

    assert code == 0
    assert out.splitlines() == [f"{SCREEN_NEW}\t11", f"{COMMAND_MID}\t7", f"{SCREEN_OLD}\t3"]


@pytest.mark.usefixtures("diag_dir")
def test_list는_묶음이_없으면_아무것도_찍지_않고_0으로_끝난다(
    capfd: pytest.CaptureFixture[str],
) -> None:
    code, out, _ = _run(capfd, "list")

    assert (code, out) == (0, "")


def test_list는_임시_파일과_꼴에_맞지_않는_파일과_하위_폴더를_찍지_않는다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    (diag_dir / SCREEN_NEW).write_bytes(b"x")
    (diag_dir / (COMMAND_MID + ".partial")).write_bytes(b"half")
    (diag_dir / "notes.json").write_bytes(b"memo")
    (diag_dir / "rag-engine-diag-20261213T012005Z-other.json").write_bytes(b"o")
    (diag_dir / SCREEN_OLD).mkdir()

    code, out, _ = _run(capfd, "list")

    assert (code, out.splitlines()) == (0, [f"{SCREEN_NEW}\t1"])
    assert (diag_dir / "notes.json").read_bytes() == b"memo"


def test_list는_데이터베이스와_백업_폴더에_닿지_않고_돈다(
    diag_dir: Path, tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    # 환경의 데이터베이스 주소는 아무것도 듣지 않는 포트이고 백업 폴더는 없는 경로다.
    (diag_dir / SCREEN_NEW).write_bytes(b"x")

    code, out, err = _run(capfd, "list")

    assert (code, out.splitlines()) == (0, [f"{SCREEN_NEW}\t1"])
    assert "데이터베이스" not in err
    assert not (tmp_path / "없는-백업-폴더").exists()


# ---------------------------------------------------------------- delete


def test_delete는_그_묶음을_지우고_표준_출력은_비우며_다른_묶음은_남긴다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    (diag_dir / SCREEN_NEW).write_bytes(b"x")
    (diag_dir / SCREEN_OLD).write_bytes(b"y")

    code, out, _ = _run(capfd, "delete", SCREEN_NEW)

    assert (code, out) == (0, "")
    assert _names(diag_dir) == [SCREEN_OLD]


def test_delete는_지운_이름을_로그에_남긴다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    (diag_dir / SCREEN_NEW).write_bytes(b"x")

    _, _, err = _run(capfd, "delete", SCREEN_NEW)

    deleted = [event for event in _log_events(err) if event.get("event") == "diag_bundle_deleted"]
    assert [event.get("name") for event in deleted] == [SCREEN_NEW]
    assert str(diag_dir) not in err


def test_delete는_없는_이름이면_1로_끝나고_다른_파일을_건드리지_않는다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    (diag_dir / SCREEN_OLD).write_bytes(b"y")

    code, out, err = _run(capfd, "delete", SCREEN_NEW)

    assert (code, out) == (1, "")
    assert "그 이름의 진단 묶음이 없습니다" in err
    assert _names(diag_dir) == [SCREEN_OLD]


@pytest.mark.parametrize(
    "name",
    [
        "x.json",
        "../" + SCREEN_NEW,
        "sub/" + SCREEN_NEW,
        "sub\\" + SCREEN_NEW,
        SCREEN_NEW + ".partial",
        SCREEN_NEW + "\n",
        "rag-engine-diag-２０２６１２１３T012005Z-screen.json",
        "rag-engine-diag-20261345T012005Z-screen.json",
        "rag-engine-20261213T012005Z-now.backup",
        "",
    ],
)
def test_delete는_꼴이_틀린_이름을_1로_거절하고_폴더를_건드리지_않는다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str], name: str
) -> None:
    (diag_dir / SCREEN_OLD).write_bytes(b"x")
    (diag_dir / (SCREEN_NEW + ".partial")).write_bytes(b"half")
    outside = diag_dir.parent / SCREEN_NEW
    outside.write_bytes(b"s")

    code, out, err = _run(capfd, "delete", name)

    assert (code, out) == (1, "")
    assert "진단 묶음 이름의 꼴이 아닙니다" in err
    assert _names(diag_dir) == sorted([SCREEN_OLD, SCREEN_NEW + ".partial"])
    assert outside.read_bytes() == b"s"


# ---------------------------------------------------------------- 폴더를 쓸 수 없을 때


@pytest.fixture(params=["설정이 없다", "경로가 없다", "폴더가 아니다"])
def unusable_folder(
    request: pytest.FixtureRequest, diag_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> str:
    """묶음 폴더를 쓸 수 없다고 보는 경우 가운데 하나를 환경에 만든다. 쓸 수 없는 경로의 글을
    낸다."""
    if request.param == "설정이 없다":
        monkeypatch.delenv("RAG_DIAG_DIR")
        return ""
    if request.param == "경로가 없다":
        missing = tmp_path / "없는-진단-폴더"
        monkeypatch.setenv("RAG_DIAG_DIR", str(missing))
        return str(missing)
    not_a_folder = tmp_path / "진단-파일"
    not_a_folder.write_bytes(b"")
    monkeypatch.setenv("RAG_DIAG_DIR", str(not_a_folder))
    return str(not_a_folder)


@pytest.mark.parametrize("arguments", [["list"], ["delete", SCREEN_NEW]])
def test_묶음_폴더를_쓸_수_없으면_까닭과_고치는_법을_한_줄_찍고_1로_끝난다(
    unusable_folder: str, capfd: pytest.CaptureFixture[str], arguments: list[str]
) -> None:
    code, out, err = _run(capfd, *arguments)

    assert (code, out) == (1, "")
    assert err.strip() == UNAVAILABLE_TEXT
    if unusable_folder:
        assert unusable_folder not in err


@pytest.mark.usefixtures("diag_dir")
@pytest.mark.parametrize("arguments", [["list"], ["delete", SCREEN_NEW]])
def test_빈_값으로_준_설정도_없는_것으로_보고_같은_글을_찍는다(
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    arguments: list[str],
) -> None:
    monkeypatch.setenv("RAG_DIAG_DIR", "")

    code, out, err = _run(capfd, *arguments)

    assert (code, out) == (1, "")
    assert err.strip() == UNAVAILABLE_TEXT


@pytest.mark.usefixtures("diag_dir")
@pytest.mark.parametrize("arguments", [["list"], ["delete", SCREEN_NEW]])
def test_필수_설정이_빠지면_설정_오류를_찍고_1로_끝난다(
    monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
    arguments: list[str],
) -> None:
    monkeypatch.delenv("RAG_DATABASE_URL")

    code, out, err = _run(capfd, *arguments)

    assert (code, out) == (1, "")
    assert "설정 오류" in err
    assert "RAG_DATABASE_URL" in err


# ---------------------------------------------------------------- 인자


@pytest.mark.parametrize(
    "arguments",
    [
        [],
        ["delete"],
        ["delete", SCREEN_NEW, SCREEN_OLD],
        ["list", "extra"],
        ["list", "--limit", "3"],
        ["delete", "--force", SCREEN_NEW],
        ["unknown"],
    ],
)
def test_인자가_틀리면_종료_코드_2이고_아무것도_지우지_않는다(
    diag_dir: Path, capfd: pytest.CaptureFixture[str], arguments: list[str]
) -> None:
    (diag_dir / SCREEN_NEW).write_bytes(b"x")

    code, out, err = _run(capfd, *arguments)

    assert (code, out) == (2, "")
    assert "error:" in err
    assert _names(diag_dir) == [SCREEN_NEW]
