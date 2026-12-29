"""tools/hook_session_cloud_setup.py 가 클라우드 세션의 준비를 맞추고, 못 하면 알리는지.

명령은 인자로 받아 가짜(파이썬 한 줄)로 성공·실패·시간 초과·실행 실패를 만든다. 진짜 uv 와
dockerd 는 띄우지 않는다. git 은 `tmp_path` 의 저장소들로 실제로 돌린다. CLI 도 실제로 부르며,
언제나 이 저장소 밖의 임시 루트를 가리켜 이 저장소와 이 기계의 상태를 건드리지 않는다. 준비가 모두
실패하는 CLI 시험은 `/opt/node24` 가 있는 기계(클라우드 컨테이너)에서 그 node 에 판을 묻는다.
"""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

import pytest
from tools.hook_session_cloud_setup import (
    DOCKER_LABEL,
    FULL_HISTORY_LABEL,
    GIT_HOOKS_LABEL,
    ORIGIN_HEAD_LABEL,
    SOURCES,
    TIMEOUT_SECONDS,
    Failure,
    Step,
    applies,
    docker_command,
    ensure_docker,
    ensure_node,
    failure_output,
    fetch_full_history,
    full_history_command,
    git_hooks_command,
    install_git_hooks,
    node_command,
    node_label,
    node_version,
    origin_head_command,
    plan,
    project_root,
    required_node,
    run_steps,
    set_origin_head,
)
from tools.run_hooks import registered_hooks, registered_matchers

from tools import hook_session_cloud_setup as hook

ROOT = Path(__file__).resolve().parents[2]
NAME = "hook_session_cloud_setup.py"
HOOK = ROOT / "tools" / NAME


def _파이썬(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def test_클라우드에서_새로_시작하거나_이어질_때만_돈다() -> None:
    assert [s for s in ("startup", "resume", "clear", "fork") if not applies("true", s)] == []
    assert not applies("true", "compact")
    assert not applies("true", None)
    for remote in (None, "", "false", "1"):
        assert not applies(remote, "startup")


def test_등록의_매처가_훅이_받는_시작_꼴과_같다() -> None:
    matchers = registered_matchers(NAME, "SessionStart")

    assert [set(matcher.split("|")) for matcher in matchers] == [set(SOURCES)]


def test_등록의_시간_제한이_훅_안의_것보다_길다() -> None:
    """등록의 것이 먼저 오면 Claude Code 가 훅을 끊어, 훅이 무엇이 실패했는지 알리지 못한다."""
    registration = registered_hooks()[NAME]

    assert registration.event == "SessionStart"
    assert registration.timeout > TIMEOUT_SECONDS


def test_프로젝트_루트는_CLAUDE_PROJECT_DIR_이_먼저다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """페이로드의 `cwd` 는 Claude 가 `cd` 하면 따라 움직인다(공식 hooks 문서)."""
    monkeypatch.chdir(tmp_path)

    assert project_root("/repo", "/repo/web") == Path("/repo")
    assert project_root(None, "/repo/web") == Path("/repo/web")
    assert project_root("", "/repo/web") == Path("/repo/web")
    assert project_root(None, None) == Path.cwd()


# --- 커밋 훅 ---------------------------------------------------------------------------------


def test_커밋_훅은_uv_가_루트로_옮겨_pre_commit_install_로_깐다(tmp_path: Path) -> None:
    expected = ["run", "--directory", str(tmp_path), "pre-commit", "install"]
    code = f"import sys; sys.exit(0 if sys.argv[1:] == {expected!r} else 1)"

    assert install_git_hooks(_파이썬(code), tmp_path, timeout=30) is None


def test_커밋_훅을_깔지_못하면_출력의_끝을_까닭으로_준다(tmp_path: Path) -> None:
    code = "import sys; print('An error has occurred: FatalError'); sys.exit(3)"

    reason = install_git_hooks(_파이썬(code), tmp_path, timeout=30)

    assert reason is not None
    assert "종료 코드 3" in reason
    assert "FatalError" in reason


def test_시간을_넘긴_명령은_그때까지의_출력과_함께_까닭이다(tmp_path: Path) -> None:
    code = "import time; print('Downloading torch', flush=True); time.sleep(30)"

    reason = install_git_hooks(_파이썬(code), tmp_path, timeout=2)

    assert reason is not None
    assert "2초 안에 끝나지 않았다" in reason
    assert "Downloading torch" in reason


def test_시간_제한에_끊은_명령이_띄운_프로세스는_마저_돈다(tmp_path: Path) -> None:
    """끊는 것은 바로 띄운 것 하나다(독스트링의 못 보는 것)."""
    done = tmp_path / "손자가 끝났다"
    grandchild = f"import time; time.sleep(4); open({str(done)!r}, 'w').close()"
    code = (
        "import subprocess, sys, time;"
        f" subprocess.Popen([sys.executable, '-c', {grandchild!r}]); time.sleep(60)"
    )

    reason = install_git_hooks(_파이썬(code), tmp_path, timeout=3)

    assert reason is not None
    deadline = time.monotonic() + 30
    while not done.exists() and time.monotonic() < deadline:
        time.sleep(0.2)
    assert done.exists()


def test_띄우지_못한_명령도_까닭이다(tmp_path: Path) -> None:
    reason = install_git_hooks([str(tmp_path / "no-such-uv")], tmp_path, timeout=30)

    assert reason is not None
    assert "no-such-uv" in reason


# --- Node ------------------------------------------------------------------------------------


def _package_json(root: Path, text: str) -> None:
    (root / "web").mkdir(exist_ok=True)
    (root / "web" / "package.json").write_text(text, encoding="utf-8")


def test_필요한_Node_는_web_의_engines_에서_부_번호까지_읽는다(tmp_path: Path) -> None:
    assert required_node(tmp_path) is None

    _package_json(tmp_path, '{"engines": {"node": ">=24.2 <25"}}')
    assert required_node(tmp_path) == (24, 2)

    _package_json(tmp_path, '{"engines": {"node": ">=26"}}')
    assert required_node(tmp_path) == (26, 0)

    # 위쪽 한계는 읽지 않는다(독스트링의 못 보는 것).
    _package_json(tmp_path, '{"engines": {"node": ">=24.2 <24.5"}}')
    assert required_node(tmp_path) == (24, 2)


@pytest.mark.parametrize(
    "text",
    [
        "{",
        "[]",
        "{}",
        '{"engines": 3}',
        '{"engines": {"node": 24}}',
        '{"engines": {"node": "^24.2"}}',
    ],
)
def test_engines_를_읽지_못하면_Node_단계가_없다(tmp_path: Path, text: str) -> None:
    _package_json(tmp_path, text)

    assert required_node(tmp_path) is None


def test_Node_의_판은_스스로_말한_글에서_읽는다(tmp_path: Path) -> None:
    assert node_version(_파이썬("print('v24.24.0')"), 30) == (24, 24)
    assert node_version(_파이썬("print('unknown')"), 30) is None
    assert node_version(_파이썬("import sys; print('v24.24.0'); sys.exit(1)"), 30) is None
    assert node_version([str(tmp_path / "no-node")], 30) is None


class _Node들:
    """프로그램 자리마다 판을 말하는 가짜. 모르는 자리는 없는 것이다."""

    def __init__(self, versions: dict[str, tuple[int, int]]) -> None:
        self.versions = versions

    def __call__(self, program: str) -> tuple[int, int] | None:
        return self.versions.get(program)


@pytest.mark.parametrize("now", [(24, 2), (24, 24)])
def test_지금_Node_가_맞으면_아무것도_적지_않는다(tmp_path: Path, now: tuple[int, int]) -> None:
    env_file = tmp_path / "env"

    reason = ensure_node((24, 2), tmp_path, str(env_file), _Node들({"node": now}))

    assert reason is None
    assert not env_file.exists()


@pytest.mark.parametrize("now", [(22, 24), (24, 1), (25, 3), None])
def test_지금_Node_가_다르거나_없으면_맞는_판을_뒤의_명령의_PATH_앞에_둔다(
    tmp_path: Path, now: tuple[int, int] | None
) -> None:
    folder = tmp_path / "node24" / "bin"
    versions = {str(folder / "node"): (24, 24)}
    if now is not None:
        versions["node"] = now
    env_file = tmp_path / "env"
    env_file.write_text("export A=1\n", encoding="utf-8")

    reason = ensure_node((24, 2), tmp_path, str(env_file), _Node들(versions))

    assert reason is None
    lines = env_file.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "export A=1"  # 다른 훅이 적은 줄을 지우지 않는다
    assert [shlex.split(line) for line in lines[1:]] == [
        ["export", f"PATH={folder.as_posix()}:$PATH"]
    ]


def test_이어서_한_세션에는_같은_줄을_또_적는다(tmp_path: Path) -> None:
    """훅은 제 환경의 `node` 만 본다(독스트링의 못 보는 것). `PATH` 에 같은 폴더가 부른 만큼
    온다."""
    versions = {"node": (22, 24), str(tmp_path / "node24" / "bin" / "node"): (24, 24)}
    env_file = tmp_path / "env"

    for _ in range(2):
        assert ensure_node((24, 2), tmp_path, str(env_file), _Node들(versions)) is None

    assert len(env_file.read_text(encoding="utf-8").splitlines()) == 2


@pytest.mark.parametrize("there", [(24, 1), None])
def test_이미지에_맞는_판이_없으면_지금_판과_찾은_판이_까닭이고_적지_않는다(
    tmp_path: Path, there: tuple[int, int] | None
) -> None:
    program = str(tmp_path / "node24" / "bin" / "node")
    versions = {"node": (22, 24)} | ({} if there is None else {program: there})
    env_file = tmp_path / "env"

    reason = ensure_node((24, 2), tmp_path, str(env_file), _Node들(versions))

    assert reason is not None
    assert "22.24" in reason
    assert program in reason
    assert ("24.1" in reason) == (there is not None)
    assert "먼저 깔아야" in reason  # 손으로 칠 명령은 그 폴더를 PATH 에 둘 뿐이다
    assert not env_file.exists()


def test_뒤의_명령에_넘길_길이_없으면_까닭이다(tmp_path: Path) -> None:
    versions = {str(tmp_path / "node24" / "bin" / "node"): (24, 24)}

    missing = ensure_node((24, 2), tmp_path, None, _Node들(versions))
    unwritable = ensure_node((24, 2), tmp_path, str(tmp_path), _Node들(versions))

    assert missing is not None
    assert "CLAUDE_ENV_FILE" in missing
    assert unwritable is not None
    assert str(tmp_path) in unwritable


def test_Node_를_손으로_고르는_줄은_커밋과_한_호출에서_치게_준다() -> None:
    """셸의 환경 변수는 Bash 호출 사이에 남지 않는다."""
    export, _, rest = node_command(24).partition(" && ")

    assert shlex.split(export) == ["export", "PATH=/opt/node24/bin:$PATH"]
    assert rest == "<커밋이나 검증 명령>"


# --- origin/HEAD -----------------------------------------------------------------------------


def _git(*args: str) -> str:
    identity = ["-c", "user.name=시험", "-c", "user.email=test@example.invalid"]
    process = subprocess.run(
        ["git", *identity, *args], capture_output=True, text=True, encoding="utf-8", check=True
    )
    return process.stdout.strip()


def _클론(tmp_path: Path, branch: str) -> Path:
    """기본 브랜치가 `dev` 인 원격에서 `branch` 하나만 받은 클론. 클라우드 세션의 클론처럼 받는
    규칙은 모든 브랜치이고, 받은 것은 시작한 브랜치뿐이며, `origin/HEAD` 는 없다."""
    source, origin, clone = (tmp_path / name for name in ("source", "origin.git", "clone"))
    _git("init", "-q", "-b", "dev", str(source))
    _git("-C", str(source), "commit", "-q", "--allow-empty", "-m", "처음")
    _git("-C", str(source), "branch", "topic")
    _git("clone", "-q", "--bare", str(source), str(origin))
    _git("init", "-q", str(clone))
    _git("-C", str(clone), "remote", "add", "origin", str(origin))
    _git("-C", str(clone), "fetch", "-q", "origin", f"{branch}:refs/remotes/origin/{branch}")
    return clone


def _origin_head(clone: Path) -> str:
    return _git("-C", str(clone), "for-each-ref", "--format=%(symref)", "refs/remotes/origin/HEAD")


@pytest.mark.parametrize("started_on", ["dev", "topic"])
def test_origin_HEAD_가_원격의_기본_브랜치를_가리키게_한다(tmp_path: Path, started_on: str) -> None:
    """`topic` 에서 시작한 클론에는 `origin/dev` 가 없어, 받은 뒤에야 가리킬 수 있다."""
    clone = _클론(tmp_path, started_on)
    # git 2.48 부터 `fetch` 가 origin/HEAD 를 스스로 만든다. 없는 상태에서 시작한다.
    _git("-C", str(clone), "remote", "set-head", "origin", "--delete")
    assert _origin_head(clone) == ""

    assert set_origin_head(["git"], clone, timeout=30) is None

    assert _origin_head(clone) == "refs/remotes/origin/dev"


def test_이미_가리키는_origin_HEAD_는_원격에_묻지_않고_그대로_둔다(tmp_path: Path) -> None:
    """이어서 한 세션에서 원격이 잠깐 답하지 않아도 거짓 알림을 내지 않는다. 그 값이 원격의 지금
    기본 브랜치와 다른 것은 놓친다(독스트링의 못 보는 것)."""
    clone = _클론(tmp_path, "topic")
    _git("-C", str(clone), "remote", "set-head", "origin", "topic")

    assert set_origin_head(["git"], clone, timeout=30) is None
    assert _origin_head(clone) == "refs/remotes/origin/topic"

    _git("-C", str(clone), "remote", "set-url", "origin", str(tmp_path / "no-origin"))
    assert set_origin_head(["git"], clone, timeout=30) is None


def test_가리키는_브랜치가_없는_origin_HEAD_는_다시_맞춘다(tmp_path: Path) -> None:
    clone = _클론(tmp_path, "topic")
    head = "refs/remotes/origin/HEAD"
    _git("-C", str(clone), "symbolic-ref", head, "refs/remotes/origin/gone")

    assert set_origin_head(["git"], clone, timeout=30) is None

    assert _origin_head(clone) == "refs/remotes/origin/dev"


def test_원격이_없으면_맞추기와_받기가_실패한_까닭을_모두_준다(tmp_path: Path) -> None:
    """맞추기가 제한을 다 쓰면 받기는 1초만 받는다. 받기의 까닭만 주면 1초가 원인으로 읽힌다."""
    _git("init", "-q", str(tmp_path))

    reason = set_origin_head(["git"], tmp_path, timeout=30)

    assert reason is not None
    assert "git remote set-head origin --auto: 종료 코드" in reason
    assert "git fetch origin: 종료 코드" in reason


def test_origin_HEAD_를_손으로_맞추는_명령은_받는_것부터_한다(tmp_path: Path) -> None:
    root = tmp_path / "공백 있는 곳"
    at = ["git", "-C", str(root)]

    commands = origin_head_command(root).split(" && ")

    assert [shlex.split(command) for command in commands] == [
        [*at, "fetch", "origin"],
        [*at, "remote", "set-head", "origin", "--auto"],
    ]


# --- 전체 기록 -------------------------------------------------------------------------------


def _얕은_클론(tmp_path: Path) -> Path:
    """클라우드 세션의 클론처럼 시작한 브랜치 `dev` 의 최근 커밋만 받은 클론. `main` 의 끝은
    `dev` 가 이미 품은 앞선 커밋이라 `dev` 에 합칠 것이 없다."""
    source, clone = tmp_path / "source", tmp_path / "clone"
    _git("init", "-q", "-b", "main", str(source))
    _git("-C", str(source), "commit", "-q", "--allow-empty", "-m", "출시")
    _git("-C", str(source), "switch", "-q", "-c", "dev")
    for title in ("둘째", "셋째"):
        _git("-C", str(source), "commit", "-q", "--allow-empty", "-m", title)
    _git("init", "-q", str(clone))
    # 주소가 아니라 경로로 주면 git 이 `--depth` 를 무시한다.
    _git("-C", str(clone), "remote", "add", "origin", source.as_uri())
    _git("-C", str(clone), "fetch", "-q", "--depth", "1", "origin", "dev:refs/remotes/origin/dev")
    return clone


def _dev_가_main_을_품었다(clone: Path) -> bool:
    """`next-session` 결정표가 "운영에서 개발로 합치기"를 고를 때 보는 명령이다."""
    ends = ("refs/remotes/origin/main", "refs/remotes/origin/dev")
    argv = ["git", "-C", str(clone), "merge-base", "--is-ancestor", *ends]
    code = subprocess.run(argv, check=False).returncode
    assert code in (0, 1)
    return code == 0


def test_얕은_클론이면_전체_기록을_받아_커밋을_품었는지의_판정이_맞아진다(tmp_path: Path) -> None:
    clone = _얕은_클론(tmp_path)
    _git("-C", str(clone), "fetch", "-q", "origin")
    assert not _dev_가_main_을_품었다(clone), "얕은 클론의 틀린 판정이 다시 나지 않는다"

    assert fetch_full_history(["git"], clone, timeout=30) is None

    assert _git("-C", str(clone), "rev-parse", "--is-shallow-repository") == "false"
    assert _dev_가_main_을_품었다(clone)


def test_전체_기록이_있으면_원격에_묻지_않는다(tmp_path: Path) -> None:
    clone = _클론(tmp_path, "dev")
    _git("-C", str(clone), "remote", "set-url", "origin", str(tmp_path / "no-origin"))

    assert fetch_full_history(["git"], clone, timeout=30) is None


def test_전체_기록을_받지_못하면_까닭이다(tmp_path: Path) -> None:
    clone = _얕은_클론(tmp_path)
    _git("-C", str(clone), "remote", "set-url", "origin", (tmp_path / "no-origin").as_uri())

    reason = fetch_full_history(["git"], clone, timeout=30)

    assert reason is not None
    assert reason.startswith("git fetch --unshallow origin: 종료 코드")


def test_끊긴_받기가_남긴_잠금이_있으면_까닭이_그_파일을_댄다(tmp_path: Path) -> None:
    """시간 제한에 끊긴 `git fetch --unshallow` 는 `.git/shallow.lock` 을 남기고, 그것이 있는 동안은
    손으로 친 같은 명령도 실패한다."""
    clone = _얕은_클론(tmp_path)
    lock = clone / ".git" / "shallow.lock"
    lock.touch()

    reason = fetch_full_history(["git"], clone, timeout=30)

    assert reason is not None
    assert f"{lock} 이 남아 있는 동안은 다시 받아도 실패한다" in reason
    assert lock.exists(), "누가 쥔 잠금인지 모르므로 지우지 않는다"

    lock.unlink()
    assert fetch_full_history(["git"], clone, timeout=30) is None


def test_얕은_클론인지_묻지_못하면_까닭이다(tmp_path: Path) -> None:
    reason = fetch_full_history([str(tmp_path / "no-git")], tmp_path, timeout=30)

    assert reason is not None
    assert reason.startswith("git rev-parse --is-shallow-repository: ")


def test_전체_기록을_손으로_받는_명령은_어디서_쳐도_루트에서_받는다(tmp_path: Path) -> None:
    root = tmp_path / "공백 있는 곳"

    assert shlex.split(full_history_command(root)) == [
        *("git", "-C", str(root)),
        *("fetch", "--unshallow", "origin"),
    ]


# --- Docker 데몬 -----------------------------------------------------------------------------


def _도커(flag: Path) -> list[str]:
    """`flag` 파일이 있을 때만 `docker info` 에 답하는 가짜."""
    return _파이썬(
        "import os, sys;"
        f" sys.exit(0 if sys.argv[1:] == ['info'] and os.path.exists({str(flag)!r}) else 1)"
    )


def test_데몬이_이미_답하면_dockerd_를_띄우지_않는다(tmp_path: Path) -> None:
    flag = tmp_path / "up"
    flag.write_text("", encoding="utf-8")
    log = tmp_path / "dockerd.log"

    assert ensure_docker(_도커(flag), [str(tmp_path / "no-dockerd")], log, timeout=30) is None
    assert not log.exists()


def test_데몬이_답하지_않으면_훅과_다른_세션으로_띄우고_답을_기다린다(tmp_path: Path) -> None:
    """같은 세션이면 훅이 끝날 때 함께 정리될 수 있다. 윈도에는 세션이 없어 늘 다르다고 본다."""
    flag = tmp_path / "up"
    code = (
        "import os, time; time.sleep(1);"
        " me = str(os.getsid(0)) if hasattr(os, 'getsid') else '없음';"
        f" open({str(flag) + '.new'!r}, 'w', encoding='utf-8').write(me);"
        f" os.replace({str(flag) + '.new'!r}, {str(flag)!r});"
        " time.sleep(3)"
    )

    reason = ensure_docker(_도커(flag), _파이썬(code), tmp_path / "dockerd.log", timeout=30)

    assert reason is None
    ours = str(os.getsid(0)) if sys.platform != "win32" else ""
    assert flag.read_text(encoding="utf-8") != ours, "데몬이 훅의 세션에 남았다"


바로_끝나는_데몬 = _파이썬(
    "import sys; print('failed to start daemon: pid file found'); sys.exit(1)"
)


def test_dockerd_가_끝나면_제한보다_짧게_기다린_뒤_로그_끝을_까닭으로_준다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hook, "OTHER_DAEMON_SECONDS", 1.0)
    started = time.monotonic()

    reason = ensure_docker(
        _도커(tmp_path / "up"), 바로_끝나는_데몬, tmp_path / "dockerd.log", timeout=30
    )

    took = time.monotonic() - started
    assert took < 20, f"{int(took)}초 만에 돌아왔다"
    assert reason is not None
    assert "종료 코드 1" in reason
    assert "pid file found" in reason


def test_dockerd_가_끝나도_먼저_뜨던_데몬이_곧_답하면_성공이다(tmp_path: Path) -> None:
    """데몬이 뜨는 중에 훅이 다시 돌면 둘째 dockerd 는 먼저 뜨던 것 때문에 바로 끝난다."""
    flag = tmp_path / "up"
    code = f"import time; time.sleep(3); open({str(flag)!r}, 'w').close()"
    first = subprocess.Popen(_파이썬(code))

    reason = ensure_docker(_도커(flag), 바로_끝나는_데몬, tmp_path / "dockerd.log", timeout=60)

    assert first.wait(timeout=30) == 0
    assert reason is None


def test_dockerd_가_제한_안에_답하지_않으면_까닭이다(tmp_path: Path) -> None:
    dockerd = _파이썬("import time; print('loading', flush=True); time.sleep(6)")

    reason = ensure_docker(_도커(tmp_path / "up"), dockerd, tmp_path / "dockerd.log", timeout=2)

    assert reason is not None
    assert "2초 안에 답하지 않았다" in reason
    assert "loading" in reason


def test_dockerd_를_띄우지_못하면_까닭이다(tmp_path: Path) -> None:
    dockerd = [str(tmp_path / "no-dockerd")]

    reason = ensure_docker(_도커(tmp_path / "up"), dockerd, tmp_path / "dockerd.log", timeout=30)

    assert reason is not None
    assert "no-dockerd" in reason


# --- 차례와 알림 ------------------------------------------------------------------------------


def _가짜_단계(what: str, reason: str | None, seen: list[tuple[str, float]]) -> Step:
    def run(timeout: float) -> str | None:
        seen.append((what, timeout))
        return reason

    return Step(what, f"{what} 손으로", run)


def test_단계들은_시간_제한_하나를_나눠_쓰고_실패해도_다음_단계로_간다() -> None:
    seen: list[tuple[str, float]] = []
    steps = [_가짜_단계(what, reason, seen) for what, reason in (("앞", "까닭"), ("뒤", None))]
    clock = iter([0.0, 0.0, 200.0])

    failures = run_steps(steps, lambda: next(clock))

    assert seen == [("앞", TIMEOUT_SECONDS), ("뒤", TIMEOUT_SECONDS - 200)]
    assert failures == [Failure("앞", "까닭", "앞 손으로")]


def test_제한을_다_써도_뒤의_단계는_조금은_받는다() -> None:
    seen: list[tuple[str, float]] = []
    clock = iter([0.0, TIMEOUT_SECONDS + 5])

    run_steps([_가짜_단계("뒤", None, seen)], lambda: next(clock))

    assert seen == [("뒤", 1.0)]


def _모두_갖춘_루트(root: Path) -> Path:
    (root / ".pre-commit-config.yaml").write_text("repos: []\n", encoding="utf-8")
    (root / "compose.test.yml").write_text("services: {}\n", encoding="utf-8")
    _package_json(root, '{"engines": {"node": ">=24.2 <25"}}')
    (root / ".git").mkdir()
    return root


def _손으로_칠_것(root: Path) -> list[tuple[str, str]]:
    return [
        (GIT_HOOKS_LABEL, git_hooks_command(root)),
        (node_label(24), node_command(24)),
        (FULL_HISTORY_LABEL, full_history_command(root)),
        (ORIGIN_HEAD_LABEL, origin_head_command(root)),
        (DOCKER_LABEL, docker_command()),
    ]


def test_계획은_루트에_파일이_있는_준비만_차례대로_든다(tmp_path: Path) -> None:
    """조용히 빠지는 커밋 훅이 먼저고, 가장 오래 기다리는 Docker 가 끝이다."""
    assert plan(tmp_path) == []

    steps = plan(_모두_갖춘_루트(tmp_path))

    assert [(step.what, step.command) for step in steps] == _손으로_칠_것(tmp_path)


def test_이_저장소의_계획에는_모든_준비가_있다() -> None:
    """파일 이름이나 `engines` 의 모양이 바뀌면 그 단계가 알림 없이 빠진다."""
    assert [(step.what, step.command) for step in plan(ROOT)] == _손으로_칠_것(ROOT)


def test_커밋_훅을_손으로_까는_명령은_어디서_쳐도_루트에_깐다(tmp_path: Path) -> None:
    root = tmp_path / "공백 있는 곳"

    assert shlex.split(git_hooks_command(root)) == [
        *("uv", "run", "--directory", str(root)),
        *("pre-commit", "install"),
    ]


def test_실패는_모델과_사용자에게_손으로_칠_명령과_함께_간다() -> None:
    failures = [Failure("앞", "앞의 까닭", "앞 명령"), Failure("뒤", "뒤의 까닭", "뒤 명령")]

    output = failure_output(failures)

    specific = output["hookSpecificOutput"]
    assert specific["hookEventName"] == "SessionStart"
    for failure in failures:
        assert [part for part in failure if part not in specific["additionalContext"]] == []
        assert failure.command in output["systemMessage"]
        assert failure.what in output["systemMessage"]


@pytest.mark.parametrize(
    ("said", "shown"),
    [
        ("'https://TOKEN@host/a.git': 거절", "'https://***@host/a.git': 거절"),
        ("'https://user:TOK@EN@host/a.git'", "'https://***@host/a.git'"),
        (
            "'https://host/a.git?key=TOKEN&b=1' 에 닿지 못했다",
            "'https://host/a.git?***' 에 닿지 못했다",
        ),
        ("http://user:TOKEN@host:80/a?key=TOKEN", "http://***@host:80/a?***"),
    ],
)
def test_까닭에_든_주소의_사용자_정보와_물음표_뒤를_가린다(said: str, shown: str) -> None:
    """git 은 실패하며 이 자리들을 그대로 말할 때가 있다. 거기 적힌 토큰이 대화에 남지 않는다."""
    output = failure_output([Failure("가", f"종료 코드 128\n{said}", "나")])

    context = output["hookSpecificOutput"]["additionalContext"]
    assert context.partition("종료 코드 128\n")[2] == shown


@pytest.mark.parametrize("said", ["git@github.com:a/b.git", "https://host/a@b", "token: SECRET"])
def test_주소의_두_자리가_아닌_글은_그대로_준다(said: str) -> None:
    """마지막 것은 못 보는 것이다. 주소 밖에 적힌 비밀은 가리지 않는다."""
    output = failure_output([Failure("가", said, "나")])

    assert output["hookSpecificOutput"]["additionalContext"].endswith(said)


# --- CLI -------------------------------------------------------------------------------------


def _CLI(root: Path, remote: str | None, path: str) -> subprocess.CompletedProcess[str]:
    """훅을 실제로 부른다. `cwd` 를 루트 아래의 폴더로 주어, 루트를 `CLAUDE_PROJECT_DIR` 로 찾는지도
    본다. `CLAUDE_ENV_FILE` 은 비운다(이 시험을 도는 세션의 파일에 적지 않게)."""
    env = {**os.environ, "PATH": path, "CLAUDE_PROJECT_DIR": str(root)}
    env |= dict.fromkeys(("TMPDIR", "TEMP", "TMP"), str(root))  # dockerd 로그의 자리
    for name in ("CLAUDE_CODE_REMOTE", "CLAUDE_ENV_FILE"):
        env.pop(name, None)
    if remote is not None:
        env["CLAUDE_CODE_REMOTE"] = remote
    payload = {"hook_event_name": "SessionStart", "source": "startup", "cwd": str(root / "web")}
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        check=False,
    )


def test_CLI_는_로컬_세션에서_아무것도_하지_않는다(tmp_path: Path) -> None:
    root = _모두_갖춘_루트(tmp_path)
    before = sorted(root.rglob("*"))

    process = _CLI(root, remote=None, path=str(tmp_path / "bin"))

    assert (process.returncode, process.stdout, process.stderr) == (0, "", "")
    assert sorted(root.rglob("*")) == before


def test_CLI_는_모든_준비가_실패해도_0으로_끝나고_모두_알린다(tmp_path: Path) -> None:
    root = _모두_갖춘_루트(tmp_path)

    process = _CLI(root, remote="true", path=str(tmp_path / "bin"))

    assert process.returncode == 0, process.stderr
    output = json.loads(process.stdout)
    context = output["hookSpecificOutput"]["additionalContext"]
    # 윈도와 리눅스의 임시 폴더가 달라, Docker 의 명령은 로그 자리를 뺀 앞부분만 대 본다.
    commands = [command.partition(" >>")[0] for _, command in _손으로_칠_것(root)]
    assert [command for command in commands if command not in context] == []
    assert [command for command in commands if command not in output["systemMessage"]] == []


def test_CLI_는_모두_성공하면_아무것도_내지_않는다(tmp_path: Path) -> None:
    """git 만 있는 저장소라 준비가 전체 기록과 `origin/HEAD` 둘이다."""
    clone = _클론(tmp_path, "topic")

    process = _CLI(clone, remote="true", path=os.environ["PATH"])

    assert (process.returncode, process.stdout) == (0, ""), process.stderr
    assert _origin_head(clone) == "refs/remotes/origin/dev"
