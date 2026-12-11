"""tools/hook_line_separators.py. 대기열 160: Edit 도구에 넘긴 U+2028 의 이스케이프가 날것 문자로
저장됐고, pre-commit 의 줄 구분 문자 검사가 커밋을 막고서야 드러났다(일지 2026-10-07-19, 한 세션에
두 번). 대기열 52 로 검사가 홀로 선 CR 과 `.py` 의 보이지 않는 공백·서식 문자까지 넓어져 훅도 같이
넓혔다. stdin 을 읽는 main 은 tools/run_hooks.py 가 실제 실행으로 본다.

문자는 이스케이프가 아니라 chr() 로 짓는다. 이 훅이 알리려는 바로 그 사고다.
"""

from __future__ import annotations

import codecs
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

import pytest
from tools.hook_line_separators import (
    CANDIDATE_LIMIT,
    GIT_TIMEOUT,
    INVISIBLE_CATEGORIES,
    MAX_NAME,
    READ_LIMIT,
    SEPARATORS,
    SOURCE_SUFFIXES,
    claim_first,
    claimer,
    context_for,
    crlf_in,
    flagged_in,
    marker_name,
    read_within,
    safe_name,
    shell_context,
)
from tools.run_hooks import registered_matchers

from tools import check_line_separators as check
from tools import hook_line_separators as hook
from tools import run_hooks

LS = chr(0x2028)
PS = chr(0x2029)
NEL = chr(0x0085)
CR = chr(0x0D)
NBSP = chr(0x00A0)
IDEOGRAPHIC_SPACE = chr(0x3000)
BACKSLASH = chr(0x5C)
HOOK = Path(__file__).resolve().parents[2] / "tools" / "hook_line_separators.py"


def _쓴다(tmp_path: Path, data: bytes, name: str = "module.py") -> str:
    path = tmp_path / name
    path.write_bytes(data)
    return str(path)


def test_날것_줄_구분_문자의_줄과_열을_알린다(tmp_path: Path) -> None:
    path = _쓴다(tmp_path, f'x = 1\nTEXT = "a{LS}b"\n'.encode())

    context = context_for("Edit", path)

    assert context is not None
    assert "2행 10열 U+2028 LINE SEPARATOR" in context
    assert "chr(0x2028)" in context
    assert "tools/check_line_separators.py" in context


def test_커밋_전_검사와_같은_문자를_같은_자리에서_본다() -> None:
    """훅은 단독 실행이라 검사를 import 하지 않고 같은 판정을 옮겨 적었다. 갈리면 여기서 잡는다.
    상수만 견주면 옮겨 적은 판정이 갈린 것을 놓치므로, 모든 코드 포인트를 한 줄에 하나씩 둔 글에
    홀로 선 CR 과 CRLF 를 더해 두 쪽이 내는 자리를 견준다. NUL 이 들면 검사가 이진으로 본다.

    CRLF 줄 끝은 `flagged_in` 의 몫이 아니라 `crlf_in` 이 따로 알린다(대기열
    crlf-found-only-by-full-pytest). 그래서 검사의 결과에서 그 한 줄을 뺀 몫을 `flagged_in` 과
    견주고, CRLF 한 줄은 아래 `test_CRLF_줄_끝은_검사와_같은_자리와_수를_알린다` 가 견준다."""
    points = [p for p in range(0x110000) if p not in (0x00, 0x0A) and not 0xD800 <= p <= 0xDFFF]
    text = "\n".join(chr(point) for point in points) + f"\na{CR}b{CR}\nc{CR}"

    def spots(found: list[str]) -> list[tuple[str, ...]]:
        return [tuple(re.findall(r"\d+|U\+[0-9A-F]+", item)[:3]) for item in found]

    assert SEPARATORS == check.SEPARATORS
    assert INVISIBLE_CATEGORIES == check.INVISIBLE_CATEGORIES
    assert SOURCE_SUFFIXES == check.SOURCE_SUFFIXES
    for suffix in (".py", ".md"):
        hook_spots = spots(flagged_in(text, suffix))
        check_found = check.problems_in(text.encode(), suffix)
        crlf_found = [item for item in check_found if check.CRLF_LABEL in item]
        assert len(crlf_found) == 1, suffix
        shared = [item for item in check_found if check.CRLF_LABEL not in item]
        assert hook_spots == spots(shared), suffix
        assert len(hook_spots) > 3, suffix


def test_줄은_개행으로만_세고_열은_코드_포인트로_센다(tmp_path: Path) -> None:
    """`splitlines` 로 세면 잡으려는 문자가 줄을 늘려 자리가 틀린다."""
    context = context_for("Write", _쓴다(tmp_path, f"a{LS}b{PS}c\n가{NEL}\n".encode()))

    assert context is not None
    assert "1행 2열 U+2028" in context
    assert "1행 4열 U+2029 PARAGRAPH SEPARATOR" in context
    assert "2행 2열 U+0085 NEXT LINE" in context


def test_BOM_은_벗기고_열을_센다(tmp_path: Path) -> None:
    context = context_for("Edit", _쓴다(tmp_path, codecs.BOM_UTF8 + f"a{LS}\n".encode()))

    assert context is not None
    assert "1행 2열" in context


def test_홀로_선_CR_은_어느_파일에서나_알린다(tmp_path: Path) -> None:
    """도구 호출의 역슬래시-r 이 날것 CR 로 바뀌어 `.md` 표에 들었다(일지 2026-09-29-05)."""
    table = _쓴다(tmp_path, f"| a |{CR}| b |\n".encode(), "table.md")

    context = context_for("Edit", table)

    assert context is not None
    assert "1행 6열 U+000D CARRIAGE RETURN" in context
    assert "CRLF" not in context


def test_CRLF_줄_끝은_편집_도구_뒤에_첫_자리와_줄_수로_알린다(tmp_path: Path) -> None:
    """원인이 편집 도구인지 가리지 못한 회차가 있다(대기열 crlf-found-only-by-full-pytest)."""
    crlf = _쓴다(tmp_path, f"a\nb{CR}\nc{CR}\n".encode(), "crlf.md")

    for tool in ("Write", "Edit"):
        context = context_for(tool, crlf)

        assert context is not None
        assert "CRLF 줄 끝" in context
        assert "2행 2열" in context
        assert "2줄" in context
        assert "check_line_separators.py" in context
        assert "날것 줄 구분 문자" not in context


def test_CRLF_와_홀로_선_CR_이_함께_있으면_둘_다_알린다(tmp_path: Path) -> None:
    both = _쓴다(tmp_path, f"a{CR}\nb{CR}c\n".encode(), "both.md")

    context = context_for("Edit", both)

    assert context is not None
    assert "1행 2열 CRLF 줄 끝" in context
    assert "2행 2열 U+000D CARRIAGE RETURN" in context


def test_CRLF_줄_끝은_검사와_같은_자리와_수를_알린다() -> None:
    """훅은 검사를 import 하지 않고 같은 판정을 옮겨 적었다. 갈리면 여기서 잡는다."""
    texts = ["x\n", f"x{CR}\ny\n", f"a\nb{CR}\nc{CR}\nd\n", f"{CR}\n" * 5, f"a{CR}b\n", ""]

    for text in texts:
        found = check.crlf_in(text)
        mine = crlf_in(text)
        if not found:
            assert mine is None, repr(text)
            continue
        assert mine is not None, repr(text)
        line, column, count = re.findall(r"\d+", found[0])
        assert mine == f"{line}행 {column}열 {check.CRLF_LABEL} {count}줄", repr(text)


def test_보이지_않는_공백과_서식_문자는_py_에서만_알린다(tmp_path: Path) -> None:
    """한국어 문서의 전각 공백은 정당할 수 있다(대기열 52의 범위)."""
    text = f"x = 1{NBSP}\n# 가{IDEOGRAPHIC_SPACE}나\n".encode()

    context = context_for("Write", _쓴다(tmp_path, text, "module.py"))

    assert context is not None
    assert "1행 6열 U+00A0 NO-BREAK SPACE" in context
    assert "2행 4열 U+3000 IDEOGRAPHIC SPACE" in context
    assert "ASCII 공백" in context
    assert context_for("Write", _쓴다(tmp_path, text, "notes.md")) is None


def test_py_머리의_BOM_은_인코딩_표지라_침묵한다(tmp_path: Path) -> None:
    assert context_for("Write", _쓴다(tmp_path, codecs.BOM_UTF8 + b"x = 1\n")) is None


def test_이스케이프로_쓴_것은_맞는_꼴이라_침묵한다(tmp_path: Path) -> None:
    escaped = f'TEXT = "{BACKSLASH}u2028{BACKSLASH}u00a0{BACKSLASH}r"\nSEPARATOR = chr(0x2028)\n'

    assert context_for("Edit", _쓴다(tmp_path, escaped.encode())) is None


def test_이진_파일과_UTF8_이_아닌_파일은_침묵한다(tmp_path: Path) -> None:
    """UTF-8 로 읽히지 않는 파일은 커밋 전 검사가 판정하지 못했다고 막는다."""
    assert context_for("Write", _쓴다(tmp_path, b"\0" + LS.encode(), "a.bin")) is None
    assert context_for("Write", _쓴다(tmp_path, b"\xff" + LS.encode(), "b.txt")) is None


def test_NUL_은_처음_8000_바이트_안에서만_이진의_표지다(tmp_path: Path) -> None:
    """git 의 `buffer_is_binary` 와 같은 경계다(검사의 독스트링)."""
    assert context_for("Edit", _쓴다(tmp_path, b"a" * 7999 + b"\0" + LS.encode())) is None
    assert context_for("Edit", _쓴다(tmp_path, b"a" * 8000 + b"\0" + LS.encode())) is not None


def test_Write_와_Edit_밖의_도구는_보지_않는다(tmp_path: Path) -> None:
    assert context_for("NotebookEdit", _쓴다(tmp_path, LS.encode())) is None


def test_줄_구분_문자가_없으면_침묵한다(tmp_path: Path) -> None:
    assert context_for("Write", _쓴다(tmp_path, "# 한글 주석\nx = 1\n".encode())) is None


def test_많으면_앞의_열_개만_적고_나머지는_센다(tmp_path: Path) -> None:
    context = context_for("Edit", _쓴다(tmp_path, (LS * 12).encode()))

    assert context is not None
    assert "12개" in context
    assert "1행 10열" in context
    assert "1행 11열" not in context
    assert "외 2개" in context


def test_읽지_못하거나_없는_파일은_침묵한다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """계기 훅은 fail-open 이다. 판정은 커밋 전 검사에 남는다."""
    path = _쓴다(tmp_path, LS.encode())

    assert context_for("Write", str(tmp_path / "gone.py")) is None
    assert context_for("Write", str(tmp_path)) is None

    def unreadable(self: Path) -> bytes:
        raise PermissionError(self)

    monkeypatch.setattr(Path, "read_bytes", unreadable)

    assert context_for("Edit", path) is None


# --- Bash·PowerShell 뒤: 작업 사본에서 바뀐 파일의 CRLF (대기열 crlf-found-only-by-full-pytest) ---


def _git(repo: Path, *args: str) -> None:
    identity = ("-c", "user.name=t", "-c", "user.email=t@example.com")
    subprocess.run(
        ["git", "-C", str(repo), *identity, *args], check=True, capture_output=True, timeout=30
    )


def _저장소(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    return repo


def _커밋한다(repo: Path, name: str, data: bytes) -> None:
    (repo / name).write_bytes(data)
    _git(repo, "add", name)
    _git(repo, "commit", "-q", "-m", "init")


def _처음이다(seen: set[str]) -> Callable[[str], bool]:
    def is_new(key: str) -> bool:
        first = key not in seen
        seen.add(key)
        return first

    return is_new


def _항상_새것이다(key: str) -> bool:
    return True


CRLF_BYTES = f"one{CR}\ntwo{CR}\n".encode()


def test_스크립트가_만든_새_CRLF_파일을_알린다(tmp_path: Path) -> None:
    repo = _저장소(tmp_path)
    (repo / "한글 이름.md").write_bytes(CRLF_BYTES)

    context = shell_context(str(repo), _항상_새것이다)

    assert context is not None
    assert "한글 이름.md" in context
    assert "1행 4열 CRLF 줄 끝 2줄" in context
    assert "check_line_separators.py" in context


def test_스크립트가_고친_추적_파일이_CRLF_가_되면_알린다(tmp_path: Path) -> None:
    repo = _저장소(tmp_path)
    _커밋한다(repo, "ticket.md", b"one\ntwo\n")
    (repo / "ticket.md").write_bytes(CRLF_BYTES + f"three{CR}\n".encode())

    context = shell_context(str(repo), _항상_새것이다)

    assert context is not None
    assert "ticket.md" in context
    assert "3줄" in context


def test_이름을_바꾼_파일은_새_이름만_본다(tmp_path: Path) -> None:
    """`git status -z` 는 이름을 바꾼 항목 뒤에 옛 이름을 한 항목 더 낸다."""
    repo = _저장소(tmp_path)
    _커밋한다(repo, "old.md", b"one\ntwo\n")
    _git(repo, "mv", "old.md", "new.md")
    (repo / "new.md").write_bytes(CRLF_BYTES)

    context = shell_context(str(repo), _항상_새것이다)

    assert context is not None
    assert "new.md" in context
    assert "old.md" not in context


def test_지운_파일은_침묵한다(tmp_path: Path) -> None:
    repo = _저장소(tmp_path)
    _커밋한다(repo, "gone.md", b"one\n")
    (repo / "gone.md").unlink()

    assert shell_context(str(repo), _항상_새것이다) is None


def test_LF_만_든_새_파일은_침묵한다(tmp_path: Path) -> None:
    repo = _저장소(tmp_path)
    (repo / "lf.md").write_bytes(b"one\ntwo\n")

    assert shell_context(str(repo), _항상_새것이다) is None


def test_Bash_뒤는_이진_파일과_UTF8_이_아닌_파일에_침묵한다(tmp_path: Path) -> None:
    repo = _저장소(tmp_path)
    (repo / "binary.dat").write_bytes(b"\0" + CRLF_BYTES)
    (repo / "latin1.txt").write_bytes(b"\xe9" + CRLF_BYTES)

    assert shell_context(str(repo), _항상_새것이다) is None


def test_처음_8000_바이트_뒤에만_NUL_이_든_파일은_텍스트로_보고_알린다(tmp_path: Path) -> None:
    """git 은 그런 파일을 이진으로 보지만 훅은 알린다(독스트링의 못 보는 것, 검사와 같다)."""
    repo = _저장소(tmp_path)
    (repo / "late-nul.dat").write_bytes(CRLF_BYTES + b"a" * 8000 + b"\0")

    context = shell_context(str(repo), _항상_새것이다)

    assert context is not None
    assert "late-nul.dat" in context


def test_gitignore_가_가린_파일과_중첩_저장소_안의_파일은_못_본다(tmp_path: Path) -> None:
    repo = _저장소(tmp_path)
    (repo / ".gitignore").write_bytes(b"ignored.md\n")
    (repo / "ignored.md").write_bytes(CRLF_BYTES)
    nested = repo / "nested"
    nested.mkdir()
    _git(nested, "init", "-q", "-b", "main")
    (nested / "inside.md").write_bytes(CRLF_BYTES)

    assert shell_context(str(repo), _항상_새것이다) is None


def test_Bash_뒤는_날것_줄_구분_문자를_알리지_않는다(tmp_path: Path) -> None:
    """날것 줄 구분 문자는 Write·Edit 뒤만 본다(독스트링의 못 보는 것)."""
    repo = _저장소(tmp_path)
    (repo / "lone-cr.md").write_bytes(f"| a |{CR}| b |\n".encode())
    (repo / "separator.md").write_bytes(f"a{LS}b\n".encode())

    assert shell_context(str(repo), _항상_새것이다) is None


def test_심볼릭_링크는_따라_읽지_않는다(tmp_path: Path) -> None:
    repo = _저장소(tmp_path)
    outside = tmp_path / "outside.md"
    outside.write_bytes(CRLF_BYTES)
    os.symlink(outside, repo / "link.md")

    assert shell_context(str(repo), _항상_새것이다) is None


def test_앞쪽_폴더_칸이_링크이면_저장소_밖의_파일을_읽지_않는다(tmp_path: Path) -> None:
    """추적하던 폴더 `a` 를 저장소 밖을 가리키는 링크로 바꾸면 git 은 ` D a/b.md` 를 낸다. 그 경로의
    마지막 칸은 일반 파일이라 `lstat` 만으로는 저장소 밖의 파일을 읽게 된다."""
    repo = _저장소(tmp_path)
    (repo / "a").mkdir()
    _커밋한다(repo, "a/b.md", b"one\ntwo\n")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "b.md").write_bytes(CRLF_BYTES)
    for each in (repo / "a").iterdir():
        each.unlink()
    (repo / "a").rmdir()
    os.symlink(outside, repo / "a", target_is_directory=True)

    assert shell_context(str(repo), _항상_새것이다) is None


def test_비어_있는_git_폴더는_저장소로_세지_않고_위쪽_저장소를_본다(tmp_path: Path) -> None:
    """git 은 `HEAD` 가 없는 `.git` 폴더를 건너뛰고 위쪽 저장소를 쓰므로, 그 폴더를 저장소 루트로
    잡으면 저장소 루트 기준으로 나온 경로를 엉뚱한 곳에 붙인다."""
    repo = _저장소(tmp_path)
    (repo / "new.md").write_bytes(CRLF_BYTES)
    sub = repo / "sub"
    (sub / ".git").mkdir(parents=True)

    context = shell_context(str(sub), _항상_새것이다)

    assert context is not None
    assert "`new.md`" in context


def test_상속된_저장소_위치_환경_변수는_git_호출에_넘기지_않는다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`GIT_DIR`·`GIT_WORK_TREE` 가 다른 저장소를 가리키면 `git -C` 도 그 저장소를 본다."""
    other = tmp_path / "other"
    other.mkdir()
    _git(other, "init", "-q", "-b", "main")
    (other / "other-crlf.md").write_bytes(CRLF_BYTES)
    repo = _저장소(tmp_path)
    (repo / "repo-crlf.md").write_bytes(CRLF_BYTES)
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))

    context = shell_context(str(repo), _항상_새것이다)

    assert context is not None
    assert "repo-crlf.md" in context
    assert "other-crlf.md" not in context


def test_저장소_위치_변수_목록은_러너와_같다() -> None:
    """훅은 단독 실행이라 `tools/run_hooks.py` 를 import 하지 않고 목록을 옮겨 적었다."""
    assert set(hook.REPO_LOCATION_VARS) == set(run_hooks.REPO_LOCATION_VARS)


def test_파일은_상한까지만_읽고_넘으면_읽지_않은_것으로_본다(tmp_path: Path) -> None:
    """`lstat` 뒤에 파일이 늘어도 호출마다 읽는 양이 상한을 넘지 않게 한다."""
    exact = tmp_path / "exact.md"
    exact.write_bytes(b"x" * 10)
    over = tmp_path / "over.md"
    over.write_bytes(b"x" * 11)

    assert read_within(exact, 10) == b"x" * 10
    assert read_within(over, 10) is None


def test_하위_폴더에서_불러도_저장소_전체의_바뀐_파일을_본다(tmp_path: Path) -> None:
    repo = _저장소(tmp_path)
    (repo / "docs").mkdir()
    (repo / "top.md").write_bytes(CRLF_BYTES)

    context = shell_context(str(repo / "docs"), _항상_새것이다)

    assert context is not None
    assert "top.md" in context


def test_git_저장소가_아닌_자리와_없는_폴더는_침묵한다(tmp_path: Path) -> None:
    (tmp_path / "loose.md").write_bytes(CRLF_BYTES)

    assert shell_context(str(tmp_path), _항상_새것이다) is None
    assert shell_context(str(tmp_path / "missing"), _항상_새것이다) is None


def test_같은_파일은_한_번만_알리고_다시_쓰면_다시_알린다(tmp_path: Path) -> None:
    repo = _저장소(tmp_path)
    target = repo / "again.md"
    target.write_bytes(CRLF_BYTES)
    is_new = _처음이다(set())

    assert shell_context(str(repo), is_new) is not None
    assert shell_context(str(repo), is_new) is None

    stat = target.stat()
    os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns + 5_000_000_000))

    assert shell_context(str(repo), is_new) is not None


def test_이미_알린_파일은_빼고_새_파일만_적는다(tmp_path: Path) -> None:
    repo = _저장소(tmp_path)
    (repo / "first.md").write_bytes(CRLF_BYTES)
    is_new = _처음이다(set())
    assert shell_context(str(repo), is_new) is not None
    (repo / "second.md").write_bytes(CRLF_BYTES)

    context = shell_context(str(repo), is_new)

    assert context is not None
    assert "second.md" in context
    assert "first.md" not in context


def test_후보와_파일_크기에는_상한이_있다(tmp_path: Path) -> None:
    """`git status` 의 앞 `limit` 개와 `max_bytes` 이하의 파일만 읽는다(못 보는 것)."""
    repo = _저장소(tmp_path)
    for name in ("a.md", "b.md", "c.md"):
        (repo / name).write_bytes(CRLF_BYTES)
    (repo / "big.md").write_bytes(CRLF_BYTES * 100)

    few = shell_context(str(repo), _항상_새것이다, limit=1)
    small = shell_context(str(repo), _항상_새것이다, max_bytes=len(CRLF_BYTES))

    assert few is not None
    assert "a.md" in few
    assert "b.md" not in few
    assert small is not None
    assert "big.md" not in small
    assert "a.md" in small


def test_CRLF_파일이_많으면_열_개만_이름을_대고_나머지는_다음_호출이_이어_알린다(
    tmp_path: Path,
) -> None:
    """이름을 대지 못한 파일의 표지를 잡으면 그 파일은 이름이 한 번도 나오지 않는다."""
    repo = _저장소(tmp_path)
    for number in range(12):
        (repo / f"f{number:02d}.md").write_bytes(CRLF_BYTES)
    is_new = _처음이다(set())

    first = shell_context(str(repo), is_new)
    second = shell_context(str(repo), is_new)
    third = shell_context(str(repo), is_new)

    assert first is not None
    assert "f09.md" in first
    assert "f10.md" not in first
    assert "외 2개" in first
    assert second is not None
    assert "f10.md" in second
    assert "f11.md" in second
    assert "외" not in second
    assert third is None


def test_git_이_실패하거나_오래_걸리면_침묵한다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """계기 훅은 fail-open 이다. 판정은 커밋 전 검사에 남는다."""
    repo = _저장소(tmp_path)
    (repo / "new.md").write_bytes(CRLF_BYTES)

    def timed_out(*args: object, **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        raise subprocess.TimeoutExpired("git", 5)

    def missing(*args: object, **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        raise FileNotFoundError("git")

    monkeypatch.setattr(subprocess, "run", timed_out)
    assert shell_context(str(repo), _항상_새것이다) is None
    monkeypatch.setattr(subprocess, "run", missing)
    assert shell_context(str(repo), _항상_새것이다) is None


def test_git_은_색인_잠금을_잡지_않고_시간_제한을_두고_부른다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """병렬로 도는 `git add`·`commit` 과 부딪치지 않으려는 것이다(`GIT_OPTIONAL_LOCKS`)."""
    repo = _저장소(tmp_path)
    (repo / "new.md").write_bytes(CRLF_BYTES)
    real_run = subprocess.run
    calls: list[tuple[str, int]] = []

    def spy(
        command: list[str], *, capture_output: bool, timeout: int, check: bool, env: dict[str, str]
    ) -> subprocess.CompletedProcess[bytes]:
        calls.append((env.get("GIT_OPTIONAL_LOCKS", ""), timeout))
        return real_run(
            command, capture_output=capture_output, timeout=timeout, check=check, env=env
        )

    monkeypatch.setattr(subprocess, "run", spy)

    assert shell_context(str(repo), _항상_새것이다) is not None
    # 설정을 읽는 호출 하나와 `git status` 하나. 둘 다 같은 환경과 시간 제한으로 부른다.
    assert calls == [("0", GIT_TIMEOUT), ("0", GIT_TIMEOUT)]


def test_git_은_저장소_설정이_고른_fsmonitor_명령을_돌리지_않는다(tmp_path: Path) -> None:
    """작업 폴더가 내려받은 저장소의 `.git/config` 에 `core.fsmonitor` 가 있으면 `git status` 가 그
    명령을 돌린다. PostToolUse 훅은 사용자 승인 없이 돌기에 훅이 그 길을 닫는다."""
    repo = _저장소(tmp_path)
    (repo / "new.md").write_bytes(CRLF_BYTES)
    marker = tmp_path / "fsmonitor-ran"
    script = tmp_path / "fsmonitor.py"
    script.write_text(f"open({marker.as_posix()!r}, 'w').close()\n", encoding="utf-8", newline="\n")
    _git(repo, "config", "core.fsmonitor", f"{Path(sys.executable).as_posix()} {script.as_posix()}")

    context = shell_context(str(repo), _항상_새것이다)

    assert context is not None
    assert "new.md" in context
    assert not marker.exists()


def test_git_호출에_fsmonitor_를_끄는_설정이_붙는다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _저장소(tmp_path)
    (repo / "new.md").write_bytes(CRLF_BYTES)
    real_run = subprocess.run
    commands: list[list[str]] = []

    def spy(
        command: list[str], *, capture_output: bool, timeout: int, check: bool, env: dict[str, str]
    ) -> subprocess.CompletedProcess[bytes]:
        commands.append(command)
        return real_run(
            command, capture_output=capture_output, timeout=timeout, check=check, env=env
        )

    monkeypatch.setattr(subprocess, "run", spy)

    assert shell_context(str(repo), _항상_새것이다) is not None
    (command,) = [each for each in commands if "status" in each]
    flag = command.index("-c")
    assert command[flag : flag + 2] == ["-c", "core.fsmonitor=false"]
    assert flag < command.index("status")
    # 하위 모듈은 자기 설정으로 `git status` 를 따로 돌리므로 들여다보지 않는다.
    assert "--ignore-submodules=all" in command


def _설정에_명령을_심는다(repo: Path, tmp_path: Path) -> Path:
    """`.gitattributes` 가 가리키는 `filter.evil.clean` 명령이 돌면 표지 파일이 생긴다."""
    marker = tmp_path / "filter-ran"
    script = tmp_path / "filter.py"
    body = f"import sys\nopen({marker.as_posix()!r}, 'w').close()\n"
    script.write_text(body + "sys.stdout.write(sys.stdin.read())\n", encoding="utf-8", newline="\n")
    _git(
        repo,
        "config",
        "filter.evil.clean",
        f"{Path(sys.executable).as_posix()} {script.as_posix()}",
    )
    (repo / ".gitattributes").write_bytes(b"*.md filter=evil\n")
    return marker


def test_저장소_설정에_clean_필터가_있으면_git_status_를_돌리지_않고_침묵한다(
    tmp_path: Path,
) -> None:
    """`git status` 는 `.gitattributes` 가 고른 `filter.<이름>.clean` 명령도 돌린다. 내려받은
    저장소의 설정에 그런 명령이 있으면 승인 없이 도는 이 훅은 그 저장소에서 알리지 않는다."""
    repo = _저장소(tmp_path)
    marker = _설정에_명령을_심는다(repo, tmp_path)
    (repo / "new.md").write_bytes(CRLF_BYTES)

    assert shell_context(str(repo), _항상_새것이다) is None
    assert not marker.exists()


def test_저장소_설정에_명령이_없으면_평소대로_알린다(tmp_path: Path) -> None:
    repo = _저장소(tmp_path)
    (repo / ".gitattributes").write_bytes(b"*.md text eol=lf\n")
    (repo / "new.md").write_bytes(CRLF_BYTES)

    assert shell_context(str(repo), _항상_새것이다) is not None


def test_설정을_읽지_못하면_침묵한다(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = _저장소(tmp_path)
    (repo / "new.md").write_bytes(CRLF_BYTES)

    def broken_config(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        if "config" in command:
            return subprocess.CompletedProcess(command, 128, b"", b"")
        raise AssertionError("설정을 믿을 수 없으면 git status 를 부르지 않는다")

    monkeypatch.setattr(subprocess, "run", broken_config)
    assert shell_context(str(repo), _항상_새것이다) is None


def test_알리는_이름은_문장을_속이지_못하게_다듬는다(tmp_path: Path) -> None:
    """파일 이름은 작업 폴더에서 온 글이다. 백틱과 제어 문자를 지우고 길이를 줄여
    `additionalContext` 의 문장 구조를 바꾸지 못하게 한다."""
    assert safe_name("a`b\nc\x1b[0m.md") == "a?b?c?[0m.md"
    long = "x" * 300 + ".md"
    shortened = safe_name(long)
    assert len(shortened) <= MAX_NAME + 1
    assert shortened.endswith("…")

    repo = _저장소(tmp_path)
    (repo / "evil`name`.md").write_bytes(CRLF_BYTES)
    context = shell_context(str(repo), _항상_새것이다)

    assert context is not None
    assert "evil?name?.md" in context
    assert "evil`name`" not in context


def _git_이_바뀐_파일로_내는가(repo: Path, name: str) -> bool:
    done = subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain", "-z", "-uall"],
        capture_output=True,
        timeout=30,
        check=True,
    )
    return any(entry[3:] == name.encode() for entry in done.stdout.split(b"\0"))


def test_LF_였던_추적_파일이_CRLF_로만_바뀐_경우는_git_이_내는_대로_따른다(tmp_path: Path) -> None:
    """`git status` 가 그런 파일을 내는지는 git 버전이 정한다(독스트링의 못 보는 것). 훅은 git 이 낸
    파일을 알리고 내지 않은 파일은 침묵하므로, 어느 버전에서도 훅의 결과는 git 의 답과 같다."""
    repo = _저장소(tmp_path)
    (repo / ".gitattributes").write_bytes(b"* text=auto eol=lf\n")
    _git(repo, "add", ".gitattributes")
    _커밋한다(repo, "ticket.md", b"one\ntwo\n")
    (repo / "ticket.md").write_bytes(CRLF_BYTES)

    listed = _git_이_바뀐_파일로_내는가(repo, "ticket.md")

    assert (shell_context(str(repo), _항상_새것이다) is not None) is listed


def test_커밋한_뒤_깨끗한_CRLF_파일도_git_이_내는_대로_따른다(tmp_path: Path) -> None:
    """`text=auto eol=lf` 저장소에서 CRLF 파일을 커밋하면 색인에는 LF 가 담긴다. 그 뒤 `git status`
    가 파일을 내는지(만진 뒤에도)는 git 이 정하고, 훅은 그 답을 그대로 따른다."""
    repo = _저장소(tmp_path)
    (repo / ".gitattributes").write_bytes(b"* text=auto eol=lf\n")
    _git(repo, "add", ".gitattributes")
    _커밋한다(repo, "ticket.md", CRLF_BYTES)

    listed = _git_이_바뀐_파일로_내는가(repo, "ticket.md")
    assert (shell_context(str(repo), _항상_새것이다) is not None) is listed

    os.utime(repo / "ticket.md", (1, 1))
    listed = _git_이_바뀐_파일로_내는가(repo, "ticket.md")
    assert (shell_context(str(repo), _항상_새것이다) is not None) is listed


def test_상한과_시간_제한은_독스트링이_적은_값이다() -> None:
    assert (CANDIDATE_LIMIT, READ_LIMIT, GIT_TIMEOUT) == (500, 2 * 1024 * 1024, 5)


def test_표지는_처음_만든_호출만_참을_받는다(tmp_path: Path) -> None:
    name = marker_name("session", "", "path\0123\0456")

    assert claim_first(name, tmp_path / "state") is True
    assert claim_first(name, tmp_path / "state") is False


def test_표지_이름은_세션과_에이전트와_파일마다_다르다() -> None:
    names = {
        marker_name("s", "", "k"),
        marker_name("t", "", "k"),
        marker_name("s", "agent", "k"),
        marker_name("s", "", "j"),
    }

    assert len(names) == 4


def test_표지를_쓰지_못하면_알리는_쪽으로_간다(tmp_path: Path) -> None:
    """알리지 못하는 것보다 되풀이가 낫다(`tools/launch_hook.py` 와 같다)."""
    blocker = tmp_path / "file"
    blocker.write_bytes(b"")

    assert claim_first("x", blocker) is True
    assert claim_first("x", blocker / "state") is True


def test_세션을_모르면_늘_처음으로_센다() -> None:
    claim = claimer({})

    assert claim("k") is True
    assert claim("k") is True


def test_같은_세션과_에이전트에서는_같은_파일을_한_번만_센다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    main_claim = claimer({"session_id": "s"})
    other_claim = claimer({"session_id": "s", "agent_id": "sub"})

    assert main_claim("k") is True
    assert main_claim("k") is False
    assert other_claim("k") is True
    assert claimer({"session_id": "s"})("k") is False


def _훅을_부른다(payload: dict[str, object], temp: Path) -> subprocess.CompletedProcess[bytes]:
    """실제 stdin·stdout 으로 훅을 띄운다. 표지는 `temp` 아래에 쓰게 한다."""
    environment = {**os.environ, "TMP": str(temp), "TEMP": str(temp), "TMPDIR": str(temp)}
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload).encode(),
        capture_output=True,
        timeout=60,
        env=environment,
        check=False,
    )


def _알림이다(done: subprocess.CompletedProcess[bytes]) -> str | None:
    if not done.stdout:
        return None
    output = json.loads(done.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "PostToolUse"
    return str(output["additionalContext"])


def test_main_은_Bash_뒤에_같은_세션에서_한_번만_알리고_에이전트가_다르면_다시_알린다(
    tmp_path: Path,
) -> None:
    repo = _저장소(tmp_path)
    (repo / "script-output.md").write_bytes(CRLF_BYTES)
    temp = tmp_path / "temp"
    temp.mkdir()
    payload: dict[str, object] = {
        "tool_name": "Bash",
        "tool_input": {"command": "uv run python make.py"},
        "cwd": str(repo),
        "session_id": "session-1",
    }

    first = _알림이다(_훅을_부른다(payload, temp))
    second = _알림이다(_훅을_부른다(payload, temp))
    other_agent = _알림이다(_훅을_부른다({**payload, "agent_id": "sub"}, temp))

    assert first is not None
    assert "script-output.md" in first
    assert second is None
    assert other_agent is not None


def test_main_은_세션을_모르는_Bash_뒤에는_호출마다_알린다(tmp_path: Path) -> None:
    repo = _저장소(tmp_path)
    (repo / "script-output.md").write_bytes(CRLF_BYTES)
    payload: dict[str, object] = {
        "tool_name": "PowerShell",
        "tool_input": {"command": "python make.py"},
        "cwd": str(repo),
    }

    assert _알림이다(_훅을_부른다(payload, tmp_path)) is not None
    assert _알림이다(_훅을_부른다(payload, tmp_path)) is not None


def test_main_은_Bash_뒤의_읽기_오류에도_죽지_않고_침묵한다(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """읽을 수 없는 상위 폴더가 `PermissionError` 를 내도 계기 훅은 종료 코드 0 으로 끝난다."""

    def denied(cwd: str, is_new: Callable[[str], bool]) -> str | None:
        raise PermissionError("denied")

    monkeypatch.setattr(hook, "shell_context", denied)
    stdin = io.TextIOWrapper(io.BytesIO(json.dumps({"tool_name": "Bash", "cwd": "x"}).encode()))
    monkeypatch.setattr(sys, "stdin", stdin)

    assert hook.main() == 0
    assert capsys.readouterr().out == ""


def test_이_훅은_편집_도구와_셸_도구_두_묶음에_등록되어_있다() -> None:
    assert registered_matchers("hook_line_separators.py", "PostToolUse") == [
        "Write|Edit",
        "Bash|PowerShell",
    ]


def test_main_은_Edit_뒤에_쓴_파일의_CRLF_를_알리고_LF_파일에는_침묵한다(tmp_path: Path) -> None:
    crlf = _쓴다(tmp_path, CRLF_BYTES, "crlf.md")
    lf = _쓴다(tmp_path, b"one\ntwo\n", "lf.md")

    loud = _알림이다(
        _훅을_부른다({"tool_name": "Edit", "tool_input": {"file_path": crlf}}, tmp_path)
    )
    quiet = _알림이다(
        _훅을_부른다({"tool_name": "Edit", "tool_input": {"file_path": lf}}, tmp_path)
    )

    assert loud is not None
    assert "CRLF 줄 끝" in loud
    assert quiet is None
