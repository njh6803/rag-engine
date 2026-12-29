"""평가 세트의 질의를 다듬는 규칙과 질의의 지문(eval-screen 명세 "데이터 모델과 마이그레이션",
"평가 세트").

지문은 병합한 뒤에 고치면 앞의 평가와 견줄 수 없게 된다. 그래서 같고 다름을 보는 시험에 더해 고정한
값 하나를 둔다.
"""

import unicodedata
from collections.abc import Sequence
from dataclasses import replace
from typing import Literal

import pytest

from rag_engine.domain.evaluation_queries import (
    EvidenceKind,
    ExpectedEvidence,
    InvalidQueryValue,
    QueryContent,
    QueryStyle,
    normalize_query_content,
    query_fingerprint,
    tidy_filter_tag,
)

_PASSAGE = ExpectedEvidence("docs", "a.md", EvidenceKind.PASSAGE, passage="연차는 15일이다")
_PAGE = ExpectedEvidence("docs", "b.pdf", EvidenceKind.PAGE, page=3)
_DOCUMENT = ExpectedEvidence("docs", "c.md", EvidenceKind.DOCUMENT)


def _content(
    query: str = "연차는 며칠인가요?",
    tags: Sequence[str] = (),
    evidence: Sequence[ExpectedEvidence] = (_PASSAGE,),
) -> QueryContent:
    return normalize_query_content(query, None, tags, evidence)


def _refused_at(
    query: str = "질의",
    tags: Sequence[str] = (),
    evidence: Sequence[ExpectedEvidence] = (_PASSAGE,),
) -> tuple[str | int, ...]:
    with pytest.raises(InvalidQueryValue) as refused:
        _content(query, tags, evidence)
    return refused.value.loc


@pytest.mark.parametrize("length", [1, 1000])
def test_질의는_1자에서_1000자까지다(length: int) -> None:
    assert len(_content(query="가" * length).query) == length


@pytest.mark.parametrize("query", ["", "  \n\t ", "가" * 1001], ids=["빈 글", "공백", "1001자"])
def test_길이를_벗어난_질의는_거절한다(query: str) -> None:
    assert _refused_at(query=query) == ("query",)


def test_질의의_양_끝_공백을_떼고_길이를_센다() -> None:
    content = _content(query="  " + "가" * 1000 + "\n")

    assert content.query == "가" * 1000


@pytest.mark.parametrize("length", [1, 2000])
def test_글귀는_1자에서_2000자까지다(length: int) -> None:
    evidence = ExpectedEvidence("docs", "a.md", EvidenceKind.PASSAGE, passage=" " + "나" * length)

    assert _content(evidence=[evidence]).evidence[0].passage == "나" * length


@pytest.mark.parametrize("passage", ["", "  ", "나" * 2001], ids=["빈 글", "공백", "2001자"])
def test_길이를_벗어난_글귀는_거절한다(passage: str) -> None:
    evidence = ExpectedEvidence("docs", "a.md", EvidenceKind.PASSAGE, passage=passage)

    assert _refused_at(evidence=[evidence]) == ("evidence", 0, "passage")


def test_글귀는_줄을_나눠_적을_수_있다() -> None:
    evidence = ExpectedEvidence("docs", "a.md", EvidenceKind.PASSAGE, passage="첫 줄\n둘째 줄")

    assert _content(evidence=[evidence]).evidence[0].passage == "첫 줄\n둘째 줄"


@pytest.mark.parametrize("tag", ["계", "가" * 50, "  표  "], ids=["1자", "50자", "양 끝 공백"])
def test_꼬리표는_1자에서_50자까지다(tag: str) -> None:
    assert _content(tags=[tag]).tags == (tag.strip(),)


@pytest.mark.parametrize(
    "tag",
    ["", "  ", "가" * 51, "인사,복무", "인사\n복무", "인사\r\n복무", "인사\u2028복무"],
    ids=["빈 글", "공백", "51자", "쉼표", "줄 바꿈", "CRLF", "유니코드 줄 바꿈"],
)
def test_꼬리표의_규칙에_어긋나면_거절한다(tag: str) -> None:
    assert _refused_at(tags=["표", tag]) == ("tags", 1)


def test_꼬리표는_20개까지다() -> None:
    twenty = [f"꼬리{number}" for number in range(20)]

    assert _content(tags=twenty).tags == tuple(twenty)
    assert _refused_at(tags=[*twenty, "하나 더"]) == ("tags",)


def test_같은_꼬리표는_처음_자리로_합치고_합친_뒤의_수를_센다() -> None:
    twenty = [f"꼬리{number}" for number in range(20)]

    content = _content(tags=[*twenty, " 꼬리0 ", "꼬리1"])

    assert content.tags == tuple(twenty)


@pytest.mark.parametrize("count", [1, 20])
def test_기대_근거는_1개에서_20개까지다(count: int) -> None:
    evidence = [ExpectedEvidence("docs", f"{n}.md", EvidenceKind.DOCUMENT) for n in range(count)]

    assert len(_content(evidence=evidence).evidence) == count


@pytest.mark.parametrize("count", [0, 21])
def test_기대_근거의_수가_벗어나면_거절한다(count: int) -> None:
    evidence = [ExpectedEvidence("docs", f"{n}.md", EvidenceKind.DOCUMENT) for n in range(count)]

    assert _refused_at(evidence=evidence) == ("evidence",)


def test_같은_기대_근거는_하나로_합치고_합친_뒤의_수를_센다() -> None:
    evidence = [ExpectedEvidence("docs", f"{n}.md", EvidenceKind.DOCUMENT) for n in range(20)]

    content = _content(evidence=[*evidence, *evidence, evidence[0]])

    assert content.evidence == tuple(evidence)


def test_앞뒤_공백과_정규화만_다른_기대_근거는_같은_것이다() -> None:
    nfd = unicodedata.normalize("NFD", "한글")
    composed = ExpectedEvidence("docs", "a.md", EvidenceKind.PASSAGE, passage="한글")
    decomposed = ExpectedEvidence(" docs ", "a.md", EvidenceKind.PASSAGE, passage=f" {nfd} ")

    content = _content(evidence=[composed, decomposed])

    assert content.evidence == (composed,)


def test_방식이나_쪽이_다르면_다른_기대_근거다() -> None:
    evidence = [
        _DOCUMENT,
        ExpectedEvidence("docs", "c.md", EvidenceKind.PAGE, page=1),
        ExpectedEvidence("docs", "c.md", EvidenceKind.PAGE, page=2),
        ExpectedEvidence("other", "c.md", EvidenceKind.DOCUMENT),
    ]

    assert _content(evidence=evidence).evidence == tuple(evidence)


@pytest.mark.parametrize("page", [1, 2_147_483_647])
def test_쪽은_1_이상의_정수다(page: int) -> None:
    evidence = ExpectedEvidence("docs", "a.pdf", EvidenceKind.PAGE, page=page)

    assert _content(evidence=[evidence]).evidence[0].page == page


@pytest.mark.parametrize("page", [0, -1, 2_147_483_648])
def test_1보다_작거나_칸에_담지_못하는_쪽은_거절한다(page: int) -> None:
    evidence = ExpectedEvidence("docs", "a.pdf", EvidenceKind.PAGE, page=page)

    assert _refused_at(evidence=[evidence]) == ("evidence", 0, "page")


@pytest.mark.parametrize(
    ("source", "key", "field"),
    [("", "a.md", "source"), ("  ", "a.md", "source"), ("docs", "", "key")],
    ids=["빈 원천", "공백 원천", "빈 키"],
)
def test_원천_이름과_키는_비울_수_없다(source: str, key: str, field: str) -> None:
    evidence = ExpectedEvidence(source, key, EvidenceKind.DOCUMENT)

    assert _refused_at(evidence=[evidence]) == ("evidence", 0, field)


@pytest.mark.parametrize("broken", ["널\x00", chr(0xD800)], ids=["널 문자", "짝 없는 서로게이트"])
def test_저장할_수_없는_글자는_어느_칸에서도_거절한다(broken: str) -> None:
    passage = ExpectedEvidence("docs", "a.md", EvidenceKind.PASSAGE, passage=broken)
    source = ExpectedEvidence(broken, "a.md", EvidenceKind.DOCUMENT)
    key = ExpectedEvidence("docs", broken, EvidenceKind.DOCUMENT)

    assert _refused_at(query=broken) == ("query",)
    assert _refused_at(tags=[broken]) == ("tags", 0)
    assert _refused_at(evidence=[passage]) == ("evidence", 0, "passage")
    assert _refused_at(evidence=[source]) == ("evidence", 0, "source")
    assert _refused_at(evidence=[key]) == ("evidence", 0, "key")


def test_거절하는_글은_받은_값을_되울리지_않는다() -> None:
    with pytest.raises(InvalidQueryValue) as refused:
        _content(tags=["비밀꼬리,표"])

    assert "비밀" not in str(refused.value)


# 지문


def _fingerprint(query: str, *evidence: ExpectedEvidence) -> str:
    return query_fingerprint(query, evidence)


def test_지문은_이_값이다() -> None:
    # 이 값이 바뀌면 앞에 저장한 질의, 실행의 사본과 견줄 수 없다. 규칙을 바꾸는 일은 결정이다.
    assert _fingerprint("연차는 며칠인가요?", _PASSAGE, _PAGE, _DOCUMENT) == (
        "17629422b30f85e2c05710dd988d7a2c8f75407e6fee8eeee433ff33e1277123"
    )


def test_기대_근거를_적은_차례와_무관하다() -> None:
    assert _fingerprint("질의", _PASSAGE, _PAGE, _DOCUMENT) == _fingerprint(
        "질의", _DOCUMENT, _PASSAGE, _PAGE
    )


def test_정규화만_다른_질의와_글귀는_같다() -> None:
    nfd = unicodedata.normalize("NFD", "한글")
    composed = ExpectedEvidence("docs", "a.md", EvidenceKind.PASSAGE, passage="한글")
    decomposed = ExpectedEvidence("docs", "a.md", EvidenceKind.PASSAGE, passage=nfd)

    assert nfd != "한글"
    assert _fingerprint("한글", composed) == _fingerprint(nfd, decomposed)


@pytest.mark.parametrize(
    "changed",
    [
        ("다른 질의", _PASSAGE, _PAGE),
        ("질의", _PASSAGE),
        ("질의", _PASSAGE, _PAGE, _DOCUMENT),
        ("질의", replace(_PASSAGE, source="other"), _PAGE),
        ("질의", replace(_PASSAGE, key="x.md"), _PAGE),
        ("질의", replace(_PASSAGE, passage="연차는 16일이다"), _PAGE),
        ("질의", ExpectedEvidence("docs", "a.md", EvidenceKind.DOCUMENT), _PAGE),
        ("질의", _PASSAGE, replace(_PAGE, page=4)),
    ],
    ids=["글", "근거 빼기", "근거 더하기", "원천", "키", "글귀", "방식", "쪽"],
)
def test_글이나_기대_근거가_다르면_달라진다(
    changed: tuple[str, *tuple[ExpectedEvidence, ...]],
) -> None:
    query, *evidence = changed

    assert _fingerprint(query, *evidence) != _fingerprint("질의", _PASSAGE, _PAGE)


def test_문체와_꼬리표는_지문에_들지_않는다() -> None:
    plain = normalize_query_content("질의", None, [], [_PASSAGE])
    tagged = normalize_query_content("질의", QueryStyle.KEYWORD, ["표"], [_PASSAGE])

    assert query_fingerprint(plain.query, plain.evidence) == query_fingerprint(
        tagged.query, tagged.evidence
    )


# 긴 글

# 앞 글자에 얹는 부호 하나. 다른 부호와 순서가 어긋나게 길게 섞이면 NFC가 느려진다. 여기서는
# 시간이 아니라 길이를 보므로 한 가지로 채운다.
_MARK = chr(0x301)


def _normalized(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """NFC에 넘어간 글을 모은다. 걸린 시간은 파이썬의 판에 따라 달라 넘어간 글의 길이를 본다."""
    seen: list[str] = []
    real = unicodedata.normalize

    def spy(form: Literal["NFC", "NFD", "NFKC", "NFKD"], text: str) -> str:
        seen.append(text)
        return real(form, text)

    monkeypatch.setattr(unicodedata, "normalize", spy)
    return seen


@pytest.mark.parametrize(
    ("limit", "loc"),
    [(1000, ("query",)), (50, ("tags", 0)), (2000, ("evidence", 0, "passage"))],
    ids=["질의", "꼬리표", "글귀"],
)
def test_상한의_네_배를_넘는_글은_정리하지_않고_거절한다(
    monkeypatch: pytest.MonkeyPatch, limit: int, loc: tuple[str | int, ...]
) -> None:
    long = _MARK * (limit * 4 + 1)
    query = long if loc[0] == "query" else "질의"
    tags = [long] if loc[0] == "tags" else []
    passage = long if loc[0] == "evidence" else "글귀"
    evidence = ExpectedEvidence("docs", "a.md", EvidenceKind.PASSAGE, passage=passage)
    seen = _normalized(monkeypatch)

    assert _refused_at(query=query, tags=tags, evidence=[evidence]) == loc
    assert max((len(text) for text in seen), default=0) <= limit * 4


def test_긴_꼬리표로_거를_때도_정리하지_않는다(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _normalized(monkeypatch)

    tidy_filter_tag(_MARK * 201)

    assert seen == []


def test_유니코드의_글자_하나는_풀어도_많아야_네_글자다() -> None:
    # NFC는 글자 수를 4분의 1 밑으로 줄이지 못한다는 근거다. 넘는 글자가 생기면 정리하기 전의 상한이
    # 받던 글을 거절할 수 있다.
    longest = max(len(unicodedata.normalize("NFD", chr(code))) for code in range(0x110000))

    assert longest == 4


@pytest.mark.parametrize("char", ["각", chr(0x1F82)], ids=["풀어 적은 한글", "풀면 네 글자"])
def test_풀어_적어_길어진_글은_정리해서_상한_안이면_받는다(char: str) -> None:
    content = _content(query=unicodedata.normalize("NFD", char) * 1000)

    assert content.query == char * 1000


def test_앞뒤의_긴_공백은_길이에_들지_않는다() -> None:
    padding = " " * 100_000

    assert _content(query=f"{padding}질의{padding}").query == "질의"
