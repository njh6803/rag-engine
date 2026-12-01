"""`tools/export_openapi.py`: 서버에서 계약 파일을 내보낸다(admin 02).

저장소의 `openapi.json`이 지금의 서버와 같은지는 `tests/server/test_openapi_contract.py`가 본다.
여기서는 도구가 파일을 쓰는 길을 임시 경로로 본다.
"""

import subprocess
import sys
from pathlib import Path

import pytest
from tools.export_openapi import export

from rag_engine.server.contract import render_contract
from tools import export_openapi

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "tools" / "export_openapi.py"


def test_내보내면_서버와_같은_글이_파일로_남는다(tmp_path: Path) -> None:
    target = tmp_path / "openapi.json"

    export(target)

    assert target.read_text(encoding="utf-8") == render_contract()


def test_파일은_줄바꿈이_lf_하나로_끝나는_바이트로_남는다(tmp_path: Path) -> None:
    target = tmp_path / "openapi.json"

    export(target)

    raw = target.read_bytes()
    assert b"\r" not in raw
    assert raw.endswith(b"}\n")


def test_계약을_만들다_실패하면_기존_파일을_비우지_않는다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "openapi.json"
    target.write_text("기존 내용\n", encoding="utf-8")

    def fail() -> str:
        raise RuntimeError("조립 실패")

    monkeypatch.setattr(export_openapi, "render_contract", fail)

    with pytest.raises(RuntimeError):
        export(target)

    assert target.read_text(encoding="utf-8") == "기존 내용\n"


def test_명령으로_부르면_준_경로에_쓰고_0으로_끝난다(tmp_path: Path) -> None:
    target = tmp_path / "openapi.json"

    result = subprocess.run(
        [sys.executable, "-X", "utf8", str(TOOL), str(target)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        timeout=120,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert target.read_text(encoding="utf-8") == render_contract()
