"""폴더 목록과 그룹 이름 목록의 관리 API(admin 09, 명세 "폴더 목록", "화면이 쓰는 조회",
"Testing Decisions"의 ① 표).

실제 uvicorn 서버와 실제 파일 시스템(시험마다 만드는 임시 부모 폴더, `RAG_SOURCES_DIR`), 실제 테스트
PostgreSQL을 쓴다. 돌아오지 않는 폴더는 폴더를 여는 호출을 이름으로 붙잡아 흉내 낸다. 서버의 호출
한도는 레지스트리의 생성자 인자로 짧게 준다.
"""

import time
from collections.abc import Callable, Iterator
from pathlib import Path
from uuid import UUID

import httpx
import pytest
from tests.harness import LogCapture, RunningServer
from tests.support.pull_source_http import SOURCES, create_pull, default_group_id, request
from tests.support.stuck_folders import STUCK, Gate, install_gate

from rag_engine.adapters.connectors.registry import EntryPointConnectorRegistry

FOLDERS = "/api/v1/admin/source-folders"
GROUPS = "/api/v1/admin/groups"
TIMEOUT_SECONDS = 4.0
# 기다리지 않고 답해야 하는 요청의 상한. 홀로 돌리면 0.1초 안쪽이고 검사 러너가 프로세스를 나눠
# 돌릴 때는 1.8초까지 걸린 적이 있다. 기다렸다면 한도(위)만큼 걸리므로 그보다 작게 둔다.
PROMPT_SECONDS = 3.0
FOLDER_FIELDS = {"name", "path", "selectable", "used_by", "contains_used"}


@pytest.fixture
def gate(monkeypatch: pytest.MonkeyPatch) -> Iterator[Gate]:
    holder = install_gate(monkeypatch)
    yield holder
    holder.release()


@pytest.fixture
def parent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "sources"
    path.mkdir()
    monkeypatch.setenv("RAG_SOURCES_DIR", str(path))
    return path


@pytest.fixture
def server(run_server: Callable[..., RunningServer], parent: Path, gate: Gate) -> RunningServer:
    """붙잡는 장치와 짧은 한도의 레지스트리를 쓰는 서버. 두 픽스처가 서버보다 먼저 선다."""
    del parent, gate
    return run_server(
        connector_registry=EntryPointConnectorRegistry(timeout_seconds=TIMEOUT_SECONDS)
    )


def _get(server: RunningServer, route: str, **query: str) -> httpx.Response:
    return httpx.get(
        server.base_url + route,
        params=query,
        headers={"Authorization": f"Bearer {server.admin_token}"},
        timeout=60,
    )


def _folders(server: RunningServer, **query: str) -> dict[str, dict[str, object]]:
    response = _get(server, FOLDERS, **query)
    assert response.status_code == 200, response.text
    return {item["name"]: item for item in response.json()["source_folders"]}


def test_폴더_목록은_폴더만_이름순으로_내고_파일과_링크와_숨김_폴더는_내지_않는다(
    server: RunningServer, parent: Path, tmp_path: Path
) -> None:
    for name in ("다", "가", "나"):
        (parent / name).mkdir()
    (parent / ".숨김").mkdir()
    (parent / "문서.pdf").write_bytes(b"x")
    (tmp_path / "밖").mkdir()
    (parent / "링크").symlink_to(tmp_path / "밖", target_is_directory=True)

    response = _get(server, FOLDERS)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"path", "source_folders", "truncated"}
    assert (body["path"], body["truncated"]) == ("", False)
    assert [item["name"] for item in body["source_folders"]] == ["가", "나", "다"]
    assert all(set(item) == FOLDER_FIELDS for item in body["source_folders"])
    assert [item["path"] for item in body["source_folders"]] == ["가", "나", "다"]


def test_다른_원천이_쓰는_폴더와_품은_폴더와_지운_원천의_폴더를_가른다(
    server: RunningServer, parent: Path
) -> None:
    for folder in ("쓰는", "품은/안", "지운", "평범"):
        (parent / folder).mkdir(parents=True)
    assert create_pull(server, "nas-handbook", "쓰는").status_code == 201
    assert create_pull(server, "deep", "품은/안").status_code == 201
    assert create_pull(server, "old", "지운").status_code == 201
    assert request(server, "DELETE", f"{SOURCES}/old").status_code == 202

    found = _folders(server)

    used, holder, gone, plain = found["쓰는"], found["품은"], found["지운"], found["평범"]
    assert (used["used_by"], used["contains_used"], used["selectable"]) == (
        "nas-handbook",
        False,
        False,
    )
    assert (holder["used_by"], holder["contains_used"], holder["selectable"]) == (
        None,
        True,
        False,
    )
    assert (gone["used_by"], gone["contains_used"], gone["selectable"]) == (None, False, True)
    assert (plain["used_by"], plain["contains_used"], plain["selectable"]) == (None, False, True)


def test_한_단계씩_내려가면_그_폴더의_상대_경로를_앞에_붙여_낸다(
    server: RunningServer, parent: Path
) -> None:
    (parent / "품은" / "안").mkdir(parents=True)
    (parent / "품은" / "밖").mkdir()
    assert create_pull(server, "deep", "품은/안").status_code == 201

    response = _get(server, FOLDERS, path="품은/")

    body = response.json()
    assert body["path"] == "품은"
    assert [(item["path"], item["used_by"]) for item in body["source_folders"]] == [
        ("품은/밖", None),
        ("품은/안", "deep"),
    ]


def test_for_source에_적은_원천의_폴더는_고를_수_있다(server: RunningServer, parent: Path) -> None:
    for folder in ("내것", "남의것"):
        (parent / folder).mkdir()
    assert create_pull(server, "mine", "내것").status_code == 201
    assert create_pull(server, "other", "남의것").status_code == 201

    found = _folders(server, for_source="mine")

    assert (found["내것"]["selectable"], found["내것"]["used_by"]) == (True, None)
    assert (found["남의것"]["selectable"], found["남의것"]["used_by"]) == (False, "other")


def test_NUL_글자가_든_for_source도_500이_아니다(server: RunningServer, parent: Path) -> None:
    (parent / "폴더").mkdir()

    response = _get(server, FOLDERS, for_source="가\0나")

    assert response.status_code == 200


@pytest.mark.parametrize("path", ["../밖", "가\\나", "/절대", "가//나", "가/./나", "가\0나"])
def test_경로의_모양이_틀리면_query_path의_422다(server: RunningServer, path: str) -> None:
    response = _get(server, FOLDERS, path=path)

    assert response.status_code == 422
    problem = response.json()
    assert problem["code"] == "validation_error"
    assert [issue["loc"] for issue in problem["errors"]] == [["query", "path"]]


def test_없는_폴더는_404_folder_not_found다(server: RunningServer) -> None:
    response = _get(server, FOLDERS, path="없는폴더")

    assert response.status_code == 404
    assert response.json()["code"] == "folder_not_found"


def test_가는_길의_토막_하나가_링크여도_404_folder_not_found다(
    server: RunningServer, parent: Path, tmp_path: Path
) -> None:
    (tmp_path / "밖" / "하위").mkdir(parents=True)
    (parent / "링크").symlink_to(tmp_path / "밖", target_is_directory=True)

    inner = _get(server, FOLDERS, path="링크/하위")
    link = _get(server, FOLDERS, path="링크")

    assert [(r.status_code, r.json()["code"]) for r in (inner, link)] == [
        (404, "folder_not_found"),
        (404, "folder_not_found"),
    ]


def test_폴더가_아닌_파일을_경로로_적으면_404다(server: RunningServer, parent: Path) -> None:
    (parent / "파일").write_bytes(b"x")

    assert _get(server, FOLDERS, path="파일").status_code == 404


def test_부모_폴더가_없으면_503_source_unreadable이다(server: RunningServer, parent: Path) -> None:
    parent.rmdir()

    response = _get(server, FOLDERS)

    assert response.status_code == 503
    assert response.json()["code"] == "source_unreadable"


def test_천_개를_넘는_폴더는_앞의_천_개만_내고_truncated가_참이다(
    server: RunningServer, parent: Path
) -> None:
    (parent / "많음").mkdir()
    for number in range(1001):
        (parent / "많음" / f"하위{number:04d}").mkdir()

    body = _get(server, FOLDERS, path="많음").json()

    assert body["truncated"] is True
    assert len(body["source_folders"]) == 1000
    assert body["source_folders"][0]["name"] == "하위0000"
    assert body["source_folders"][-1]["name"] == "하위0999"


def test_돌아오지_않는_폴더는_한도_뒤_503이고_같은_폴더의_다음_요청만_바로_503이다(
    server: RunningServer, parent: Path, gate: Gate
) -> None:
    for folder in (STUCK, "정상"):
        (parent / folder).mkdir()
    gate.arm()

    started = time.monotonic()
    first = _get(server, FOLDERS, path=STUCK)
    first_elapsed = time.monotonic() - started
    started = time.monotonic()
    again = _get(server, FOLDERS, path=STUCK)
    again_elapsed = time.monotonic() - started
    started = time.monotonic()
    other = _get(server, FOLDERS, path="정상")
    other_elapsed = time.monotonic() - started

    assert (first.status_code, first.json()["code"]) == (503, "source_unreadable")
    assert TIMEOUT_SECONDS <= first_elapsed < TIMEOUT_SECONDS + 10
    assert (again.status_code, again.json()["code"]) == (503, "source_unreadable")
    assert again_elapsed < PROMPT_SECONDS
    assert len(gate.threads) == 1, "남은 호출이 있는 동안 폴더를 다시 열었다"
    assert other.status_code == 200
    assert other_elapsed < PROMPT_SECONDS


def test_끝의_슬래시만_다른_같은_폴더도_기다리지_않고_바로_503이다(
    server: RunningServer, parent: Path, gate: Gate
) -> None:
    (parent / STUCK).mkdir()
    gate.arm()
    assert _get(server, FOLDERS, path=STUCK).status_code == 503

    started = time.monotonic()
    alias = _get(server, FOLDERS, path=f"{STUCK}/")
    elapsed = time.monotonic() - started

    assert (alias.status_code, alias.json()["code"]) == (503, "source_unreadable")
    assert elapsed < PROMPT_SECONDS
    assert len(gate.threads) == 1, "글자만 다른 같은 폴더를 다시 열었다"


def test_폴더_목록이_끊긴_폴더는_같은_폴더로_원천을_만드는_요청도_기다리지_않고_거절한다(
    server: RunningServer, parent: Path, gate: Gate
) -> None:
    (parent / STUCK).mkdir()
    gate.arm()
    assert _get(server, FOLDERS, path=STUCK).status_code == 503

    started = time.monotonic()
    created = create_pull(server, "wiki", STUCK)
    elapsed = time.monotonic() - started

    assert created.status_code == 422
    assert elapsed < PROMPT_SECONDS
    assert len(gate.threads) == 1, "남은 호출이 있는 동안 폴더를 다시 열었다"


def test_원천_만들기가_끊긴_폴더는_같은_폴더의_폴더_목록도_기다리지_않고_503이다(
    server: RunningServer, parent: Path, gate: Gate
) -> None:
    (parent / STUCK).mkdir()
    gate.arm()
    assert create_pull(server, "wiki", STUCK).status_code == 422

    started = time.monotonic()
    listed = _get(server, FOLDERS, path=STUCK)
    elapsed = time.monotonic() - started

    assert (listed.status_code, listed.json()["code"]) == (503, "source_unreadable")
    assert elapsed < PROMPT_SECONDS
    assert len(gate.threads) == 1, "남은 호출이 있는 동안 폴더를 다시 열었다"


def test_요청_로그에_경로의_값이_실리지_않는다(
    server: RunningServer, parent: Path, log_capture: LogCapture
) -> None:
    (parent / "비밀폴더이름").mkdir()
    log_capture.text()

    assert _get(server, FOLDERS, path="비밀폴더이름", for_source="비밀원천").status_code == 200
    assert _get(server, FOLDERS, path="비밀없는폴더").status_code == 404

    lines = log_capture.events("http_request", count=2)
    assert [(line["status"], line["path"]) for line in lines] == [(200, FOLDERS), (404, FOLDERS)]
    text = log_capture.text()
    assert "비밀" not in text


def test_그룹_목록은_기본_그룹을_UUID와_함께_이름순으로_낸다(server: RunningServer) -> None:
    response = _get(server, GROUPS)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"groups"}
    assert [(group["name"], set(group)) for group in body["groups"]] == [
        (
            "default",
            {
                "id",
                "name",
                "description",
                "is_default",
                "knowledge_bases",
                "document_count",
                "source_count",
            },
        )
    ]
    assert str(UUID(body["groups"][0]["id"])) == body["groups"][0]["id"]
    assert body["groups"][0]["id"] == default_group_id(server)
    assert body["groups"][0]["is_default"] is True
