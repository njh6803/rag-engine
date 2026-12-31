"""평가 도구가 평가용 Qdrant의 검색 사본을 채우고, 덜 찼으면 재지 않는다(qdrant-search 16, 명세의
장면 "평가 도구").

뒤에는 실제 테스트 PostgreSQL과 Qdrant, TEI 스텁을 붙이고 도구의 `main(argv)`를 부른다. 사본은
Qdrant의 HTTP API로 직접 읽어 견준다. 평가가 후보를 Qdrant에서 뽑게 된 뒤(qdrant-search 18)의
두 장면, 두 번 낸 보고서의 수가 같은 것과 도중에 Qdrant가 답하지 않는 것도 본다.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import LiteralString
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from pydantic import BaseModel
from tests.support.eval_run_support import (
    DOCUMENTS,
    EMBEDDINGS,
    Report,
    make_bundle,
    mark_all_documents,
    read_report,
    run_fast,
    run_index,
)
from tests.support.eval_world import QDRANT_API_KEY_ENV, QDRANT_URL_ENV, World
from tests.support.tei_stub import TeiStub

from rag_engine.adapters.postgres.database_url import database_name
from rag_engine.adapters.qdrant import QdrantSearchCopy, collection_prefix
from rag_engine.domain.entities import JsonValue
from rag_engine.domain.errors import CopyFailureReason, SearchCopyError
from tools import search_eval

# 아무것도 듣지 않는 포트다.
CLOSED_URL = "http://127.0.0.1:1"


class Point(BaseModel):
    id: UUID
    vector: dict[str, JsonValue]
    payload: dict[str, JsonValue]


class SparseWords(BaseModel):
    indices: list[int]
    values: list[float]


class Page(BaseModel):
    points: list[Point]


class ScrollAnswer(BaseModel):
    result: Page


class CollectionName(BaseModel):
    name: str


class Collections(BaseModel):
    collections: list[CollectionName]


class CollectionsAnswer(BaseModel):
    result: Collections


class Qdrant:
    """시험용 Qdrant를 평가 도구의 코드를 거치지 않고 읽는다."""

    def __init__(self, url: str, api_key: str) -> None:
        self._client = httpx.Client(base_url=url, headers={"api-key": api_key}, trust_env=False)

    def names(self) -> set[str]:
        answer = self._client.get("/collections").raise_for_status()
        return {
            item.name
            for item in CollectionsAnswer.model_validate_json(answer.content).result.collections
        }

    def points(self, name: str) -> dict[UUID, Point]:
        answer = self._client.post(
            f"/collections/{name}/points/scroll",
            json={"limit": 1000, "with_payload": True, "with_vector": True},
        ).raise_for_status()
        return {p.id: p for p in ScrollAnswer.model_validate_json(answer.content).result.points}

    def put_point(self, name: str, point: Point) -> None:
        self._client.put(
            f"/collections/{name}/points",
            params={"wait": "true"},
            json={"points": [point.model_dump(mode="json")]},
        ).raise_for_status()

    def create(self, name: str) -> None:
        self._client.put(
            f"/collections/{name}", json={"vectors": {"size": 4, "distance": "Cosine"}}
        ).raise_for_status()

    def delete(self, name: str) -> None:
        self._client.delete(f"/collections/{name}").raise_for_status()

    def close(self) -> None:
        self._client.close()


@pytest.fixture
def qdrant(world: World, qdrant_url: str, qdrant_api_key: str):
    client = Qdrant(qdrant_url, qdrant_api_key)
    yield client
    client.close()


def _행들(database_url: str, statement: LiteralString) -> list[tuple[object, ...]]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        return [tuple(row) for row in connection.execute(statement).fetchall()]


def _실행(database_url: str, statement: LiteralString) -> None:
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(statement)


def _지금_컬렉션(world: World) -> str:
    """이 평가 데이터베이스의 지금 사본이 든 컬렉션의 이름. 사본의 줄이 하나라고 본다."""
    ((copy_id,),) = _행들(world.database_url, "SELECT copy_id FROM search_copies")
    assert isinstance(copy_id, UUID)
    return collection_prefix(database_name(world.database_url)) + copy_id.hex


def _이_데이터베이스의_것(world: World, names: set[str]) -> set[str]:
    prefix = collection_prefix(database_name(world.database_url))
    return {name for name in names if name.startswith(prefix)}


def _조각_ids(world: World) -> set[object]:
    return {row[0] for row in _행들(world.database_url, "SELECT id FROM chunks")}


def _멈춤을_확인(
    world: World,
    bundle: Path,
    out: Path,
    tei_stub: TeiStub,
    capsys: pytest.CaptureFixture[str],
    expected: Sequence[str],
) -> None:
    """`run`이 1로 끝나고 `expected`의 글을 모두 말하며, 질의를 임베딩하지 않고 보고서를 쓰지
    않는다."""
    embedded = tei_stub.count(EMBEDDINGS)
    capsys.readouterr()

    assert run_fast(bundle, out) == 1

    err = capsys.readouterr().err
    for text in expected:
        assert text in err
    assert tei_stub.count(EMBEDDINGS) == embedded
    assert not out.exists()


def test_index_뒤_사본에_조각_표의_조각이_모두_들고_표시가_없다(
    world: World, qdrant: Qdrant, tmp_path: Path
) -> None:
    assert run_index(make_bundle(tmp_path)) == 0

    assert set(qdrant.points(_지금_컬렉션(world))) == _조각_ids(world) != set()
    assert _행들(world.database_url, "SELECT 1 FROM search_copy_marks") == []
    assert _행들(world.database_url, "SELECT 1 FROM search_copies WHERE filled_at IS NULL") == []


def test_index를_다시_치면_사본을_새_컬렉션에_같은_값으로_다시_채우고_옛_것을_지운다(
    world: World, qdrant: Qdrant, tmp_path: Path
) -> None:
    """옛 컬렉션에만 있던 조각(지운 조각이 낱말의 무게에 남는 자리)은 새 컬렉션에 오지 않는다. 다른
    앞머리의 컬렉션은 건드리지 않는다."""
    bundle = make_bundle(tmp_path)
    foreign = f"rag_00000000_{uuid4().hex}"
    qdrant.create(foreign)
    try:
        assert run_index(bundle) == 0
        first_name = _지금_컬렉션(world)
        first = qdrant.points(first_name)
        leftover = next(iter(first.values())).model_copy(update={"id": uuid4()})
        qdrant.put_point(first_name, leftover)

        assert run_index(bundle) == 0

        second_name = _지금_컬렉션(world)
        assert second_name != first_name
        assert qdrant.points(second_name) == first
        assert _이_데이터베이스의_것(world, qdrant.names()) == {second_name}
        assert foreign in qdrant.names()
        # 낱말의 번호와 값이 실제로 실렸다. 비어 있으면 위의 견줌이 헛돈다.
        for point in first.values():
            words = SparseWords.model_validate(point.vector["words"])
            assert words.indices
            assert words.values
    finally:
        qdrant.delete(foreign)


def test_표시가_남으면_run이_몇_건인지_말하고_멈춘다(
    world: World, tei_stub: TeiStub, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bundle = make_bundle(tmp_path)
    assert run_index(bundle) == 0
    mark_all_documents(world.database_url)

    _멈춤을_확인(
        world,
        bundle,
        tmp_path / "out",
        tei_stub,
        capsys,
        ["평가를 끝내지 못했다", "반영하지 못한 문서가 2건", "index를 다시"],
    )


@pytest.mark.parametrize(
    ("failure_code", "reason"),
    [
        (None, "아직 반영하지 않음 2건"),
        ("unreachable", "Qdrant에 닿지 못함 2건"),
        ("no_space", "Qdrant의 디스크에 자리가 없음 2건"),
        ("invalid", "Qdrant가 조각의 값을 거절함 2건"),
    ],
)
def test_다_채우지_못한_사본이면_run이_남은_건수와_까닭을_말한다(
    world: World,
    tei_stub: TeiStub,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    failure_code: str | None,
    reason: str,
) -> None:
    bundle = make_bundle(tmp_path)
    assert run_index(bundle) == 0
    _실행(world.database_url, "UPDATE search_copies SET filled_at = NULL")
    mark_all_documents(world.database_url, failure_code)

    _멈춤을_확인(
        world,
        bundle,
        tmp_path / "out",
        tei_stub,
        capsys,
        ["검색 사본을 다 채우지 못했다", "남은 문서 2건", reason],
    )


@pytest.mark.parametrize(
    ("statement", "reason"),
    [
        ("DELETE FROM search_copies", "검색 사본을 채운 적이 없다"),
        (
            "UPDATE search_copies SET format_version = format_version + 1",
            "검색 사본의 형식이 지금과 다르다",
        ),
    ],
)
def test_사본의_줄이_없거나_형식이_다르면_run이_까닭을_말하고_멈춘다(
    world: World,
    tei_stub: TeiStub,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    statement: LiteralString,
    reason: str,
) -> None:
    bundle = make_bundle(tmp_path)
    assert run_index(bundle) == 0
    _실행(world.database_url, statement)

    _멈춤을_확인(world, bundle, tmp_path / "out", tei_stub, capsys, [reason, "index를 다시 친다"])


def test_사본의_컬렉션이_없으면_run이_멈춘다(
    world: World,
    qdrant: Qdrant,
    tei_stub: TeiStub,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    bundle = make_bundle(tmp_path)
    assert run_index(bundle) == 0
    qdrant.delete(_지금_컬렉션(world))

    _멈춤을_확인(world, bundle, tmp_path / "out", tei_stub, capsys, ["검색 사본의 컬렉션이 없다"])


@pytest.mark.parametrize(
    ("name", "value", "reason"),
    [
        (QDRANT_URL_ENV, CLOSED_URL, "Qdrant에 닿지 못했다"),
        (QDRANT_API_KEY_ENV, "wrong-qdrant-key", "Qdrant의 비밀 키가 다르다"),
    ],
)
def test_Qdrant를_쓰지_못하면_run이_임베딩_실패와_같은_모양으로_끝난다(
    world: World,
    tei_stub: TeiStub,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    name: str,
    value: str,
    reason: str,
) -> None:
    bundle = make_bundle(tmp_path)
    assert run_index(bundle) == 0
    monkeypatch.setenv(name, value)

    _멈춤을_확인(
        world, bundle, tmp_path / "out", tei_stub, capsys, [f"평가를 끝내지 못했다: {reason}"]
    )


@pytest.mark.parametrize(
    ("name", "value", "reason"),
    [
        (QDRANT_URL_ENV, CLOSED_URL, "Qdrant에 닿지 못했다"),
        (QDRANT_API_KEY_ENV, "wrong-qdrant-key", "Qdrant의 비밀 키가 다르다"),
    ],
)
def test_Qdrant를_쓰지_못하면_index가_까닭을_말하고_1로_끝난다(
    world: World,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    name: str,
    value: str,
    reason: str,
) -> None:
    bundle = make_bundle(tmp_path)
    monkeypatch.setenv(name, value)
    capsys.readouterr()

    assert run_index(bundle) == 1

    captured = capsys.readouterr()
    assert f"검색 사본을 채우지 못했다: {reason}" in captured.err
    # 주소와 키를 싣지 않는다(원칙 V).
    assert value not in captured.out + captured.err
    # 문서를 넣기 전에 끝난다. 문서가 남으면 `--records write`를 다시 칠 수 없다.
    assert _행들(world.database_url, "SELECT to_regclass('documents')") == [(None,)]


def test_inspect도_사본에_표시가_남으면_멈춘다(
    world: World, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`inspect`와 `judge`는 `run`과 같은 판정을 지난다."""
    bundle = make_bundle(tmp_path)
    assert run_index(bundle) == 0
    mark_all_documents(world.database_url)
    capsys.readouterr()

    assert search_eval.main(["inspect", str(bundle), "human", "q1"]) == 1

    assert "반영하지 못한 문서가 2건" in capsys.readouterr().err


@pytest.mark.parametrize(("failure_code", "told"), [("invalid", 1), ("rejected", 0)])
def test_값이_잘못됐다고_거절된_조각만_다시_쳐도_그대로일_수_있다고_알린다(
    world: World,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    failure_code: str,
    told: int,
) -> None:
    """그 밖의 거절에는 서버의 일시 오류도 들어, 다시 치면 풀릴 수 있다."""
    bundle = make_bundle(tmp_path)
    assert run_index(bundle) == 0
    mark_all_documents(world.database_url, failure_code)
    capsys.readouterr()

    assert run_fast(bundle, tmp_path / "out") == 1

    assert capsys.readouterr().err.count("다시 쳐도 그대로일 수 있다") == told


def test_컬렉션을_만들다_거절당하면_index가_그_까닭을_말한다(
    world: World,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    del world

    async def refuse(search_copy: QdrantSearchCopy, copy_id: UUID, dimensions: int) -> None:
        del search_copy, copy_id, dimensions
        raise SearchCopyError(CopyFailureReason.REJECTED, 500)

    monkeypatch.setattr(QdrantSearchCopy, "create_collection", refuse)
    bundle = make_bundle(tmp_path)
    capsys.readouterr()

    assert run_index(bundle) == 1

    assert "컬렉션을 만들지 못했다: Qdrant가 요청을 거절했다" in capsys.readouterr().err


def test_머리에_실을_수_없는_Qdrant_키는_run이_설정_오류로_알린다(
    world: World,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    del world
    bundle = make_bundle(tmp_path)
    assert run_index(bundle) == 0
    monkeypatch.setenv(QDRANT_API_KEY_ENV, "평가-키")
    capsys.readouterr()

    assert run_fast(bundle, tmp_path / "out") == 1

    err = capsys.readouterr().err
    assert "설정 오류" in err
    assert "평가-키" not in err


def test_색인에_실패한_문서가_있어도_나머지의_사본은_채운다(
    world: World, qdrant: Qdrant, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = DOCUMENTS["a.docx"][:200]
    bundle = make_bundle(tmp_path, documents={**DOCUMENTS, "broken.docx": broken})

    assert run_index(bundle) == 1

    captured = capsys.readouterr()
    assert "broken.docx" in captured.err
    assert "검색 사본을 새로 채웠다(문서 2건)" in captured.out
    assert set(qdrant.points(_지금_컬렉션(world))) == _조각_ids(world) != set()


def test_index와_run을_두_번_돌려도_보고서의_수가_같다(world: World, tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)
    reports: list[Report] = []
    for out in (tmp_path / "out1", tmp_path / "out2"):
        assert run_index(bundle) == 0
        assert run_fast(bundle, out) == 0
        reports.append(read_report(out))

    first, second = reports
    assert first.rows == second.rows
    assert first.rows, "보고서에 줄이 없어 견준 것이 없다"


def test_평가_도중에_Qdrant에_닿지_못하면_까닭을_말하고_1로_끝난다(
    world: World,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    bundle = make_bundle(tmp_path)
    assert run_index(bundle) == 0

    async def unreachable(*_args: object, **_kwargs: object) -> None:
        raise SearchCopyError(CopyFailureReason.UNREACHABLE)

    monkeypatch.setattr(QdrantSearchCopy, "search_candidates", unreachable)
    capsys.readouterr()

    assert run_fast(bundle, tmp_path / "out") == 1

    assert "검색에 쓰는 Qdrant에 닿지 못해" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()
