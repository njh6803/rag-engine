"""MCP `search` 도구의 계약(명세 "MCP 도구", 티켓 07).

도구 목록에서의 표지와 출력 스키마, 결과의 `format_version`, 범위 밖 지식베이스의 오류를 공식 SDK
클라이언트로 HTTP 접속해 본다(`.claude/rules/tests.md`).
"""

from uuid import uuid4

import httpx2
import psycopg
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from pydantic import TypeAdapter
from tests.support.round_trip import RoundTrip, error_body, output

from rag_engine.server.tool_models import FORMAT_VERSION, SearchOutput

_ITEMS = TypeAdapter(list[dict[str, object]])


async def _tools(round_trip: RoundTrip) -> dict[str, object]:
    async with httpx2.AsyncClient(headers=round_trip.auth()) as http:
        async with Client(
            streamable_http_client(round_trip.server.mcp_url, http_client=http)
        ) as client:
            listed = await client.list_tools()
    return {tool.name: tool for tool in listed.tools}


async def test_search_도구는_읽기_전용_표지와_출력_스키마를_공개한다(round_trip: RoundTrip) -> None:
    tools = await _tools(round_trip)

    tool = tools["search"]
    assert getattr(tool, "annotations") is not None  # noqa: B009
    annotations = getattr(tool, "annotations")  # noqa: B009
    assert (
        annotations.read_only_hint,
        annotations.destructive_hint,
        annotations.idempotent_hint,
        annotations.open_world_hint,
    ) == (True, False, True, False)
    schema = getattr(tool, "output_schema")  # noqa: B009
    assert schema["properties"].keys() == SearchOutput.model_json_schema()["properties"].keys()
    assert "format_version" in schema["required"]


async def test_search_도구의_설명은_UUID를_지식베이스_목록_도구에서_얻는다고_적는다(
    round_trip: RoundTrip,
) -> None:
    tools = await _tools(round_trip)

    description = getattr(tools["search"], "description")  # noqa: B009
    schema = getattr(tools["search"], "input_schema")  # noqa: B009
    groups = schema["$defs"]["SearchFilterInput"]["properties"]["groups"]["description"]
    assert "list_knowledge_bases" in description
    assert "이름이 아니라 UUID로 가리키고" in description
    assert "그룹의 UUID" in groups
    assert "list_knowledge_bases의 groups" in groups
    knowledge_base = schema["properties"]["knowledge_base"]["description"]
    assert "지식베이스의 UUID" in knowledge_base
    assert "list_knowledge_bases에서 얻는다" in knowledge_base


async def test_결과는_출력_스키마와_형식의_버전_1_1_0에_맞는다(round_trip: RoundTrip) -> None:
    await round_trip.ingest("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
    await round_trip.work()

    found = output(await round_trip.search("연차휴가"))

    assert found.format_version == FORMAT_VERSION == "1.1.0"
    assert found.results != []


async def test_결과와_출력_스키마에_접근_그룹_칸이_없고_버전은_1_1_0_그대로다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
    await round_trip.work()

    tools = await _tools(round_trip)
    result = await round_trip.search("연차휴가")

    schema = getattr(tools["search"], "output_schema")  # noqa: B009
    assert "access_groups" not in schema["$defs"]["SearchResult"]["properties"]
    assert result.structured_content is not None
    items = _ITEMS.validate_python(result.structured_content["results"])
    assert items != []
    assert all("access_groups" not in item for item in items)
    assert output(result).format_version == "1.1.0"


async def test_현재_버전이_없는_지식베이스는_빈_결과를_낸다(round_trip: RoundTrip) -> None:
    with psycopg.connect(round_trip.server.settings.database_url, autocommit=True) as connection:
        connection.execute("UPDATE knowledge_bases SET current_index_version_id = NULL")

    found = output(await round_trip.search("연차휴가"))

    assert (found.knowledge_base, found.results) == ("default", [])
    assert found.knowledge_base_id == round_trip.knowledge_base_id("default")


async def test_토큰_범위_밖_지식베이스는_없는_지식베이스와_같은_오류를_낸다(
    round_trip: RoundTrip,
) -> None:
    round_trip.add_knowledge_base("비공개")
    reader = await round_trip.issue_reader("default")
    hidden_id = str(round_trip.knowledge_base_id("비공개"))

    hidden = error_body(await round_trip.search("연차휴가", token=reader, knowledge_base=hidden_id))
    missing = error_body(
        await round_trip.search("연차휴가", token=reader, knowledge_base=str(uuid4()))
    )

    assert hidden["code"] == missing["code"] == "knowledge_base_not_found"
    assert (hidden["status"], hidden["title"]) == (missing["status"], missing["title"])
    assert set(hidden) == {"type", "title", "status", "code", "request_id"}


async def test_이름을_안_주면_범위_밖인_기본_지식베이스도_찾을_수_없다(
    round_trip: RoundTrip,
) -> None:
    round_trip.add_knowledge_base("비공개")
    reader = await round_trip.issue_reader("비공개")

    body = error_body(await round_trip.search("연차휴가", token=reader))

    assert body["code"] == "knowledge_base_not_found"
