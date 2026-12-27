"""평가 지표와 글귀 적중 판정(티켓 search-eval 04, 명세 "적중의 단위"와 "지표", 티켓 eval-screen 01,
eval-screen 명세 "지표와 놓친 질의").

순수 함수라 손으로 계산한 값과 견준다. `reach`는 순위 순으로 그 조각이 닿은 기대 근거의 번호
집합이다. 문서는 (원천의 이름, 키) 쌍으로 가리킨다.
"""

import math
import unicodedata
from collections.abc import Sequence

import pytest

from rag_engine.app.eval_metrics import (
    BlockPages,
    DocumentRef,
    QueryScore,
    StageMetrics,
    aggregate,
    is_from_expected_document,
    passage_reaches,
    reaches,
    score_query,
)
from rag_engine.domain.eval_set import (
    DocumentEvidence,
    Expectation,
    PageEvidence,
    PassageEvidence,
)

NONE: frozenset[int] = frozenset()
FIRST: frozenset[int] = frozenset({0})
SECOND: frozenset[int] = frozenset({1})
BOTH: frozenset[int] = frozenset({0, 1})


def _gain(rank: int) -> float:
    return 1 / math.log2(rank + 1)


def _score(reach: Sequence[frozenset[int]], *, expected: int) -> QueryScore:
    """기대 근거의 문서에서 나온 조각이 하나도 없다고 친 질의의 점수. 정답 문서 비율을 보지 않는
    시험이 쓴다."""
    return score_query(reach, expected=expected, from_expected_document=[False] * len(reach))


def test_첫_적중이_1위이면_모든_지표가_1이다() -> None:
    score = _score([FIRST, NONE, NONE], expected=1)

    assert score == QueryScore(
        first_rank=1,
        reached=1,
        expected=1,
        ndcg=1.0,
        ndcg_truncated=False,
        expected_document_chunks=0,
    )


def test_첫_적중이_3위이면_MRR의_근거_순위가_3이고_nDCG는_순위의_할인을_받는다() -> None:
    score = _score([NONE, NONE, FIRST], expected=1)

    assert score.first_rank == 3
    assert score.ndcg == pytest.approx(_gain(3))
    assert score.ndcg == pytest.approx(0.5)


def test_상위_10_밖의_적중은_놓친_것으로_센다() -> None:
    reach = [NONE] * 10 + [FIRST]

    score = _score(reach, expected=1)

    assert score == QueryScore(
        first_rank=None,
        reached=0,
        expected=1,
        ndcg=0.0,
        ndcg_truncated=False,
        expected_document_chunks=0,
    )


def test_기대_근거_둘_가운데_하나만_닿으면_재현율의_분자가_1이고_nDCG는_이상적_순위에_견준다() -> (
    None
):
    score = _score([FIRST, NONE], expected=2)

    assert score.reached == 1
    assert score.ndcg == pytest.approx(1 / (1 + _gain(2)))


def test_기대_근거_둘이_1위와_3위에_닿으면_nDCG가_손으로_계산한_값이다() -> None:
    score = _score([FIRST, NONE, SECOND], expected=2)

    assert score.reached == 2
    assert score.ndcg == pytest.approx((1 + _gain(3)) / (1 + _gain(2)))
    assert not score.ndcg_truncated


def test_같은_기대_근거에_다시_닿는_조각은_이득을_더하지_않는다() -> None:
    """겹침 때문에 같은 자리를 담은 조각이 여럿 나와도 이득은 한 번이다."""
    score = _score([FIRST, FIRST, FIRST], expected=1)

    assert score.ndcg == 1.0
    assert score.reached == 1
    # 이득이 겹쳐 더해지면 1을 넘어 1에서 잘린 것으로 센다. 값 1.0만으로는 그 차이가 가려진다.
    assert not score.ndcg_truncated


def test_조각_하나가_기대_근거_둘에_닿으면_nDCG가_1에서_잘리고_잘린_질의로_센다() -> None:
    score = _score([BOTH], expected=2)

    assert score.reached == 2
    assert score.ndcg == 1.0
    assert score.ndcg_truncated is True


def test_이상적인_순위는_기대_근거가_열_개를_넘어도_열에서_끊는다() -> None:
    """기대 근거가 12개이고 상위 10이 모두 새 기대 근거에 닿으면 이상적인 순위와 같아 1이다."""
    reach = [frozenset({rank}) for rank in range(10)]

    score = _score(reach, expected=12)

    assert score.ndcg == pytest.approx(1.0)
    assert score.reached == 10
    assert not score.ndcg_truncated


def test_집계는_질의_수와_적중률과_MRR과_재현율과_nDCG와_잘린_수를_낸다() -> None:
    scores = [
        _score([FIRST], expected=1),  # 1위 적중
        _score([NONE, NONE, FIRST], expected=1),  # 3위 적중
        _score([NONE] * 4 + [FIRST], expected=1),  # 5위 적중
        _score([NONE], expected=1),  # 놓침
        _score([BOTH], expected=2),  # 1위, nDCG가 잘린다
    ]

    metrics = aggregate(scores)

    assert metrics == StageMetrics(
        queries=5,
        hit_at_1=2 / 5,
        hit_at_3=3 / 5,
        hit_at_5=4 / 5,
        hit_at_10=4 / 5,
        mrr=(1 + 1 / 3 + 1 / 5 + 0 + 1) / 5,
        recall=(1 + 1 + 1 + 0 + 1) / 5,
        ndcg_at_10=(1 + _gain(3) + _gain(5) + 0 + 1) / 5,
        ndcg_truncated=1,
        expected_document_ratio_at_10=0.0,
    )


def test_질의가_없으면_집계하지_않는다() -> None:
    assert aggregate([]) is None


# 정답 문서 비율@10의 표에 쓰는 문서. `A`와 `B`는 기대 근거가 가리키고 `OTHER`는 가리키지 않는다.
# `A_ELSEWHERE`는 `A`와 키가 같고 원천이 다른 문서다.
A: DocumentRef = ("default", "a.docx")
B: DocumentRef = ("default", "b.docx")
OTHER: DocumentRef = ("default", "c.docx")
A_ELSEWHERE: DocumentRef = ("wiki", "a.docx")
ONE_DOCUMENT: tuple[Expectation, ...] = (DocumentEvidence(source="default", document="a.docx"),)
TWO_DOCUMENTS: tuple[Expectation, ...] = (
    PassageEvidence(source="default", document="a.docx", passage="글귀"),
    PageEvidence(source="default", document="b.docx", page=1),
)


@pytest.mark.parametrize(
    ("evidence", "top", "ratio"),
    [
        pytest.param(ONE_DOCUMENT, [A] * 3 + [OTHER] * 7, 0.3, id="위쪽이_10개"),
        pytest.param(ONE_DOCUMENT, [OTHER] * 9 + [A] + [A] * 2, 0.1, id="11위부터는_세지_않는다"),
        pytest.param(ONE_DOCUMENT, [A, OTHER, A], 0.2, id="10개보다_적어도_10으로_나눈다"),
        pytest.param(ONE_DOCUMENT, [], 0.0, id="후보가_없다"),
        pytest.param(ONE_DOCUMENT, [OTHER] * 10, 0.0, id="정답_문서의_조각이_하나도_없다"),
        pytest.param(
            TWO_DOCUMENTS, [A, B, B, OTHER, A, OTHER], 0.4, id="기대_근거가_문서_둘을_가리킨다"
        ),
        pytest.param(ONE_DOCUMENT, [A_ELSEWHERE] * 10, 0.0, id="키가_같고_원천이_다르다"),
    ],
)
def test_정답_문서_비율은_위쪽_10개에서_기대_근거의_문서에서_나온_조각_수를_10으로_나눈다(
    evidence: tuple[Expectation, ...], top: list[DocumentRef], ratio: float
) -> None:
    """조각이 글귀나 쪽에 닿았는지(`reach`)는 보지 않는다. 문서가 같으면 센다."""
    score = score_query(
        [NONE] * len(top),
        expected=len(evidence),
        from_expected_document=[is_from_expected_document(evidence, ref) for ref in top],
    )

    metrics = aggregate([score])

    assert metrics is not None
    assert metrics.expected_document_ratio_at_10 == pytest.approx(ratio)


def test_정답_문서_비율은_지표_계산에_든_질의에_걸쳐_평균한다() -> None:
    """3/10인 질의, 10/10인 질의, 하나도 없는 질의의 평균이다."""
    scores = [
        score_query([NONE] * 10, expected=1, from_expected_document=[True] * 3 + [False] * 7),
        score_query([NONE] * 10, expected=1, from_expected_document=[True] * 10),
        score_query([NONE] * 10, expected=1, from_expected_document=[False] * 10),
    ]

    metrics = aggregate(scores)

    assert metrics is not None
    assert metrics.expected_document_ratio_at_10 == pytest.approx((0.3 + 1.0 + 0.0) / 3)


def test_글귀는_조각_글의_부분_문자열이면_닿는다() -> None:
    assert passage_reaches("연차휴가는 입사 일 년 뒤부터", "연차휴가는 입사 일 년 뒤부터 발생한다.")


def test_공백과_줄바꿈과_NFC가_달라도_닿는다() -> None:
    chunk = "연차휴가는\n입사 일 년\t뒤부터 발생한다."
    decomposed = unicodedata.normalize("NFD", "연차휴가는 입사 일 년 뒤부터")

    assert passage_reaches(decomposed, chunk)


def test_글귀가_조각의_경계에서_갈리면_닿지_않는다() -> None:
    assert not passage_reaches("연차휴가는 입사 일 년 뒤부터 발생한다", "연차휴가는 입사 일 년")
    assert not passage_reaches("연차휴가는 입사 일 년 뒤부터 발생한다", "뒤부터 발생한다")


# 문서 `a.pdf`의 블록 순번(0부터)과 그 블록이 놓인 쪽이다. 블록 2는 쪽이 없다. 원천 `wiki`의 같은
# 키는 다른 문서라 쪽 번호가 다르다.
PDF: DocumentRef = ("default", "a.pdf")
PDF_B: DocumentRef = ("default", "b.pdf")
PDF_ELSEWHERE: DocumentRef = ("wiki", "a.pdf")
PAGES: BlockPages = {PDF: {0: 1, 1: 1, 2: None, 3: 2, 4: 3}, PDF_ELSEWHERE: {0: 9}}


def _page(page: int, *, source: str = "default") -> PageEvidence:
    return PageEvidence(source=source, document="a.pdf", page=page)


def test_쪽으로_적은_기대_근거는_덮은_블록의_쪽_번호에_기대한_쪽이_있으면_닿는다() -> None:
    assert reaches(_page(2), PDF, "조각 글", (3, 3), PAGES)


def test_두_쪽에_걸친_조각은_첫_블록이_아닌_쪽의_기대_근거에도_닿는다() -> None:
    """근거 위치에 실린 쪽은 첫 블록의 것(1쪽)뿐이지만, 블록 1~3을 덮으므로 2쪽에도 닿는다."""
    assert reaches(_page(2), PDF, "조각 글", (1, 3), PAGES)


def test_덮은_블록의_쪽에_기대한_쪽이_없으면_닿지_않는다() -> None:
    assert not reaches(_page(3), PDF, "조각 글", (0, 3), PAGES)


def test_쪽이_없는_블록만_덮은_조각은_쪽으로_적은_기대_근거에_닿지_않는다() -> None:
    assert not reaches(_page(1), PDF, "글", (2, 2), PAGES)


def test_쪽으로_적은_기대_근거는_다른_문서의_조각에_닿지_않는다() -> None:
    assert not reaches(_page(2), PDF_B, "글", (3, 3), PAGES)


def test_쪽_번호는_같은_키라도_원천마다_따로_본다() -> None:
    assert reaches(_page(9, source="wiki"), PDF_ELSEWHERE, "글", (0, 0), PAGES)
    assert not reaches(_page(9), PDF, "글", (0, 0), PAGES)
    assert not reaches(_page(1, source="wiki"), PDF_ELSEWHERE, "글", (0, 0), PAGES)


def test_글귀로_적은_기대_근거는_문서가_같고_글귀가_조각_글에_들_때만_닿는다() -> None:
    expectation = PassageEvidence(source="default", document="a.pdf", passage="연차 발생")

    assert reaches(expectation, PDF, "연차 발생 시기", (0, 0), PAGES)
    assert not reaches(expectation, PDF_B, "연차 발생 시기", (0, 0), PAGES)
    assert not reaches(expectation, PDF, "출장비 정산", (0, 0), PAGES)


def test_문서만_적은_기대_근거는_조각의_문서가_그_문서이면_닿는다() -> None:
    expectation = DocumentEvidence(source="default", document="a.pdf")

    assert reaches(expectation, PDF, "아무 글", (2, 2), PAGES)
    assert reaches(expectation, PDF, "", (7, 7), {})
    assert not reaches(expectation, PDF_B, "아무 글", (2, 2), PAGES)


@pytest.mark.parametrize(
    "expectation",
    [
        pytest.param(
            PassageEvidence(source="default", document="a.pdf", passage="연차 발생"), id="글귀"
        ),
        pytest.param(PageEvidence(source="default", document="a.pdf", page=1), id="쪽"),
        pytest.param(DocumentEvidence(source="default", document="a.pdf"), id="문서만"),
    ],
)
def test_키가_같아도_원천이_다른_문서의_조각에는_닿지_않는다(expectation: Expectation) -> None:
    """글귀가 들고 쪽이 맞아도 원천이 다르면 다른 문서다."""
    pages: BlockPages = {PDF: {0: 1}, PDF_ELSEWHERE: {0: 1}}

    assert reaches(expectation, PDF, "연차 발생", (0, 0), pages)
    assert not reaches(expectation, PDF_ELSEWHERE, "연차 발생", (0, 0), pages)
