"""tools/wait_ci.py의 순수 함수와 대기 루프 검증. gh와 git을 부르는 부분은 실제 실행으로 확인한다.

검사 조각은 `gh api repos/{owner}/{repo}/commits/<헤드>/check-runs` 와 `…/commits/<헤드>/status` 의
실제 모양을 따른다(PR 303 의 헤드에서 2026-12-29 에 손으로 봤다). 체크 런의 `status` 와 `conclusion`
은 소문자이고, 끝나지 않은 것의 `conclusion` 은 null 이다. GitHub Actions 의 체크 런은
`output.title` 이 null 이고 CodeRabbit 의 것은 글이다. 상태(`statuses`)의 항목에는 `context`, 소문자
`state`, `description` 이 있다(agent-os 의 PR 220 에서 봤다). 설명 문구는 CodeRabbit 의 이력에 나온
그대로다.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Sequence

import pytest
from tools.wait_ci import (
    CALL_TIMEOUT,
    EXIT_CANNOT_WAIT,
    EXIT_FAILED,
    EXIT_PASSED,
    EXIT_TIMED_OUT,
    EXIT_USAGE,
    LOG_PREFIX,
    FetchError,
    Json,
    Options,
    fetch_pr,
    fetch_talk,
    job_limit,
    judge,
    limit_message,
    main,
    parse_snapshot,
    wait,
)

from tools import gh_run_summary

HEAD = "1c98d6400000000000000000000000000000000a"
OLD_HEAD = "88038b8000000000000000000000000000000000"
NEW_HEAD = "b067ed7000000000000000000000000000000000"
EXPECTED = ("verify", "claude-review", "CodeRabbit")
SKIPPED = "Review skipped: manual review required for this OSS repository"
COMPLETED = "Review completed"
RATE_LIMITED = "Review rate limited"


def run(
    name: str,
    status: str = "completed",
    conclusion: str = "success",
    job: str = "117440173217",
    title: str | None = None,
) -> Json:
    """체크 런 목록의 항목 하나."""
    return {
        "name": name,
        "status": status,
        "conclusion": conclusion if status == "completed" else None,
        "details_url": f"https://github.com/njh6803/agent-os/actions/runs/39047880157/job/{job}",
        "output": {"title": title},
    }


def context(name: str, state: str, description: str = "") -> Json:
    """커밋 상태 목록의 항목 하나."""
    return {"context": name, "state": state, "description": description}


def coderabbit(state: str = "success", description: str = COMPLETED) -> Json:
    """커밋 상태로 낸 CodeRabbit 의 결과."""
    return context("CodeRabbit", state, description)


def coderabbit_run(
    conclusion: str = "neutral", title: str = RATE_LIMITED, status: str = "completed"
) -> Json:
    """체크 런으로 낸 CodeRabbit 의 결과. 설명이 `output.title` 에 있다."""
    return run("CodeRabbit", status=status, conclusion=conclusion, title=title)


def payload(*checks: Json, head: str = HEAD, mergeable: Json = True) -> Json:
    """`fetch_pr` 의 출력."""
    dicts = [c for c in checks if isinstance(c, dict)]
    check_runs: list[Json] = [c for c in dicts if "name" in c]
    statuses: list[Json] = [c for c in dicts if "context" in c]
    return {"head": head, "mergeable": mergeable, "check_runs": check_runs, "statuses": statuses}


def green(head: str = HEAD, description: str = COMPLETED) -> Json:
    return payload(
        run("python"),
        run("verify"),
        run("claude-review"),
        coderabbit(description=description),
        head=head,
    )


def test_기대한_이름이_모두_끝나고_실패가_없으면_통과다() -> None:
    verdict = judge(parse_snapshot(green()), EXPECTED)
    assert verdict.done
    assert verdict.failed == ()


def test_기대한_이름이_빠졌으면_나머지가_끝나도_끝나지_않았다() -> None:
    # 나타난 것만 보면 푸시 직후의 빈 목록이나 아직 붙지 않은 검사 앞에서 끝났다고 한다.
    snapshot = parse_snapshot(payload(run("python"), run("verify"), run("claude-review")))
    verdict = judge(snapshot, EXPECTED)
    assert not verdict.done
    assert verdict.missing == ("CodeRabbit",)


def test_진행_중인_체크_런은_끝나지_않았다() -> None:
    snapshot = parse_snapshot(payload(run("python", status="in_progress")))
    assert snapshot.checks == {"python": None}


def test_커밋_상태의_pending은_끝나지_않았고_success는_끝났다() -> None:
    pending = parse_snapshot(payload(context("CodeRabbit", "pending")))
    done = parse_snapshot(payload(context("CodeRabbit", "success")))
    assert pending.checks == {"CodeRabbit": None}
    assert done.checks == {"CodeRabbit": "SUCCESS"}


def test_리뷰를_요청하기_전의_건너뜀_상태는_SUCCESS여도_끝나지_않았다() -> None:
    # CodeRabbit 은 푸시마다 리뷰 없이 SUCCESS "Review skipped" 를 먼저 단다(PR #196~#220 모두).
    snapshot = parse_snapshot(
        payload(run("verify"), run("claude-review"), coderabbit(description=SKIPPED))
    )
    verdict = judge(snapshot, EXPECTED)
    assert not verdict.done
    assert verdict.unrequested == ("CodeRabbit",)
    assert verdict.pending == ()


def test_체크_런_모양의_CodeRabbit_건너뜀_제목도_요청하기_전으로_센다() -> None:
    # CodeRabbit 은 결과를 체크 런의 제목으로 내게 바뀌어 combined status 가 비었다. 상태만
    # 보면 SKIPPED 라 통과로 끝나 리뷰를 기다리지 않았다(PR #489, 대기열 499).
    snapshot = parse_snapshot(
        payload(run("verify"), run("claude-review"), coderabbit_run("skipped", SKIPPED))
    )
    verdict = judge(snapshot, EXPECTED)
    assert snapshot.notes == {"CodeRabbit": SKIPPED}
    assert verdict.unrequested == ("CodeRabbit",)
    assert not verdict.done


def test_제목이_없는_진행_중_체크_런도_끝나지_않은_것으로_읽는다() -> None:
    # 리뷰가 진행 중일 때의 제목은 비어 있을 수 있다. 제목이 아니라 status 로 판정한다.
    snapshot = parse_snapshot(
        payload(run("verify"), run("claude-review"), coderabbit_run("", "", status="in_progress"))
    )
    assert snapshot.checks["CodeRabbit"] is None
    assert "CodeRabbit" not in snapshot.notes
    assert not judge(snapshot, EXPECTED).done


def test_제목이_없는_체크_런은_설명으로_읽지_않는다() -> None:
    # GitHub Actions 의 체크 런은 `output.title` 이 null 이다. 통과 줄에 이름만 늘면 안 된다.
    no_output: Json = {
        "name": "python",
        "status": "completed",
        "conclusion": "success",
        "output": None,
    }
    snapshot = parse_snapshot(
        payload(run("verify"), no_output, run("lint", title="  "), coderabbit_run())
    )
    assert snapshot.notes == {"CodeRabbit": RATE_LIMITED}
    assert snapshot.checks == {
        "verify": "SUCCESS",
        "python": "SUCCESS",
        "lint": "SUCCESS",
        "CodeRabbit": "NEUTRAL",
    }


@pytest.mark.parametrize("conclusion", ["skipped", "neutral"])
def test_건너뛴_검사와_중립은_통과로_센다(conclusion: str) -> None:
    # 초안 PR의 claude-review는 잡의 if로 건너뛰어 skipped로 남는다.
    snapshot = parse_snapshot(
        payload(run("verify"), run("claude-review", conclusion=conclusion), coderabbit())
    )
    assert judge(snapshot, EXPECTED).failed == ()


@pytest.mark.parametrize(
    "check",
    [
        run("python", conclusion="failure"),
        run("python", conclusion="cancelled"),
        run("python", conclusion="timed_out"),
        context("python", "error"),
    ],
)
def test_실패와_취소와_시간_초과는_실패로_센다(check: Json) -> None:
    snapshot = parse_snapshot(payload(check, run("verify"), run("claude-review"), coderabbit()))
    verdict = judge(snapshot, EXPECTED)
    assert verdict.done
    assert verdict.failed == ("python",)


def test_같은_이름이_둘이면_끝나지_않은_쪽과_실패한_쪽을_든다() -> None:
    # 같은 머리에 워크플로가 두 번 돌면 이름이 같은 체크 런이 둘 남는다(PR 250, 301).
    done = run("python")
    queued = run("python", status="queued")
    red = run("python", conclusion="failure")
    for first, second in ((done, queued), (queued, done), (red, queued), (queued, red)):
        held = parse_snapshot(payload(first, second)).checks
        assert held == {"python": None}, f"고른 것 {held}"
    for first, second in ((done, red), (red, done)):
        assert parse_snapshot(payload(first, second)).checks == {"python": "FAILURE"}


def test_같은_이름의_체크_런과_커밋_상태도_같은_차례로_고르고_설명도_고른_쪽의_것이다() -> None:
    # 고른 결과에 다른 쪽의 설명을 붙이면, 진행 중인데 끝났다는 글이 함께 찍힌다.
    reviewing = coderabbit("pending", "Review in progress")
    by_status = parse_snapshot(payload(coderabbit_run("success", "Finished"), reviewing))
    assert by_status.checks == {"CodeRabbit": None}
    assert by_status.notes == {"CodeRabbit": "Review in progress"}
    running = coderabbit_run("", "", status="in_progress")
    by_run = parse_snapshot(payload(running, coderabbit(description=SKIPPED)))
    assert by_run.checks == {"CodeRabbit": None}
    assert by_run.notes == {}


def test_체크_런과_커밋_상태가_둘_다_통과면_커밋_상태의_설명을_든다() -> None:
    # PR 68 의 머리. 체크 런으로 건너뜀을 낸 뒤 요청을 받고 상태로 한도를 냈다. 체크 런을 들면
    # 이미 요청한 리뷰를 요청되지 않았다고 끝낸다.
    asked = parse_snapshot(
        payload(coderabbit_run("skipped", SKIPPED), coderabbit(description=RATE_LIMITED))
    )
    assert asked.checks == {"CodeRabbit": "SUCCESS"}
    assert asked.notes == {"CodeRabbit": RATE_LIMITED}
    # 못 보는 것. 어느 쪽이 나중인지 가르지 않아, 거꾸로 낸 머리에서는 옛 상태를 든다.
    done = parse_snapshot(
        payload(coderabbit_run("success", "Finished"), coderabbit(description=SKIPPED))
    )
    assert done.notes == {"CodeRabbit": SKIPPED}


def test_같은_이름이_모두_통과면_목록에서_먼저_나온_새_실행의_설명을_든다() -> None:
    # 목록은 새로 만든 체크 런이 먼저다. 옛 건너뜀을 들면 끝난 리뷰를 요청되지 않았다고 읽는다.
    snapshot = parse_snapshot(
        payload(coderabbit_run("success", "Finished"), coderabbit_run("skipped", SKIPPED))
    )
    assert snapshot.checks == {"CodeRabbit": "SUCCESS"}
    assert snapshot.notes == {"CodeRabbit": "Finished"}


class Script:
    """조회마다 정해 둔 응답을 차례로 내고(마지막 것은 되풀이한다), 잠든 시간만큼 시계를 민다."""

    def __init__(
        self,
        *responses: Json | FetchError,
        limits: Sequence[str | FetchError | None] = (None,),
        talks: Sequence[Json | FetchError] = ({"since": "", "comments": []},),
    ) -> None:
        self.responses = list(responses)
        self.limits = list(limits)
        self.talks = list(talks)
        self.talked: list[str] = []
        self.now = 0.0
        self.sleeps: list[float] = []
        self.fetched: list[str] = []
        self.classified: list[str] = []

    def classify(self, job: str) -> str | None:
        """claude-review 잡의 한도 문구. 정해 둔 것을 차례로 낸다(마지막 것은 되풀이한다)."""
        self.classified.append(job)
        limit = self.limits.pop(0) if len(self.limits) > 1 else self.limits[0]
        if isinstance(limit, FetchError):
            raise limit
        return limit

    def talk(self, number: str, head: str) -> Json:
        """PR 의 코멘트. 정해 둔 것을 차례로 낸다(마지막 것은 되풀이한다)."""
        self.talked.append(head)
        talk = self.talks.pop(0) if len(self.talks) > 1 else self.talks[0]
        if isinstance(talk, FetchError):
            raise talk
        return talk

    def fetch(self, number: str) -> Json:
        self.fetched.append(number)
        response = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(response, FetchError):
            raise response
        return response

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self) -> float:
        return self.now


def options(**overrides: float) -> Options:
    return Options(
        expected=EXPECTED,
        timeout=overrides.get("timeout", 600.0),
        interval=overrides.get("interval", 30.0),
        head_grace=overrides.get("head_grace", 120.0),
        request_grace=overrides.get("request_grace", 60.0),
        max_fetch_errors=3,
    )


def waited(script: Script, opts: Options | None = None) -> tuple[int, str]:
    """기다린 결과를 낸다. 어느 길로 끝나든 마지막 줄이 `끝:` 인지 함께 본다.

    깨어난 세션은 그 줄을 결과와 다음 할 일로 읽는다(next-session merge.md 2).
    """
    fetch: Callable[[str], Json] = script.fetch
    code, lines = wait(
        "221",
        HEAD,
        opts or options(),
        fetch,
        script.sleep,
        script.clock,
        script.classify,
        script.talk,
    )
    assert lines[-1].startswith("끝:")
    return code, "\n".join(lines)


def test_끝나지_않았으면_간격만큼_자고_다시_본다() -> None:
    script = Script(payload(run("python", status="in_progress")), green())
    code, out = waited(script)
    assert code == EXIT_PASSED
    assert script.sleeps == [30.0]
    assert script.fetched == ["221", "221"]
    assert out.endswith(f"끝: 모두 통과. CodeRabbit: {COMPLETED}")


def test_한도에_걸린_리뷰는_통과로_끝나되_끝_줄에_적는다() -> None:
    # PR #196~#219의 마지막 헤드에서 요청 스물둘 가운데 스물하나가 몇 초 만에 이 상태였다.
    script = Script(green(description=RATE_LIMITED))
    code, out = waited(script)
    assert code == EXIT_PASSED
    assert out.endswith(f"CodeRabbit: {RATE_LIMITED}")


@pytest.mark.parametrize(
    ("conclusion", "title"), [("neutral", RATE_LIMITED), ("success", "Finished")]
)
def test_체크_런_모양의_CodeRabbit이_끝나면_통과_줄에_제목을_적는다(
    conclusion: str, title: str
) -> None:
    # 한도에 걸린 것(neutral)과 리뷰한 것(success)이 같은 통과 줄이면 사람이 코멘트를 열어 봐야
    # 갈린다. PR #489 의 대기가 리뷰 여부 없이 끝났다(대기열 499).
    script = Script(
        payload(run("verify"), run("claude-review"), coderabbit_run(conclusion, title), head=HEAD)
    )
    code, out = waited(script)
    assert code == EXIT_PASSED
    assert out.endswith(f"끝: 모두 통과. CodeRabbit: {title}")


def test_체크_런_모양의_CodeRabbit이_건너뜀이면_요청_유예_뒤에_기다릴_수_없다() -> None:
    script = Script(
        payload(run("verify"), run("claude-review"), coderabbit_run("skipped", SKIPPED))
    )
    code, out = waited(script)
    assert code == EXIT_CANNOT_WAIT
    assert "@coderabbitai review" in out.splitlines()[-1]
    assert script.sleeps == [30.0, 30.0]


def test_체크_런_모양의_CodeRabbit이_건너뜀에서_진행을_거쳐_끝날_때까지_기다린다() -> None:
    script = Script(
        payload(run("verify"), run("claude-review"), coderabbit_run("skipped", SKIPPED)),
        payload(
            run("verify"),
            run("claude-review"),
            coderabbit_run("", "Review in progress", status="in_progress"),
        ),
        payload(run("verify"), run("claude-review"), coderabbit_run("success", "Finished")),
    )
    code, out = waited(script)
    assert code == EXIT_PASSED
    assert script.sleeps == [30.0, 30.0]
    assert out.endswith("CodeRabbit: Finished")


def test_리뷰가_요청되면_건너뜀에서_진행을_거쳐_끝날_때까지_기다린다() -> None:
    script = Script(
        payload(
            run("verify", status="in_progress"),
            run("claude-review"),
            coderabbit(description=SKIPPED),
        ),
        payload(
            run("verify"),
            run("claude-review"),
            coderabbit(state="pending", description="Review in progress"),
        ),
        green(),
    )
    code, _ = waited(script)
    assert code == EXIT_PASSED
    assert script.sleeps == [30.0, 30.0]


def test_나머지가_끝났는데_리뷰가_요청되지_않았으면_요청_유예_뒤에_기다릴_수_없다() -> None:
    # PR #208·#214의 마지막 헤드는 요청이 없어 건너뜀 상태에 머물렀다.
    script = Script(green(description=SKIPPED))
    code, out = waited(script)
    assert code == EXIT_CANNOT_WAIT
    assert "@coderabbitai review" in out.splitlines()[-1]
    assert script.sleeps == [30.0, 30.0]


def test_요청_직후에_다시_띄우면_건너뜀이_진행으로_바뀌기를_유예_안에서_기다린다() -> None:
    # 건너뜀에서 Review in progress 까지 7~40초였다. 요청하고 곧바로 띄운 대기의 첫 조회는
    # 아직 건너뜀을 볼 수 있다(PR 직전 버그 리뷰).
    script = Script(
        green(description=SKIPPED),
        payload(
            run("verify"),
            run("claude-review"),
            coderabbit(state="pending", description="Review in progress"),
        ),
        green(),
    )
    code, _ = waited(script)
    assert code == EXIT_PASSED
    assert script.sleeps == [30.0, 30.0]


def test_실패가_있으면_리뷰가_요청되지_않았어도_실패로_곧바로_끝난다() -> None:
    # 고쳐서 다시 푸시할 헤드에 리뷰를 요청하면 한도만 쓴다.
    script = Script(
        payload(
            run("verify", conclusion="failure"),
            run("claude-review"),
            coderabbit(description=SKIPPED),
        )
    )
    code, out = waited(script)
    assert code == EXIT_FAILED
    assert out.splitlines()[-1].startswith("끝: 실패 verify")
    assert script.sleeps == []


def test_실패가_있으면_1이고_실패한_이름을_찍는다() -> None:
    script = Script(
        payload(
            run("python", conclusion="failure"),
            run("verify", conclusion="failure"),
            run("claude-review"),
            coderabbit(),
        )
    )
    code, out = waited(script)
    assert code == EXIT_FAILED
    assert "python FAILURE" in out
    assert out.endswith("끝: 실패 python, verify")


LIMIT = "You've hit your weekly limit · resets Oct 18, 9pm (UTC)"


def job_log(*body: str) -> list[str]:
    """`gh run view --job <잡> --log` 의 줄 모양. 실행 39047880157(PR #292)의 claude-review 잡에서
    결과 블록의 판정에 쓰는 키만 남겼다."""
    prefix = "claude-review\tRun Claude Code Review\t2026-10-17T16:05:46.9839275Z "
    return [f"{prefix}{line}" for line in body]


def result_block(*, is_error: str, result: str, reason: str = "api_error") -> list[str]:
    return job_log(
        "{",
        '  "permission_denials": [],',
        f'  "terminal_reason": "{reason}",',
        f'  "is_error": {is_error},',
        '  "num_turns": 1,',
        '  "subtype": "success",',
        '  "api_error_status": 429,',
        f'  "result": {result},',
        '  "type": "result"',
        "}",
    )


def test_결과_블록이_오류이고_주간_한도_문구면_그_문구를_낸다() -> None:
    lines = [
        *job_log("##[group]Run anthropics/claude-code-action@v1"),
        *result_block(is_error="true", result=f'"{LIMIT}"'),
        *job_log(
            "##[error]Action failed with error: Claude execution failed: result is_error:true"
        ),
    ]
    assert limit_message(lines) == LIMIT


@pytest.mark.parametrize(
    "lines",
    [
        # 리뷰를 마친 뒤 다른 단계에서 빨갰다. 결과 블록은 오류가 아니다.
        result_block(is_error="false", result=f'"{LIMIT}"'),
        # 오류이고 한도 문구지만 API 오류로 끝나지 않았다(본 한도 실행 셋은 모두 api_error 였다).
        result_block(is_error="true", result=f'"{LIMIT}"', reason="completed"),
        # 한도가 아닌 API 오류.
        result_block(is_error="true", result='"API Error: 500 Internal server error"'),
        # 주간 한도 밖의 한도 문구는 진짜 실패로 센다(독스트링의 못 보는 것). 지어낸 문구다.
        result_block(is_error="true", result='"You\'ve hit your session limit · resets 3pm"'),
        # 결과가 문자열이 아니다.
        result_block(is_error="true", result="null"),
        # Claude 단계 전에 끝났다(체크아웃 실패 등).
        job_log("##[error]Process completed with exit code 128."),
        # 한도 문구가 결과 블록 밖(Read 로 읽은 파일 원문 등)에만 있다.
        job_log(f"  {LIMIT}"),
    ],
)
def test_한도가_아닌_빨강은_문구를_내지_않는다(lines: list[str]) -> None:
    assert limit_message(lines) is None


def test_잡_로그의_접두는_gh_run_summary와_같은_모양으로_뗀다() -> None:
    # 이 도구는 스크립트로 돌아 tools.gh_run_summary 를 import 하지 못해 같은 패턴을 다시 짰다.
    assert LOG_PREFIX.pattern == gh_run_summary.PREFIX.pattern


def test_빨간_체크_런의_주소에서_잡_번호를_읽는다() -> None:
    snapshot = parse_snapshot(
        payload(
            run("claude-review", conclusion="failure", job="111"),
            run("claude-review", conclusion="failure", job="222"),
            run("verify"),
            coderabbit(),
        )
    )
    # 같은 이름의 빨간 실행은 모두 담고, 통과한 검사는 담지 않는다.
    assert snapshot.failed_jobs == {"claude-review": ("111", "222")}


def test_claude_review가_한도로_빨가면_실패로_세지_않고_CodeRabbit을_마저_기다린다() -> None:
    # PR #292 에서 리뷰를 요청한 직후 띄운 대기가 `끝: 실패 claude-review` 로 끝났다(대기열 327).
    limited = run("claude-review", conclusion="failure")
    script = Script(
        payload(run("verify"), limited, coderabbit(description=SKIPPED)),
        payload(
            run("verify"), limited, coderabbit(state="pending", description="Review in progress")
        ),
        payload(run("verify"), limited, coderabbit()),
        limits=[LIMIT],
    )
    code, out = waited(script)
    assert code == EXIT_PASSED
    assert script.sleeps == [30.0, 30.0]
    last = out.splitlines()[-1]
    assert "claude-review" in last
    assert "리뷰 없음" in last
    assert LIMIT in last
    assert f"CodeRabbit: {COMPLETED}" in last
    # 같은 잡의 로그는 한 번만 읽는다.
    assert script.classified == ["117440173217"]


def test_claude_review의_진짜_빨강은_곧바로_실패로_끝난다() -> None:
    script = Script(
        payload(
            run("verify"),
            run("claude-review", conclusion="failure"),
            coderabbit(description=SKIPPED),
        ),
        limits=[None],
    )
    code, out = waited(script)
    assert code == EXIT_FAILED
    assert out.splitlines()[-1] == "끝: 실패 claude-review"
    assert script.sleeps == []


def test_한도인지_가르지_못하면_실패로_세고_이유를_적는다() -> None:
    script = Script(
        payload(
            run("verify"),
            run("claude-review", conclusion="failure"),
            coderabbit(description=SKIPPED),
        ),
        limits=[FetchError("gh 가 60초 안에 돌아오지 않았다")],
    )
    code, out = waited(script)
    assert code == EXIT_FAILED
    assert out.splitlines()[-1] == "끝: 실패 claude-review"
    assert "가르지 못했다: 잡 117440173217 로그를 3번 읽지 못했다" in out
    assert "gh 가 60초 안에 돌아오지 않았다" in out
    # PR 조회처럼 max_fetch_errors(3) 번까지 읽어 본다.
    assert script.classified == ["117440173217"] * 3
    assert script.sleeps == [30.0, 30.0]


def test_가르지_못한_잡은_다른_검사를_기다리는_동안_다시_읽지_않는다() -> None:
    # 다른 검사가 아직 돌면 가르지 못한 뒤에도 대기가 이어진다. 그동안 조회마다 다시 읽으면
    # 실패마다 CALL_TIMEOUT 을 쓰고, 나중에 읽히면 낸 판정이 뒤집힌다(PR 직전 bug-perf-review).
    red = run("claude-review", conclusion="failure")
    running = payload(run("verify", status="in_progress"), red, coderabbit())
    script = Script(
        running,
        running,
        running,
        running,
        running,
        payload(run("verify"), red, coderabbit()),
        limits=[FetchError("gh 가 60초 안에 돌아오지 않았다")] * 3 + [LIMIT],
    )
    code, out = waited(script)
    assert code == EXIT_FAILED
    assert out.splitlines()[-1] == "끝: 실패 claude-review"
    assert "가르지 못했다: 잡 117440173217 로그를 3번 읽지 못했다" in out
    assert script.classified == ["117440173217"] * 3


def test_잡_로그_읽기가_한_번_실패해도_다음_조회에서_다시_읽어_한도를_가른다() -> None:
    # 나머지 검사가 모두 끝나 있어도 한 번의 gh 실패로 곧바로 실패로 끝나지 않는다.
    script = Script(
        payload(run("verify"), run("claude-review", conclusion="failure"), coderabbit()),
        limits=[FetchError("gh 가 60초 안에 돌아오지 않았다"), LIMIT],
    )
    code, out = waited(script)
    assert code == EXIT_PASSED
    assert f"claude-review: 계정 한도로 리뷰 없음({LIMIT})" in out.splitlines()[-1]
    assert script.sleeps == [30.0]


def test_잡_주소가_없으면_가르지_못한_것으로_실패로_센다() -> None:
    no_url = run("claude-review", conclusion="failure")
    assert isinstance(no_url, dict)
    del no_url["details_url"]
    script = Script(payload(run("verify"), no_url, coderabbit()), limits=[LIMIT])
    code, out = waited(script)
    assert code == EXIT_FAILED
    assert out.splitlines()[-1] == "끝: 실패 claude-review"
    assert "가르지 못했다: 체크 런에 잡 주소(details_url)가 없다" in out
    assert script.classified == []


@pytest.mark.parametrize("limits", [[None, LIMIT], [LIMIT, None]])
def test_같은_이름의_빨간_잡이_둘이면_모두_한도일_때만_뺀다(
    limits: list[str | None],
) -> None:
    # 진짜 실패와 한도로 빨간 재실행이 함께 남으면, 목록의 순서와 상관없이 실패다.
    script = Script(
        payload(
            run("verify"),
            run("claude-review", conclusion="failure", job="111"),
            run("claude-review", conclusion="failure", job="222"),
            coderabbit(),
        ),
        limits=limits,
    )
    code, out = waited(script)
    assert code == EXIT_FAILED
    assert out.splitlines()[-1] == "끝: 실패 claude-review"
    assert "리뷰 없음" not in out


def test_같은_이름의_빨간_잡이_모두_한도면_뺀다() -> None:
    script = Script(
        payload(
            run("verify"),
            run("claude-review", conclusion="failure", job="111"),
            run("claude-review", conclusion="failure", job="222"),
            coderabbit(),
        ),
        limits=[LIMIT],
    )
    code, _ = waited(script)
    assert code == EXIT_PASSED
    assert script.classified == ["111", "222"]


def test_claude_review가_한도여도_다른_실패가_있으면_그것만_실패로_든다() -> None:
    script = Script(
        payload(
            run("verify", conclusion="failure"),
            run("claude-review", conclusion="failure"),
            coderabbit(),
        ),
        limits=[LIMIT],
    )
    code, out = waited(script)
    assert code == EXIT_FAILED
    assert out.splitlines()[-1] == "끝: 실패 verify"
    assert LIMIT in out


def test_다른_검사가_빨가면_한도를_가르지_않는다() -> None:
    # 로그를 읽는 것은 claude-review 뿐이다. 다른 검사의 빨강은 한도 문구가 있어도 실패다.
    script = Script(
        payload(run("verify", conclusion="failure"), run("claude-review"), coderabbit(), head=HEAD),
        limits=[LIMIT],
    )
    code, out = waited(script)
    assert code == EXIT_FAILED
    assert out.splitlines()[-1] == "끝: 실패 verify"
    assert script.classified == []


def test_잡_로그는_시간_제한을_두고_읽고_실패하면_조회_실패로_센다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[object] = []

    def stuck(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen.append(kwargs.get("timeout"))
        raise subprocess.TimeoutExpired(args, CALL_TIMEOUT)

    monkeypatch.setattr(subprocess, "run", stuck)
    with pytest.raises(FetchError):
        job_limit("117440173217")
    assert seen == [CALL_TIMEOUT]


def test_PR_헤드가_로컬_HEAD로_바뀌기를_기다린다() -> None:
    # 푸시 직후 PR이 아직 옛 헤드를 가리키면 옛 헤드의 초록을 보고 끝나면 안 된다.
    script = Script(green(head=OLD_HEAD), green())
    code, _ = waited(script)
    assert code == EXIT_PASSED
    assert script.sleeps == [30.0]


def test_헤드가_유예를_넘겨도_다르면_기다릴_수_없다() -> None:
    script = Script(green(head=OLD_HEAD))
    code, out = waited(script, options(head_grace=60.0))
    assert code == EXIT_CANNOT_WAIT
    assert script.sleeps == [30.0, 30.0]
    assert OLD_HEAD[:7] in out
    assert HEAD[:7] in out


def test_기다리던_헤드가_바뀌면_곧바로_끝난다() -> None:
    # 새 푸시가 있으면 앞 대기는 유예를 기다리지 않고 바뀐 헤드를 알리며 끝난다.
    script = Script(payload(run("verify", status="in_progress")), green(head=NEW_HEAD))
    code, out = waited(script)
    assert code == EXIT_CANNOT_WAIT
    assert script.sleeps == [30.0]
    assert NEW_HEAD[:7] in out.splitlines()[-1]


def test_시간_제한을_넘기면_남은_이름을_찍는다() -> None:
    script = Script(payload(run("python", status="in_progress"), run("verify")))
    code, out = waited(script, options(timeout=90.0))
    assert code == EXIT_TIMED_OUT
    assert script.sleeps == [30.0, 30.0, 30.0]
    last = out.splitlines()[-1]
    assert "python" in last
    assert "claude-review" in last
    assert "CodeRabbit" in last
    # `gh pr checks` 는 클라우드 세션에서 막힌다. 물음표가 든 주소라 따옴표째로 안내한다.
    commit = f"repos/{{owner}}/{{repo}}/commits/{HEAD}"
    assert f'`gh api "{commit}/check-runs?per_page=100"`' in last


def test_충돌이면_검사를_기다리지_않는다() -> None:
    # 충돌한 PR에는 pull_request 워크플로가 돌지 않아, 기다리면 시간 제한까지 간다
    # (일지 2026-10-12-34).
    script = Script(payload(mergeable=False))
    code, out = waited(script)
    assert code == EXIT_FAILED, out
    assert "충돌" in out.splitlines()[-1]
    assert script.sleeps == []


def test_충돌이면_검사가_다_끝났어도_1이다() -> None:
    script = Script(
        payload(
            run("python"),
            run("verify"),
            run("claude-review"),
            coderabbit(),
            mergeable=False,
        )
    )
    code, out = waited(script)
    assert code == EXIT_FAILED
    assert "충돌" in out.splitlines()[-1]


def test_충돌_여부가_아직_계산되지_않았으면_충돌로_보지_않는다() -> None:
    # GitHub 는 병합할 수 있는지를 뒤에서 계산해, 그동안의 조회는 null 을 준다.
    pending = payload(run("verify", status="in_progress"), mergeable=None)
    code, out = waited(Script(pending, green()))
    assert code == EXIT_PASSED, out


def test_충돌_여부가_계산되지_않았어도_검사가_모두_통과했으면_기다리지_않고_끝난다() -> None:
    # 못 보는 것. 병합할 수 있는지는 병합 직전의 확인이 다시 본다.
    script = Script(
        payload(run("verify"), run("claude-review"), coderabbit(), mergeable=None),
    )
    code, _ = waited(script)
    assert code == EXIT_PASSED
    assert script.sleeps == []


def test_gh가_한_번_실패하면_다시_본다() -> None:
    script = Script(FetchError("HTTP 502"), green())
    code, _ = waited(script)
    assert code == EXIT_PASSED


def test_gh_실패는_사이에_성공이_끼면_처음부터_센다() -> None:
    pending = payload(run("verify", status="in_progress"))
    script = Script(
        FetchError("HTTP 502"),
        FetchError("HTTP 502"),
        pending,
        FetchError("HTTP 502"),
        FetchError("HTTP 502"),
        green(),
    )
    code, _ = waited(script)
    assert code == EXIT_PASSED
    assert len(script.fetched) == 6


def test_gh가_연달아_실패하면_기다릴_수_없다() -> None:
    script = Script(FetchError("HTTP 502"))
    code, out = waited(script)
    assert code == EXIT_CANNOT_WAIT
    assert "HTTP 502" in out
    assert len(script.fetched) == 3


def test_gh_호출이_멈추면_시간_제한으로_끊고_조회_실패로_센다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 멈춘 gh 는 subprocess.run 에서 돌아오지 않아 대기의 시간 제한에도 걸리지 않는다
    # (PR 직전 버그 리뷰). 호출 하나에 시간 제한을 두고, 넘기면 연속 실패로 센다.
    seen: list[object] = []

    def stuck(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen.append(kwargs.get("timeout"))
        raise subprocess.TimeoutExpired(args, CALL_TIMEOUT)

    monkeypatch.setattr(subprocess, "run", stuck)
    with pytest.raises(FetchError):
        fetch_pr("221")
    assert seen == [CALL_TIMEOUT]


def test_fetch_pr은_PR과_그_헤드의_상태와_체크_런을_모두_gh_api로_읽는다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # `gh pr view` 는 클라우드 세션에서 HTTP 403 이다(대기열 wait-ci-gh-pr-view-in-cloud).
    commit = f"repos/{{owner}}/{{repo}}/commits/{HEAD}"
    answers: dict[str, Json] = {
        "repos/{owner}/{repo}/pulls/221": {"head": {"sha": HEAD}, "mergeable": False},
        f"{commit}/status?per_page=100": {"state": "pending", "statuses": [coderabbit()]},
        f"{commit}/check-runs?per_page=100": {"total_count": 1, "check_runs": [run("verify")]},
    }
    calls: list[list[str]] = []
    timeouts: list[object] = []

    def gh(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        timeouts.append(kwargs.get("timeout"))
        body = json.dumps(answers.get(args[2]))
        return subprocess.CompletedProcess(args, 0, stdout=body, stderr="")

    monkeypatch.setattr(subprocess, "run", gh)
    fetched = fetch_pr("221")
    assert {tuple(args[:2]) for args in calls} == {("gh", "api")}
    assert fetched == payload(run("verify"), coderabbit(), mergeable=False)
    assert timeouts == [CALL_TIMEOUT] * len(calls)


def test_검사를_읽는_사이에_헤드가_바뀌면_옛_헤드의_검사를_버린다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 새 푸시는 옛 헤드의 실행을 취소한다. 그 취소를 새 헤드나 옛 헤드의 실패로 읽으면, 다시
    # 띄우라고 끝나야 할 대기가 고칠 실패가 있다고 끝난다.
    pushed = "e" * 40
    heads = iter((HEAD, pushed))

    def gh(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if "/pulls/" in args[2]:
            body: Json = {"head": {"sha": next(heads)}, "mergeable": None}
        else:
            body = {"statuses": [], "check_runs": [run("verify", conclusion="cancelled")]}
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(body), stderr="")

    monkeypatch.setattr(subprocess, "run", gh)
    assert fetch_pr("221") == payload(head=pushed, mergeable=None)


@pytest.mark.parametrize("body", [[], {"message": "x"}, {"head": None}, {"head": {"sha": ""}}])
def test_PR_응답에_머리_커밋이_없으면_조회_실패로_센다(
    body: Json, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 빈 커밋으로 상태를 물으면 다른 자리의 오류가 되어 까닭이 가려진다.
    def gh(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(body), stderr="")

    monkeypatch.setattr(subprocess, "run", gh)
    with pytest.raises(FetchError, match="머리 커밋"):
        fetch_pr("221")


def test_check_runs_조회가_실패하면_조회_실패로_센다(monkeypatch: pytest.MonkeyPatch) -> None:
    def gh(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        if "check-runs" in args[2]:
            return subprocess.CompletedProcess(args, 1, stdout="", stderr="HTTP 502")
        body: Json = {"head": {"sha": HEAD}, "statuses": []}
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(body), stderr="")

    monkeypatch.setattr(subprocess, "run", gh)
    with pytest.raises(FetchError, match="HTTP 502"):
        fetch_pr("221")


def test_gh를_띄우지_못하면_조회_실패로_센다(monkeypatch: pytest.MonkeyPatch) -> None:
    def denied(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        raise PermissionError(args[0])

    monkeypatch.setattr(subprocess, "run", denied)
    with pytest.raises(FetchError):
        fetch_pr("221")


def test_로컬_HEAD를_읽는_git이_멈추면_끝_줄을_찍고_기다릴_수_없다(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # claude-review 가 짚었다. gh 에만 시간 제한을 두면 git 이 멈출 때 대기가 시작도 못 한다.
    seen: list[object] = []

    def stuck(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        seen.append(kwargs.get("timeout"))
        raise subprocess.TimeoutExpired(args, CALL_TIMEOUT)

    monkeypatch.setattr(subprocess, "run", stuck)
    code = main(["221"])
    assert code == EXIT_CANNOT_WAIT
    assert seen == [CALL_TIMEOUT]
    assert capsys.readouterr().out.splitlines()[-1].startswith("끝:")


@pytest.mark.parametrize(
    "argv",
    [
        ["abc"],
        ["²"],  # isdigit 은 참이지만 gh 가 받지 못한다
        ["221", "--interval", "0"],
        ["221", "--head", "abc1234"],  # 짧은 SHA 는 PR 헤드와 끝내 같지 않다
    ],
)
def test_인자가_잘못되면_gh를_부르기_전에_끝_줄을_찍고_2로_끝난다(
    argv: list[str], capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        raise AssertionError(f"부르지 않아야 한다: {args}")

    monkeypatch.setattr(subprocess, "run", forbidden)
    code = main(argv)
    assert code == EXIT_USAGE
    assert capsys.readouterr().out.splitlines()[-1].startswith("끝:")


# CodeRabbit 의 거절 글. 답 코멘트와 요약 코멘트의 본문은 이 저장소의 PR 에 달린 것에서 판정에 쓰는
# 줄만 남겼다(PR 127·153·175·211 의 답, PR 345 의 요약. 2026-12-30 에 `gh api` 로 받아 손으로 봤다).
HEAD_DATE = "2026-12-30T12:29:57Z"
ASKED = "2026-12-30T12:58:12Z"
ANSWERED = "2026-12-30T12:58:33Z"
NOT_REQUESTED = "CodeRabbit 리뷰가 요청되지 않았다"
NO_ANSWER = "거절의 글이 없"
BOT = "coderabbitai[bot]"
REPLY_MARKER = "<!-- This is an auto-generated reply by CodeRabbit -->"
LIMIT_MARKER = "<!-- This is an auto-generated comment: rate limited by coderabbit.ai -->"


def comment(
    body: str, created: str, updated: str = "", login: str = BOT, association: str = "OWNER"
) -> Json:
    """`…/issues/<N>/comments` 의 항목 하나. association 은 글쓴이와 저장소의 관계다."""
    return {
        "body": body,
        "created_at": created,
        "updated_at": updated or created,
        "author_association": association,
        "user": {"login": login, "type": "Bot" if login.endswith("[bot]") else "User"},
    }


def request(
    created: str = ASKED, body: str = "@coderabbitai review", association: str = "OWNER"
) -> Json:
    text = f"{body}\n\n---\n_Generated by [Claude Code](x)_"
    return comment(text, created, login="someone", association=association)


def bare_reply(sentence: str, created: str = ANSWERED) -> Json:
    """요청에 단 답. PR 211 처럼 머리말 없이 표지 뒤에 문장만 있다."""
    return comment(f"<!-- coderabbit-ai-generated:v1 -->\n\n{REPLY_MARKER}\n{sentence}", created)


def reply(sentence: str, created: str = ANSWERED, title: str = "Action not completed") -> Json:
    """요청에 단 답. 머리말(title)을 접은 글에 문장이 든다."""
    return bare_reply(
        f"<details>\n<summary>{title}</summary>\n<dl>\n<dd>\n<br>\n\n"
        f"{sentence}\n\n> Note: CodeRabbit is an incremental review system.\n\n"
        "</dd>\n</dl>\n</details>",
        created,
    )


def summary(updated: str = ANSWERED, minutes: str = "22 minutes", head: str = HEAD) -> Json:
    """한도에 걸린 요약 코멘트. PR 을 열 때 달리고 그 뒤로 고쳐진다."""
    body = (
        "<!-- This is an auto-generated comment: summarize by coderabbit.ai -->\n"
        f"{LIMIT_MARKER}\n\n> [!WARNING]\n> ## Review limit reached\n> \n"
        f"> **Next included review available in {minutes}.**\n"
        f"> Reviewing files that changed from the base of the PR and between {OLD_HEAD} and "
        f"{head}.\n"
        "<!-- end of auto-generated comment: rate limited by coderabbit.ai -->\n"
    )
    return comment(body, "2026-12-30T09:32:18Z", updated)


def talk(*comments: Json, since: str = HEAD_DATE, runs: Sequence[Json] = ()) -> Json:
    """`fetch_talk` 의 출력. runs 는 접지 않은 CodeRabbit 의 체크 런 목록이다."""
    return {"since": since, "comments": list(comments), "runs": list(runs)}


def skipped_head() -> Json:
    """거절됐거나 요청하기 전의 헤드. CodeRabbit 의 체크 런이 건너뜀이고 나머지는 통과다."""
    return payload(run("verify"), run("claude-review"), coderabbit_run("skipped", SKIPPED))


def refused(*talks: Json | FetchError) -> Script:
    return Script(skipped_head(), talks=talks)


@pytest.mark.parametrize(
    ("answers", "until"),
    [
        # PR 345. 답 코멘트 없이 요약 코멘트만 고쳐졌다. 12:58:33 의 22분 뒤를 분 단위로 올렸다.
        ((summary(),), "2026-12-30 13:21 UTC"),
        ((summary(minutes="1 minute"),), "2026-12-30 13:00 UTC"),
        # 답 코멘트가 분을 적었으면 답의 것을 든다.
        (
            (reply("Review rate limited. More included reviews will be available in 20 minutes."),),
            "2026-12-30 13:19 UTC",
        ),
        # 분이 없는 답은 요약 코멘트의 분을 쓴다.
        ((reply("Review rate limited."), summary()), "2026-12-30 13:21 UTC"),
        # 어느 글에도 분이 없으면 시각을 모른다고 적는다.
        ((reply("Review rate limited."),), "풀리는 시각은 글에 없다"),
    ],
)
def test_시간당_한도로_거절된_요청은_통과로_끝내고_풀리는_시각을_적는다(
    answers: tuple[Json, ...], until: str
) -> None:
    # 도구가 `리뷰가 요청되지 않았다` 며 다시 요청하라고 끝났다
    # (대기열 wait-ci-coderabbit-file-limit).
    script = refused(talk(request(), *answers))
    code, out = waited(script)
    last = out.splitlines()[-1]
    assert code == EXIT_PASSED, out
    assert NOT_REQUESTED not in out
    head = "끝: 모두 통과. CodeRabbit: 시간당 한도로 리뷰 없음"
    assert last.startswith(f"{head}({RATE_LIMITED})")
    assert until in last
    assert "다시 남기지 않는다" in last
    assert SKIPPED not in last
    # 요청 유예(60초) 안의 조회도 읽어 요청을 처음 본 때를 잡는다.
    assert script.sleeps == [30.0, 30.0]
    assert script.talked == [HEAD] * 3


@pytest.mark.parametrize("answer", [reply, bare_reply])
def test_파일_수_한도로_거절되면_다시_요청하지_말라고_한다(
    answer: Callable[[str], Json],
) -> None:
    sentence = "Review skipped: 114 files exceed the limit of 100."
    code, out = waited(refused(talk(request(), answer(sentence))))
    last = out.splitlines()[-1]
    assert code == EXIT_PASSED, out
    assert "파일 수 한도로 리뷰 없음(114 files exceed the limit of 100)" in last
    assert "다시 요청하지 않" in last
    # claude-review 도 리뷰가 없을 수 있어 봇 이름으로 판정하라고 적지 않는다.
    assert "받은 리뷰로 판정한다" in last
    assert "claude-review" not in last


@pytest.mark.parametrize("body", ["@coderabbitai review", "@coderabbitai full review"])
def test_요청했는데_거절의_글이_없으면_없다고_적고_끝난다(body: str) -> None:
    # PR 238. 두 번 요청했는데 답 코멘트가 없었고 체크는 건너뜀 그대로였다.
    code, out = waited(refused(talk(request(body=body))))
    last = out.splitlines()[-1]
    assert code == EXIT_CANNOT_WAIT
    assert NO_ANSWER in last
    assert NOT_REQUESTED not in out


@pytest.mark.parametrize(
    "comments",
    [
        (),
        # 앞 머리의 요청과 그 거절. 새 머리는 아직 요청하지 않았다.
        (
            request("2026-12-30T12:00:00Z"),
            reply("Review rate limited.", "2026-12-30T12:00:09Z"),
            summary("2026-12-30T12:00:09Z"),
        ),
        # PR 을 열 때부터 한도였고 아직 요청하지 않았다. 출시 PR 은 요청하지 않는 것이 정상이다.
        (summary(),),
        # 요청은 줄 머리에서만 센다. 다른 글에 인용한 말은 요청이 아니다.
        (comment("병합 전에 `@coderabbitai review` 를 남긴다", ASKED, login="someone"),),
        # 봇의 글은 요청이 아니다.
        (comment("@coderabbitai review", ASKED, login="claude[bot]"),),
        # 저장소 관계자가 아닌 사람의 요청은 세지 않는다. 공개 저장소라 누구나 글을 단다.
        (request(association="NONE"), reply("Review rate limited.")),
        (request(association="CONTRIBUTOR"), summary()),
        # 요약 코멘트의 체크박스로 한 요청은 보지 못한다(독스트링의 못 보는 것).
        (comment("- [x] <!-- {} --> Trigger review", "2026-12-30T09:32:18Z", ASKED),),
    ],
)
def test_이_헤드의_요청이_없으면_요청하라고_끝난다(comments: tuple[Json, ...]) -> None:
    code, out = waited(refused(talk(*comments)))
    assert code == EXIT_CANNOT_WAIT
    assert out.splitlines()[-1] == (
        f"끝: {NOT_REQUESTED}. `@coderabbitai review` 를 남기고 다시 띄운다"
    )


@pytest.mark.parametrize(
    "answer",
    [
        # 앞 요청의 거절. 마지막 요청 뒤의 글만 답이다.
        reply("Review rate limited.", "2026-12-30T12:40:00Z"),
        summary("2026-12-30T12:40:00Z"),
        # 거절이 아닌 답이 거절 문구를 옮겨 적었다(지은 입력이다).
        comment(
            f"{REPLY_MARKER}\n<summary>Analysis chain</summary>\n통과 줄(`Review rate limited`)\n"
            "Review rate limited.\n",
            ANSWERED,
        ),
        # 사람이 거절 글을 옮겨 적었다.
        comment(f"{REPLY_MARKER}\nReview rate limited.", ANSWERED, login="someone"),
        comment(f"{LIMIT_MARKER}\n## Review limit reached", ANSWERED, login="someone"),
        # 요약 코멘트가 표지를 본문 속에 옮겨 적었다. 줄 머리의 표지만 읽는다.
        comment(
            "<!-- This is an auto-generated comment: summarize by coderabbit.ai -->\n"
            f"이 PR 은 `{LIMIT_MARKER}` 를 읽는다\n",
            ANSWERED,
        ),
        # CodeRabbit 이 문구를 바꾸면 거절로 읽지 못한다(독스트링의 못 보는 것).
        reply("You have reached your review quota."),
        # 옛 헤드를 본 한도 구획이 남은 요약 코멘트가 요청 뒤에 다른 까닭으로 고쳐졌다.
        summary(head=OLD_HEAD),
        # 어느 커밋을 봤는지 없는 구획은 이 헤드의 것인지 알 수 없다.
        comment(
            "<!-- This is an auto-generated comment: summarize by coderabbit.ai -->\n"
            f"{LIMIT_MARKER}\n## Review limit reached\n"
            "<!-- end of auto-generated comment: rate limited by coderabbit.ai -->\n",
            ANSWERED,
        ),
    ],
)
def test_마지막_요청의_거절이_아닌_글은_거절로_읽지_않는다(answer: Json) -> None:
    code, out = waited(refused(talk(request("2026-12-30T12:35:00Z"), request(), answer)))
    assert code == EXIT_CANNOT_WAIT, out
    assert NO_ANSWER in out.splitlines()[-1]


def test_커밋_시각_뒤의_요청은_푸시보다_앞이어도_이_헤드의_것으로_센다() -> None:
    # 못 보는 것. 푸시 시각은 REST 에 없어 머리 커밋의 시각으로 가른다. 커밋하고 푸시하기 전에 남긴
    # 요청(옛 헤드의 것)도 이 헤드의 요청으로 읽는다.
    asked = "2026-12-30T12:29:58Z"
    code, out = waited(refused(talk(request(asked), reply("Review rate limited.", ANSWERED))))
    assert code == EXIT_PASSED, out


def test_요약_코멘트가_나중에_고쳐지면_풀리는_시각이_그만큼_늦게_나온다() -> None:
    # 못 보는 것. 요약 코멘트에는 거절한 시각이 없어 마지막으로 고친 시각에 분을 더한다.
    code, out = waited(refused(talk(request(), summary("2026-12-30T13:10:00Z"))))
    assert code == EXIT_PASSED
    assert "2026-12-30 13:32 UTC" in out.splitlines()[-1]


def test_같은_헤드의_옛_거절_구획이_요청_뒤에_고쳐지면_새_요청의_거절로_읽는다() -> None:
    # 못 보는 것. 구획에는 본 커밋만 있고 어느 요청의 것인지는 없다. 요청이 받아들여지면 요청 유예
    # 안에 체크가 진행 중이 되어 이 갈래에 오지 않는 것에 기댄다.
    first = request("2026-12-30T12:35:00Z")
    code, out = waited(refused(talk(first, request(), summary("2026-12-30T12:59:00Z"))))
    assert code == EXIT_PASSED, out


def test_요청을_받아들인_답이_있으면_요약_코멘트의_한도_구획을_읽지_않는다() -> None:
    accepted = reply("Review finished.", title="Action performed")
    code, out = waited(refused(talk(request(), accepted, summary())))
    assert code == EXIT_CANNOT_WAIT, out
    assert NO_ANSWER in out.splitlines()[-1]


def test_대기_중에_들어온_요청은_처음_본_때부터_요청_유예를_기다린다() -> None:
    # 요청 직전에 검사가 다 끝나 있으면, 받아들여진 요청도 아직 건너뜀으로 보인다. 유예를 대기의
    # 시작부터만 재면 옛 거절의 글을 새 요청의 답으로 읽어 리뷰 전에 통과로 끝난다.
    refused_first = reply("Review rate limited.", "2026-12-30T12:35:09Z")
    before = talk(request("2026-12-30T12:35:00Z"), refused_first)
    after = talk(request("2026-12-30T12:35:00Z"), request(), summary())
    running = payload(
        run("verify"), run("claude-review"), coderabbit_run("", "", status="in_progress")
    )
    script = Script(
        payload(
            run("verify", status="in_progress"),
            run("claude-review"),
            coderabbit_run("skipped", SKIPPED),
        ),
        skipped_head(),
        skipped_head(),
        running,
        payload(run("verify"), run("claude-review"), coderabbit_run("success", "Finished")),
        talks=[before, after],
    )
    code, out = waited(script)
    assert code == EXIT_PASSED, out
    assert out.endswith("CodeRabbit: Finished")


def test_요청이_없다가_들어오면_그때부터_요청_유예를_기다린다() -> None:
    script = Script(skipped_head(), talks=[talk(), talk(), talk(request(), summary())])
    code, out = waited(script)
    assert code == EXIT_PASSED, out
    # 요청을 처음 본 것이 셋째 조회(60초)라 120초에 끝난다.
    assert script.sleeps == [30.0] * 4


def test_코드_블록_안의_줄_머리_요청도_요청으로_센다() -> None:
    # 못 보는 것. 글의 문법을 읽지 않고 줄 머리만 본다.
    quoted = comment("```\n@coderabbitai review\n```", ASKED, login="someone")
    code, out = waited(refused(talk(quoted)))
    assert code == EXIT_CANNOT_WAIT
    assert NO_ANSWER in out.splitlines()[-1]


def test_커밋한_기계의_시계가_앞서면_곧바로_남긴_요청을_놓친다() -> None:
    # 못 보는 것. 커밋 시각이 GitHub 의 시계보다 앞으로 적히면 그 뒤의 요청이 앞선 것으로 읽힌다.
    asked = talk(request(), reply("Review rate limited."), since="2026-12-30T12:59:00Z")
    code, out = waited(refused(asked))
    assert code == EXIT_CANNOT_WAIT
    assert NOT_REQUESTED in out.splitlines()[-1]


def test_접힌_진행_중_실행이_있으면_거절의_글이_있어도_끝내지_않는다() -> None:
    # 기본 체크 런 목록은 같은 check suite 의 앞 실행을 접는다. 앞 요청의 리뷰가 도는 중에 뒤
    # 요청이 거절되면 새 건너뜀만 보여, 리뷰 중인 헤드를 리뷰 없음으로 통과시킨다.
    running = coderabbit_run("", "Review in progress", status="in_progress")
    hidden = talk(request(), summary(), runs=[coderabbit_run("skipped", SKIPPED), running])
    done = talk(request(), summary(), runs=[coderabbit_run("skipped", SKIPPED)])
    script = refused(hidden, hidden, hidden, hidden, done)
    code, out = waited(script)
    assert code == EXIT_PASSED, out
    assert script.sleeps == [30.0] * 4


def test_끝나지_않은_채_남은_CodeRabbit_실행이_있으면_시간_초과로_끝난다() -> None:
    # 못 보는 것. 접힌 실행이 끝내 끝나지 않으면 거절도 요청 없음도 가르지 않고 기다린다.
    stuck = talk(runs=[coderabbit_run("", "", status="queued")])
    code, out = waited(refused(stuck), options(timeout=120.0))
    assert code == EXIT_TIMED_OUT, out
    assert "CodeRabbit(건너뜀)" in out.splitlines()[-1]


def test_다른_검사가_빨가면_코멘트를_읽지_않고_실패로_끝난다() -> None:
    script = Script(
        payload(
            run("verify", conclusion="failure"),
            run("claude-review"),
            coderabbit_run("skipped", SKIPPED),
        ),
        talks=[talk(request(), summary())],
    )
    code, out = waited(script)
    assert code == EXIT_FAILED
    assert out.splitlines()[-1] == "끝: 실패 verify"
    assert script.talked == []


def test_건너뜀이_아니면_코멘트를_읽지_않는다() -> None:
    script = Script(green())
    assert waited(script)[0] == EXIT_PASSED
    assert script.talked == []


def test_한도여도_다른_검사가_돌면_끝날_때까지_기다린다() -> None:
    running = payload(
        run("verify", status="in_progress"),
        run("claude-review"),
        coderabbit_run("skipped", SKIPPED),
    )
    script = Script(running, running, running, skipped_head(), talks=[talk(request(), summary())])
    code, _ = waited(script)
    assert code == EXIT_PASSED
    # 다른 검사가 도는 동안에는 읽지 않는다. 끝난 것을 본 90초에 읽고 60초를 더 기다린다.
    assert script.sleeps == [30.0] * 5
    assert script.talked == [HEAD] * 3


def test_코멘트_읽기가_한_번_실패하면_다음_조회에서_다시_읽는다() -> None:
    failed = FetchError("HTTP 502")
    script = refused(failed, failed, talk(request(), summary()))
    code, out = waited(script)
    assert code == EXIT_PASSED, out


def test_코멘트를_읽지_못하면_통과로_끝내지_않고_읽지_못했다고_적는다() -> None:
    script = refused(FetchError("HTTP 502"))
    code, out = waited(script)
    assert code == EXIT_CANNOT_WAIT
    assert "코멘트를 3번 읽지 못해" in out
    assert "HTTP 502" in out
    # 이미 요청해 거절됐을 수 있어 요청하라고 끝내지 않는다.
    last = out.splitlines()[-1]
    assert "코멘트를 보고" in last
    assert "남기고 다시 띄운다" not in last
    assert script.sleeps == [30.0, 30.0]
    assert script.talked == [HEAD] * 3


def test_코멘트_읽기_실패는_사이에_성공이_끼면_처음부터_센다() -> None:
    failed = FetchError("HTTP 502")
    asked = talk(request(), summary())
    script = refused(failed, failed, asked, failed, failed, asked)
    code, out = waited(script)
    assert code == EXIT_PASSED, out


def test_fetch_talk은_머리_커밋의_시각과_그_뒤의_코멘트를_쪽마다_gh_api로_읽는다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    timeouts: list[object] = []
    full: list[Json] = [request() for _ in range(100)]

    def gh(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert args[:2] == ["gh", "api"]
        calls.append(args[2])
        timeouts.append(kwargs.get("timeout"))
        body: Json = {"committer": {"date": HEAD_DATE}}
        if "/issues/" in args[2]:
            body = full if args[2].endswith("&page=1") else [summary()]
        if "check-runs" in args[2]:
            body = {"total_count": 1, "check_runs": [coderabbit_run()]}
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(body), stderr="")

    monkeypatch.setattr(subprocess, "run", gh)
    assert fetch_talk("221", HEAD) == talk(*full, summary(), runs=[coderabbit_run()])
    comments = f"repos/{{owner}}/{{repo}}/issues/221/comments?since={HEAD_DATE}&per_page=100"
    assert calls == [
        f"repos/{{owner}}/{{repo}}/git/commits/{HEAD}",
        f"repos/{{owner}}/{{repo}}/commits/{HEAD}/check-runs?check_name=CodeRabbit&filter=all"
        "&per_page=100",
        f"{comments}&page=1",
        f"{comments}&page=2",
    ]
    assert timeouts == [CALL_TIMEOUT] * 4


@pytest.mark.parametrize(
    ("commit", "runs", "comments", "why"),
    [
        ({}, {"check_runs": []}, [], "committer.date"),
        ({"committer": {"date": ""}}, {"check_runs": []}, [], "committer.date"),
        ({"committer": {"date": HEAD_DATE}}, {"message": "x"}, [], "check_runs"),
        ({"committer": {"date": HEAD_DATE}}, {"check_runs": []}, {}, "목록이 아니다"),
    ],
)
def test_커밋_시각이나_체크_런이나_코멘트_목록이_없으면_조회_실패로_센다(
    commit: Json, runs: Json, comments: Json, why: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 빈 시각으로 읽으면 앞 머리의 요청까지 이 헤드의 것이 된다.
    def gh(args: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        body = comments if "/issues/" in args[2] else commit
        if "check-runs" in args[2]:
            body = runs
        return subprocess.CompletedProcess(args, 0, stdout=json.dumps(body), stderr="")

    monkeypatch.setattr(subprocess, "run", gh)
    with pytest.raises(FetchError, match=why):
        fetch_talk("221", HEAD)
