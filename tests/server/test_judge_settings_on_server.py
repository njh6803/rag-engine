"""판정기의 설정 셋을 넣은 서버(eval-screen 티켓 22, 명세 eval-screen "설정", 원칙 V).

실제 uvicorn 서버를 설정마다 띄워 본다. 셋이 하나도 없거나 일부만 있어도 서버가 뜨는지, 일부만
있으면 빠진 이름만 시작 로그에 한 줄 남는지, 키를 넣은 설치의 진단 묶음과 응답과 로그에 키가 한
번도 나오지 않는지를 본다. 주소가 주소로 읽히지 않는 설치에서도 서버가 뜨고 판정기가 없다고 내는지
본다. 키는 가짜 값이고 LLM에는 요청을 보내지 않는다.
"""

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Final

import httpx
import pytest
from tests.harness import LogCapture, RunningServer
from tests.support.claude_stub import JUDGE_API_KEY, JUDGE_MODEL
from tests.support.login_world import (
    STRONG_PASSWORD,
    FakeClock,
    RecordingHasher,
    World,
    logged_in_cookie,
    seed_account,
)

from rag_engine.domain.operators import OperatorTier

BUNDLES: Final = "/api/v1/admin/diagnostic-bundles"
OPTIONS: Final = "/api/v1/admin/evaluation-options"
URL_SECRET: Final = "SECRET-IN-JUDGE-URL"
JUDGE: Final[Mapping[str, str]] = {
    "judge_url": f"https://judge:{URL_SECRET}@llm.example.org/v1",
    "judge_model": JUDGE_MODEL,
    "judge_api_key": JUDGE_API_KEY,
}


def _started(server: RunningServer, logs: LogCapture) -> str:
    """서버가 요청 하나에 답한 뒤까지 찍은 로그. 시작 로그가 모두 든다."""
    assert httpx.get(f"{server.base_url}/health").status_code == 200
    logs.events("http_request", count=1)
    return logs.text()


def test_셋이_하나도_없으면_서버가_뜨고_판정기_로그를_남기지_않는다(
    run_server: Callable[..., RunningServer], capsys: pytest.CaptureFixture[str]
) -> None:
    text = _started(run_server(), LogCapture(capsys))

    assert "judge_settings_incomplete" not in text


def test_셋이_모두_있으면_서버가_뜨고_판정기_로그와_값을_남기지_않는다(
    run_server: Callable[..., RunningServer], capsys: pytest.CaptureFixture[str]
) -> None:
    text = _started(run_server(**JUDGE), LogCapture(capsys))

    assert "judge_settings_incomplete" not in text
    assert all(value not in text for value in JUDGE.values())


@pytest.mark.parametrize("missing", JUDGE)
def test_하나씩_빠지면_서버가_뜨고_빠진_이름만_시작_로그에_한_줄_남긴다(
    run_server: Callable[..., RunningServer],
    capsys: pytest.CaptureFixture[str],
    missing: str,
) -> None:
    logs = LogCapture(capsys)
    given = {name: value for name, value in JUDGE.items() if name != missing}

    text = _started(run_server(**given), logs)

    (event,) = logs.events("judge_settings_incomplete", count=1)
    assert event["level"] == "warning"
    assert event["missing"] == f"RAG_{missing.upper()}"
    assert all(value not in text for value in given.values())


def test_주소가_주소로_읽히지_않으면_서버가_뜨고_이름만_남기며_판정기가_없다고_낸다(
    run_server: Callable[..., RunningServer], capsys: pytest.CaptureFixture[str]
) -> None:
    logs = LogCapture(capsys)
    clock = FakeClock()
    hasher = RecordingHasher()
    broken = {**JUDGE, "judge_url": f"https://judge:{URL_SECRET}/x@llm.example.org"}
    server = run_server(clock=clock, hasher=hasher, **broken)
    seed_account(server.settings, "alice", STRONG_PASSWORD, tier=OperatorTier.SYSTEM_ADMIN)

    options = httpx.get(
        server.base_url + OPTIONS, headers=logged_in_cookie(World(server, clock, hasher))
    )
    (event,) = logs.events("judge_settings_invalid", count=1)

    assert options.status_code == 200
    assert [options.json()["judge_configured"], options.json()["judge_model"]] == [False, None]
    assert [event["level"], event["invalid"]] == ["warning", "RAG_JUDGE_URL"]
    assert URL_SECRET not in logs.text() + options.text
    assert JUDGE_API_KEY not in logs.text() + options.text


def test_키를_넣은_설치의_진단_묶음과_응답과_로그에_키가_한_번도_없다(
    run_server: Callable[..., RunningServer], capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    logs = LogCapture(capsys)
    folder = tmp_path / "diag"
    folder.mkdir()
    clock = FakeClock()
    hasher = RecordingHasher()
    server = run_server(clock=clock, hasher=hasher, diag_dir=folder, **JUDGE)
    seed_account(server.settings, "alice", STRONG_PASSWORD, tier=OperatorTier.SYSTEM_ADMIN)
    headers = logged_in_cookie(World(server, clock, hasher))

    created = httpx.post(server.base_url + BUNDLES, headers=headers, timeout=60)
    listed = httpx.get(server.base_url + BUNDLES, headers=headers)
    options = httpx.get(server.base_url + OPTIONS, headers=headers)
    logs.events("http_request", count=4)

    assert [created.status_code, listed.status_code, options.status_code] == [201, 200, 200]
    (bundle,) = folder.glob("rag-engine-diag-*.json")
    written = bundle.read_text(encoding="utf-8")
    everything = written + created.text + listed.text + options.text + logs.text()
    keys, passwords = everything.count(JUDGE_API_KEY), everything.count(URL_SECRET)
    assert (keys, passwords) == (0, 0), f"키 {keys}번, 주소 속 비밀번호 {passwords}번"
    # 설정이 실제로 묶음에 들었다(판정기의 칸이 빠져서 초록인 시험이 아니다).
    assert '"llm.example.org:443"' in written
    assert f'"{JUDGE_MODEL}"' in written
