"""데이터베이스 주소(`RAG_DATABASE_URL`)를 읽고, 모양이 틀렸으면 값 없이 거절한다.

SQLAlchemy는 비밀번호를 첫 `@`에서 끊는다. 비밀번호에 `@`가 들면 그 뒷부분이 호스트, 포트,
데이터베이스 이름, 질의 칸으로 읽히고, 접속하다 난 오류의 글에 그 조각이 실린다(원칙 V). 그래서
비밀번호가 끝난 자리 뒤에 `@`가 또 있으면 모양이 틀린 주소로 본다.

- `urlsplit`으로 가르지 않는다. `@`가 든 비밀번호는 바르다고 읽고, `/`, `#`, `?`가 들었어도 지금
  통하는 비밀번호는 틀렸다고 읽는다.
- 질의 칸의 값(인증서의 경로, 접속 이름)에는 `@`가 들 수 있다. 칸의 이름이 모두 libpq가 아는
  것이면 받는다. 비밀번호의 뒷부분이 질의로 읽혔으면 그 조각이 칸의 이름이 되어 걸린다.
- 비밀번호가 있는 주소에서 데이터베이스 이름에 `@`를 그대로 적은 것은 비밀번호에 `@`와 `/`가 든
  주소와 가를 수 없어 거절한다. `%40`으로 적으면 읽힌다.

못 보는 것은 둘이다. 비밀번호에 `@`와 `?`가 차례로 들고 `?` 바로 뒤가 `user=`처럼 libpq가 아는 칸의
이름인 주소와, 비밀번호를 질의 칸(`?password=`)에 `@`까지 그대로 적은 주소는 지나간다.
"""

import re
from typing import Final
from urllib.parse import parse_qsl

from psycopg import pq
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

from rag_engine.domain.errors import ConfigurationError

_MALFORMED_MESSAGE: Final = (
    "RAG_DATABASE_URL을 데이터베이스 주소로 읽을 수 없다. 비밀번호나 데이터베이스 이름에 `@`, `/`,"
    " `?`, `#`처럼 주소에서 다른 뜻으로 쓰는 글자가 들었는지 본다"
)
# SQLAlchemy와 같은 자리에서 가른다. 사용자 이름은 첫 `:`까지, 비밀번호는 그 뒤 첫 `@`까지다.
_AFTER_PASSWORD: Final = re.compile(
    r"[^:]+://[^:/]*:[^@]*@(?P<place>[^?]*)\??(?P<query>.*)", re.DOTALL
)
_LIBPQ_OPTIONS: Final = frozenset(option.keyword.decode() for option in pq.Conninfo.get_defaults())


def malformed_database_url() -> ConfigurationError:
    """주소의 모양이 틀렸다는 설정 오류. 설정의 이름만 담는다."""
    return ConfigurationError(_MALFORMED_MESSAGE)


def read_database_url(database_url: str) -> URL:
    """SQLAlchemy가 읽은 주소를 낸다. 모양이 틀렸으면 `malformed_database_url`을 올린다."""
    try:
        url = make_url(database_url)
    except (ArgumentError, ValueError):
        # `ValueError`는 비밀번호의 뒷부분을 포트로 읽을 때 나고, 그 글에 조각이 든다.
        raise malformed_database_url() from None
    if _at_sign_after_password(database_url):
        raise malformed_database_url()
    return url


def database_name(database_url: str) -> str:
    """주소가 가리키는 데이터베이스의 이름. 주소에 이름이 없으면 libpq처럼 사용자 이름이고,
    사용자 이름도 없으면 빈 글이다.
    Qdrant의 컬렉션 이름 앞머리를 정한다."""
    url = read_database_url(database_url)
    return url.database or url.username or ""


def _at_sign_after_password(database_url: str) -> bool:
    """비밀번호가 끝난 자리 뒤에 비밀번호의 것으로 보이는 `@`가 또 있는지 본다."""
    parts = _AFTER_PASSWORD.fullmatch(database_url)
    if parts is None:
        return False
    if "@" in parts["place"]:
        return True
    if "@" not in parts["query"]:
        return False
    names = {name for name, _ in parse_qsl(parts["query"], keep_blank_values=True)}
    return not names <= _LIBPQ_OPTIONS
