"""평가 세트의 문체(문장형, 키워드형)를 질의 글만 보고 규칙으로 가를 수 있는지 표본 세트에서 센다.

eval-screen 설계 인터뷰(2026-12-22)에서 문체 칸을 사람이 고르게 할지 서버가 질의 글을 읽고 채우게
할지 정하려고 돌렸다. 표본은 평가 묶음의 `eval-set.json`이 문체를 적어 둔 질의 목록들이다
(`evals/public-docs`에서는 `question` 목록 하나와 `keyword` 목록 하나). 정답은 그 `style` 값이다.

세는 규칙은 셋이다.
- 물음표: 글이 `?`로 끝나면 문장형으로 본다.
- 어절 수: 띄어쓰기로 가른 어절이 N개 이상이면 문장형으로 본다(N은 4부터 8까지).
- 끝 글자: 끝의 `?`와 `.`을 뗀 뒤 마지막 글자가 종결 어미에 흔한 글자면 문장형으로 본다. 물음표를
  치지 않고 쓴 문장형 질의를 흉내 낸 것이다. 글자 묶음은 좁은 것(요, 까, 죠)과 넓은 것(좁은 것에
  나, 가, 지, 니, 다, 야, 냐, 줘를 더한 것) 둘을 따로 센다.

못 보는 것. 이 표본은 묶음을 만든 쪽이 같은 기대 근거에 맞춰 두 문체로 일부러 나눠 쓴 글이다.
그래서 여기서 잘 갈린다고 설치처의 운영자가 쓴 질의(물음표 없는 문장, 조사가 붙은 짧은 구, 명령형,
영어가 섞인 글)에서도 잘 갈린다고 볼 수 없다. 그런 질의는 이 표본에 없어 세지 못한다.

    uv run python -X utf8 .scratch/eval-screen/probes/query-style-rule/probe_style_rules.py \
        evals/public-docs .scratch/eval-screen/probes/query-style-rule/probe_style_rules_out.txt

둘째 인자를 주면 같은 글을 그 파일에 UTF-8, LF로 쓴다. 출력은 건수와, 틀리게 갈린 질의의 기대 근거
이름표와 마지막 어절이다. 표본은 공개 문서로 만든 저장소의 평가 세트라 그 글이 저장소에 이미 있다.
"""

import json
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

NARROW_ENDINGS = frozenset("요까죠")
BROAD_ENDINGS = NARROW_ENDINGS | frozenset("나가지니다야냐줘")
WORD_THRESHOLDS = range(4, 9)
SHOWN_MISSES = 12
SHOWN_ENDINGS = 10
QUESTION = "question"
KEYWORD = "keyword"


@dataclass(frozen=True)
class Query:
    evidence_id: str
    text: str


def read_styles(bundle: Path) -> dict[str, list[Query]]:
    """`eval-set.json`의 질의 목록을 읽어 문체마다 질의를 모은다."""
    manifest = json.loads((bundle / "eval-set.json").read_text(encoding="utf-8"))
    by_style: dict[str, list[Query]] = {QUESTION: [], KEYWORD: []}
    for ref in manifest["query_lists"]:
        style = ref["style"]
        file_name = ref["file"]
        if not isinstance(style, str) or not isinstance(file_name, str):
            raise SystemExit("eval-set.json: query_lists의 style과 file이 글이 아니다")
        if style not in by_style:
            raise SystemExit(f"eval-set.json: 모르는 문체 {style}")
        by_style[style].extend(read_queries(bundle / file_name))
    return by_style


def read_queries(path: Path) -> list[Query]:
    queries: list[Query] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        row = json.loads(line)
        evidence_id = row["evidence_id"]
        text = row["query"]
        if not isinstance(evidence_id, str) or not isinstance(text, str):
            raise SystemExit(f"{path.name} {number}행: evidence_id와 query가 글이 아니다")
        queries.append(Query(evidence_id=evidence_id, text=text))
    return queries


def ends_with_question_mark(text: str) -> bool:
    return text.rstrip().endswith("?")


def word_count(text: str) -> int:
    return len(text.split())


def last_character(text: str) -> str:
    """끝의 물음표와 마침표를 뗀 뒤의 마지막 글자. 빈 글이면 빈 글."""
    stripped = text.rstrip().rstrip("?.").rstrip()
    return stripped[-1] if stripped else ""


def last_word(text: str) -> str:
    words = text.split()
    return words[-1] if words else ""


def judge(
    name: str,
    looks_like_question: Callable[[str], bool],
    questions: list[Query],
    keywords: list[Query],
) -> list[str]:
    """규칙 하나가 두 문체를 얼마나 맞게 가르는지와 틀리게 가른 질의를 적는다."""
    missed_questions = [query for query in questions if not looks_like_question(query.text)]
    missed_keywords = [query for query in keywords if looks_like_question(query.text)]
    right = len(questions) - len(missed_questions) + len(keywords) - len(missed_keywords)
    total = len(questions) + len(keywords)
    lines = [
        f"[{name}] 맞게 가른 것 {right}/{total}건. "
        f"문장형 {len(questions)}건 가운데 키워드형으로 잘못 본 것 {len(missed_questions)}건, "
        f"키워드형 {len(keywords)}건 가운데 문장형으로 잘못 본 것 {len(missed_keywords)}건"
    ]
    lines.extend(shown("  문장형인데 키워드형으로 봄", missed_questions))
    lines.extend(shown("  키워드형인데 문장형으로 봄", missed_keywords))
    return lines


def shown(label: str, misses: list[Query]) -> list[str]:
    if not misses:
        return []
    head = ", ".join(
        f"{query.evidence_id}({last_word(query.text)})" for query in misses[:SHOWN_MISSES]
    )
    rest = len(misses) - SHOWN_MISSES
    tail = f" 외 {rest}건" if rest > 0 else ""
    return [f"{label}: {head}{tail}"]


def distribution(label: str, counts: Counter[int]) -> str:
    cells = ", ".join(f"{words}어절 {count}건" for words, count in sorted(counts.items()))
    return f"{label}: {cells}"


def endings(label: str, queries: list[Query]) -> str:
    counts = Counter(last_character(query.text) for query in queries)
    cells = ", ".join(f"{char} {count}건" for char, count in counts.most_common(SHOWN_ENDINGS))
    return f"{label}(끝 글자 {len(counts)}가지 가운데 많은 {SHOWN_ENDINGS}가지): {cells}"


def main() -> None:
    bundle = Path(sys.argv[1])
    by_style = read_styles(bundle)
    questions = by_style[QUESTION]
    keywords = by_style[KEYWORD]
    lines = [
        f"파이썬 {sys.version.split()[0]}, 묶음 {bundle.as_posix()}",
        f"문장형(style={QUESTION}) {len(questions)}건, 키워드형(style={KEYWORD}) {len(keywords)}건",
        "",
        "어절 수의 분포",
        distribution("  문장형", Counter(word_count(query.text) for query in questions)),
        distribution("  키워드형", Counter(word_count(query.text) for query in keywords)),
        "",
        "물음표와 마침표를 뗀 뒤의 마지막 글자",
        endings("  문장형", questions),
        endings("  키워드형", keywords),
        "",
        "규칙마다 맞게 가른 건수",
    ]
    lines.extend(judge("물음표로 끝나면 문장형", ends_with_question_mark, questions, keywords))
    for threshold in WORD_THRESHOLDS:
        lines.extend(
            judge(
                f"어절이 {threshold}개 이상이면 문장형",
                lambda text, least=threshold: word_count(text) >= least,
                questions,
                keywords,
            )
        )
    lines.extend(
        judge(
            "끝 글자가 요·까·죠면 문장형(물음표는 보지 않음)",
            lambda text: last_character(text) in NARROW_ENDINGS,
            questions,
            keywords,
        )
    )
    lines.extend(
        judge(
            "끝 글자가 요·까·죠·나·가·지·니·다·야·냐·줘면 문장형(물음표는 보지 않음)",
            lambda text: last_character(text) in BROAD_ENDINGS,
            questions,
            keywords,
        )
    )
    text = "\n".join(lines) + "\n"
    sys.stdout.write(text)
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
