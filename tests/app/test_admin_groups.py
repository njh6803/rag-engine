"""그룹을 만들고 고치고 지우는 유스케이스(group-kb 명세 "그룹", "관리 API", 티켓 05).

실제 테스트 PostgreSQL 위에서 돈다. 목록과 하나의 수(문서, 원천, 임시 삭제한 것), 이름 겹침,
남은 것마다의 삭제 거부, 기본 그룹의 보호, 삭제 기록 행만 남은 그룹의 삭제, 지식베이스에 든 빈
그룹의 삭제를 본다.
"""

import unicodedata
from datetime import timedelta
from uuid import UUID

import pytest
from tests.records import NOW
from tests.support.docx_files import docx_bytes
from tests.support.pipeline import Pipeline

from rag_engine.app.admin_groups import (
    create_group,
    delete_group,
    get_group,
    list_group_usages,
    retention_ends_at,
    update_group,
)
from rag_engine.app.delete_source import request_source_deletion
from rag_engine.domain.entities import Group, GroupUsage, Source, SourceKind
from rag_engine.domain.errors import ErrorCode, GroupNotEmptyError, InvalidInput, RequestError
from rag_engine.domain.identifiers import new_id

휴가 = docx_bytes("제1조 휴가", "연차휴가는 입사 일 년 뒤부터 발생한다.")
출장 = docx_bytes("제2조 출장", "출장비는 실비로 정산한다.")
RETENTION_DAYS = 30


async def _usage(pipeline: Pipeline, group_id: UUID) -> GroupUsage:
    return await get_group(pipeline.unit_of_work, group_id)


async def _pull_source(pipeline: Pipeline, name: str, group: Group) -> Source:
    source = Source(
        new_id(),
        name,
        SourceKind.PULL,
        NOW,
        connector="server_path",
        config={"folder": name},
        group_id=group.id,
        exclude_patterns=(),
    )
    async with pipeline.unit_of_work.begin() as transaction:
        await transaction.catalog.create_source(source)
    return source


async def _delete_error(pipeline: Pipeline, group_id: UUID) -> RequestError:
    with pytest.raises(RequestError) as caught:
        await delete_group(pipeline.unit_of_work, group_id, retention_days=RETENTION_DAYS)
    return caught.value


async def test_그룹을_만들면_기본이_아니고_비어_있다(pipeline: Pipeline) -> None:
    created = await create_group(pipeline.unit_of_work, "인사 규정", "휴가와 근태")

    assert created.group.name == "인사 규정"
    assert created.group.description == "휴가와 근태"
    assert not created.group.is_default
    assert created.knowledge_bases == ()
    assert (created.document_count, created.source_count) == (0, 0)
    assert await get_group(pipeline.unit_of_work, created.group.id) == created


async def test_이름은_다듬어_저장되고_풀어_쓴_한글은_모아_쓴_이름과_같은_이름이다(
    pipeline: Pipeline,
) -> None:
    created = await create_group(pipeline.unit_of_work, "  인사   규정 ", "")
    assert created.group.name == "인사 규정"

    taken = unicodedata.normalize("NFD", "인사 규정")
    with pytest.raises(RequestError) as caught:
        await create_group(pipeline.unit_of_work, taken, "")

    assert caught.value.code is ErrorCode.GROUP_NAME_TAKEN


async def test_대소문자만_다른_이름은_다른_그룹이다(pipeline: Pipeline) -> None:
    await create_group(pipeline.unit_of_work, "Sales", "")
    await create_group(pipeline.unit_of_work, "sales", "")

    names = [usage.group.name for usage in await list_group_usages(pipeline.unit_of_work)]

    assert "Sales" in names and "sales" in names


@pytest.mark.parametrize(
    "name", ["", "가" * 51, "줄\n바꿈", "01a2895a-9e39-7f57-8db4-0c8e114b61f1"]
)
async def test_규칙에_어긋난_이름은_이름_칸을_가리키는_입력_오류다(
    pipeline: Pipeline, name: str
) -> None:
    with pytest.raises(InvalidInput) as caught:
        await create_group(pipeline.unit_of_work, name, "")

    assert caught.value.code is ErrorCode.VALIDATION_ERROR
    assert caught.value.loc == ("name",)


async def test_설명이_500자를_넘으면_설명_칸을_가리키는_입력_오류다(pipeline: Pipeline) -> None:
    await create_group(pipeline.unit_of_work, "경계", "가" * 500)

    with pytest.raises(InvalidInput) as caught:
        await create_group(pipeline.unit_of_work, "초과", "가" * 501)

    assert caught.value.loc == ("description",)


async def test_수정은_보낸_칸만_고친다(pipeline: Pipeline) -> None:
    created = await create_group(pipeline.unit_of_work, "인사", "옛 설명")

    renamed = await update_group(
        pipeline.unit_of_work, created.group.id, name="인사 규정", description=None
    )
    assert (renamed.group.name, renamed.group.description) == ("인사 규정", "옛 설명")

    described = await update_group(
        pipeline.unit_of_work, created.group.id, name=None, description=""
    )
    assert (described.group.name, described.group.description) == ("인사 규정", "")


async def test_수정은_자기_자신의_이름을_그대로_보내도_받는다(pipeline: Pipeline) -> None:
    created = await create_group(pipeline.unit_of_work, "인사", "")

    again = await update_group(
        pipeline.unit_of_work, created.group.id, name="인사", description="x"
    )

    assert again.group.description == "x"


async def test_다른_그룹이_쓰는_이름으로_고치면_거부된다(pipeline: Pipeline) -> None:
    await create_group(pipeline.unit_of_work, "인사", "")
    other = await create_group(pipeline.unit_of_work, "개발", "")

    with pytest.raises(RequestError) as caught:
        await update_group(pipeline.unit_of_work, other.group.id, name="인사", description=None)

    assert caught.value.code is ErrorCode.GROUP_NAME_TAKEN
    assert (await _usage(pipeline, other.group.id)).group.name == "개발"


async def test_없는_그룹의_조회와_수정과_삭제는_group_not_found다(pipeline: Pipeline) -> None:
    missing = new_id()

    with pytest.raises(RequestError) as got:
        await get_group(pipeline.unit_of_work, missing)
    with pytest.raises(RequestError) as updated:
        await update_group(pipeline.unit_of_work, missing, name="가", description=None)
    deleted = await _delete_error(pipeline, missing)

    for error in (got.value, updated.value, deleted):
        assert error.code is ErrorCode.GROUP_NOT_FOUND


async def test_기본_그룹은_이름을_고쳐도_기본_표시가_남는다(pipeline: Pipeline) -> None:
    renamed = await update_group(
        pipeline.unit_of_work, pipeline.group.id, name="전사 공통", description=None
    )

    assert renamed.group.is_default
    assert renamed.group.name == "전사 공통"


async def test_그룹을_적지_않은_수집은_이름을_고친_기본_그룹에_든다(pipeline: Pipeline) -> None:
    await update_group(pipeline.unit_of_work, pipeline.group.id, name="전사 공통", description=None)

    ingested = await pipeline.ingest(휴가)

    async with pipeline.unit_of_work.begin() as transaction:
        document = await transaction.documents.get(ingested.document_id)
    assert document is not None and document.group_id == pipeline.group.id


async def test_목록과_하나는_문서와_원천과_든_지식베이스를_센다(pipeline: Pipeline) -> None:
    team = await pipeline.add_group("팀A")
    knowledge_base, _ = await pipeline.add_knowledge_base("팀 검색", team)
    await pipeline.ingest(휴가, "a.docx", group=team.id)
    await pipeline.ingest(출장, "b.docx", group=team.id)
    await _pull_source(pipeline, "공유폴더", team)

    usage = await _usage(pipeline, team.id)

    assert (usage.document_count, usage.source_count) == (2, 1)
    assert [(ref.id, ref.name) for ref in usage.knowledge_bases] == [(knowledge_base.id, "팀 검색")]
    listed = {item.group.id: item for item in await list_group_usages(pipeline.unit_of_work)}
    assert listed[team.id] == usage
    assert listed[pipeline.group.id].knowledge_bases != ()


async def test_문서_수는_임시_삭제한_문서를_빼고_세고_따로_센다(pipeline: Pipeline) -> None:
    await pipeline.ingest(휴가, "a.docx")
    await pipeline.ingest(출장, "b.docx")
    await pipeline.delete("a.docx")

    usage = await _usage(pipeline, pipeline.group.id)

    assert usage.document_count == 1
    assert usage.deleted_document_count == 1
    assert usage.last_deleted_at == pipeline.clock[0]


async def test_원천_수는_지운_뒤_보관_중인_원천을_빼고_밀어_넣는_원천은_세지_않는다(
    pipeline: Pipeline,
) -> None:
    await pipeline.ingest(휴가)
    kept = await _pull_source(pipeline, "남는폴더", pipeline.group)
    gone = await _pull_source(pipeline, "지운폴더", pipeline.group)
    await request_source_deletion(
        pipeline.unit_of_work, gone.name, request_id=new_id(), now=pipeline.clock[0]
    )

    usage = await _usage(pipeline, pipeline.group.id)

    assert kept.name == "남는폴더"
    assert usage.source_count == 1
    assert usage.deleted_source_count == 1


async def test_보관_기간이_끝나는_때는_가장_늦게_지운_것에_보관_일수를_더한_때다(
    pipeline: Pipeline,
) -> None:
    await pipeline.ingest(휴가, "a.docx")
    await pipeline.ingest(출장, "b.docx")
    await pipeline.delete("a.docx")
    pipeline.clock[0] = pipeline.clock[0] + timedelta(days=2)
    await pipeline.delete("b.docx")

    usage = await _usage(pipeline, pipeline.group.id)

    assert retention_ends_at(usage, RETENTION_DAYS) == pipeline.clock[0] + timedelta(days=30)
    empty = await create_group(pipeline.unit_of_work, "빈 그룹", "")
    assert retention_ends_at(empty, RETENTION_DAYS) is None


async def test_빈_그룹은_삭제되고_목록에서_사라진다(pipeline: Pipeline) -> None:
    created = await create_group(pipeline.unit_of_work, "임시", "")

    await delete_group(pipeline.unit_of_work, created.group.id, retention_days=RETENTION_DAYS)

    ids = [usage.group.id for usage in await list_group_usages(pipeline.unit_of_work)]
    assert created.group.id not in ids


async def test_문서가_남은_그룹은_남은_것의_수와_함께_거부된다(pipeline: Pipeline) -> None:
    team = await pipeline.add_group("팀A")
    await pipeline.ingest(휴가, "a.docx", group=team.id)

    error = await _delete_error(pipeline, team.id)

    assert isinstance(error, GroupNotEmptyError)
    assert error.code is ErrorCode.GROUP_NOT_EMPTY
    assert (error.document_count, error.deleted_document_count) == (1, 0)
    assert (error.source_count, error.deleted_source_count) == (0, 0)
    assert error.retention_ends_at is None
    assert await _usage(pipeline, team.id) is not None


async def test_임시_삭제한_문서만_남아도_거부되고_보관_기간이_끝나는_날을_싣는다(
    pipeline: Pipeline,
) -> None:
    team = await pipeline.add_group("팀A")
    await pipeline.ingest(휴가, "a.docx", group=team.id)
    await pipeline.delete("a.docx")

    error = await _delete_error(pipeline, team.id)

    assert isinstance(error, GroupNotEmptyError)
    assert (error.document_count, error.deleted_document_count) == (0, 1)
    assert error.retention_ends_at == pipeline.clock[0] + timedelta(days=RETENTION_DAYS)


async def test_가져오는_원천이_남은_그룹은_거부된다(pipeline: Pipeline) -> None:
    team = await pipeline.add_group("팀A")
    await _pull_source(pipeline, "공유폴더", team)

    error = await _delete_error(pipeline, team.id)

    assert isinstance(error, GroupNotEmptyError)
    assert (error.source_count, error.deleted_source_count) == (1, 0)


async def test_지운_뒤_보관_중인_원천이_남은_그룹도_거부되고_날짜를_싣는다(
    pipeline: Pipeline,
) -> None:
    team = await pipeline.add_group("팀A")
    source = await _pull_source(pipeline, "공유폴더", team)
    await request_source_deletion(
        pipeline.unit_of_work, source.name, request_id=new_id(), now=pipeline.clock[0]
    )

    error = await _delete_error(pipeline, team.id)

    assert isinstance(error, GroupNotEmptyError)
    assert (error.source_count, error.deleted_source_count) == (0, 1)
    assert error.retention_ends_at == pipeline.clock[0] + timedelta(days=RETENTION_DAYS)


async def test_기본_그룹은_group_protected로_거부된다(pipeline: Pipeline) -> None:
    error = await _delete_error(pipeline, pipeline.group.id)

    assert error.code is ErrorCode.GROUP_PROTECTED
    assert not isinstance(error, GroupNotEmptyError)


async def test_삭제_기록_행만_남은_그룹은_삭제되고_그_행은_기본_그룹을_가리킨다(
    pipeline: Pipeline,
) -> None:
    team = await pipeline.add_group("팀A")
    ingested = await pipeline.ingest(휴가, "a.docx", group=team.id)
    await pipeline.make_tombstone(ingested.document_id)

    await delete_group(pipeline.unit_of_work, team.id, retention_days=RETENTION_DAYS)

    async with pipeline.unit_of_work.begin() as transaction:
        assert await transaction.catalog.get_group_by_id(team.id) is None
        record = await transaction.documents.get(ingested.document_id)
    assert record is not None and record.purged_at is not None
    assert record.group_id == pipeline.group.id


async def test_지식베이스에_든_빈_그룹을_삭제하면_소속도_사라진다(pipeline: Pipeline) -> None:
    team = await pipeline.add_group("팀A")
    knowledge_base, _ = await pipeline.add_knowledge_base("팀 검색", team)

    await delete_group(pipeline.unit_of_work, team.id, retention_days=RETENTION_DAYS)

    async with pipeline.unit_of_work.begin() as transaction:
        assert await transaction.catalog.list_groups_of_knowledge_base(knowledge_base.id) == []
        assert await transaction.catalog.get_group_by_id(team.id) is None
