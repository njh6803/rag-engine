"""그룹 응답의 원천 수(group-kb 티켓 05, 명세 "관리 API").

실제 uvicorn 서버와 실제 데이터베이스에 HTTP로 접속한다. 원천 수는 지워지지 않은 가져오는 원천만
센다. 밀어 넣는 원천은 그룹이 없어 어느 그룹에도 세지 않고, 지운 뒤 보관 중인 원천은
`deleted_source_count`로 따로 세며 그 그룹의 삭제를 `group_not_empty`로 막는다.
"""

from datetime import datetime
from pathlib import Path

import httpx
import pytest
from tests.harness import RunningServer
from tests.support.pull_source_http import request

GROUPS = "/api/v1/admin/groups"
SOURCES = "/api/v1/admin/sources"


@pytest.fixture
def parent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "sources"
    (path / "pulled").mkdir(parents=True)
    monkeypatch.setenv("RAG_SOURCES_DIR", str(path))
    return path


def _group(server: RunningServer, group_id: object) -> dict[str, object]:
    response = request(server, "GET", f"{GROUPS}/{group_id}")
    assert response.status_code == 200
    body: dict[str, object] = response.json()
    return body


def _listed(server: RunningServer) -> dict[str, dict[str, object]]:
    response = request(server, "GET", GROUPS)
    assert response.status_code == 200
    return {item["name"]: item for item in response.json()["groups"]}


@pytest.mark.usefixtures("parent")
def test_원천_수는_가져오는_원천만_세고_지운_뒤_보관_중인_원천은_따로_세며_삭제를_막는다(
    server: RunningServer,
) -> None:
    team = request(server, "POST", GROUPS, name="팀A").json()
    pulled = request(
        server,
        "POST",
        SOURCES,
        name="pulled",
        kind="pull",
        connector="server_path",
        config={"folder": "pulled"},
        group=team["id"],
    )
    assert pulled.status_code == 201
    assert request(server, "POST", SOURCES, name="pushed", kind="push").status_code == 201

    alive = _group(server, team["id"])
    listed = _listed(server)
    assert (alive["source_count"], alive["deleted_source_count"]) == (1, 0)
    assert listed["팀A"]["source_count"] == 1
    assert listed["default"]["source_count"] == 0
    assert alive["retention_ends_at"] is None

    assert request(server, "DELETE", f"{SOURCES}/pulled").status_code == 202

    kept = _group(server, team["id"])
    assert (kept["source_count"], kept["deleted_source_count"]) == (0, 1)
    assert isinstance(kept["retention_ends_at"], str)
    assert datetime.fromisoformat(kept["retention_ends_at"]) > datetime.now().astimezone()
    assert "deleted_source_count" not in _listed(server)["팀A"]
    refused = httpx.delete(
        f"{server.base_url}{GROUPS}/{team['id']}",
        headers={"Authorization": f"Bearer {server.admin_token}"},
    )
    assert refused.status_code == 409
    problem = refused.json()
    assert problem["code"] == "group_not_empty"
    assert (problem["source_count"], problem["deleted_source_count"]) == (0, 1)
    assert problem["retention_ends_at"] == kept["retention_ends_at"]
