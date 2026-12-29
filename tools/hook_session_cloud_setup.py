"""SessionStart 훅(startup|resume|clear|fork). 클라우드 세션이면 커밋과 검사가 돌 준비를 맞춘다.

claude.ai 의 클라우드 세션은 새 컨테이너에서 시작한다. 거기에는 커밋 전 검사를 부르는 git 훅이 없고,
기본 Node 가 `web/` 이 요구하는 것보다 낮고, 클론에 최근 커밋만 있고, `origin/HEAD` 가 없고, Docker
데몬이 꺼져 있다. 세션마다 손으로 맞추다가 첫 커밋이 검사 없이 만들어지고, 데몬이 시간 제한에
꺼지고, 내장 `/security-review` 의 첫 명령이 실패했다(대기열 `cloud-session-manual-setup`, 24회차).
본보기는 agent-os 의 `tools/hook_session_web_deps.py` 이고, 그 가운데 옮기지 않은 단계와 까닭은
harness 티켓 `cloud-session-setup-hook` 이 적는다.

준비는 이 차례로 돈다(`plan`). 단계마다 프로젝트 루트에 그 준비가 필요한 파일이 있을 때만 한다.

1. 커밋 훅(`.pre-commit-config.yaml`). `uv run --directory <루트> pre-commit install`. 등록의
   `--no-sync` 가 만든 빈 `.venv` 도 이때 채워진다. 이것이 빠진 커밋은 조용히 만들어지므로 먼저
   한다.
2. Node(`web/package.json` 의 `engines.node`). 지금 `node` 가 맞지 않으면 이미지의
   `/opt/node<주 번호>/bin` 을 `PATH` 앞에 두는 줄을 `CLAUDE_ENV_FILE` 에 덧붙인다. 그 파일은 뒤의
   Bash 명령마다 먼저 돈다(공식 hooks 문서의 "Persist environment variables", 2026-12-28 읽음).
3. 전체 기록(`.git`). 얕은 클론이면 `git fetch --unshallow origin`. 최근 커밋만 있으면 한 브랜치가
   다른 브랜치를 품었는지의 판정이 틀린다. `next-session` 결정표의 `git merge-base --is-ancestor
   origin/main origin/dev` 가 합칠 것이 없는데도 1 로 끝나 "운영에서 개발로 합치기" 줄이 맞는 것으로
   나왔다(harness 티켓 `cloud-next-session`).
4. `origin/HEAD`(`.git`). 없으면 `git remote set-head origin --auto` 가 원격에 기본 브랜치를 물어
   맞춘다. 클라우드의 클론은 시작한 브랜치 하나만 받아, 다른 브랜치에서 시작한 세션에는 `origin/dev`
   가 없고 이 명령이 실패한다. 그때는 `git fetch origin` 뒤에 한 번 더 한다.
5. Docker(`compose.test.yml`). `docker info` 가 답하지 않으면 `dockerd` 를 훅과 다른 세션으로 띄우고
   답할 때까지 기다린다. 시험 데이터베이스 컨테이너는 검사 러너(`tools/run_checks.py`)가 띄운다.

환경 변수 `CLAUDE_CODE_REMOTE` 가 `true` 이고 페이로드의 `source` 가 `SOURCES` 일 때만 돈다.
`/clear` 와 fork 는 새 세션이라 `CLAUDE_ENV_FILE` 에 적은 줄이 이어지지 않는다고 보고 다시 적는다
(재지 않은 어림이다). compact 는 같은 세션이라 뺐다. 이미 맞은 준비는 확인만 하고 지나가고, 커밋
훅만 깔려 있어도 다시 깐다(pre-commit 이 같은 파일을 다시 쓴다).

모두 성공하면 아무것도 내지 않는다. 실패한 단계가 있으면 나머지 단계를 마저 돈 뒤, 모델에게는
단계마다 까닭과 손으로 칠 명령을(`additionalContext`), 사용자에게는 손으로 칠 명령을
(`systemMessage`) 알리고 0 으로 끝난다. SessionStart 는 종료 코드로 세션을 막지 못한다(같은 문서).

까닭에는 명령의 출력 끝이 든다. git 은 비밀번호를 묻지 못하면 주소의 사용자 이름을, 원격에 닿지
못하면 주소의 물음표 뒤를 그대로 말한다. 거기에 토큰을 적은 원격이 있을 수 있어 둘 다 가리고 준다.

터미널 세션을 시작하거나 `/clear` 를 치면 첫 프롬프트는 이 훅이 끝난 뒤에 간다(같은 문서). 클라우드
세션도 그랬다(2026-12-29 새 세션 하나에서 봤다). 단계들은 `TIMEOUT_SECONDS` 하나를 나눠 쓴다. 등록의
`timeout` 이 먼저 오면 Claude Code 가 훅을 끊어 아무것도 알리지 못하므로 그보다 짧다.

못 보는 것:
- 저장소를 여럿 연 클라우드 세션과 프로젝트의 클라우드 스레드. 저장소의 `.claude/settings.json` 에
  적은 훅을 싣지 않는다(공식 cloud-environments 문서, 2026-12-28 읽음). 거기서는 손으로 맞춘다.
- `engines.node` 가 `>=<주 번호>` 로 시작하지 않는 꼴(`^24.2`)과 위쪽 한계(`<25`). 앞의 것은 Node
  단계가 알림 없이 빠지고(이 저장소의 계획에 모든 단계가 있는지는 시험이 본다), 뒤의 것은 주
  번호가 같은지로 대신 본다.
- 이어서 한 세션이 앞서 적은 `CLAUDE_ENV_FILE` 의 줄. 훅은 제 환경의 `node` 만 보므로 같은 줄을 또
  적을 수 있다. `PATH` 앞에 같은 폴더가 부른 만큼 올 뿐이다.
- 이미 있는 `origin/HEAD` 가 원격의 지금 기본 브랜치와 다른 것. 원격이 답하지 않을 때의 거짓 알림을
  피하려고, 있으면 묻지 않는다.
- 이미 답하는 데몬이 누구의 것인지. 시간 제한이 있는 백그라운드 작업으로 띄운 데몬도 그대로 둔다.
- 주소 밖에 적힌 비밀. 명령이 토큰을 주소가 아닌 글로 말하면 까닭에 그대로 실린다.
- 시간 제한에 끊은 명령이 띄운 프로세스. 끊는 것은 바로 띄운 것 하나라, 그것이 띄운 것은 뒤에서
  마저 돌 수 있다.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple, TypedDict, TypeGuard

SOURCES = frozenset({"startup", "resume", "clear", "fork"})
# 등록의 timeout(300초)보다 짧다. 시험이 대조한다.
TIMEOUT_SECONDS = 240.0
MIN_STEP_SECONDS = 1.0
TAIL_LINES = 20
# 셸의 환경 변수는 Bash 호출 사이에 남지 않는다.
SAME_CALL = " && <커밋이나 검증 명령>"

GIT_HOOKS_LABEL = "커밋 훅 설치"
FULL_HISTORY_LABEL = "전체 기록 받기"
ORIGIN_HEAD_LABEL = "origin/HEAD 맞추기"
DOCKER_LABEL = "Docker 데몬 띄우기"

NODE_HOMES = Path("/opt")  # 클라우드 이미지는 `/opt/node<주 번호>/bin` 에 Node 를 둔다.
NODE_SECONDS = 10.0
# 원격에 묻는 두 단계의 제한. 원격이 답하지 않아도 Docker 의 몫을 남긴다.
HISTORY_SECONDS = 60.0
ORIGIN_SECONDS = 60.0
DOCKER_WAIT_SECONDS = 60.0
# 우리가 띄운 것이 끝난 뒤, 먼저 뜨던 다른 데몬을 기다리는 시간.
OTHER_DAEMON_SECONDS = 10.0
DOCKER_INFO_SECONDS = 10.0
DOCKER_POLL_SECONDS = 0.5

type NodeVersion = tuple[int, int]


class Failure(NamedTuple):
    what: str
    reason: str
    command: str  # 손으로 칠 명령


@dataclass(frozen=True)
class Step:
    """준비 하나. `run(시간 제한)` 이 성공하면 None, 실패하면 까닭이다."""

    what: str
    command: str
    run: Callable[[float], str | None]


class HookPayload(TypedDict, total=False):
    """Claude Code 가 stdin 으로 주는 SessionStart 입력 가운데 이 훅이 읽는 부분."""

    source: str
    cwd: str


class _Specific(TypedDict):
    hookEventName: str
    additionalContext: str


class HookOutput(TypedDict):
    hookSpecificOutput: _Specific
    systemMessage: str


def applies(remote: str | None, source: str | None) -> bool:
    """클라우드 세션이 새로 시작하거나 이어질 때만 참이다."""
    return remote == "true" and source in SOURCES


def project_root(project_dir: str | None, cwd: str | None) -> Path:
    """준비할 저장소의 루트. `CLAUDE_PROJECT_DIR`, 페이로드의 `cwd`, 지금 폴더 차례다."""
    return Path(project_dir or cwd or os.getcwd())


def _hide_url_secrets(text: str) -> str:
    """주소의 사용자 정보(`//` 와 `@` 사이)와 물음표 뒤를 가린다."""
    text = re.sub(r"(://)[^\s/'\"?]+@", r"\1***@", text)
    return re.sub(r"(://[^\s'\"?]+\?)[^\s'\"]+", r"\1***", text)


def _tail(text: str) -> str:
    return "\n".join(text.splitlines()[-TAIL_LINES:])


def _output(argv: list[str], timeout: float) -> tuple[str | None, str]:
    """`argv` 를 띄운다. 까닭(성공하면 None)과 출력이다. 묻는 화면에서 멈추지 않게 입력을 닫는다."""
    try:
        process = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            check=False,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
    except subprocess.TimeoutExpired as error:
        said: bytes | None = error.stdout
        text = (said or b"").decode("utf-8", "replace")
        return f"{timeout:g}초 안에 끝나지 않았다\n{_tail(text)}", text
    except OSError as error:
        return f"{argv[0]} 를 띄우지 못했다: {error}", ""
    text = process.stdout.decode("utf-8", "replace")
    if process.returncode == 0:
        return None, text
    return f"종료 코드 {process.returncode}\n{_tail(text)}", text


def _run(argv: list[str], timeout: float) -> str | None:
    """`argv` 를 띄운다. 성공하면 None, 아니면 까닭이다."""
    return _output(argv, timeout)[0]


# --- 커밋 훅 ---------------------------------------------------------------------------------


def _git_hooks_args(root: Path) -> list[str]:
    """pre-commit 은 지금 폴더의 저장소에 깔므로 uv 가 `--directory` 로 루트에 옮겨 띄운다."""
    return ["run", "--directory", str(root), "pre-commit", "install"]


def git_hooks_command(root: Path) -> str:
    return shlex.join(["uv", *_git_hooks_args(root)])


def install_git_hooks(uv: list[str], root: Path, timeout: float) -> str | None:
    return _run([*uv, *_git_hooks_args(root)], timeout)


# --- Node ------------------------------------------------------------------------------------


def _is_object(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def required_node(root: Path) -> NodeVersion | None:
    """`web/package.json` 의 `engines.node`(`>=24.2 <25`)가 요구하는 가장 낮은 판의 주 번호와 부
    번호. 파일이 없거나 읽지 못하면 None 이다."""
    try:
        manifest: object = json.loads((root / "web" / "package.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    engines = manifest.get("engines") if _is_object(manifest) else None
    wanted = engines.get("node") if _is_object(engines) else None
    found = re.match(r"\s*>=\s*(\d+)(?:\.(\d+))?", wanted) if isinstance(wanted, str) else None
    return None if found is None else (int(found[1]), int(found[2] or 0))


def node_version(node: list[str], timeout: float) -> NodeVersion | None:
    """`node --version` 이 말하는 주 번호와 부 번호. 묻지 못하면 None 이다."""
    reason, text = _output([*node, "--version"], timeout)
    found = re.match(r"v(\d+)\.(\d+)\.", text)
    return None if reason is not None or found is None else (int(found[1]), int(found[2]))


def node_label(major: int) -> str:
    return f"Node {major} 고르기"


def _path_line(folder: Path) -> str:
    return f'export PATH={shlex.quote(folder.as_posix())}:"$PATH"'


def node_command(major: int) -> str:
    return _path_line(NODE_HOMES / f"node{major}" / "bin") + SAME_CALL


def ensure_node(
    wanted: NodeVersion,
    homes: Path,
    env_file: str | None,
    version_of: Callable[[str], NodeVersion | None],
) -> str | None:
    """지금 `node` 가 `wanted` 에 맞지 않으면 `homes` 의 판을 뒤의 Bash 명령의 `PATH` 앞에 둔다.
    성공하면 None, 아니면 까닭이다."""

    def fits(version: NodeVersion | None) -> bool:
        return version is not None and version[0] == wanted[0] and version >= wanted

    def said(version: NodeVersion | None) -> str:
        return "없음" if version is None else f"{version[0]}.{version[1]}"

    now = version_of("node")
    if fits(now):
        return None
    folder = homes / f"node{wanted[0]}" / "bin"
    there = version_of(str(folder / "node"))
    if not fits(there):
        found = f"지금 판: {said(now)}, {folder / 'node'}: {said(there)}"
        first = f"맞는 판을 {folder.parent} 에 먼저 깔아야 이 명령이 듣는다"
        return f"{said(wanted)} 이상이 필요하다. {found}. {first}"
    if not env_file:
        return "CLAUDE_ENV_FILE 이 없어 뒤의 명령에 넘기지 못한다"
    try:
        with open(env_file, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(_path_line(folder) + "\n")
    except OSError as error:
        return f"{env_file} 에 적지 못했다: {error}"
    return None


# --- 전체 기록 -------------------------------------------------------------------------------

_IS_SHALLOW = ("rev-parse", "--is-shallow-repository")
_UNSHALLOW = ("fetch", "--unshallow", "origin")


def full_history_command(root: Path) -> str:
    return shlex.join(["git", "-C", str(root), *_UNSHALLOW])


def fetch_full_history(git: list[str], root: Path, timeout: float) -> str | None:
    """얕은 클론이면 전체 기록을 받는다. 성공하면 None, 아니면 까닭이다.

    시간 제한에 끊긴 git 은 `.git/shallow.lock` 을 남기고, 그것이 있는 동안은 손으로 친 같은 명령도
    실패한다. 다른 git 이 쥔 잠금과 가를 수 없어 지우지 않고 까닭에 적는다."""
    limit = min(timeout, HISTORY_SECONDS)
    at = [*git, "-C", str(root)]
    reason, said = _output([*at, *_IS_SHALLOW], limit)
    if reason is not None:
        return f"git {' '.join(_IS_SHALLOW)}: {reason}"
    if "true" not in said.split():
        return None
    reason = _run([*at, *_UNSHALLOW], limit)
    if reason is None:
        return None
    lock = root / ".git" / "shallow.lock"
    left = (
        f"\n{lock} 이 남아 있는 동안은 다시 받아도 실패한다. 도는 git 이 없으면 지운 뒤 다시 친다"
        if lock.exists()
        else ""
    )
    return f"git {' '.join(_UNSHALLOW)}: {reason}{left}"


# --- origin/HEAD -----------------------------------------------------------------------------

_HAS_HEAD = ("rev-parse", "--verify", "--quiet", "refs/remotes/origin/HEAD")
_SET_HEAD = ("remote", "set-head", "origin", "--auto")
_FETCH = ("fetch", "origin")


def origin_head_command(root: Path) -> str:
    at = ["git", "-C", str(root)]
    return f"{shlex.join([*at, *_FETCH])} && {shlex.join([*at, *_SET_HEAD])}"


def set_origin_head(git: list[str], root: Path, timeout: float) -> str | None:
    """`origin/HEAD` 가 없으면 원격의 기본 브랜치를 가리키게 한다. 그 브랜치를 받지 않아 실패하면
    받은 뒤 한 번 더 한다. 성공하면 None, 아니면 까닭이다."""
    deadline = time.monotonic() + min(timeout, ORIGIN_SECONDS)

    def attempt(args: tuple[str, ...]) -> str | None:
        left = max(deadline - time.monotonic(), MIN_STEP_SECONDS)
        reason = _run([*git, "-C", str(root), *args], left)
        return None if reason is None else f"git {' '.join(args)}: {reason}"

    if attempt(_HAS_HEAD) is None:
        return None
    first = attempt(_SET_HEAD)
    if first is None:
        return None
    second = attempt(_FETCH) or attempt(_SET_HEAD)
    return None if second is None else f"{first}\n{second}"


# --- Docker 데몬 -----------------------------------------------------------------------------


def _dockerd_log() -> Path:
    return Path(tempfile.gettempdir()) / "rag-engine-dockerd.log"


def docker_command() -> str:
    """도구의 호출이 끝나도 데몬이 남게 `setsid` 로 따로 띄운다."""
    return f"setsid dockerd >> {shlex.quote(str(_dockerd_log()))} 2>&1 < /dev/null &"


def ensure_docker(docker: list[str], dockerd: list[str], log: Path, timeout: float) -> str | None:
    """데몬이 답하지 않으면 `dockerd` 를 띄우고 답할 때까지 기다린다. 데몬의 출력은 `log` 에
    덧붙인다. 성공하면 None, 아니면 까닭이다.

    먼저 뜨던 데몬이 있으면 우리 것은 바로 끝난다(훅이 끊긴 뒤 다시 돌 때). 그래서 끝난 뒤에도
    `OTHER_DAEMON_SECONDS` 동안 더 묻는다."""
    limit = min(timeout, DOCKER_WAIT_SECONDS)
    deadline = time.monotonic() + limit

    def answers() -> bool:
        left = max(deadline - time.monotonic(), MIN_STEP_SECONDS)
        return _run([*docker, "info"], min(left, DOCKER_INFO_SECONDS)) is None

    def log_tail() -> str:
        return _tail(log.read_text(encoding="utf-8", errors="replace"))

    if answers():
        return None
    try:
        with log.open("ab") as output:
            daemon = subprocess.Popen(
                dockerd,
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                start_new_session=True,  # 훅이 끝나도 남는다.
            )
    except OSError as error:
        return f"{dockerd[0]} 를 띄우지 못했다: {error}"
    code: int | None = None
    while not answers():
        if code is None:
            code = daemon.poll()
            if code is not None:
                deadline = min(deadline, time.monotonic() + OTHER_DAEMON_SECONDS)
        if time.monotonic() >= deadline:
            end = (
                f"{limit:g}초 안에 답하지 않았다" if code is None else f"종료 코드 {code} 로 끝났다"
            )
            return f"dockerd 가 {end}\n{log_tail()}"
        time.sleep(DOCKER_POLL_SECONDS)
    return None


# --- 차례와 알림 ------------------------------------------------------------------------------


def _node_step(wanted: NodeVersion) -> Step:
    def run(timeout: float) -> str | None:
        limit = min(timeout, NODE_SECONDS)
        env_file = os.environ.get("CLAUDE_ENV_FILE")
        return ensure_node(wanted, NODE_HOMES, env_file, lambda node: node_version([node], limit))

    return Step(node_label(wanted[0]), node_command(wanted[0]), run)


def plan(root: Path) -> list[Step]:
    """`root` 에서 할 준비를 차례대로. 빠져도 조용한 커밋 훅이 먼저고, 가장 오래 기다리는 Docker 가
    끝이다."""
    steps: list[Step] = []
    if (root / ".pre-commit-config.yaml").is_file():
        steps.append(
            Step(
                GIT_HOOKS_LABEL,
                git_hooks_command(root),
                lambda timeout: install_git_hooks(["uv"], root, timeout),
            )
        )
    wanted = required_node(root)
    if wanted is not None:
        steps.append(_node_step(wanted))
    if (root / ".git").exists():  # 워크트리에서는 파일이다.
        steps += [
            Step(
                FULL_HISTORY_LABEL,
                full_history_command(root),
                lambda timeout: fetch_full_history(["git"], root, timeout),
            ),
            Step(
                ORIGIN_HEAD_LABEL,
                origin_head_command(root),
                lambda timeout: set_origin_head(["git"], root, timeout),
            ),
        ]
    if (root / "compose.test.yml").is_file():
        steps.append(
            Step(
                DOCKER_LABEL,
                docker_command(),
                lambda timeout: ensure_docker(["docker"], ["dockerd"], _dockerd_log(), timeout),
            )
        )
    return steps


def run_steps(steps: list[Step], clock: Callable[[], float]) -> list[Failure]:
    """준비를 차례로 돌고 실패를 모은다. 모두가 `TIMEOUT_SECONDS` 하나를 나눠 쓰고, 다 썼어도 뒤의
    단계는 `MIN_STEP_SECONDS` 를 받는다."""
    deadline = clock() + TIMEOUT_SECONDS
    failures: list[Failure] = []
    for step in steps:
        reason = step.run(max(deadline - clock(), MIN_STEP_SECONDS))
        if reason is not None:
            failures.append(Failure(step.what, reason, step.command))
    return failures


def failure_output(failures: list[Failure]) -> HookOutput:
    """모델에게는 단계마다 까닭과 손으로 칠 명령을, 사용자에게는 손으로 칠 명령을 준다."""
    items = [
        f"- {f.what}: `{f.command}` 를 직접 친다. 까닭:\n{_hide_url_secrets(f.reason)}"
        for f in failures
    ]
    commands = ", ".join(f"{f.what} `{f.command}`" for f in failures)
    return {
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": "\n".join(
                ["클라우드 세션의 준비가 덜 됐다. 커밋과 검증 명령 전에 아래를 맞춘다.", *items]
            ),
        },
        "systemMessage": f"클라우드 세션의 준비가 덜 됐다. 직접 칠 것: {commands}",
    }


def main() -> int:
    payload: HookPayload = json.load(sys.stdin.buffer)
    if not applies(os.environ.get("CLAUDE_CODE_REMOTE"), payload.get("source")):
        return 0
    root = project_root(os.environ.get("CLAUDE_PROJECT_DIR"), payload.get("cwd"))
    failures = run_steps(plan(root), time.monotonic)
    if failures:
        print(json.dumps(failure_output(failures)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
