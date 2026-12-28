"""표를 조각의 글로 적을 때 쓰는 기호와 태그가 키워드 토큰에 드는지 본다.

제품의 키워드 함수(`rag_engine.adapters.kiwi.tokenize_keywords`)에 이 스크립트가 지은 표의 글을 넣고
나온 토큰을 찍는다(hwp-binary 명세, 2026-12-24). 문서의 글은 쓰지 않는다. 넣는 글은 넷이다.

- `markdown`: 명세가 정한 마크다운 표. 줄 앞뒤의 `|`, 구분선 `---`, 칸의 글에 든 `\\|`가 있다
- `html`: 명세가 정한 HTML 표. 태그 여섯(`table`, `caption`, `tr`, `th`, `td`, `br`), 속성 둘
  (`rowspan`, `colspan`), 엔티티 셋(`&amp;`, `&lt;`, `&gt;`)이 있다
- `html_filtered`: 그 글에서 태그를 지우고 엔티티를 글자로 되돌린 것. 명세의 거르기를 흉내 낸다
- `markdown_plain`, `html_plain`: 그 표에 적힌 칸의 글만 줄을 바꿔 이은 것. 견주는 기준이다.
  마크다운 표는 세로로 합쳐진 칸의 글을 행마다 적으므로 기준에도 두 번 들어간다

줄마다 찍는 값:

- `tokens`: 나온 토큰의 수
- `marks`: 그 가운데 기준에서 나오지 않은 토큰과 그 수. 기호나 태그에서 왔거나, 앞뒤의 기호
  때문에 낱말이 다르게 갈린 토큰이다
- `missing`: 기준에서는 나왔는데 이 글에서는 나오지 않은 토큰과 그 수

저장소 루트에서 친다.

    uv run python -X utf8 .scratch/hwp-binary/probes/table-format/table_marks_keywords.py
"""

import html
import io
import re
import sys
from collections import Counter
from importlib.metadata import version
from typing import Final

from rag_engine.adapters.kiwi import tokenize_keywords

_CAPTION: Final = "지역별 발급 현황"
_ROWS: Final = (
    ("구분", "발급 건수", "비고"),
    ("수도권", "1200", "전년 대비 증가"),
    ("수도권", "300", "A|B 유형 합산"),
    ("충청권", "450", "연구개발 R&D <잠정> 집계"),
)
_TAG: Final = re.compile(r"</?(?:table|caption|tr|th|td|br)(?: (?:rowspan|colspan)=\"\d+\")*>")


def _markdown() -> str:
    lines = [_CAPTION]
    for at, row in enumerate(_ROWS):
        lines.append("| " + " | ".join(cell.replace("|", "\\|") for cell in row) + " |")
        if at == 0:
            lines.append("| " + " | ".join("---" for _ in row) + " |")
    return "\n".join(lines)


def _html() -> str:
    lines = ["<table>", f"<caption>{html.escape(_CAPTION, quote=False)}</caption>"]
    head, first, second, third = _ROWS
    lines.append("<tr>" + "".join(f"<th>{html.escape(cell, quote=False)}</th>" for cell in head))
    lines[-1] += "</tr>"
    lines.append(
        f'<tr><td rowspan="2">{first[0]}</td><td>{first[1]}</td>'
        f"<td>{html.escape(first[2], quote=False)}</td></tr>"
    )
    lines.append(f"<tr><td>{second[1]}</td><td>{html.escape(second[2], quote=False)}</td></tr>")
    lines.append(
        f"<tr><td>{third[0]}</td>"
        f'<td colspan="2">{third[1]}<br>{html.escape(third[2], quote=False)}</td></tr>'
    )
    lines.append("</table>")
    return "\n".join(lines)


def _plain(*, repeat_merged: bool) -> str:
    merged = [_ROWS[2][0]] if repeat_merged else []
    cells = [_CAPTION, *_ROWS[0], *_ROWS[1], *merged, _ROWS[2][1], _ROWS[2][2], *_ROWS[3]]
    return "\n".join(cells)


def _line(name: str, text: str, base: Counter[str]) -> str:
    found = Counter(tokenize_keywords(text))
    marks = found - base
    missing = base - found
    return (
        f"{name}\ttokens={sum(found.values())} marks={dict(sorted(marks.items()))} "
        f"missing={dict(sorted(missing.items()))}"
    )


def main() -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    print(f"kiwipiepy {version('kiwipiepy')}", flush=True)
    repeated = Counter(tokenize_keywords(_plain(repeat_merged=True)))
    once = Counter(tokenize_keywords(_plain(repeat_merged=False)))
    print(f"markdown_plain\ttokens={sum(repeated.values())}", flush=True)
    print(_line("markdown", _markdown(), repeated), flush=True)
    markup = _html()
    print(f"html_plain\ttokens={sum(once.values())}", flush=True)
    print(_line("html", markup, once), flush=True)
    print(_line("html_filtered", html.unescape(_TAG.sub(" ", markup)), once), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
