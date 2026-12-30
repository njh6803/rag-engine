"""Claude 가짜 판정 끝점을 프로세스로 띄운다. 브라우저 e2e(`web/apps/admin/e2e/stack.ts`)가 판정기
자리에 세운다.

`python -m tests.support.claude_stub_main <포트>`를 저장소 루트에서 친다. `ClaudeStub`의
`POST /v1/messages`를 `127.0.0.1`에서 내고, 받은 판정 요청의 수를 `GET /requests/count`로 낸다.
브라우저 장면이 요청이 나가지 않은 것을 그 수로 본다. 판정은 모든 조각을 관련 있다고 답한다. 그래야
기대 근거에 닿지 않은 조각이 빠진 정답 후보로 나온다. 시험이 쓰는 스텁
(`tests/support/claude_stub.py`)과 같은 코드이고 프로세스로만 띄운다.
"""

import sys

import uvicorn
from tests.support.claude_stub import ClaudeStub


def _always_relevant(query: str, passage: str) -> bool:
    del query, passage
    return True


def counting_stub() -> ClaudeStub:
    """받은 요청의 수를 내는 경로를 더한 스텁."""
    stub = ClaudeStub(relevant_when=_always_relevant)

    def count() -> dict[str, int]:
        return {"count": stub.count()}

    stub.app.add_api_route("/requests/count", count, methods=["GET"])
    return stub


def main(argv: list[str]) -> None:
    if len(argv) != 1:
        raise SystemExit("사용법: python -m tests.support.claude_stub_main <포트>")
    uvicorn.run(counting_stub().app, host="127.0.0.1", port=int(argv[0]), log_level="warning")


if __name__ == "__main__":
    main(sys.argv[1:])
