"""지식베이스의 청킹·최소 점수·리랭커 규칙(group-kb 명세 "지식베이스의 생성과 수정", "리랭커와 최소
점수", "단위 시험")."""

import math
from uuid import UUID

import pytest

from rag_engine.domain.entities import ChunkingConfig, KnowledgeBase
from rag_engine.domain.errors import ErrorCode
from rag_engine.domain.knowledge_base_rules import (
    DEFAULT_CHUNKING,
    InvalidKnowledgeBaseSetting,
    RerankerRuleViolation,
    check_chunking,
    check_min_score,
    check_reranker_rules,
    search_blocked,
)


def test_청킹의_제품_기본값은_구조_우선_512_64이다() -> None:
    assert DEFAULT_CHUNKING == ChunkingConfig("structure_first", 512, 64)


@pytest.mark.parametrize(
    ("max_tokens", "overlap_tokens", "ok"),
    [
        (63, 0, False),
        (64, 0, True),
        (64, 32, True),
        (64, 33, False),
        (8192, 4096, True),
        (8192, 4097, False),
        (8193, 0, False),
        (512, -1, False),
        (512, 0, True),
        (512, 256, True),
        (512, 257, False),
    ],
)
def test_조각_최대_크기와_겹침의_경계(*, max_tokens: int, overlap_tokens: int, ok: bool) -> None:
    if ok:
        assert check_chunking("structure_first", max_tokens, overlap_tokens) == ChunkingConfig(
            "structure_first", max_tokens, overlap_tokens
        )
        return
    with pytest.raises(InvalidKnowledgeBaseSetting):
        check_chunking("structure_first", max_tokens, overlap_tokens)


def test_조각_최대_크기가_범위_밖이면_그_칸을_가리킨다() -> None:
    with pytest.raises(InvalidKnowledgeBaseSetting) as raised:
        check_chunking("structure_first", 63, 0)
    assert raised.value.loc == ("chunking", "max_tokens")


def test_겹침이_절반을_넘으면_겹침_칸을_가리킨다() -> None:
    with pytest.raises(InvalidKnowledgeBaseSetting) as raised:
        check_chunking("structure_first", 100, 51)
    assert raised.value.loc == ("chunking", "overlap_tokens")


def test_모르는_전략은_전략_칸을_가리킨다() -> None:
    with pytest.raises(InvalidKnowledgeBaseSetting) as raised:
        check_chunking("sentence", 512, 64)
    assert raised.value.loc == ("chunking", "strategy")


@pytest.mark.parametrize("value", [0.0, 0.5, 1.0, None])
def test_최소_점수는_영과_일과_비우기를_받는다(value: float | None) -> None:
    assert check_min_score(value) == value


@pytest.mark.parametrize("value", [-0.01, 1.01, math.nan, math.inf, -math.inf])
def test_최소_점수가_범위_밖이면_받지_않는다(value: float) -> None:
    with pytest.raises(InvalidKnowledgeBaseSetting) as raised:
        check_min_score(value)
    assert raised.value.loc == ("min_score",)


# 리랭커 규칙의 표. 열은 (설치에 리랭커 서버가 있는가, 저장된 리랭커 사용, 저장된 최소 점수, 저장한
# 뒤의 리랭커 사용, 저장한 뒤의 최소 점수, 기대). 저장한 뒤의 값이 저장된 값과 같으면 요청이 그
# 값을 건드리지 않은 것이다.
@pytest.mark.parametrize(
    ("installed", "stored_enabled", "stored_min", "enabled", "min_score", "expected"),
    [
        # 리랭커가 있는 설치
        (True, False, None, True, None, None),
        (True, False, None, True, 0.4, None),
        (True, False, None, False, None, None),
        (True, True, 0.4, False, 0.4, ErrorCode.MIN_SCORE_REQUIRES_RERANKER),
        (True, True, 0.4, False, None, None),
        (True, False, None, False, 0.4, ErrorCode.MIN_SCORE_REQUIRES_RERANKER),
        (True, True, 0.4, True, 0.7, None),
        (True, True, None, True, None, None),
        # 리랭커 서버가 없는 설치
        (False, False, None, True, None, ErrorCode.RERANKER_NOT_INSTALLED),
        (False, False, None, False, 0.4, ErrorCode.RERANKER_NOT_INSTALLED),
        (False, False, None, True, 0.4, ErrorCode.RERANKER_NOT_INSTALLED),
        (False, False, None, False, None, None),
        # 이미 어긋난 지식베이스(리랭커가 빠졌는데 켜진 채 기억되고 최소 점수도 남았다)
        (False, True, 0.4, True, 0.4, None),
        (False, True, 0.4, True, None, None),
        (False, True, 0.4, False, None, None),
        (False, True, 0.4, True, 0.7, ErrorCode.RERANKER_NOT_INSTALLED),
        (False, True, None, True, 0.4, ErrorCode.RERANKER_NOT_INSTALLED),
        (False, True, 0.4, False, 0.4, ErrorCode.MIN_SCORE_REQUIRES_RERANKER),
        # 이미 어긋난 지식베이스에서 이름만 고치는 요청은 설치와 상관없이 받는다
        (True, False, 0.4, False, 0.4, None),
        (False, False, 0.4, False, 0.4, None),
        (True, False, 0.4, False, 0.7, ErrorCode.MIN_SCORE_REQUIRES_RERANKER),
        # 값을 비우는 요청과 리랭커 사용을 끄는 요청은 설치에 리랭커가 없어도 받는다
        (False, False, 0.4, False, None, None),
        (True, True, 0.4, True, None, None),
        (False, True, None, False, None, None),
        # 어긋난 지식베이스에서 리랭커를 켜 다시 점수를 두는 요청은 서버가 없는 설치에서 거부한다
        (False, False, 0.4, True, 0.4, ErrorCode.RERANKER_NOT_INSTALLED),
    ],
)
def test_리랭커_규칙의_표(
    *,
    installed: bool,
    stored_enabled: bool,
    stored_min: float | None,
    enabled: bool,
    min_score: float | None,
    expected: ErrorCode | None,
) -> None:
    if expected is None:
        check_reranker_rules(
            installed=installed,
            stored_enabled=stored_enabled,
            stored_min_score=stored_min,
            enabled=enabled,
            min_score=min_score,
        )
        return
    with pytest.raises(RerankerRuleViolation) as raised:
        check_reranker_rules(
            installed=installed,
            stored_enabled=stored_enabled,
            stored_min_score=stored_min,
            enabled=enabled,
            min_score=min_score,
        )
    assert raised.value.code is expected


def _knowledge_base(
    *, min_score: float | None, endpoint: str | None = "http://rerank", model: str | None = "r"
) -> KnowledgeBase:
    return KnowledgeBase(
        id=UUID(int=1),
        name="kb",
        description="",
        embedding_endpoint="http://tei",
        embedding_model="m",
        embedding_dimensions=8,
        reranker_endpoint=endpoint,
        reranker_model=model,
        chunking=ChunkingConfig("structure_first", 512, 64),
        current_index_version_id=None,
        is_default=False,
        min_score=min_score,
        reranker_enabled=True,
        llm_export_allowed=False,
    )


def test_최소_점수가_없으면_검색이_막히지_않는다() -> None:
    assert not search_blocked(_knowledge_base(min_score=None, endpoint=None, model=None))


def test_최소_점수가_있고_리랭커가_있으면_막히지_않는다() -> None:
    assert not search_blocked(_knowledge_base(min_score=0.4))


def test_최소_점수가_있는데_리랭커_주소가_없으면_막힌다() -> None:
    assert search_blocked(_knowledge_base(min_score=0.4, endpoint=None))


def test_최소_점수가_있는데_리랭커_모델이_없으면_막힌다() -> None:
    assert search_blocked(_knowledge_base(min_score=0.4, model=None))
