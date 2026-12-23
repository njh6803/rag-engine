"""TEI 스텁을 프로세스로 띄운다. 브라우저 e2e(`web/apps/admin/e2e/stack.ts`)가 임베딩 서버 자리와
리랭커 자리에 하나씩 세운다.

`python -m tests.support.tei_stub_main <포트> [<모델 이름>]`을 저장소 루트에서 친다. `/info`,
`/v1/embeddings`, `/tokenize`, `/rerank`를 `127.0.0.1`에서 낸다. 차원은 기본 색인 버전의
차원(`DEFAULT_DIMENSIONS`)이다. 모델 이름은 `/info`가 알리는 값이고 리랭커 자리에 세울 때 준다
(어댑터가 설정의 모델 이름과 맞는지 본다). 시험이 쓰는 스텁(`tests/support/tei_stub.py`)과 같은
코드이고 프로세스로만 띄운다.

환경 변수 `TEI_STUB_EMBED_DELAY_SECONDS`가 0보다 크면 임베딩 요청마다 그만큼 기다린 뒤 답한다. 올린
문서의 상태가 "수집 중"으로 머무는 시간을 만들어 브라우저 시험이 그 상태를 놓치지 않게 한다.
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
    if delay > 0:

        def wait(requests_so_far: int) -> None:
            # 이벤트 루프를 막는 대기다. 이 프로세스는 e2e 하나만 쓰므로 요청이 겹치지 않는다.
            del requests_so_far
            time.sleep(delay)

        stub.on_embeddings = wait
    uvicorn.run(stub.app, host="127.0.0.1", port=int(argv[0]), log_level="warning")


if __name__ == "__main__":
    main(sys.argv[1:])
