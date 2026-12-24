"""`tools/ci_scope.py` 의 시험. 문서만 바꾼 PR 의 CI 에서 오래 걸리는 시험을 좁힐지 가른다(하네스
티켓 skip-repeated-full-tests).

판정 함수는 순수하다. 이벤트 이름, PR 이 갈 브랜치, 바뀐 경로 목록만 보고 답한다. 확실히 dev 로 가는
문서만의 PR 이라고 읽힐 때만 좁히고, 나머지는 모두 전체를 돈다. 바뀐 경로를 git 에서 읽는 일은 진짜
저장소로 보고, CI 가 부르는 진입점은 subprocess 로 실제로 부른다. `ci.yml` 이 그 답을 어디에
쓰는지는 워크플로의 글로 본다.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from tools.ci_scope import CI_DOC_TESTS, decide, main
from tools.run_checks import DOC_STATE_TESTS

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "ci_scope.py"
WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
_IDENTITY = ("-c", "user.name=t", "-c", "user.email=t@example.com")
_FULL = "if: needs.scope.outputs.docs_only != 'true'"
_NARROW = "if: needs.scope.outputs.docs_only == 'true'"


# --- 판정 ---------------------------------------------------------------------------------


def _전체를_돈다(event: str, base: str, changed: list[str] | None) -> None:
    narrowed, reason = decide(event, base, changed)
    assert not narrowed, f"좁혔다: {reason}"


def test_dev_로_가는_문서만의_PR_은_좁힌다() -> None:
    assert decide("pull_request", "dev", ["docs/PRD.md", ".scratch/plan.md", "CLAUDE.md"])[0]


@pytest.mark.parametrize(
    "path",
    [
        "src/rag_engine/main.py",
        "tests/test_plan_status.py",
        "tools/ci_scope.py",
        ".github/workflows/ci.yml",
        ".claude/skills/implement/SKILL.md",
        "web/README.md",
        "deploy/standalone/README.md",
        ".scratch/core/probes/facts/run.py",
    ],
)
def test_문서가_아닌_파일이_하나라도_섞이면_전체를_돈다(path: str) -> None:
    _전체를_돈다("pull_request", "dev", ["docs/PRD.md", path])


@pytest.mark.parametrize("changed", [None, []], ids=["읽지_못함", "빈_목록"])
def test_바뀐_경로를_모르면_전체를_돈다(changed: list[str] | None) -> None:
    _전체를_돈다("pull_request", "dev", changed)


@pytest.mark.parametrize("base", ["main", "", "feature/x", "refs/heads/dev", "DEV"])
def test_dev_로_가는_PR_이_아니면_문서만_바꿔도_전체를_돈다(base: str) -> None:
    _전체를_돈다("pull_request", base, ["docs/PRD.md"])


@pytest.mark.parametrize("event", ["push", "workflow_dispatch", "schedule", ""])
def test_PR_이_아닌_실행은_문서만_바꿔도_전체를_돈다(event: str) -> None:
    """병합 뒤의 dev 푸시가 전체를 돌아야, 좁힌 PR 이 놓친 시험이 거기서 드러난다."""
    _전체를_돈다(event, "dev", ["docs/PRD.md"])


# --- 좁힌 PR 이 도는 시험 -------------------------------------------------------------------


def test_좁힌_PR_은_커밋_때의_문서_시험에_다른_훅이_보던_시험을_더해_돈다() -> None:
    """커밋 때는 표, 줄 구분 문자, 인용을 pre-commit 의 다른 훅이 본다. CI 는 pytest 로만 본다."""
    wanted = (
        *DOC_STATE_TESTS,
        "tests/tools/test_check_md_tables.py::test_이_저장소의_표는_전부_GFM_에서_깨지지_않는다",
        "tests/tools/test_check_line_separators.py"
        "::test_이_저장소의_추적_파일에_날것_줄_구분_문자가_없다",
        "tests/tools/test_check_quotes.py::test_CLI_진입점이_알려진_빨강을_출력한다",
        "tests/tools/test_check_quotes.py::test_CLI_는_경고가_없어도_본_인용_수를_출력한다",
    )

    missing = [node for node in wanted if node not in CI_DOC_TESTS]
    assert not missing, f"빠진 시험 {len(missing)}개: {missing}"
    assert wanted == CI_DOC_TESTS


def test_좁힌_PR_이_도는_시험은_모두_있다() -> None:
    for node in CI_DOC_TESTS:
        file, _, name = node.partition("::")
        text = (ROOT / file).read_text(encoding="utf-8")
        assert not name or f"def {name}(" in text, node


# --- 진입점 --------------------------------------------------------------------------------


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *_IDENTITY, "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
        encoding="utf-8",
        timeout=120,
    )
    return result.stdout.strip()


def _커밋한다(repo: Path, message: str) -> str:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _저장소(tmp_path: Path) -> tuple[Path, str]:
    """코드 하나와 문서 하나가 든 저장소와 그 첫 커밋."""
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "docs").mkdir()
    (repo / "src" / "a.py").write_text("x = 1\n" * 40, encoding="utf-8")
    (repo / "docs" / "a.md").write_text("처음\n", encoding="utf-8")
    _git(tmp_path, "init", "-q", "-b", "dev", str(repo))
    return repo, _커밋한다(repo, "base")


def _부른다(repo: Path, *args: str, **extra: str) -> subprocess.CompletedProcess[str]:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GITHUB_")}
    env.update(extra, PYTHONUTF8="1")
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )


def _PR_로_부른다(repo: Path, base: str, head: str, out: Path) -> tuple[str, str]:
    """`GITHUB_OUTPUT` 에 쓴 글과, 이유가 실린 표준 출력."""
    result = _부른다(
        repo,
        GITHUB_EVENT_NAME="pull_request",
        PR_BASE_REF="dev",
        PR_BASE_SHA=base,
        PR_HEAD_SHA=head,
        GITHUB_OUTPUT=str(out),
    )
    assert result.returncode == 0, result.stderr
    written = out.read_text(encoding="utf-8")
    assert written.strip() in result.stdout
    return written, result.stdout


def test_진입점은_문서만_바꾼_PR_에서_true_를_쓴다(tmp_path: Path) -> None:
    repo, base = _저장소(tmp_path)
    (repo / "docs" / "한글 이름.md").write_text("새 글\n", encoding="utf-8")
    head = _커밋한다(repo, "docs")

    written, printed = _PR_로_부른다(repo, base, head, tmp_path / "out")

    assert written == "docs_only=true\n"
    assert "문서만 바뀌었다(바뀐 파일 1개)" in printed


def test_진입점은_앞_커밋이_코드를_바꿨으면_마지막_커밋이_문서만이어도_false_를_쓴다(
    tmp_path: Path,
) -> None:
    repo, base = _저장소(tmp_path)
    (repo / "src" / "a.py").write_text("x = 2\n" * 40, encoding="utf-8")
    _커밋한다(repo, "src")
    (repo / "docs" / "a.md").write_text("다음\n", encoding="utf-8")
    head = _커밋한다(repo, "docs")

    written, printed = _PR_로_부른다(repo, base, head, tmp_path / "out")

    assert written == "docs_only=false\n"
    assert "문서가 아닌 파일이 바뀌어" in printed


def test_진입점은_코드를_문서_이름으로_옮긴_PR_에서_false_를_쓴다(tmp_path: Path) -> None:
    repo, base = _저장소(tmp_path)
    _git(repo, "mv", "src/a.py", "docs/b.md")
    head = _커밋한다(repo, "mv")

    written, printed = _PR_로_부른다(repo, base, head, tmp_path / "out")

    assert written == "docs_only=false\n"
    assert "문서가 아닌 파일이 바뀌어" in printed


def test_진입점은_base_커밋을_찾지_못하면_false_를_쓴다(tmp_path: Path) -> None:
    repo, _ = _저장소(tmp_path)
    head = _git(repo, "rev-parse", "HEAD")

    written, printed = _PR_로_부른다(repo, "0" * 40, head, tmp_path / "out")

    assert written == "docs_only=false\n"
    assert "바뀐 경로를 읽지 못했거나" in printed


def test_main_은_푸시에서_false_를_쓴다(tmp_path: Path) -> None:
    out = tmp_path / "out"
    env = {"GITHUB_EVENT_NAME": "push", "GITHUB_OUTPUT": str(out)}

    assert main([], env=env, repo=tmp_path) == 0
    assert out.read_text(encoding="utf-8") == "docs_only=false\n"


def test_진입점은_좁힌_PR_이_돌_시험을_한_줄에_하나씩_낸다(tmp_path: Path) -> None:
    result = _부른다(tmp_path, "--doc-tests")

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == list(CI_DOC_TESTS)


# --- ci.yml 이 그 답을 쓰는 자리 ---------------------------------------------------------------


def _잡(name: str) -> str:
    """`ci.yml` 의 잡 하나의 글. 두 칸 이하로 들여 쓴 다음 줄(빈 줄과 주석 줄은 빼고) 앞에서
    끝난다."""
    match = re.search(
        rf"^  {re.escape(name)}:\n(.*?)(?=^ {{0,2}}[^\s#]|\Z)",
        WORKFLOW.read_text(encoding="utf-8"),
        re.DOTALL | re.MULTILINE,
    )
    assert match is not None, f"{name} 잡을 찾지 못했다"
    return match.group(1)


def _스텝(job: str, command: str) -> str:
    """잡에서 `command` 를 도는 스텝 하나의 글(주석 줄은 뺀다)."""
    lines = [line for line in _잡(job).splitlines() if not line.lstrip().startswith("#")]
    steps = re.split(r"^      - ", "\n".join(lines), flags=re.MULTILINE)[1:]
    found = [step for step in steps if command in step]
    assert len(found) == 1, f"{job} 잡에서 `{command}` 스텝이 하나가 아니다: {found}"
    return found[0]


@pytest.mark.parametrize(
    ("job", "command"),
    [
        ("python", "uv run pytest -q -n auto"),
        ("visual", "pnpm install --frozen-lockfile"),
        ("visual", "build-storybook"),
        ("visual", "playwright test -c visual/playwright.config.ts"),
    ],
)
def test_오래_걸리는_스텝은_문서만의_PR_이_아닐_때_돈다(job: str, command: str) -> None:
    """`!= 'true'` 라 판정이 비어 있으면 돈다. `== 'false'` 로 쓰면 빈 답에서 조용히 건너뛴다."""
    step = _스텝(job, command)

    assert _FULL in step, f"{job} 잡의 `{command}` 에 조건이 없다: {step}"


def test_스토리_시험은_설치를_건너뛰면_함께_건너뛴다() -> None:
    assert "steps.install.outcome == 'success'" in _스텝("visual", "pnpm test:storybook")


def test_문서만의_PR_은_python_잡에서_문서_시험을_돈다() -> None:
    step = _스텝("python", "tools/ci_scope.py --doc-tests")

    assert _NARROW in step
    assert "| xargs uv run pytest -q" in step


@pytest.mark.parametrize(
    "command",
    [
        "uv run ruff check .",
        "uv run pyright",
        "uv run lint-imports",
        "uv run python tools/check_instructions.py",
        "uv run python tools/run_hooks.py",
        "uv run zizmor",
    ],
)
def test_짧은_검사는_문서만의_PR_에서도_돈다(command: str) -> None:
    assert "docs_only" not in _스텝("python", command)


@pytest.mark.parametrize("job", ["python", "visual"])
def test_좁히는_잡은_판정_잡을_기다리고_건너뛰지_않는다(job: str) -> None:
    """잡에 `if` 를 달아 건너뛰면 필수 검사 verify 가 빨강으로 센다. 스텝만 건너뛴다."""
    text = _잡(job)

    assert re.search(r"^    needs: \[scope\]$", text, re.MULTILINE)
    assert not re.search(r"^    if:", text, re.MULTILINE)


def test_판정_잡은_답을_내보내고_필수_검사에_든다() -> None:
    scope = _잡("scope")
    needs = re.search(r"^    needs: \[(.*)\]$", _잡("verify"), re.MULTILINE)

    assert "docs_only: ${{ steps.scope.outputs.docs_only }}" in scope
    assert "fetch-depth: 0" in scope
    assert "PR_BASE_REF: ${{ github.base_ref }}" in scope
    assert needs is not None
    assert "scope" in needs[1].split(", "), f"verify 가 기다리는 잡: {needs[1]}"
