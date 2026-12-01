"""서버에서 계약 파일 `openapi.json`을 내보낸다(admin 02, 명세 "웹 워크스페이스").

화면의 API 코드는 저장소 뿌리의 이 파일에서 만들어진다. 서버의 경로나 칸을 바꾼 변경은 이 도구로
파일을 다시 내고, 이어서 `pnpm -C web run generate:api-client`로 API 코드를 다시 만들어 같은 커밋에
싣는다. 내용은 `rag_engine.server.contract.render_contract()`가 정한다(제품 번호 칸은 고정 값).

사용: `uv run python tools/export_openapi.py [파일]`. 파일을 주지 않으면 저장소 뿌리의
`openapi.json`이다. 파일이 서버와 같은지 보는 일은 이 도구가 아니라 파이썬
시험(`tests/server/test_openapi_contract.py`)이 언제나 한다.

못 보는 것: 서버 조립이 데이터베이스나 추론 서버에 닿지 않는다고 전제한다. 닿게 되면 이 도구가
그곳을 기다린다. 이 전제는 `assemble_app`이 엔진을 늦게 연다는 사실에 기댄다. 조립이 루트 로거의
핸들러를 하나 더하는 전역 부작용(`configure_logging`)도 있어, 이 도구를 다른 프로세스 안에서 부르면
그 로그 설정이 바뀐다.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

from rag_engine.server.contract import render_contract

ROOT: Final = Path(__file__).resolve().parents[1]
DEFAULT_TARGET: Final = ROOT / "openapi.json"


def export(target: Path) -> None:
    """계약 파일을 쓴다. 줄 끝은 윈도에서도 `\\n` 하나로 둔다(저장소가 `eol=lf`).

    글을 먼저 만든 뒤에 파일을 연다. 조립이나 직렬화가 실패해도 기존 파일이 비워지지 않는다."""
    text = render_contract()
    with target.open("w", encoding="utf-8", newline="\n") as file:
        file.write(text)


def main(argv: Sequence[str]) -> int:
    parser = argparse.ArgumentParser(description="서버에서 계약 파일 openapi.json을 내보낸다")
    parser.add_argument("target", nargs="?", type=Path, default=DEFAULT_TARGET)
    args = parser.parse_args(argv)
    target: Path = args.target
    export(target)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
