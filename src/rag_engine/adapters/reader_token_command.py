"""`rag-engine create-reader-token <이름> [--replace]`의 조립(api-port-and-reader-token 명세 "명령의
모양").

검색만 할 수 있는 토큰 하나를 만든다. 성공하면 표준 출력에 그 토큰 한 줄만 찍어 설치 스크립트가 받아
가게 한다. 안내와 거절의 까닭과 로그는 모두 표준 오류로 간다. 종료 코드는 0(성공)과 1(실패나
거절)이고, 인자가 틀린 2는 인자 해석이 낸다.

차례는 데이터베이스의 모양 번호를 보고, 토큰을 저장하고, 그 뒤에 찍는 것이다. 먼저 찍으면 저장되지
않은 토큰을 받아 갈 수 있다. 그래서 찍다 실패하면 토큰은 남아 있고 `--replace`로 다시 만든다.

데이터베이스를 부르다 난 실패는 예외의 글을 옮기지 않는다. 접속 주소가 들 수 있다(원칙 V).
접속 주소의 꼴이 틀린 때는 다른 관리 명령과 같이 여기서 가리지 않는다(core 티켓 23).
"""

import os
import sys
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Final

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.backup_command import (
    EXIT_FAILED,
    EXIT_OK,
    UNREACHABLE,
    note,
    schema_mismatch_text,
)
from rag_engine.adapters.log_format import configure_logging
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.migrate import head_revision
from rag_engine.adapters.postgres.schema_revision import read_schema_revision
from rag_engine.adapters.postgres.token_store import PostgresTokenStore
from rag_engine.adapters.settings import Settings
from rag_engine.app.tokens import (
    ReaderTokenExists,
    ReaderTokenRestricted,
    create_reader_token,
    replace_reader_token,
)
from rag_engine.domain.errors import ReaderTokensChanged
from rag_engine.domain.ports import TokenStore

_CREATED: Final = (
    "읽기 토큰을 만들었습니다. 이 토큰은 다시 볼 수 없으니 지금 적어 두세요. 잃어버렸으면 같은"
    " 명령에 `--replace`를 붙여 다시 만드세요."
)
_CREATED_NOTHING_REPLACED: Final = (
    "읽기 토큰을 만들었습니다. 지금 통하는 같은 이름의 읽기 토큰이 없어 회수한 것은 없습니다. 이"
    " 토큰은 다시 볼 수 없으니 지금 적어 두세요. 잃어버렸으면 같은 명령을 다시 치세요."
)
_EXISTS: Final = (
    "같은 이름의 읽기 토큰이 이미 있어 아무것도 바꾸지 않았습니다. 그 토큰을 잃어버렸거나 새로"
    " 바꾸려면 `--replace`를 붙여 다시 치세요. 그러면 지금 쓰는 토큰은 바로 거부됩니다."
)
_RESTRICTED: Final = (
    "같은 이름의 읽기 토큰 가운데 지식베이스 범위나 만료를 정한 것이 있어 아무것도 바꾸지"
    " 않았습니다. 이 명령이 만드는 토큰은 모든 지식베이스를 검색하고 만료가 없습니다. 그 토큰을"
    " 계속 쓰려면 다른 이름으로 만들고, 더 쓰지 않으려면 관리자 페이지의 '토큰' 화면에서 회수한 뒤"
    " 다시 치세요."
)
_CHANGED: Final = (
    "그사이 다른 곳에서 같은 이름의 읽기 토큰을 만들거나 회수해 아무것도 바꾸지 않았습니다. 같은"
    " 명령이 두 번 돌지 않았는지 본 뒤 다시 치세요. `--replace`를 붙여 다시 치면 그사이 만든"
    " 토큰도 거부됩니다."
)
_UNKNOWN: Final = (
    "데이터베이스가 오류를 냈거나 연결이 끊겨 토큰을 만들었는지 알 수 없습니다. 데이터베이스의"
    " 로그와 디스크에 남은 자리를 본 뒤 같은 명령을 다시 치고, 같은 이름의 토큰이 있다고 거절되면"
    " `--replace`를 붙이세요."
)
_INTERRUPTED: Final = (
    "끊어서 멈췄습니다. 토큰을 만들었는지 알 수 없습니다. 같은 명령을 다시 치고, 같은 이름의 토큰이"
    " 있다고 거절되면 `--replace`를 붙이세요."
)
_WRITE_FAILED: Final = (
    "토큰을 만들었지만 표준 출력에 쓰지 못했습니다. 그 토큰은 다시 볼 수 없으니 `--replace`를 붙여"
    " 다시 치세요."
)


def _replaced_text(count: int) -> str:
    if count == 0:
        return _CREATED_NOTHING_REPLACED
    return (
        f"같은 이름의 읽기 토큰 {count}개를 회수하고 새로 만들었습니다. 회수한 토큰을 쓰던"
        " 프로그램은 새 토큰을 적을 때까지 검색이 거부됩니다. 새 토큰은 다시 볼 수 없으니 지금"
        " 적어 두세요."
    )


type _Issue = Callable[[TokenStore, str, datetime], Awaitable[tuple[str, str]]]
"""토큰을 저장하고 (원문, 안내 글)을 내는 일."""


async def _create(store: TokenStore, name: str, now: datetime) -> tuple[str, str]:
    issued = await create_reader_token(store, name, now)
    return issued.raw, _CREATED


async def _replace(store: TokenStore, name: str, now: datetime) -> tuple[str, str]:
    replaced = await replace_reader_token(store, name, now)
    return replaced.issued.raw, _replaced_text(replaced.revoked_count)


async def create_reader_token_command(settings: Settings, name: str) -> int:
    """`--replace` 없는 명령을 돌려 종료 코드를 낸다."""
    return await _run(settings, name, _create)


async def replace_reader_token_command(settings: Settings, name: str) -> int:
    """`--replace`를 붙인 명령을 돌려 종료 코드를 낸다."""
    return await _run(settings, name, _replace)


def interrupted_reader_token() -> int:
    """Ctrl+C로 끊겼음을 알리고 종료 코드를 낸다. 저장이 끝났는지는 알 수 없다."""
    note(_INTERRUPTED)
    return EXIT_FAILED


async def _run(settings: Settings, name: str, issue: _Issue) -> int:
    configure_logging(settings.log_format, stream="stderr")
    head = head_revision()
    engine = create_engine(settings.database_url)
    try:
        saved = await _save(engine, head, name, issue)
    finally:
        await engine.dispose()
    if saved is None:
        return EXIT_FAILED
    return _print_token(*saved)


async def _save(engine: AsyncEngine, head: str, name: str, issue: _Issue) -> tuple[str, str] | None:
    """토큰을 저장해 (원문, 안내 글)을 낸다. 저장하지 않았거나 했는지 모르면 까닭을 알리고
    `None`이다."""
    try:
        found = await read_schema_revision(engine)
    except (SQLAlchemyError, OSError):
        note(UNREACHABLE)
        return None
    if found != head:
        note(schema_mismatch_text(found, head))
        return None
    try:
        return await issue(PostgresTokenStore(engine), name, datetime.now(UTC))
    except ReaderTokenExists:
        note(_EXISTS)
    except ReaderTokenRestricted:
        note(_RESTRICTED)
    except ReaderTokensChanged:
        note(_CHANGED)
    except (SQLAlchemyError, OSError):
        note(_UNKNOWN)
    return None


def _print_token(token: str, guidance: str) -> int:
    """토큰을 표준 출력에 쓰고 비운 뒤에야 만들었다고 알린다."""
    try:
        print(token, flush=True)
    except OSError:
        # 버퍼에 남은 글을 끝날 때 다시 쓰다 실패하면 파이썬이 종료 코드를 120으로 바꾼다. 표준
        # 출력을 버리는 곳으로 돌려 그 쓰기가 성공하게 한다.
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        note(_WRITE_FAILED)
        return EXIT_FAILED
    note(guidance)
    return EXIT_OK
