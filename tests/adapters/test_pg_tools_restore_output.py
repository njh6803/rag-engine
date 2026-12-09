"""되돌리기가 `psql`의 표준 출력을 바이트로 돌려주는지 본다(backup-upgrade 티켓 07).

복원은 덤프를 넣은 같은 트랜잭션에서 손댄 이름을 `psql`에 찍게 하고(`RestoreTouch`), 되돌리기가 낸
출력에서 그 이름을 읽는다. 출력은 접속 주소를 싣지 않는 표준 출력만이다. 덤프의 SQL이 내는
군더더기가 많아도 `psql`이 막히지 않게 되돌리기가 계속 비우고, 이름이 든 끝부분만 남긴다.
"""

import sys
from pathlib import Path

import pytest
from tests.support.fake_pg_tool import DEFAULT_DUMP

from rag_engine.adapters.pg_tools import PgTools
from rag_engine.domain.errors import DatabaseToolError

FAKE_TOOL = Path(__file__).parents[1] / "support" / "fake_pg_tool.py"
PREFIX = [sys.executable, str(FAKE_TOOL)]
URL = "postgresql://user:secret@db.internal:5433/rag"
# 되돌리기가 남기는 출력의 상한. 군더더기가 이보다 많으면 끝쪽만 남긴다.
OUTPUT_LIMIT = 1024 * 1024


def _tools() -> PgTools:
    return PgTools(URL, prefix=PREFIX)


def test_되돌리기는_psql이_표준_출력에_낸_바이트를_낸다(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_PG_PSQL_OUT", "touched\n한글\n")

    output = _tools().restore([DEFAULT_DUMP])

    assert output == "touched\n한글\n".encode()


def test_psql이_아무것도_내지_않으면_빈_바이트다() -> None:
    assert _tools().restore([DEFAULT_DUMP]) == b""


def test_출력이_상한보다_많아도_막히지_않고_끝쪽만_남긴다(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_PG_PSQL_FLOOD", str(3 * OUTPUT_LIMIT))
    monkeypatch.setenv("FAKE_PG_PSQL_OUT", "THE-END\n")

    output = _tools().restore([DEFAULT_DUMP])

    assert output.endswith(b"THE-END\n")
    assert len(output) == OUTPUT_LIMIT


def test_psql이_실패하면_출력을_내지_않고_실패를_올린다(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_PG_PSQL_OUT", "partial\n")
    monkeypatch.setenv("FAKE_PG_PSQL_EXIT", "3")

    with pytest.raises(DatabaseToolError) as caught:
        _tools().restore([DEFAULT_DUMP])

    assert (caught.value.tool, caught.value.exit_code) == ("psql", 3)
