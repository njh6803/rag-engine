"""진단 묶음의 점검과 사실 칸이 데이터베이스를 읽을 때 거는 한도(diag-bundle 명세 "점검의 한도").

읽기 하나마다 한도(`DATABASE_READ_LIMIT_SECONDS`가 기본값)를 건다. 한도가 지나면 읽기를 취소해
쥐고 있던 연결을 돌려주게 하되, 취소에 응하지 않는 읽기는 기다리지 않고 버려둔다. 어느 쪽이든
뒤늦게 끝난 결과는 쓰지 않는다. 연결을 돌려주는 일은 취소에 맡겼다. 읽던 호출을 취소하면 엔진 풀이
빌려 준 연결이 0으로 돌아오고 데이터베이스에서 그 질의를 돌리는 접속도 0이 되는 것을 프로브가
보였기 때문이다(`.scratch/diag-bundle/probes/database-read-cancel/run.py`. 데이터베이스 쪽의
`statement_timeout`은 걸지 않는다).

색인, 임베딩 서버와 리랭커, 원천 폴더 점검과 사실 칸이 데이터베이스를 읽을 때도 이 함수로 읽는다.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Final

# 취소한 읽기가 쥔 연결을 돌려줄 때까지 기다려 주는 시간(초). 취소에 응하는 읽기는 이 안에 정리를
# 끝내고, 응하지 않는 읽기는 이 시간이 지나면 버려둔다.
CANCEL_GRACE_SECONDS: Final = 1.0


class DatabaseReadTimedOutError(Exception):
    """데이터베이스를 읽는 일이 한도를 넘겼다. 읽기가 스스로 낸 시간 초과와 다르다."""


def discard_outcome[T](task: asyncio.Future[T]) -> None:
    """버려둔 읽기가 뒤늦게 끝나면 값을 내려놓고, 오류로 끝났어도 어디에도 싣지 않는다."""
    if not task.cancelled():
        task.exception()


async def read_within_limit[T](
    read: Callable[[], Awaitable[T]], limit: float, *, cancel_grace: float = CANCEL_GRACE_SECONDS
) -> T:
    """`read()`를 `limit`초 안에 끝내 그 값을 낸다. 한도가 지나면 읽기를 취소하고 `cancel_grace`초
    동안 정리가 끝나기를 기다린 뒤 `DatabaseReadTimedOutError`를 올린다. 읽기가 낸 오류는 그대로
    올라온다. 바깥에서 취소하면 읽기도 취소한다."""
    task = asyncio.ensure_future(read())
    # 읽기가 오류로 끝난 바로 그 순간 바깥이 취소되면 아무도 그 오류를 읽지 않는다. 처음부터 걸어
    # 두어야 오류의 글이 asyncio의 로그로 새지 않는다.
    task.add_done_callback(discard_outcome)
    try:
        done, _ = await asyncio.wait({task}, timeout=limit)
        if task in done:
            return task.result()
    finally:
        # 한도가 지났거나 바깥에서 끊겼다. 끝나지 않은 읽기를 취소한다.
        if not task.done():
            task.cancel()
            await _wait_for_cleanup(task, cancel_grace)
    raise DatabaseReadTimedOutError


async def _wait_for_cleanup[T](task: asyncio.Future[T], grace: float) -> None:
    """취소한 읽기가 연결을 돌려주기까지 잠깐 기다린다. 응하지 않으면 기다리지 않고 버려둔다."""
    await asyncio.wait({task}, timeout=grace)
