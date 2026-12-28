"""데이터베이스 주소의 모양을 가르는 공통 자리(core 티켓 23).

엔진을 만드는 코드와 백업 도구를 부르는 코드가 이 자리를 지난다. 여기서 통과시킬 주소와 거절할
주소를 글자로 본다.
명령이 내는 글은 `tests/test_database_address_password.py`가 본다.
"""

import traceback

import pytest
from sqlalchemy.engine import make_url

from rag_engine.adapters.pg_tools import PgTools
from rag_engine.adapters.postgres.migrate import async_database_url
from rag_engine.domain.errors import ConfigurationError


@pytest.mark.parametrize(
    "address",
    [
        "rag:pa@DUMMY@db:5432/rag",
        "rag:pa@DUMMY@db:5432",
        "rag:pa@ss:DUMMY@db:5432/rag",
        "rag:pa@ss/DUMMY@db:5432/rag",
        "rag:pa@ss/DUMMY@db/rag",
        "rag:pa@ss?DUMMY@db:5432/rag",
        "rag:pa@ss#DUMMY@db:5432/rag",
        "rag:pa@[DUMMY]x@db:5432/rag",
        "rag:pa@d/DUMMY@db:5432/rag",
        "rag:pa@ss/DUMMY@[::1]:5432/rag?sslmode=require",
        # 뒤에 데이터베이스 이름이 없거나 질의의 값에 `@`가 또 있는 주소.
        "rag:pa@ss/DUMMY@db",
        "rag:pa@ss/DUMMY@db:5432",
        "rag:pa@ss/DUMMY@db:5432/rag?application_name=me@corp",
        "rag:pa@ss/DUMMY@db/rag?sslrootcert=/etc/me@corp/ca.pem",
        # 비밀번호의 뒷부분이 질의 칸으로 읽히는 주소.
        "rag:pa@ss?DUMMY=z@db:5432/rag",
        "rag:pa@ss?DUMMY=z@db/rag?sslmode=require",
        "rag:pa@ss?DUMMY&z@db/rag",
        # 데이터베이스 이름에 `@`를 그대로 적은 주소. 위의 꼴과 가를 수 없다.
        "rag:plain@db:5432/DUMMY@name",
    ],
)
def test_비밀번호의_뒷부분을_호스트로_읽는_주소는_값_없이_설정_이름만_담아_거절한다(
    address: str,
) -> None:
    with pytest.raises(ConfigurationError, match="^RAG_DATABASE_URL") as caught:
        async_database_url(f"postgresql://{address}")

    message = str(caught.value)
    assert not [piece for piece in ("rag:", "pa@", "ss", "DUMMY", "5432") if piece in message]
    # 원인 사슬이 남으면 오류 추적 글에 주소를 읽던 예외의 글이 함께 찍힌다.
    assert "DUMMY" not in "".join(traceback.format_exception(caught.value))


@pytest.mark.parametrize(
    ("address", "password", "host"),
    [
        ("rag:plain@db:5432/rag", "plain", "db"),
        ("rag:pa/DUMMY@db:5432/rag", "pa/DUMMY", "db"),
        ("rag:pa#DUMMY@db:5432/rag", "pa#DUMMY", "db"),
        ("rag:pa?DUMMY@db:5432/rag", "pa?DUMMY", "db"),
        ("rag:pa?x=DUMMY/y@db/rag", "pa?x=DUMMY/y", "db"),
        ("rag:pa:DUMMY@db:5432/rag", "pa:DUMMY", "db"),
        ("rag:pa%DUMMY@db:5432/rag", "pa%DUMMY", "db"),
        ("rag:pa%40DUMMY@db:5432/rag", "pa@DUMMY", "db"),
        ("rag:pa%2FDUMMY@db:5432/rag", "pa/DUMMY", "db"),
        ("rag:pa＠DUMMY@db:5432/rag", "pa＠DUMMY", "db"),
        ("rag:pa[DUMMY]x@db:5432/rag", "pa[DUMMY]x", "db"),
        ("rag:plain@[::1]:5432/rag", "plain", "::1"),
        ("rag:plain@/rag?host=/var/run/postgresql", "plain", None),
        ("me@corp:plain@db:5432/rag", "plain", "db"),
        ("rag:plain@db", "plain", "db"),
        ("rag@db:5432/rag", None, "db"),
        ("db:5432/rag", None, "db"),
        ("rag:plain@db:5432/my%40db", "plain", "db"),
        # `@`가 비밀번호가 아니라 질의의 값에 든 주소는 바르게 읽힌다.
        ("rag:plain@db:5432/rag?application_name=me@corp", "plain", "db"),
        ("rag:plain@db:5432/rag?sslrootcert=/etc/me@corp/ca.pem", "plain", "db"),
        ("rag:plain@db/rag?application_name=me@corp&sslrootcert=/etc/ca.pem", "plain", "db"),
    ],
)
def test_바르게_읽히는_주소는_스킴만_바꿔_그대로_낸다(
    address: str, password: str | None, host: str | None
) -> None:
    changed = async_database_url(f"postgresql://{address}")

    assert changed == f"postgresql+psycopg://{address}"
    read = make_url(changed)
    assert (read.password, read.host) == (password, host)


@pytest.mark.parametrize(
    "address",
    [
        "rag:/DUMMY@db:5432/rag",
        "rag:7/DUMMY@db:5432/rag",
        # 사용자 이름에도 `@`가 들어, 끊긴 앞부분에서 사용자 이름의 일부가 읽히는 주소.
        "me@corp:7/DUMMY@db:5432/rag",
        "me@corp:7?DUMMY@db:5432/rag",
        "me@corp:7#DUMMY@db:5432/rag",
        ":/DUMMY@db:5432/rag",
    ],
)
def test_백업_도구_쪽만_비밀번호를_끊어_읽는_주소는_값_없이_설정_이름만_담아_거절한다(
    address: str,
) -> None:
    with pytest.raises(ConfigurationError, match="^RAG_DATABASE_URL") as caught:
        PgTools(f"postgresql://{address}")

    assert "DUMMY" not in "".join(traceback.format_exception(caught.value))


@pytest.mark.parametrize(
    "address",
    ["me@corp:pa%2FDUMMY@db:5432/rag", "rag:plain@db:5432/my%40db", "rag@db/rag", ":plain@db/rag"],
)
def test_두_쪽이_같게_읽는_주소는_백업_도구도_받는다(address: str) -> None:
    PgTools(f"postgresql://{address}")
