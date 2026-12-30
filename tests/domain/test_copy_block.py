"""검색 사본이 막힌 까닭을 하나 고르는 규칙(qdrant-search 명세 "Qdrant가 멈추거나 거절할 때")."""

import pytest

from rag_engine.domain.errors import CopyFailureReason
from rag_engine.domain.search_copy import CopyBlock, choose_copy_block


def test_물은_결과가_정상이고_적힌_까닭이_없으면_막힌_까닭이_없다() -> None:
    assert choose_copy_block(None, ()) is None


@pytest.mark.parametrize(
    ("asked", "expected"),
    [
        (CopyFailureReason.UNREACHABLE, CopyBlock.UNREACHABLE),
        (CopyFailureReason.BAD_KEY, CopyBlock.BAD_KEY),
        (CopyFailureReason.NO_SPACE, CopyBlock.NO_SPACE),
        (CopyFailureReason.REJECTED, CopyBlock.REJECTED),
        (CopyFailureReason.INVALID, CopyBlock.REJECTED),
        (CopyFailureReason.MISSING, CopyBlock.REJECTED),
    ],
)
def test_지금_물은_까닭은_그_이름의_코드가_되고_셋에_들지_않으면_그_밖의_거절이다(
    asked: CopyFailureReason, expected: CopyBlock
) -> None:
    assert choose_copy_block(asked, ()) is expected


def test_적힌_닿지_못함은_물은_결과가_정상이면_쓰지_않는다() -> None:
    assert choose_copy_block(None, (CopyFailureReason.UNREACHABLE,)) is None


@pytest.mark.parametrize(
    ("recorded", "expected"),
    [
        (CopyFailureReason.BAD_KEY, CopyBlock.BAD_KEY),
        (CopyFailureReason.NO_SPACE, CopyBlock.NO_SPACE),
        (CopyFailureReason.REJECTED, CopyBlock.REJECTED),
        (CopyFailureReason.INVALID, CopyBlock.REJECTED),
    ],
)
def test_물은_결과가_정상이어도_적힌_까닭은_알린다(
    recorded: CopyFailureReason, expected: CopyBlock
) -> None:
    assert choose_copy_block(None, (recorded,)) is expected


def test_둘_이상이면_닿지_못함_키가_다름_자리가_없음_그_밖의_거절_차례로_고른다() -> None:
    everything = (
        CopyFailureReason.REJECTED,
        CopyFailureReason.NO_SPACE,
        CopyFailureReason.BAD_KEY,
    )

    assert choose_copy_block(CopyFailureReason.UNREACHABLE, everything) is CopyBlock.UNREACHABLE
    assert choose_copy_block(None, everything) is CopyBlock.BAD_KEY
    assert choose_copy_block(None, everything[:2]) is CopyBlock.NO_SPACE
    assert choose_copy_block(CopyFailureReason.REJECTED, everything[1:2]) is CopyBlock.NO_SPACE
