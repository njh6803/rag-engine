"""형태소 분석(Kiwi)의 품사로 문체(문장형, 키워드형)를 가를 수 있는지 표본 세트에서 센다.

eval-screen 설계 인터뷰(2026-12-22)에서 사용자가 "비워 둔 질의만 서버가 규칙으로 추정해 채운다"를
고른 뒤, 어떤 규칙을 쓸지 정하려고 돌렸다. 글자 모양을 보는 규칙은 `probe_style_rules.py`가 세고,
이 파일은 저장소가 키워드 검색에 이미 쓰는 형태소 분석기로 조사와 어미가 있는지를 본다. 분석은
`src/rag_engine/adapters/kiwi.py`와 같이 `Kiwi().tokenize(글, normalize_coda=True)`로 부른다. 그
파일의 전처리(라틴 글자 뒤의 문장 부호 떼기)는 옮기지 않았다.

세는 규칙은 다섯이다. 품사 꼬리표는 Kiwi의 것이다.
- 종결 어미: `EF`가 하나라도 있으면 문장형으로 본다.
- 어미: `E`로 시작하는 꼬리표(EP, EF, EC, ETN, ETM)가 하나라도 있으면 문장형으로 본다.
- 조사나 어미: `J`나 `E`로 시작하는 꼬리표가 하나라도 있으면 문장형으로 본다.
- 용언이나 어미: 동사·형용사·보조 용언·지정사(VV, VA, VX, VCP, VCN)나 어미가 있으면 문장형으로 본다.
- 물음표나 종결 어미: 글이 `?`로 끝나거나 `EF`가 하나라도 있으면 문장형으로 본다. 분석기가 문장의
  끝맺음을 종결 어미로 보지 않은 질의를 물음표가 받치는지 보려고 더했다.

표본과 정답, 못 보는 것은 `probe_style_rules.py`의 머리 주석과 같다. 표본의 문장형은 모두 "~요?"
꼴이라, 여기서 잘 갈려도 설치처의 운영자가 쓴 질의에서 얼마나 맞는지는 알 수 없다. 끝의 "지어낸
예"는 이 세션이 지어낸 글이고 정답이 없다. 규칙이 그 글을 어느 쪽으로 보는지와 품사만 적는다.

    uv run python -X utf8 .scratch/eval-screen/probes/query-style-rule/probe_style_morphemes.py \
        evals/public-docs .scratch/eval-screen/probes/query-style-rule/probe_style_morphemes_out.txt
"""

import sys
from collections import Counter
from collections.abc import Callable
from importlib.metadata import version
from pathlib import Path

from kiwipiepy import Kiwi
from probe_style_rules import (
    KEYWORD,
    QUESTION,
    Query,
    ends_with_question_mark,
    judge,
    read_styles,
)

PREDICATE_TAGS = frozenset({"VV", "VA", "VX", "VCP", "VCN"})
FINAL_ENDING = "EF"
SHOWN_TAGS = 12

# 정답이 없는 글이다. 이 세션이 "물음표 없는 문장", "묻는 꼴로 끝난 짧은 구", "물음표를 붙인
# 검색어", "조사가 붙은 검색어", "영어가 섞인 글"을 하나씩 지어냈다.
MADE_UP = (
    "연차 이월 한도 알려줘",
    "퇴직금 중간정산 가능한지",
    "재택근무 규정?",
    "출장비 정산 방법",
    "법인카드 한도는",
    "회의실 예약하는 법",
    "VPN 접속 안 됨",
    "신입 사원 교육 일정이 어떻게 되는지 궁금합니다",
    "How do I reset my password",
    "password reset policy",
)


def tags_of(kiwi: Kiwi, text: str) -> list[str]:
    return [token.tag for token in kiwi.tokenize(text, normalize_coda=True)]


def has_final_ending(tags: list[str]) -> bool:
    return FINAL_ENDING in tags


def has_ending(tags: list[str]) -> bool:
    return any(tag.startswith("E") for tag in tags)


def has_particle_or_ending(tags: list[str]) -> bool:
    return any(tag.startswith(("J", "E")) for tag in tags)


def has_predicate_or_ending(tags: list[str]) -> bool:
    return has_ending(tags) or any(tag in PREDICATE_TAGS for tag in tags)


def question_mark_or_final_ending(text: str, tags: list[str]) -> bool:
    return ends_with_question_mark(text) or has_final_ending(tags)


def by_tags(check: Callable[[list[str]], bool]) -> Callable[[str, list[str]], bool]:
    """품사만 보는 규칙을 글과 품사를 받는 꼴로 맞춘다."""
    return lambda _text, tags: check(tags)


RULES: tuple[tuple[str, Callable[[str, list[str]], bool]], ...] = (
    ("종결 어미(EF)가 있으면 문장형", by_tags(has_final_ending)),
    ("어미(E*)가 하나라도 있으면 문장형", by_tags(has_ending)),
    ("조사(J*)나 어미(E*)가 하나라도 있으면 문장형", by_tags(has_particle_or_ending)),
    ("용언(VV, VA, VX, VCP, VCN)이나 어미(E*)가 있으면 문장형", by_tags(has_predicate_or_ending)),
    ("물음표로 끝나거나 종결 어미(EF)가 있으면 문장형", question_mark_or_final_ending),
)


def grammar_counts(label: str, kiwi: Kiwi, queries: list[Query]) -> list[str]:
    """조사나 어미의 꼬리표가 든 질의가 몇 건인지와, 어느 꼬리표가 몇 건의 질의에 나왔는지."""
    per_query = [set(tags_of(kiwi, query.text)) for query in queries]
    counts = Counter(tag for tags in per_query for tag in tags if tag.startswith(("J", "E")))
    with_any = sum(1 for tags in per_query if has_particle_or_ending(sorted(tags)))
    cells = ", ".join(f"{tag} {count}건" for tag, count in counts.most_common(SHOWN_TAGS))
    return [
        f"  {label} {len(queries)}건 가운데 조사나 어미가 든 것 {with_any}건",
        f"    꼬리표마다 그것이 든 질의의 수: {cells if cells else '없음'}",
    ]


def made_up_lines(kiwi: Kiwi) -> list[str]:
    lines = ["지어낸 예(정답 없음). 규칙 다섯의 판정을 차례로 적는다(문=문장형, 키=키워드형)"]
    for text in MADE_UP:
        tags = tags_of(kiwi, text)
        verdicts = " ".join("문" if rule(text, tags) else "키" for _, rule in RULES)
        lines.append(f"  [{verdicts}] {text} :: {' '.join(tags)}")
    return lines


def main() -> None:
    bundle = Path(sys.argv[1])
    by_style = read_styles(bundle)
    questions = by_style[QUESTION]
    keywords = by_style[KEYWORD]
    kiwi = Kiwi()
    lines = [
        f"파이썬 {sys.version.split()[0]}, kiwipiepy {version('kiwipiepy')}, "
        f"kiwipiepy_model {version('kiwipiepy_model')}, 묶음 {bundle.as_posix()}",
        f"문장형(style={QUESTION}) {len(questions)}건, 키워드형(style={KEYWORD}) {len(keywords)}건",
        "",
        "조사(J*)와 어미(E*)가 든 질의",
    ]
    lines.extend(grammar_counts("문장형", kiwi, questions))
    lines.extend(grammar_counts("키워드형", kiwi, keywords))
    lines.extend(["", "규칙마다 맞게 가른 건수"])
    for name, rule in RULES:
        lines.extend(
            judge(
                name,
                lambda text, check=rule: check(text, tags_of(kiwi, text)),
                questions,
                keywords,
            )
        )
    lines.append("")
    lines.extend(made_up_lines(kiwi))
    text = "\n".join(lines) + "\n"
    sys.stdout.write(text)
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
