"""TEI 스텁을 프로세스로 띄운다. 브라우저 e2e(`web/apps/admin/e2e/stack.ts`)가 임베딩 서버 자리와
리랭커 자리에 하나씩 세운다.

`python -m tests.support.tei_stub_main <포트> [<모델 이름>]`을 저장소 루트에서 친다. `/info`,
`/v1/embeddings`, `/tokenize`, `/rerank`를 `127.0.0.1`에서 낸다. 차원은 기본 색인 버전의
차원(`DEFAULT_DIMENSIONS`)이다. 모델 이름은 `/info`가 알리는 값이고 리랭커 자리에 세울 때 준다
(어댑터가 설정의 모델 이름과 맞는지 본다). 시험이 쓰는 스텁(`tests/support/tei_stub.py`)과 같은
코드이고 프로세스로만 띄운다.

환경 변수 `TEI_STUB_EMBED_DELAY_SECONDS`가 0보다 크면 임베딩 요청마다 그만큼 기다린 뒤 답한다. 올린
문서의 상태가 "수집 중"으로 머무는 시간을 만들어 브라우저 시험이 그 상태를 놓치지 않게 한다.
띄운 뒤에 기다림을 바꾸려면 `PUT /control/embedding-delay?seconds=<초>`를 부른다(TEI에 없는
시험용 끝점). 평가 장면이 평가가 "평가 중"으로 머무는 시간을 늘릴 때 쓴다.
`PUT /control/reject-text?text=<글>`은 그 글이 든 임베딩 요청을 거절하게 하고, 빈 글을 주면 푼다.
재색인에서 문서 하나만 실패하게 하는 장면이 쓴다.
"""

import os
import sys
import time
from typing import Final

import uvicorn
from tests.support.round_trip import DEFAULT_DIMENSIONS
from tests.support.tei_stub import TeiStub

DELAY_ENV: Final = "TEI_STUB_EMBED_DELAY_SECONDS"


def main(argv: list[str]) -> None:
    if len(argv) not in (1, 2):
        raise SystemExit("사용법: python -m tests.support.tei_stub_main <포트> [<모델 이름>]")
    delay = float(os.environ.get(DELAY_ENV, "0"))
    stub = TeiStub(dimensions=DEFAULT_DIMENSIONS)
    if len(argv) == 2:
        stub.model_id = argv[1]
    waiting = {"seconds": delay}

    def wait(requests_so_far: int) -> None:
        # 이벤트 루프를 막는 대기다. 이 프로세스는 e2e 하나만 쓰고, 그사이 온 다른 요청은 대기가
        # 끝난 뒤에 받는다.
        del requests_so_far
        time.sleep(waiting["seconds"])

    async def set_delay(seconds: float) -> None:
        waiting["seconds"] = seconds

    async def set_reject_text(text: str = "") -> None:
        stub.reject_text = text or None

    stub.on_embeddings = wait
    stub.app.add_api_route("/control/embedding-delay", set_delay, methods=["PUT"])
    stub.app.add_api_route("/control/reject-text", set_reject_text, methods=["PUT"])
    uvicorn.run(stub.app, host="127.0.0.1", port=int(argv[0]), log_level="warning")


if __name__ == "__main__":
    main(sys.argv[1:])
