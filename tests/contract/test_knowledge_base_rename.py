"""지식베이스 이름을 고친 뒤의 MCP 계약(group-kb 명세 "MCP 도구", 스토리 38, 42, 72, 73, 티켓 07).

서버는 실제 uvicorn이고 도구는 공식 MCP SDK의 클라이언트로 HTTP 접속해 부른다
(`.claude/rules/tests.md`). 운영자가 관리 API로 지식베이스의 이름을 고쳐도 같은 UUID로 검색이
계속 되고, 검색 결과와 목록 도구가 새 이름을 UUID와 함께 내는지 본다.
"""

import httpx
from tests.support.round_trip import RoundTrip, knowledge_bases_output, output

휴가 = ("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
RENAMED = "전사 공통"


def _rename(round_trip: RoundTrip, name: str) -> None:
    server = round_trip.server
    knowledge_base_id = round_trip.knowledge_base_id()
    response = httpx.patch(
        f"{server.base_url}/api/v1/admin/knowledge-bases/{knowledge_base_id}",
        json={"name": name},
        headers=round_trip.auth(),
    )
    assert response.status_code == 200, response.text


async def test_이름을_고친_뒤에도_같은_UUID로_검색이_되고_결과가_새_이름과_같은_UUID를_낸다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()
    knowledge_base_id = round_trip.knowledge_base_id()
    before = output(await round_trip.search("연차휴가", knowledge_base=str(knowledge_base_id)))

    _rename(round_trip, RENAMED)
    after = output(await round_trip.search("연차휴가", knowledge_base=str(knowledge_base_id)))

    assert before.results != []
    assert [result.text for result in after.results] == [result.text for result in before.results]
    assert (before.knowledge_base, after.knowledge_base) == ("default", RENAMED)
    assert before.knowledge_base_id == after.knowledge_base_id == knowledge_base_id


async def test_이름을_고친_뒤_목록_도구가_새_이름과_같은_UUID를_낸다(round_trip: RoundTrip) -> None:
    knowledge_base_id = round_trip.knowledge_base_id()

    _rename(round_trip, RENAMED)
    listed = knowledge_bases_output(await round_trip.list_knowledge_bases())

    assert [(item.name, item.id) for item in listed.knowledge_bases] == [
        (RENAMED, knowledge_base_id)
    ]


async def test_이름을_고친_뒤에도_지식베이스를_적지_않은_검색은_기본_지식베이스로_간다(
    round_trip: RoundTrip,
) -> None:
    await round_trip.ingest(*휴가)
    await round_trip.work()

    _rename(round_trip, RENAMED)
    found = output(await round_trip.search("연차휴가"))

    assert found.knowledge_base == RENAMED
    assert found.knowledge_base_id == round_trip.knowledge_base_id(RENAMED)
    assert found.results != []
