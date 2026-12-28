"""한글이 자동으로 매기는 번호를 번호 정의에서 직접 셈해, 목차에 적힌 제목과 맞는지 본다.

자동 번호는 글자로 저장되지 않는다(`auto_numbers.py`). 파일에는 문단 모양의 표시(개요나 번호,
수준)와 번호 정의(수준마다의 시작 값, 번호 모양, `^1.` 같은 틀)만 있다. 이 프로브는 그것만으로
번호를 셈한다(hwp-binary 명세, 2026-12-24). 셈하는 법은 이렇다.

- 세는 값은 번호 정의마다 수준별로 둔다. 개요 문단은 그 구역의 개요 번호 정의를, 번호 문단은 문단
  모양이 가리키는 번호 정의를 쓴다.
- 문단을 만나면 그 수준의 값을 하나 올리고(처음이면 그 수준의 시작 값) 더 깊은 수준의 값을 지운다.
- 틀의 `^1`~`^10`은 그 수준의 값을 그 수준의 번호 모양으로 적은 것으로, `^n`은 첫 수준부터 이
  수준까지를 점으로 이은 것으로, `^N`은 거기에 점을 하나 더 붙인 것으로 바꾼다.
- 문단은 파일에 놓인 차례로 돈다. 표의 칸이나 글상자 안의 문단도 그 차례에 넣어 센다. 글이 없는
  문단도 센다.

목차 줄은 `../other-parsers/compare.py`와 같은 식으로 고른다(점줄이나 탭 뒤에 쪽 번호가 적힌 본문
문단). 글은 글자와 숫자만 남겨 견준다. 문서의 글은 찍지 않는다. 줄마다 찍는 값:

- `entries`: 목차 줄의 수
- `plain`: 목차의 제목과 글자가 같은 본문 문단이 하나뿐인 줄의 수(번호를 넣지 않은 글)
- `numbered`: 셈한 번호를 문단 앞에 넣었을 때 그런 줄의 수. `none`은 그때 글자가 같은 문단이 하나도
  없는 줄의 수이고 `many`는 둘 이상인 줄의 수다. 제목에 글자도 숫자도 없는 줄은 `plain`과 이 셋에서
  뺀다
- `headings`: 개요나 번호가 붙은 문단의 수. `empty`는 그 가운데 글이 없는 본문 문단, `nested`는
  표의 칸이나 글상자 안에 든 문단
- `tokens`: 그 문단들의 틀에 나온 `^` 표시마다의 수
- `shapes`: 번호를 적을 때 쓴 번호 모양마다의 수
- `starts`: 그 문단들의 수준에 적힌 시작 값마다의 수
- `unknown`: 이 프로브가 적지 못하는 번호 모양을 만난 수(그 자리는 비워 둔다)
- `orphan`: 틀이 가리키는 위 수준을 아직 세지 않은 수(그 자리는 그 수준의 시작 값으로 적는다)
- `literal`: 틀에 `^` 표시 말고 글자나 숫자가 든 문단의 수
- `no_definition`: 가리키는 번호 정의가 파일에 없는 문단의 수(세지 않는다)

저장소 루트에서 친다. 환경 변수 `HWPX_NO_UPDATE_CHECK=1`을 준다. 공개 보고서는 저장소 환경에서
돈다.

    uv run --with "python-hwpx==7.4.0" python -I -X utf8 \\
        .scratch/hwp-binary/probes/python-hwpx/number_count.py <파일> [<파일> ...]

한컴 문서는 `rhwp convert`로 푼 사본을 네트워크를 끊은 짝 이미지 안에서만 연다. 그 이미지의
python-hwpx는 6.11.0이라 7.4.0을 푼 폴더를 첫 인자 `--lib=<폴더>`로 준다(Git Bash에서는
`MSYS_NO_PATHCONV=1`).

    docker run --rm --network none -e HWPX_NO_UPDATE_CHECK=1 \\
        -v <푼 사본 폴더>:/samples:ro -v <7.4.0을 푼 폴더>:/lib740:ro \\
        -v <이 폴더>:/probe:ro --entrypoint sh hwp-binary-pair -c 'cp -r /lib740 /tmp/lib740 && \\
        /app/.venv/bin/python -X utf8 /probe/number_count.py --lib=/tmp/lib740 /samples/<파일> ...'
"""

import io
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from importlib.metadata import version
from pathlib import Path
from typing import Final, Protocol

_CONTENTS: Final = re.compile(
    r"(?P<title>.*?\S)\s*(?:\t|[·‧∙․…]|\.\.)[\s.·‧∙․…]*(?P<page>\d{1,3})\s*", re.DOTALL
)
_TOKEN: Final = re.compile(r"\^(\d{1,2}|[nN])")
_HANGUL: Final = "가나다라마바사아자차카타파하"
_ROMAN: Final = (
    (1000, "M"),
    (900, "CM"),
    (500, "D"),
    (400, "CD"),
    (100, "C"),
    (90, "XC"),
    (50, "L"),
    (40, "XL"),
    (10, "X"),
    (9, "IX"),
    (5, "V"),
    (4, "IV"),
    (1, "I"),
)


class _Level(Protocol):
    start: int
    number_format: str
    text: str


class _Numbering(Protocol):
    def level(self, level: int) -> _Level | None: ...


@dataclass(slots=True)
class _Tally:
    facts: Counter[str] = field(default_factory=Counter[str])
    tokens: Counter[str] = field(default_factory=Counter[str])
    shapes: Counter[str] = field(default_factory=Counter[str])
    starts: Counter[int] = field(default_factory=Counter[int])


def _letters(text: str) -> str:
    return "".join(char for char in text if char.isalnum())


def _roman(number: int) -> str:
    out: list[str] = []
    for value, mark in _ROMAN:
        while number >= value:
            out.append(mark)
            number -= value
    return "".join(out)


def _shape(number: int, shape: str) -> str | None:
    """번호 하나를 그 모양의 글자로 적는다. 적지 못하는 모양이면 `None`이다."""
    if shape == "DIGIT":
        return str(number)
    if number < 1:
        return None
    if shape == "HANGUL_SYLLABLE":
        return _HANGUL[(number - 1) % len(_HANGUL)]
    if shape == "CIRCLED_DIGIT":
        return chr(0x2460 + number - 1) if number <= 20 else None
    if shape == "LATIN_CAPITAL":
        return chr(ord("A") + (number - 1) % 26)
    if shape == "LATIN_SMALL":
        return chr(ord("a") + (number - 1) % 26)
    if shape == "ROMAN_CAPITAL":
        return _roman(number)
    if shape == "ROMAN_SMALL":
        return _roman(number).lower()
    return None


def _number_at(wanted: int, state: dict[int, int], numbering: _Numbering, tally: _Tally) -> str:
    head = numbering.level(wanted)
    shape = "DIGIT" if head is None else head.number_format
    tally.shapes[shape] += 1
    if wanted not in state:
        tally.facts["orphan"] += 1
    written = _shape(state.get(wanted, 1 if head is None else head.start), shape)
    if written is None:
        tally.facts["unknown"] += 1
    return written or ""


def _written(
    template: str, level: int, state: dict[int, int], numbering: _Numbering, tally: _Tally
) -> str:
    def swap(found: re.Match[str]) -> str:
        token = found[1]
        tally.tokens[f"^{token}"] += 1
        if token in "nN":
            steps = range(1, level + 1)
            path = ".".join(_number_at(step, state, numbering, tally) for step in steps)
            return f"{path}." if token == "N" else path
        return _number_at(int(token), state, numbering, tally)

    if _letters(_TOKEN.sub("", template)):
        tally.facts["literal"] += 1
    return _TOKEN.sub(swap, template)


def _check(path: Path) -> str:
    from hwpx import HwpxDocument

    document = HwpxDocument.open(path.read_bytes())
    counts: dict[str, dict[int, int]] = {}
    tally = _Tally()
    entries: list[str] = []
    plain: Counter[str] = Counter()
    numbered: Counter[str] = Counter()
    for section in document.sections:
        setting = section.element.find(".//{*}secPr")
        outline_id = None if setting is None else setting.get("outlineShapeIDRef")
        for paragraph in section.paragraphs:
            text = paragraph.text or ""
            if entry := _CONTENTS.fullmatch(text):
                entries.append(_letters(entry["title"]))
            prefix = ""
            for at, element in enumerate(paragraph.element.iter("{*}p")):
                properties = document.styles.paragraph_property(element.get("paraPrIDRef"))
                heading = None if properties is None else properties.heading
                kind = None if heading is None else str(heading.type)
                if heading is None or kind not in ("OUTLINE", "NUMBER"):
                    continue
                numbering_id = outline_id if kind == "OUTLINE" else heading.id_ref
                numbering = document.styles.numbering(numbering_id)
                if numbering is None:
                    tally.facts["no_definition"] += 1
                    continue
                level = (heading.level or 0) + 1
                own = numbering.level(level)
                state = counts.setdefault(str(numbering_id), {})
                first = 1 if own is None else own.start
                state[level] = state[level] + 1 if level in state else first
                for deeper in [key for key in state if key > level]:
                    del state[deeper]
                tally.facts["headings"] += 1
                tally.starts[first] += 1
                if at:
                    tally.facts["nested"] += 1
                elif not text.strip():
                    tally.facts["empty"] += 1
                template = "" if own is None else own.text
                written = _written(template, level, state, numbering, tally)
                if not at:
                    prefix = written
            plain[_letters(text)] += 1
            numbered[_letters(prefix + text)] += 1
    document.close()
    facts = tally.facts
    return (
        f"{path.name}\tentries={len(entries)} "
        f"plain={sum(plain[title] == 1 for title in entries if title)} "
        f"numbered={sum(numbered[title] == 1 for title in entries if title)} "
        f"none={sum(numbered[title] == 0 for title in entries if title)} "
        f"many={sum(numbered[title] > 1 for title in entries if title)} "
        f"headings={facts['headings']} empty={facts['empty']} nested={facts['nested']} "
        f"tokens={dict(sorted(tally.tokens.items()))} shapes={dict(tally.shapes.most_common())} "
        f"starts={dict(sorted(tally.starts.items()))} unknown={facts['unknown']} "
        f"orphan={facts['orphan']} literal={facts['literal']} "
        f"no_definition={facts['no_definition']}"
    )


def main(arguments: list[str]) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    if arguments and arguments[0].startswith("--lib="):
        sys.path.insert(0, arguments[0].removeprefix("--lib="))
        arguments = arguments[1:]
    print(f"python-hwpx {version('python-hwpx')}", flush=True)
    for name in arguments:
        print(_check(Path(name)), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
