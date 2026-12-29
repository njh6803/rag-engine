"""tools/run_checks.py — 검사를 함께 띄우고 결과를 모으는 러너(ADR 0005 이력 2026-10-07).

함께 띄우는지는 시간으로 재지 않는다. 두 검사가 서로의 표지 파일을 기다리게 해, 하나씩 돌면 앞의
것이 기다리다 실패하고 함께 돌아야만 둘 다 통과한다. 배관은 SKIP 으로 모든 검사를 건너뛴 CLI 를
실제로 불러 본다. 진짜 검사를 띄우면 이 테스트가 pytest 를 다시 띄워 돌고 돌아서, CLI 테스트는
PATH 를 비워 둔다.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import NoReturn

import pytest
from tools.run_checks import (
    CHECKS,
    DOC_STATE_TESTS,
    WEB_CHECK,
    Check,
    Running,
    checks_for,
    docs_only,
    is_doc_path,
    needs_test_database,
    needs_web,
    pyright_checks,
    pytest_workers,
    run,
    run_one,
    skipped_ids,
    staged_paths,
)

from tools import run_checks

ROOT = Path(__file__).resolve().parents[2]


def _python(check_id: str, code: str) -> Check:
    return Check(check_id, (sys.executable, "-c", code))


def _waits_for(mine: Path, other: Path) -> str:
    return (
        "import pathlib, sys, time\n"
        f"pathlib.Path({str(mine)!r}).touch()\n"
        "deadline = time.monotonic() + 20\n"
        "while time.monotonic() < deadline:\n"
        f"    if pathlib.Path({str(other)!r}).exists():\n"
        "        sys.exit(0)\n"
        "    time.sleep(0.05)\n"
        "sys.exit(1)\n"
    )


def test_SKIP_을_pre_commit_처럼_쉼표로_나누고_공백을_걷는다() -> None:
    assert skipped_ids({"SKIP": " pytest, zizmor ,,"}) == {"pytest", "zizmor"}
    assert skipped_ids({}) == frozenset()


@pytest.mark.parametrize(
    ("cpu_count", "workers"),
    [(16, 8), (15, 7), (2, 1), (1, 1), (None, 1)],
)
def test_pytest_프로세스_수는_논리_CPU_의_절반이고_1_아래로_내려가지_않는다(
    cpu_count: int | None, workers: int
) -> None:
    """ADR 0035. `os.cpu_count()` 는 값을 알아내지 못하면 None 이다."""
    assert pytest_workers(cpu_count) == workers


def test_러너의_pytest_는_계산한_프로세스_수로_나눠_돈다() -> None:
    """`-n` 은 러너와 CI 에 둔다(손으로 치는 pytest 와 mutate 는 한 프로세스로 둔다는 결정, ADR
    0035. CI 는 2026-11-23에 나눠 돌리기로 바꿨고 그 시험은 `test_run_checks_database.py`)."""
    (pytest_check,) = [check for check in CHECKS if check.id == "pytest"]
    command = pytest_check.command

    assert command[:4] == ("uv", "run", "pytest", "-q")
    assert "-n" in command
    assert command[command.index("-n") + 1] == str(pytest_workers(os.cpu_count()))


@pytest.mark.parametrize("platform", ["win32", "darwin"])
def test_리눅스가_아닌_곳의_pyright_는_리눅스_플랫폼으로_한_번_더_돈다(platform: str) -> None:
    """이 PC(윈도)의 pyright 가 초록인 시험 파일을 리눅스 CI 의 pyright 가 빨갛게
    냈다(대기열 403)."""
    checks = pyright_checks(platform)

    assert [check.id for check in checks] == ["pyright", "pyright-linux"]
    assert checks[0].command == ("uv", "run", "pyright")
    assert checks[1].command == ("uv", "run", "pyright", "--pythonplatform", "Linux")


def test_리눅스의_pyright_는_한_번만_돈다() -> None:
    """리눅스에서는 두 검사가 같아 한 번 더 돌 몫이 없다."""
    assert [check.id for check in pyright_checks("linux")] == ["pyright"]


def test_러너의_pyright_는_이_플랫폼의_검사다() -> None:
    expected = [check.id for check in pyright_checks(sys.platform)]

    assert [check.id for check in CHECKS if check.id.startswith("pyright")] == expected


def test_검사를_함께_띄운다(tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    checks = (_python("a", _waits_for(a, b)), _python("b", _waits_for(b, a)))
    out = io.BytesIO()

    code = run(checks, {}, tmp_path, out)

    assert code == 0, out.getvalue().decode()


def test_실패한_검사의_출력만_찍고_1로_끝난다(tmp_path: Path) -> None:
    checks = (
        _python("loud", "import sys; print('boom'); sys.exit(3)"),
        _python("calm", "print('quiet')"),
    )
    out = io.BytesIO()

    code = run(checks, {}, tmp_path, out)

    text = out.getvalue().decode()
    assert code == 1
    assert "boom" in text
    assert "quiet" not in text
    assert any(line.startswith("loud") and "Failed" in line for line in text.splitlines())
    assert any(line.startswith("calm") and "Passed" in line for line in text.splitlines())


def test_SKIP_에_든_검사는_띄우지_않는다(tmp_path: Path) -> None:
    mark = tmp_path / "ran"
    checks = (_python("pytest", f"import pathlib; pathlib.Path({str(mark)!r}).touch()"),)
    out = io.BytesIO()

    code = run(checks, {"SKIP": "pytest"}, tmp_path, out)

    assert code == 0
    assert not mark.exists()
    assert "Skipped" in out.getvalue().decode()


def test_명령을_찾지_못하면_실패로_알린다(tmp_path: Path) -> None:
    checks = (Check("ghost", ("agent-os-no-such-command",)),)
    out = io.BytesIO()

    code = run(checks, {}, tmp_path, out)

    assert code == 1
    assert "agent-os-no-such-command" in out.getvalue().decode()


def test_띄우지_못한_명령도_실패로_알린다(tmp_path: Path) -> None:
    """찾았지만 띄울 수 없는 파일(실행 형식이 아니다)도 traceback 이 아니라 실패 한 줄이다."""
    program = tmp_path / "not-a-program"
    program.write_bytes(b"\x00\x01 not an executable")
    program.chmod(0o755)
    out = io.BytesIO()

    code = run((Check("broken", (str(program),)),), {}, tmp_path, out)

    assert code == 1
    assert "not-a-program" in out.getvalue().decode()


def _stops_growing(path: Path, within: float) -> bool:
    """`within` 초 안에 파일이 1초 동안 자라지 않으면 참. 끝내기가 늦은 것과 끝내지 못한 것을
    가르려고, 한 번만 견주지 않고 기한까지 거듭 견준다(대기열 306)."""
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        before = path.stat().st_size
        time.sleep(1)
        if path.stat().st_size == before:
            return True
    return False


def test_시간_제한을_넘긴_검사는_손자까지_끝내고_실패로_알린다(tmp_path: Path) -> None:
    """pytest 작업 프로세스 여덟이 약 11시간 남아 커밋을 붙잡았다(대기열 333). 검사는 손자를
    띄우고 120초 잔다. 손자는 검사의 출력 파이프를 물려받은 채 0.1초마다 표지 파일을 키운다.

    제한(5초)은 부모와 손자가 뜨는 시간보다, 경과의 상한(60초)은 제한과 끝내기를 홀로 잰 시간보다
    한참 넉넉하게 둔다(tests.md).
    """
    beat = tmp_path / "beat"
    grandchild = (
        "import pathlib, time\n"
        "while True:\n"
        f"    with pathlib.Path({str(beat)!r}).open('a') as f:\n"
        "        f.write('.')\n"
        "    time.sleep(0.1)\n"
    )
    parent = (
        "import subprocess, sys, time\n"
        f"subprocess.Popen([sys.executable, '-c', {grandchild!r}])\n"
        "time.sleep(120)\n"
    )
    check = Check("stuck", (sys.executable, "-c", parent), timeout=5)
    out = io.BytesIO()
    start = time.monotonic()

    code = run((check,), {}, tmp_path, out)

    elapsed = time.monotonic() - start
    text = out.getvalue().decode()
    assert code == 1
    assert "5초 시간 제한을 넘겼다" in text
    assert elapsed < 60, f"돌아오기까지 {elapsed:.1f}초"
    assert beat.exists(), "손자가 뜨기 전에 끊었다. 손자를 끝냈는지 재지 못한다"
    assert _stops_growing(beat, within=15), "시간 제한 뒤에도 손자가 돈다"


class _InterruptingOut(io.BytesIO):
    """첫 줄을 쓰는 순간 Ctrl-C 처럼 `KeyboardInterrupt` 를 던지는 출력."""

    def write(self, data: object, /) -> int:
        raise KeyboardInterrupt


def test_기다리는_도중_Ctrl_C_가_나면_남은_검사의_손자까지_끝낸다(tmp_path: Path) -> None:
    """POSIX 에서 자식은 제 세션을 이끌어 터미널의 Ctrl-C 를 받지 못한다. 그래서 러너가 끝낸다.

    빠른 검사는 손자의 표지 파일이 생긴 뒤에 끝나고, 그 결과를 찍는 순간 Ctrl-C 가 난다. 그래서
    손자가 떴는지를 시간에 기대지 않고 안다. 멈춘 검사의 제한(45초)은 러너가 끝내지 않을 때도
    시험이 그때 돌아와 경과의 상한(30초)으로 빨개지게 하려는 것이다. 30초는 홀로 돈 이 시험의
    경과보다 한참 넉넉하다(tests.md).
    """
    beat = tmp_path / "beat"
    grandchild = (
        "import pathlib, time\n"
        "while True:\n"
        f"    with pathlib.Path({str(beat)!r}).open('a') as f:\n"
        "        f.write('.')\n"
        "    time.sleep(0.1)\n"
    )
    stuck = (
        "import subprocess, sys, time\n"
        f"subprocess.Popen([sys.executable, '-c', {grandchild!r}])\n"
        "time.sleep(120)\n"
    )
    waits = (
        "import pathlib, time\n"
        f"while not pathlib.Path({str(beat)!r}).exists():\n"
        "    time.sleep(0.1)\n"
    )
    checks = (
        Check("stuck", (sys.executable, "-c", stuck), timeout=45),
        Check("quick", (sys.executable, "-c", waits)),
    )
    start = time.monotonic()

    with pytest.raises(KeyboardInterrupt):
        run(checks, {}, tmp_path, _InterruptingOut())

    elapsed = time.monotonic() - start
    assert elapsed < 30, f"Ctrl-C 뒤 돌아오기까지 {elapsed:.1f}초"
    assert _stops_growing(beat, within=15), "Ctrl-C 뒤에도 손자가 돈다"


def test_멈춘_뒤에_띄운_검사는_곧바로_끝내고_실패로_알린다(tmp_path: Path) -> None:
    """Ctrl-C 로 `stop` 한 뒤 띄워진 검사는 `add` 가 받지 않아 띄운 스레드가 끝낸다. 남은 출력은
    `_drain` 으로 읽어, 트리를 떠난 손자가 파이프를 쥐어도 기다림이 끝난다. 그 손자는 띄운 직후
    끝내는 순서라 시험으로 만들지 못해, 여기서는 그 갈래가 120초 자는 검사를 곧바로 끝내는지만 본다.
    경과의 상한(30초)은 홀로 돈 경과보다 한참 넉넉하다(tests.md)."""
    running = Running()
    running.stop()
    check = Check("late", (sys.executable, "-c", "import time; time.sleep(120)"))
    start = time.monotonic()

    outcome = run_one(check, tmp_path, running)

    elapsed = time.monotonic() - start
    assert not outcome.passed
    assert "멈추는 중이라 띄운 검사를 곧바로 끝냈다" in outcome.output.decode()
    assert elapsed < 30, f"돌아오기까지 {elapsed:.1f}초"


def test_검사의_시간_제한은_관측_최대의_네_배_이상이다() -> None:
    """관측 최대는 agent-os 에서 xdist 전 한 프로세스 pre-commit pytest 의 1,048초다(대기열 333).
    그보다 짧으면 부하 아래의 정상 실행을 멈춘 검사로 끊는다."""
    assert CHECKS, "검사 목록이 비었다"
    assert all(check.timeout >= 4 * 1048 for check in CHECKS)


def _cli(path_dir: Path, skips: list[str]) -> subprocess.CompletedProcess[str]:
    """CLI 를 PATH 를 비운 채 부른다.

    PATH 가 빈 디렉터리라 SKIP 이 깨져도 uv 를 찾지 못해 곧바로 끝난다. 그러지 않으면 러너가
    띄운 pytest 가 이 테스트를 다시 불러 러너를 또 띄운다(변이 표를 처음 돌릴 때 그렇게 돌았다).
    """
    return subprocess.run(
        [sys.executable, str(ROOT / "tools" / "run_checks.py")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        env={**os.environ, "PATH": str(path_dir), "SKIP": ",".join(skips)},
        check=False,
    )


def test_CLI_진입점이_SKIP_으로_모든_검사를_건너뛴다(tmp_path: Path) -> None:
    """main 의 배관(검사 목록, SKIP)을 진짜 검사를 띄우지 않고 지난다."""
    process = _cli(tmp_path, [check.id for check in (*CHECKS, WEB_CHECK)])

    assert process.returncode == 0, process.stdout + process.stderr
    # PATH 가 비어 git 을 찾지 못하면 스테이징한 목록을 읽지 못해(None) 웹 검사도 목록에 든다.
    assert process.stdout.count("Skipped") == len(CHECKS) + 1


def test_CLI_진입점이_알려진_빨강을_종료_코드와_출력으로_낸다(tmp_path: Path) -> None:
    """검사 하나만 남기고 PATH 를 비우면 그 명령을 찾지 못한다. 종료 코드가 main 밖으로 나가는지
    본다."""
    target = CHECKS[-1]
    process = _cli(tmp_path, [check.id for check in (*CHECKS, WEB_CHECK) if check is not target])

    assert process.returncode == 1, process.stdout + process.stderr
    assert target.command[0] in process.stdout
    assert any(
        line.startswith(target.id) and "Failed" in line for line in process.stdout.splitlines()
    )


def test_이_저장소의_pre_commit_은_러너의_검사를_따로_등록하지_않는다() -> None:
    """같은 검사를 러너와 훅에 함께 두면 커밋마다 두 번 돈다(대기열 118과 같은 낭비).

    글자 그대로의 명령과 같은 id 만 본다. 옵션을 바꿔 적은 명령(`uv run pytest` 처럼 `-q` 를 뺀
    것)은 못 본다.
    """
    config = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    lines = [line.strip() for line in config.splitlines()]
    entries = {line.removeprefix("entry:").strip() for line in lines if line.startswith("entry:")}
    hook_ids = {line.removeprefix("- id:").strip() for line in lines if line.startswith("- id:")}

    assert "uv run python tools/run_checks.py" in entries
    assert CHECKS
    for check in (*CHECKS, WEB_CHECK):
        assert " ".join(check.command) not in entries, check.id
        assert check.id not in hook_ids, check.id


# --- 문서만 바꾼 커밋은 pytest 를 문서를 읽는 시험으로 좁힌다 -----------------------------------
# 문서만 바꾼 커밋의 pre-commit 이 전체 pytest 를 약 7분에서 21분 돌았다(대기열
# docs-only-commit-full-pytest 의 기록 434초~1292초).


@pytest.mark.parametrize(
    "path",
    [
        "CLAUDE.md",
        "GLOSSARY.md",
        "CODING_STANDARDS.md",
        "README.md",
        "docs/PRD.md",
        "docs/adr/0001-x.md",
        "docs/journal/2026-11-23-1200-x.md",
        ".scratch/plan.md",
        ".scratch/harness/issues/x.md",
        ".scratch/core/probes/facts/out.txt",
        ".scratch/core/probes/facts/out.json",
        ".scratch/search-eval/probes/report.tsv",
        ".scratch/search-eval/probes/report.csv",
        ".scratch/eval-screen/design/run.dc.html",
        ".scratch/eval-screen/design/screens/run.dc.html",
        ".scratch/eval-screen/design/canvas.json",
    ],
)
def test_문서_범위_안의_경로는_문서다(path: str) -> None:
    assert is_doc_path(path)


@pytest.mark.parametrize(
    "path",
    [
        "src/rag_engine/main.py",
        "tests/test_plan_status.py",
        "tools/run_checks.py",
        "pyproject.toml",
        "uv.lock",
        ".github/workflows/ci.yml",
        ".claude/rules/tests.md",
        ".claude/skills/retro/SKILL.md",
        ".pre-commit-config.yaml",
        "evals/public-docs/a.md",
        "deploy/standalone/README.md",
        "docs/diagram.png",
        "docs/data.json",
        ".scratch/core/probes/facts/run.py",
        ".scratch/core/probes/facts/run.sh",
        ".scratch/core/probes/x_mutations.toml",
        ".scratch/core/probes/facts/a.yml",
        ".scratch/eval-screen/design/run.html",
        ".scratch/eval-screen/design/run.dc.html.py",
        ".scratch/eval-screen/design/run-dc.html",
        ".scratch/eval-screen/design/support.js",
        ".scratch/eval-screen/probes/run.dc.html",
        ".scratch/eval-screen/run.dc.html",
        ".scratch/design/run.dc.html",
        ".scratch/eval-screen/probes/design/run.dc.html",
        "docs/.scratch/eval-screen/design/run.dc.html",
        "docs/design/run.dc.html",
        "docs/eval-screen/design/run.dc.html",
        "web/apps/design/run.dc.html",
        "src/notes.md",
        "tests/notes.md",
        "web/README.md",
        "docs",
        "",
    ],
)
def test_문서_범위_밖의_경로는_문서가_아니다(path: str) -> None:
    """같은 확장자라도 자리가 다르면 시험이 읽는 파일일 수 있다. `docs/` 아래의 `.json` 은 문서
    범위가 아니고, `.scratch/` 아래에서만 프로브 출력(`.txt` `.json` `.tsv` `.csv`)을 문서로
    센다. 화면 그림(`.dc.html`)은 기능의 디자인 폴더(`.scratch/<기능>/design/`) 아래에서만
    문서다."""
    assert not is_doc_path(path)


def test_스테이징한_경로가_전부_문서일_때만_문서만_바꾼_커밋이다() -> None:
    assert docs_only(["docs/PRD.md", ".scratch/plan.md"])
    assert docs_only([".scratch/eval-screen/design/run.dc.html", "docs/journal/a.md"])
    assert not docs_only([".scratch/eval-screen/design/run.dc.html", "tools/run_checks.py"])
    assert not docs_only(["docs/PRD.md", "src/rag_engine/main.py"])
    assert not docs_only(["tools/run_checks.py"])


def test_스테이징한_경로가_없으면_문서만_바꾼_커밋이_아니다() -> None:
    """빈 목록은 `all([])` 이 참이라, 막지 않으면 빈 커밋이 좁힌 시험으로 지난다."""
    assert not docs_only([])


def _pytest_검사(checks: tuple[Check, ...]) -> Check:
    (found,) = [check for check in checks if check.id == "pytest"]
    return found


def test_문서만_바꾼_커밋은_pytest_를_문서_시험으로만_좁힌다() -> None:
    command = _pytest_검사(checks_for(["docs/PRD.md"])).command

    assert command[:4] == ("uv", "run", "pytest", "-q")
    assert command[4:] == DOC_STATE_TESTS
    assert "-n" not in command


def test_pytest_밖의_검사는_문서만_바꾼_커밋에서도_그대로다() -> None:
    narrowed = checks_for(["docs/PRD.md"])

    assert [check.id for check in narrowed] == [check.id for check in CHECKS]
    assert [check for check in narrowed if check.id != "pytest"] == [
        check for check in CHECKS if check.id != "pytest"
    ]


def test_좁힌_pytest_는_전체_pytest_보다_짧은_시간_제한을_둔다() -> None:
    """처음 남긴 넷을 손으로 돌려 24~165초였고 뒤에 더한 둘은 1초가 안 걸렸다. 멈추면 전체 pytest 의
    시간 제한을 기다리지 않는다."""
    assert _pytest_검사(checks_for(["docs/PRD.md"])).timeout < _pytest_검사(CHECKS).timeout


@pytest.mark.parametrize(
    "staged",
    [[], ["src/rag_engine/main.py"], ["docs/PRD.md", "tools/run_checks.py"]],
    ids=["빈_목록", "코드", "문서와_코드"],
)
def test_문서만_바꾼_커밋이_아니면_전체_pytest_를_돈다(staged: list[str]) -> None:
    assert checks_for(staged) == CHECKS


def test_읽지_못한_목록은_좁히지_않고_웹_검사까지_돈다() -> None:
    """무엇이 바뀌는지 모르면 문서만 바꾼 커밋이라고도, 파이썬만 바꾼 커밋이라고도 하지 않는다."""
    assert checks_for(None) == (*CHECKS, WEB_CHECK)


# --- 웹 검사는 `web/` 아래나 `openapi.json` 이 든 커밋에서만 돈다 ---------------------------------
# 파이썬만 고친 커밋이 Node 를 기다리지 않게 한다(admin 명세 "CI와 커밋 훅", ADR 0026).


def test_웹_검사는_web_워크스페이스의_verify_를_친다() -> None:
    assert WEB_CHECK.id == "web"
    assert WEB_CHECK.command == ("pnpm", "-C", "web", "verify")
    assert WEB_CHECK not in CHECKS


@pytest.mark.parametrize(
    "path",
    [
        "web/apps/admin/app/page.tsx",
        "web/packages/ui/src/index.ts",
        "web/pnpm-lock.yaml",
        "web/package.json",
        "openapi.json",
    ],
)
def test_웹_아래의_파일이나_계약_파일이_든_커밋은_웹_검사가_필요하다(path: str) -> None:
    assert needs_web([path])
    assert needs_web(["src/rag_engine/main.py", path])


@pytest.mark.parametrize(
    "paths",
    [
        [],
        ["src/rag_engine/main.py"],
        ["docs/PRD.md"],
        ["tools/run_checks.py", "tests/tools/test_run_checks.py"],
        ["webhook/x.py"],
        ["docs/web/notes.md"],
        ["openapi.json.bak"],
        ["src/openapi.json"],
    ],
    ids=[
        "빈_목록",
        "코드",
        "문서",
        "도구와_시험",
        "이름만_비슷한_폴더",
        "중간의_web",
        "접미",
        "다른_자리",
    ],
)
def test_그_밖의_커밋은_웹_검사가_필요하지_않다(paths: list[str]) -> None:
    assert not needs_web(paths)
    assert WEB_CHECK not in checks_for(paths)


def test_웹_파일이_든_커밋은_웹_검사를_맨_끝에_더한다() -> None:
    assert checks_for(["web/apps/admin/app/page.tsx"]) == (*CHECKS, WEB_CHECK)


def test_웹_파일과_문서가_섞인_커밋은_pytest_를_좁히지_않고_웹_검사를_더한다() -> None:
    """웹 파일은 문서 범위 밖이라 문서만 바꾼 커밋이 아니다."""
    assert checks_for(["docs/PRD.md", "web/package.json"]) == (*CHECKS, WEB_CHECK)


def test_문서만_바꾼_커밋은_시험_데이터베이스를_준비하지_않는다() -> None:
    """좁힌 시험 여섯은 데이터베이스를 쓰지 않아, Docker 가 없어도 문서 커밋을 할 수 있다."""
    assert not needs_test_database({}, ["docs/PRD.md"])


@pytest.mark.parametrize("staged", [None, [], ["src/rag_engine/main.py"]])
def test_그_밖의_커밋은_시험_데이터베이스를_준비한다(staged: list[str] | None) -> None:
    assert needs_test_database({}, staged)


def test_SKIP_pytest_면_시험_데이터베이스를_준비하지_않는다() -> None:
    assert not needs_test_database({"SKIP": "pytest"}, ["src/rag_engine/main.py"])


def test_남길_문서_시험은_파일과_시험_이름이_실제로_있다() -> None:
    """이름을 바꾸거나 지우면 좁힌 pytest 가 '시험이 없다'로 빨개지기 전에 여기서 먼저 빨개진다."""
    assert len(DOC_STATE_TESTS) == 6
    for item in DOC_STATE_TESTS:
        path, _, name = item.partition("::")
        text = (ROOT / path).read_text(encoding="utf-8")
        assert not name or f"def {name}(" in text, item


def _git(repo: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=repo,
        capture_output=True,
        check=True,
        timeout=30,
    )


def _저장소(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "base.md").write_text("처음\n", encoding="utf-8")
    _git(repo, "add", "base.md")
    _git(repo, "commit", "-q", "-m", "base")
    return repo


def test_스테이징한_경로를_읽는다(tmp_path: Path) -> None:
    repo = _저장소(tmp_path)
    (repo / "docs").mkdir()
    (repo / "docs" / "한글 문서.md").write_text("글\n", encoding="utf-8")
    (repo / "code.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "unstaged.md").write_text("안 올림\n", encoding="utf-8")
    _git(repo, "add", "docs/한글 문서.md", "code.py")

    assert sorted(staged_paths(repo) or []) == ["code.py", "docs/한글 문서.md"]


def test_이름을_바꾼_파일은_옛_경로와_새_경로를_모두_읽는다(tmp_path: Path) -> None:
    """코드 파일을 문서 경로로 옮기는 커밋이 새 경로만 보여 문서만 바꾼 커밋으로 읽히지 않게
    한다."""
    repo = _저장소(tmp_path)
    (repo / "mod.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", "mod.py")
    _git(repo, "commit", "-q", "-m", "code")
    (repo / "docs").mkdir()
    _git(repo, "mv", "mod.py", "docs/mod.md")

    paths = staged_paths(repo)

    assert paths is not None
    assert sorted(paths) == ["docs/mod.md", "mod.py"]
    assert not docs_only(paths)


def test_지운_파일도_스테이징한_경로로_읽는다(tmp_path: Path) -> None:
    repo = _저장소(tmp_path)
    (repo / "mod.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", "mod.py")
    _git(repo, "commit", "-q", "-m", "code")
    _git(repo, "rm", "-q", "mod.py")

    assert staged_paths(repo) == ["mod.py"]


def test_코드를_커밋한_뒤_문서만_스테이징하면_문서만으로_읽힌다(tmp_path: Path) -> None:
    """`git commit --amend` 의 한계를 고정한다. `--cached` 는 옛 HEAD 와 색인의 차이만 읽어서,
    코드가 든 커밋을 고치며 문서만 스테이징하면 완성되는 커밋에 코드가 있어도 문서만으로 읽힌다."""
    repo = _저장소(tmp_path)
    (repo / "mod.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", "mod.py")
    _git(repo, "commit", "-q", "-m", "code")
    (repo / "docs").mkdir()
    (repo / "docs" / "note.md").write_text("글\n", encoding="utf-8")
    _git(repo, "add", "docs/note.md")

    assert docs_only(staged_paths(repo))


def test_스테이징한_것이_없으면_빈_목록이다(tmp_path: Path) -> None:
    assert staged_paths(_저장소(tmp_path)) == []


def test_저장소가_아니면_읽지_못한다고_None_이다(tmp_path: Path) -> None:
    """읽지 못하면 전체 pytest 로 간다. 좁히는 쪽으로 틀리지 않는다."""
    assert staged_paths(tmp_path) is None


def test_git_이_없으면_읽지_못한다고_None_이다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _저장소(tmp_path)
    monkeypatch.setenv("PATH", str(tmp_path))

    assert staged_paths(repo) is None


def test_git_이_시간을_넘기면_읽지_못한다고_None_이다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _저장소(tmp_path)

    def 시간을_넘긴다(*_: object, **__: object) -> NoReturn:
        raise subprocess.TimeoutExpired("git", 30)

    monkeypatch.setattr(run_checks.subprocess, "run", 시간을_넘긴다)

    assert staged_paths(repo) is None


def test_읽지_못한_목록은_문서만_바꾼_커밋이_아니다() -> None:
    assert not docs_only(None)


def _main_을_돌린다(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    staged: list[str] | None,
    skip: str = "",
) -> tuple[tuple[Check, ...], list[str], str]:
    """검사는 띄우지 않고 main 의 배관만 지난다. 러너가 받은 검사 목록, 데이터베이스를 준비한 횟수,
    찍은 글을 돌려준다."""
    prepared: list[str] = []
    ran: list[tuple[Check, ...]] = []

    def 스테이징한_경로(_: Path) -> list[str] | None:
        return staged

    def 데이터베이스를_준비한다(*_: object) -> str:
        prepared.append("준비")
        return "postgresql://ready/x"

    def 검사를_기록한다(checks: Sequence[Check], *_: object) -> int:
        ran.append(tuple(checks))
        return 0

    monkeypatch.setenv("SKIP", skip)
    monkeypatch.setenv("RAG_TEST_DATABASE_URL", "postgresql://before/x")
    monkeypatch.setattr(run_checks, "staged_paths", 스테이징한_경로)
    monkeypatch.setattr(run_checks, "prepare_test_database", 데이터베이스를_준비한다)
    monkeypatch.setattr(run_checks, "run", 검사를_기록한다)

    assert run_checks.main() == 0
    return ran[0], prepared, capsys.readouterr().out


def test_main_은_문서만_바꾼_커밋에서_좁힌_검사를_돌리고_데이터베이스를_준비하지_않는다(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    ran, prepared, out = _main_을_돌린다(monkeypatch, capsys, ["docs/PRD.md"])

    assert ran == checks_for(["docs/PRD.md"])
    assert prepared == []
    assert "docs-only" in out


@pytest.mark.parametrize(
    ("staged", "expected"),
    [(None, (*CHECKS, WEB_CHECK)), (["src/rag_engine/main.py"], CHECKS)],
    ids=["읽지_못함", "코드"],
)
def test_main_은_문서만_바꾼_커밋이_아니면_전체_검사를_돌리고_데이터베이스를_준비한다(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    staged: list[str] | None,
    expected: tuple[Check, ...],
) -> None:
    ran, prepared, out = _main_을_돌린다(monkeypatch, capsys, staged)

    assert ran == expected
    assert prepared == ["준비"]
    assert "docs-only" not in out


def test_main_은_SKIP_pytest_면_문서만_바꾼_커밋이어도_좁혔다고_찍지_않는다(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _, prepared, out = _main_을_돌린다(monkeypatch, capsys, ["docs/PRD.md"], skip="pytest")

    assert prepared == []
    assert "docs-only" not in out
