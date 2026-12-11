"""PostToolUse 훅(Write|Edit, Bash|PowerShell). 날것 줄 구분 문자와 보이지 않는 문자, CRLF 줄 끝이
있으면 그 자리를 컨텍스트에 넣는다.

편집 도구에 넘긴 U+2028·U+2029 의 역슬래시-u 이스케이프가 날것 문자로 저장된다(대기열 22·160). 그
문자는 보이지 않아 쓴 세션도 리뷰어도 모르고, 커밋 전 `tools/check_line_separators.py` 가 pre-commit
끝에 커밋을 막고서야 드러났다. 일지 2026-10-07-19 에서는 테스트 소스에서 한 번, 그 사건을 적던
일지에서 한 번 더 났다. 막는 것은 그 검사가 이미 한다. 이 훅은 알리는 때를 편집 직후로 당기는 계기
훅이다(대기열 160, 막는 훅의 기준은 .claude/rules/tools.md).

Write·Edit 뒤. 판정은 그 검사와 같다(아래 못 보는 것). 처음 8000 바이트에 NUL 이 없고 UTF-8 로
읽히는 파일에서, BOM 을 벗기고 줄은 개행으로만, 열은 코드 포인트로 세어 U+2028·U+2029·U+0085 와 뒤에
LF 가 없는 CR 을 찾고, `.py` 에서는 ASCII 밖의 유니코드 일반 범주 Zs·Cf 문자(줄바꿈 없는 공백, 전각
공백, 폭 없는 공백, 방향 제어 문자, 머리 뒤의 U+FEFF 등)도 찾는다(대기열 52). 훅은 단독 실행이라 그
검사를 import 하지 않고 같은 판정을 옮겨 적었다. 두 쪽이 잡는 문자와 그 자리가 갈리면 테스트가 모든
코드 포인트로 잡는다. 디코드 길(BOM, NUL, UTF-8 실패)과 문자 이름은 견주지 않고 각자의 테스트가
본다. 줄 구분 문자는 파일의 확장자와 자리를 가리지 않는다 — 검사는 추적 파일만 보지만, 날것 줄 구분
문자는 어느 파일에서든 거의 늘 사고다.

CRLF 줄 끝(대기열 crlf-found-only-by-full-pytest). `.gitattributes` 가 `* text=auto eol=lf` 라서
작업 사본의 텍스트 파일이 CRLF 인 것은 늘 사고다. 검사(`crlf_in`)가 커밋 전에 막지만, 스크립트의
`write_text` 나 stdout 리다이렉트가 만든 CRLF 는 커밋 전에 손으로 돈 59분짜리 전체 pytest 와
24분짜리 `run_checks` 의 끝에서야 알려졌다(열다섯 번). 같은 검사를 손으로 치면 몇 초다. 그래서 두
때에 알린다.
- Write·Edit 뒤: 쓴 파일의 첫 CRLF 자리와 CRLF 줄 수를 파일마다 한 줄로 알린다. 파일은 이미 읽었다.
- Bash·PowerShell 뒤: 파일 이름은 명령 글에 없다(스크립트가 쓴다). 그래서 `git status --porcelain -z
  -uall` 의 새 파일·바뀐 파일을 후보로 읽는다. 후보 방법의 시간은 이 저장소(추적 파일 3238개)에서
  2026-12-11 에 한 번씩 손으로 봤다(커밋하지 않은 PowerShell `Measure-Command` 와 스크래치
  스크립트). 훅이 부르는 `git -c core.fsmonitor=false status --porcelain -z -uall` 은 세 번에
  131~156ms, 옵션 없는 `git status --porcelain` 은 한 번 63ms(세 번 다시 쟀더니 66~107ms), 추적
  파일 전부를 훑는 `git ls-files --eol -c -o --exclude-standard` 1804ms, 추적 파일 전부를 파이썬
  `os.stat` 으로 보는 데 222ms 였고, 뒤의 둘은 호출마다 돌기에 버렸다. 후보에서 텍스트 파일만 열어
  CRLF 를 본다. 같은 파일은 세션·에이전트마다 경로·수정 시각· 크기가 같으면 한 번만
  알린다(Write·Edit 쪽은 쓴 직후라 표지가 없다). 한 번에 이름을 대는 것은 `SHOWN` 개이고, 표지는
  이름을 댄 파일만 잡아 나머지는 다음 호출에서 이어 알린다. 세션을 모르거나 표지를 쓰지 못하면
  호출마다 알린다. 알리지 못하는 것보다 되풀이가 낫다(`tools/launch_hook.py` 와 같다). 막지 않는다.
  앞의 티켓이 만든 검사가 커밋을 막는다.

못 보는 것:
- Write·Edit 뒤의 판정은 그 파일만 본다. 같은 명령이 다른 파일을 만든 것은 Bash 뒤가 본다.
- Bash 뒤는 `git status` 가 아는 파일만 본다. `.gitignore` 가 가린 파일, git 저장소 밖에서 돈 명령,
  명령이 만들었다 지운 파일은 못 본다. 후보는 `CANDIDATE_LIMIT`(500)개, 파일은
  `READ_LIMIT`(2MiB)까지만 읽는다. 넘는 몫은 커밋 전 검사가 본다. `-uall` 의 untracked 가 아주 많은
  저장소에서는 git 이 `GIT_TIMEOUT`(5초)을 넘기면 아무것도 알리지 않는다.
- 커밋한 뒤에 작업 사본이 깨끗한 파일. `text=auto eol=lf` 저장소에서 CRLF 파일을 커밋하면 git 은
  색인에 LF 로 담고 `git status` 는 그 파일을 내지 않아, 작업 사본은 CRLF 로 남아도 Bash 뒤는
  침묵한다(커밋 전 검사의 몫이다. 이 PC 의 git 2.32.0 에서 손으로 봤고 테스트는 git 버전에 기대서
  고정하지 않는다). 중첩 git 저장소 안의 파일도 `-uall` 이 펼치지 않아 못 본다(테스트가 고정한다).
- 심볼릭 링크는 따라 읽지 않는다. 파일 이름의 마지막 칸이 링크이면 `lstat` 이 걸러내고, 앞쪽 폴더
  칸이 저장소 밖을 가리키는 링크이면 경로를 풀어 본 부모가 저장소 안이 아니라서 건너뛴다(저장소 밖의
  파일을 읽지 않으려는 것이다. 둘 다 테스트가 고정한다). 저장소 안을 가리키는 폴더 링크는 따라간다.
- 위 시간은 부하에 따라 달라진다. 같은 날 다른 세션이 여럿 돌 때 래퍼를 거친 값이 두 배에서 세
  배쯤 달랐다.
  그래서 값 자체가 아니라 차례(`git status` ≪ `os.stat` 전부 ≪ `git ls-files --eol`)만 근거로 쓴다.
- Bash 뒤는 표지를 보기 전에 후보를 모두 읽는다(위 상한까지). 이 비용은 재지 않았다. 표지 파일은
  임시 폴더 아래 `STATE_DIR` 에 남고 이 훅이 지우지 않는다. 빈 파일이라 쌓여도 작다. 운영체제가
  임시 폴더를 비우는지는 설정에 달려 있다(Windows 는 저장 공간 센스를 켜야 한다).
- 표지를 잡은 뒤 알림을 내기 전에 훅이 죽거나 시간 제한에 잘리면 그 알림은 사라지고 파일이 바뀔
  때까지 다시 알리지 않는다.
- `HEAD` 가 없는 `.git` 폴더(빈 폴더 등)는 저장소로 세지 않고 위쪽 저장소를 찾는다. git 이 그
  폴더를 건너뛰기 때문이고, 테스트가 고정한다. 파일은 앞 `READ_LIMIT` 바이트까지만 읽고(`lstat` 뒤에
  파일이 늘어도 상한을 넘지 않는다), 상속된 `REPO_LOCATION_VARS`(`GIT_DIR` 등)는 git 에 넘기지
  않는다.
- 저장소 설정(local·worktree 범위)에 `filter.<이름>.clean` 이나 `.process` 가 있으면 Bash 뒤는 그
  저장소에서 침묵한다. `git status` 가 `.gitattributes` 가 고른 그 명령을 돌릴 수 있는데 이 훅은
  승인 없이 돌기 때문이다(자동 보안 리뷰가 냈다. 이 PC 의 `git config --show-scope --list -z`
  는 26~44ms 였다, 세 번 손으로 봤다). 시스템·전역 범위의 필터(git-lfs 등)는 보지 않는다.
  `core.fsmonitor` 는 `-c core.fsmonitor=false` 로 끄고, 하위 모듈은 자기 설정으로 `git status`
  를 따로 돌리므로 `--ignore-submodules=all` 로 보지 않는다(그 안의 바뀐 파일은 못 본다).
  설정을 읽지 못해도 침묵한다. 알림에 적는 파일 이름은 `safe_name` 이 백틱과 제어 문자를 `?` 로
  바꾸고 `MAX_NAME` 자로 줄인다(이름은 작업 폴더에서 온 글이다).
- Bash 뒤는 CRLF 만 본다. 날것 줄 구분 문자와 보이지 않는 문자는 Write·Edit 뒤만 본다.
- LF 였던 추적 파일이 CRLF 로만 바뀌면 `git status` 가 바뀐 파일로 내는지는 git 이 정한다. 이 PC 의
  git 2.32.0(Windows)에서 `.gitattributes` 가 `* text=auto eol=lf` 인 임시 저장소로 손으로 봤고(셋째
  `git status` 까지 바뀐 파일로 남았다), 다른 버전은 재지 않았다. 그 경우 Bash 뒤는 그 파일을 놓치고
  커밋 전 검사가 잡는다. 이 판정은 테스트가 고정하지 않고(버전에 기대기 때문이다) 내용이 함께 바뀐
  파일만 테스트가 본다.
- 이 훅이 돌기 전에 다른 세션이 만든 CRLF 도 새 세션의 첫 Bash 뒤에 한 번 알린다.
- 처음 8000 바이트 뒤에만 NUL 이 든 파일은 텍스트로 보고 CRLF 를 알린다. git 은 그런 파일을 이진으로
  보지만(검사 독스트링과 같다) 훅은 알리고, 안내의 "CR 만 지운다"가 그 파일을 망칠 수 있다.
- Write·Edit 에서 CRLF 는 `.py` 밖의 파일에서도 알린다. CRLF 가 정당한 텍스트 파일(이 저장소의
  `.gitattributes` 는 LF 만 정하므로 가르지 않는다)은 없다고 본다(검사와 같다). 다만
  `.gitattributes` 에 `binary` 로 적힌 경로(PDF, `*.f32` 등)는 훅도 검사도 가르지 않는다. 지금 그
  파일들에는 CR 이 없지만, UTF-8 로 읽히고 CRLF 가 든 파일이 거기 생기면 훅의 "CR 만 지운다" 안내가
  그 파일을 망칠 수 있다. 저장소 밖의 파일(다른 프로젝트, 홈의 설정)도 저장소 여부를 보지 않고
  알린다.
- UTF-8 로 읽히지 않는 파일과 이진 파일(검사가 앞의 것을 판정하지 못했다고 막는다). `.py` 밖의
  보이지 않는 문자와 Zs·Cf 밖의 보이지 않는 문자(검사도 보지 않는다, 그 독스트링). 파일을 읽지
  못하면 아무것도 알리지 않는다(fail-open, 판정은 커밋 전 검사에 남는다).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unicodedata
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import TypedDict

# 이스케이프가 아니라 chr() 다. 이 훅이 알리려는 사고가 이 파일에 나면 검사에 걸린다. CR 은 뒤에 LF
# 가 없을 때만 잡는다.
CR = chr(0x0D)
SEPARATORS = {
    chr(0x2028): "LINE SEPARATOR",
    chr(0x2029): "PARAGRAPH SEPARATOR",
    chr(0x0085): "NEXT LINE",
    CR: "CARRIAGE RETURN",
}
INVISIBLE_CATEGORIES = frozenset({"Zs", "Cf"})
SOURCE_SUFFIXES = frozenset({".py"})
_LF = chr(0x0A)
_CRLF = CR + _LF
_CRLF_PATTERN = re.compile(re.escape(_CRLF))
CRLF_LABEL = "CRLF 줄 끝"
_SEPARATOR_PATTERN = "|".join(
    re.escape(each) + (f"(?!{_LF})" if each == CR else "") for each in SEPARATORS
)
# git 의 xdiff-interface.c `FIRST_FEW_BYTES`. 이 길이 안에 NUL 이 있으면 이진이다.
TEXT_PROBE = 8000
SHOWN = 10
EDIT_TOOLS = ("Write", "Edit")
SHELL_TOOLS = ("Bash", "PowerShell")
# Bash·PowerShell 뒤에 읽을 후보의 수와 파일 하나의 크기. 훅이 호출마다 도므로 넘는 몫은 보지
# 않는다.
CANDIDATE_LIMIT = 500
READ_LIMIT = 2 * 1024 * 1024
# `git status` 를 기다리는 초(대기열 342, tools/check_instructions.py 가 판정한다).
GIT_TIMEOUT = 5
STATE_DIR = "rag-engine-line-separators"
# 알림에 적는 파일 이름의 최대 글자 수. 이름은 작업 폴더에서 온 글이다.
MAX_NAME = 120
# 저장소를 가리키는 git 환경 변수. 상속된 값이 `git -C` 가 볼 저장소를 바꾸지 않게 git 에 넘기지
# 않는다. 훅은 단독 실행이라 `tools/run_hooks.py` 의 같은 이름 목록을 옮겨 적었고 테스트가 견준다.
REPO_LOCATION_VARS = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_COMMON_DIR",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_PREFIX",
)
# `git status` 가 돌릴 수 있는 명령을 정하는 설정 키(`core.fsmonitor` 는 `-c` 로 끈다).
_EXECUTING_KEY = re.compile(r"^filter\..+\.(clean|process)$", re.IGNORECASE)
CRLF_ADVICE = (
    "rag-engine 은 .gitattributes 로 LF 하나만 쓰도록 정했다(다른 프로젝트의 파일이면 CRLF 가 "
    "정당할 수 있으니 무시한다). 흔한 원인은 스크립트의 write_text 나 "
    "stdout 리다이렉트가 Windows 에서 LF 를 CRLF 로 바꾼 것이다. 줄 끝의 CR 문자만 지워 LF 로 "
    "되돌리고, 스크립트로 쓸 때는 newline 인자에 LF 를 주거나 바이트로 쓴다. 커밋 전 검사가 막지만 "
    "전체 pytest 는 끝에서야 알리니 지금 고친다. 확인은 "
    "`uv run python tools/check_line_separators.py <파일>`."
)


class ToolInput(TypedDict, total=False):
    file_path: str


class HookPayload(TypedDict, total=False):
    """Claude Code 가 stdin 으로 주는 훅 입력 중 이 훅이 읽는 부분."""

    tool_name: str
    tool_input: ToolInput
    cwd: str
    session_id: str
    agent_id: str


def _spots(text: str, pattern: re.Pattern[str]) -> Iterator[tuple[int, int, str]]:
    """`pattern` 이 맞은 문자마다 (줄, 열, 문자). 줄은 개행으로만 세고 열은 코드 포인트로 센다."""
    line, line_start, scanned = 1, 0, 0
    for match in pattern.finditer(text):
        start = match.start()
        newlines = text.count(_LF, scanned, start)
        if newlines:
            line += newlines
            line_start = text.rfind(_LF, scanned, start) + 1
        scanned = start
        yield line, start - line_start + 1, match.group()


def _invisible_name(character: str) -> str | None:
    if unicodedata.category(character) in INVISIBLE_CATEGORIES:
        return unicodedata.name(character, "")
    return None


def _name(character: str) -> str | None:
    """알릴 문자면 그 이름. 어느 쪽을 알릴지는 정규식이 정한다."""
    return SEPARATORS.get(character) or _invisible_name(character)


def _invisible_class(text: str) -> str | None:
    """`text` 에 든 ASCII 밖의 Zs·Cf 문자만 담은 문자 클래스. 범주는 서로 다른 글자에만 묻는다."""
    found = sorted(
        each for each in set(text) if ord(each) > 0x7F and _invisible_name(each) is not None
    )
    return f"[{''.join(re.escape(each) for each in found)}]" if found else None


def flagged_in(text: str, suffix: str) -> list[str]:
    """확장자가 `suffix` 인 파일의 글에서 알릴 문자의 자리. 항목은 `"<줄>행 <열>열 U+XXXX
    <이름>"` 이고 자리 순이다. 보이지 않는 문자는 `SOURCE_SUFFIXES` 에서만 본다. CRLF 줄 끝은
    `crlf_in` 이 따로 알린다."""
    invisible = _invisible_class(text) if suffix in SOURCE_SUFFIXES else None
    pattern = _SEPARATOR_PATTERN if invisible is None else f"{_SEPARATOR_PATTERN}|{invisible}"
    return [
        f"{line}행 {column}열 U+{ord(character):04X} {name}"
        for line, column, character in _spots(text, re.compile(pattern))
        if (name := _name(character)) is not None
    ]


def crlf_in(text: str) -> str | None:
    """CRLF 줄 끝이 있으면 `"<줄>행 <열>열 CRLF 줄 끝 <수>줄"` 하나(첫 CRLF 의 CR 자리와 CRLF 의
    수), 없으면 None. 파일마다 한 줄이라 줄이 많은 파일도 문장이 길지 않다. 검사의 `crlf_in` 과 같은
    판정이다(시험이 견준다)."""
    first = next(_spots(text, _CRLF_PATTERN), None)
    if first is None:
        return None
    line, column, _ = first
    return f"{line}행 {column}열 {CRLF_LABEL} {text.count(_CRLF)}줄"


def summary(file_path: str, found: list[str]) -> str:
    """찾은 자리들을 컨텍스트 문장으로. 앞의 `SHOWN` 개만 적고 나머지는 센다."""
    shown = ", ".join(found[:SHOWN])
    rest = f" 외 {len(found) - SHOWN}개" if len(found) > SHOWN else ""
    return (
        f"`{file_path}` 에 날것 줄 구분 문자나 보이지 않는 문자가 {len(found)}개 있다: "
        f"{shown}{rest}. 편집 도구가 역슬래시-u·역슬래시-r 이스케이프를 날것 문자로 저장했을 수 "
        "있다(대기열 22·52·160). 소스에 그 문자가 필요하면 chr(0x2028) 처럼 만들고, 문서에는 "
        "이스케이프 대신 `U+2028` 로 적는다. 필요 없는 문자면 지우거나 공백은 ASCII 공백으로, 홀로 "
        "선 CR 은 개행으로 바꾼다. 커밋 전 `tools/check_line_separators.py` 가 막으니 지금 고친다."
    )


def crlf_summary(file_path: str, spot: str) -> str:
    return f"`{file_path}` 에 {CRLF_LABEL}이 있다: {spot}. {CRLF_ADVICE}"


def _readable_text(data: bytes) -> str | None:
    """이진이거나 UTF-8 로 읽히지 않으면 None, 아니면 BOM 을 벗긴 글."""
    if b"\0" in data[:TEXT_PROBE]:
        return None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def context_for(tool_name: str, file_path: str) -> str | None:
    """Write·Edit 가 쓴 파일에 알릴 문자나 CRLF 가 있으면 컨텍스트 문장, 아니면 None."""
    if tool_name not in EDIT_TOOLS:
        return None
    path = Path(file_path)
    try:
        data = path.read_bytes()
    except OSError:
        return None
    text = _readable_text(data)
    if text is None:
        return None
    found = flagged_in(text, path.suffix)
    spot = crlf_in(text)
    parts = [summary(file_path, found)] if found else []
    if spot is not None:
        parts.append(crlf_summary(file_path, spot))
    return " ".join(parts) if parts else None


def repository_root(start: Path) -> Path | None:
    """`start` 와 그 위 폴더 가운데 `.git`(폴더나 워크트리의 파일)이 있는 가장 가까운 폴더."""
    for each in (start, *start.parents):
        git = each / ".git"
        # `HEAD` 가 없는 `.git` 폴더(빈 폴더 등)는 git 이 건너뛰고 위쪽 저장소를 쓴다. 같이 건너뛰지
        # 않으면 위쪽 저장소 루트 기준으로 나온 경로를 엉뚱한 곳에 붙인다.
        if git.is_file() or (git / "HEAD").exists():
            return each
    return None


def _git_environment() -> dict[str, str]:
    """git 을 부를 환경. 색인 잠금을 잡지 않고(병렬로 도는 `git add`·`commit` 과 부딪치지 않으려는
    것이다. 선례는 `tools/tidy_checkouts.py`), 상속된 저장소 위치 변수는 넘기지 않는다."""
    inherited = {k: v for k, v in os.environ.items() if k not in REPO_LOCATION_VARS}
    return {**inherited, "GIT_OPTIONAL_LOCKS": "0"}


def read_within(path: Path, limit: int) -> bytes | None:
    """`path` 의 앞 `limit` 바이트까지만 읽는다. 더 길면 None. `lstat` 뒤에 파일이 늘어도 읽는
    양이 상한을 넘지 않는다."""
    with path.open("rb") as handle:
        data = handle.read(limit + 1)
    return data if len(data) <= limit else None


def safe_name(name: str) -> str:
    """알림에 적을 파일 이름. 이름은 작업 폴더에서 온 글이라 백틱과 제어 문자를 `?` 로 바꾸고
    `MAX_NAME` 자까지만 적어, 알림 문장의 구조를 바꾸지 못하게 한다."""
    cleaned = "".join(each if each.isprintable() and each != "`" else "?" for each in name)
    return cleaned if len(cleaned) <= MAX_NAME else cleaned[:MAX_NAME] + "…"


def config_runs_commands(root: Path) -> bool:
    """`git status` 가 돌릴 수 있는 명령을 저장소 설정(local·worktree 범위)이 정해 두었거나 설정을
    읽지 못했으면 True. `.gitattributes` 가 고른 `filter.<이름>.clean`(`process` 도) 명령은
    `git status` 가 파일을 견줄 때 돌린다. 설정을 읽는 `git config` 는 명령을 돌리지 않는다."""
    try:
        done = subprocess.run(
            ["git", "-C", str(root), "config", "--show-scope", "--list", "-z"],
            capture_output=True,
            timeout=GIT_TIMEOUT,
            check=False,
            env=_git_environment(),
        )
    except (OSError, subprocess.SubprocessError):
        return True
    if done.returncode != 0:
        return True
    # `-z` 는 범위와 `키\n값` 을 널 문자로 번갈아 낸다.
    tokens = done.stdout.decode("utf-8", "surrogateescape").split("\0")
    for scope, entry in zip(tokens[0::2], tokens[1::2], strict=False):
        key = entry.split("\n", 1)[0]
        if scope in ("local", "worktree") and _EXECUTING_KEY.match(key):
            return True
    return False


def changed_files(root: Path, limit: int) -> list[Path]:
    """`git status` 가 새 파일이나 바뀐 파일로 낸 경로, 앞의 `limit` 개. git 이 실패하거나
    `GIT_TIMEOUT` 초 안에 돌아오지 않으면 빈 목록(fail-open)."""
    # `core.fsmonitor` 는 저장소 설정이 고른 명령을 `git status` 가 돌리게 한다. 이 훅은 사용자 승인
    # 없이 모든 Bash·PowerShell 호출 뒤에 돌고 `cwd` 는 내려받은 저장소일 수 있어 그 길을 닫는다.
    try:
        done = subprocess.run(
            [
                "git",
                "-c",
                "core.fsmonitor=false",
                "-C",
                str(root),
                "status",
                "--porcelain",
                "-z",
                "-uall",
                "--ignore-submodules=all",
            ],
            capture_output=True,
            timeout=GIT_TIMEOUT,
            check=False,
            env=_git_environment(),
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if done.returncode != 0:
        return []
    entries = done.stdout.decode("utf-8", "surrogateescape").split("\0")
    paths: list[Path] = []
    index = 0
    while index < len(entries) and len(paths) < limit:
        entry = entries[index]
        index += 1
        if len(entry) < 4:
            continue
        status, name = entry[:2], entry[3:]
        if "R" in status or "C" in status:
            index += 1  # `-z` 는 새 이름 뒤에 옛 이름을 한 항목 더 낸다.
        paths.append(root / name)
    return paths


def shell_summary(found: list[tuple[str, str]], rest: int) -> str:
    """CRLF 가 든 파일들(이름, 자리)을 컨텍스트 문장으로. `rest` 는 이름을 대지 못한 몫이다."""
    shown = ", ".join(f"`{name}` ({spot})" for name, spot in found)
    more = f" 외 {rest}개가 더 있을 수 있고 다음 호출에서 이어 알린다" if rest else ""
    return (
        f"작업 사본에 {CRLF_LABEL}이 든 텍스트 파일이 있다: {shown}{more}. "
        f"방금 돈 명령이 만들었을 수 있다. {CRLF_ADVICE}"
    )


def read_candidate(
    path: Path, real_root: Path, max_bytes: int
) -> tuple[bytes, os.stat_result] | None:
    """후보 파일의 내용과 `lstat` 결과. 저장소 안의 일반 파일이 아니거나 `max_bytes` 를 넘거나 읽지
    못하면 None. 앞쪽 폴더 칸이 저장소 밖을 가리키는 링크이면 `lstat` 이 그 링크를 따라가므로 경로를
    풀어 본 부모가 저장소 안인지 먼저 본다."""
    try:
        if not path.parent.resolve().is_relative_to(real_root):
            return None
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > max_bytes:
            return None
        data = read_within(path, max_bytes)
    except OSError:
        return None
    return None if data is None else (data, info)


def shell_context(
    cwd: str,
    is_new: Callable[[str], bool],
    *,
    limit: int = CANDIDATE_LIMIT,
    max_bytes: int = READ_LIMIT,
) -> str | None:
    """Bash·PowerShell 가 돈 뒤, `cwd` 의 저장소에서 바뀐 텍스트 파일 가운데 CRLF 가 든 것이 있으면
    컨텍스트 문장, 아니면 None. `is_new(키)` 가 False 인 파일(이미 알렸고 그 뒤 쓰지 않은 것)은
    뺀다. 키는 경로·수정 시각·크기다. 이름을 대는 것은 `SHOWN` 개까지이고 표지(`is_new` 가
    잡는다)도 그 파일만 잡는다. 나머지는 세기만 해서 다음 호출이 이어 알린다. 심볼릭 링크는 따라
    읽지 않는다(저장소 밖의 파일을 읽지 않으려는 것이다)."""
    start = Path(cwd)
    if not start.is_dir():
        return None
    root = repository_root(start)
    if root is None or config_runs_commands(root):
        return None
    found: list[tuple[str, str]] = []
    rest = 0
    try:
        real_root = root.resolve()
    except OSError:
        return None
    for path in changed_files(root, limit):
        read = read_candidate(path, real_root, max_bytes)
        if read is None:
            continue
        data, info = read
        if _CRLF.encode() not in data:
            continue
        text = _readable_text(data)
        spot = crlf_in(text) if text is not None else None
        if spot is None:
            continue
        if len(found) >= SHOWN:
            rest += 1
        elif is_new(f"{path}\0{info.st_mtime_ns}\0{info.st_size}"):
            found.append((safe_name(path.relative_to(root).as_posix()), spot))
    return shell_summary(found, rest) if found else None


def marker_name(session_id: str, agent_id: str, key: str) -> str:
    """세션·에이전트·파일 하나의 표지 파일 이름. 셋의 해시다(`tools/launch_hook.py` 의 모양)."""
    joined = f"{session_id}\0{agent_id}\0{key}"
    return hashlib.sha256(joined.encode("utf-8", "surrogatepass")).hexdigest()


def claim_first(name: str, directory: Path) -> bool:
    """`directory` 에 표지 `name` 을 이 호출이 처음 만들었으면 True, 이미 있으면 False. 만들지
    못하면 True 다. 폴더 자리의 파일은 makedirs 가 FileExistsError 로 알리므로 표지가 이미 있는 것과
    따로 잡는다."""
    try:
        os.makedirs(directory, exist_ok=True)
    except OSError:
        return True
    try:
        os.close(os.open(directory / name, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        return False
    except OSError:
        return True
    return True


def claimer(payload: HookPayload) -> Callable[[str], bool]:
    """이 세션·에이전트에서 처음 알리는 파일인지 가르는 함수. 세션을 모르면 늘 처음이다."""
    session = payload.get("session_id")
    if not isinstance(session, str) or not session:
        return lambda key: True
    agent = payload.get("agent_id")
    agent_id = agent if isinstance(agent, str) else ""
    try:
        directory = Path(tempfile.gettempdir()) / STATE_DIR
    except OSError:
        # 쓸 수 있는 임시 폴더가 없다. 표지를 쓰지 못한 것과 같이 알린다.
        return lambda key: True
    return lambda key: claim_first(marker_name(session, agent_id, key), directory)


def main() -> int:
    # stdin 은 바이트로. 이유는 .claude/rules/tools.md(대기열 25).
    payload: HookPayload = json.load(sys.stdin.buffer)
    tool_name = payload.get("tool_name", "")
    context: str | None = None
    if tool_name in SHELL_TOOLS:
        cwd = payload.get("cwd")
        try:
            context = shell_context(cwd if isinstance(cwd, str) else os.getcwd(), claimer(payload))
        except OSError:
            # 읽을 수 없는 상위 폴더 같은 것이다. 계기 훅은 알리지 못해도 세션을 막지 않는다.
            return 0
    else:
        file_path = payload.get("tool_input", {}).get("file_path")
        if file_path is not None:
            context = context_for(tool_name, file_path)
    if context is None:
        return 0
    print(
        json.dumps(
            {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": context}}
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
