"""운영자 저장소가 진단 묶음의 로그인 기록을 센다(diag-bundle 티켓 10, 명세 "사실 칸", "서버 시험과
계약 시험").

테스트 PostgreSQL에 줄을 넣어 본다. 줄 수의 상한은 작은 값을 인자로 넣어 시험한다.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncEngine

from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.domain.diag_activity import (
    LOGIN_EVENTS_DAYS,
    LOGIN_EVENTS_ROW_LIMIT,
    LoginEventsReport,
)
from rag_engine.domain.operators import LoginEvent, LoginEventKind

NOW = datetime(2026, 12, 16, 5, 0, tzinfo=UTC)
SINCE = NOW - timedelta(days=LOGIN_EVENTS_DAYS)


def _event(
    at: datetime,
    kind: LoginEventKind = LoginEventKind.LOGIN_FAILED,
    *,
    target: str | None = "kim",
    actor: str | None = None,
    address: str | None = "10.0.0.7",
) -> LoginEvent:
    return LoginEvent(
        occurred_at=at,
        kind=kind,
        target_account=target,
        actor_account=actor,
        remote_address=address,
    )


async def _add(engine: AsyncEngine, *events: LoginEvent) -> None:
    unit_of_work = PostgresUnitOfWork(engine)
    async with unit_of_work.begin() as transaction:
        for event in events:
            await transaction.operators.add_login_event(event)


async def _report(engine: AsyncEngine, limit: int = LOGIN_EVENTS_ROW_LIMIT) -> LoginEventsReport:
    unit_of_work = PostgresUnitOfWork(engine)
    async with unit_of_work.begin() as transaction:
        return await transaction.operators.login_events_report(SINCE, limit)


async def test_줄이_없으면_줄과_빠진_줄이_없고_모든_종류의_건수가_0이다(
    engine: AsyncEngine,
) -> None:
    report = await _report(engine)

    assert report.since == SINCE
    assert (list(report.rows), report.omitted_count) == ([], 0)
    assert list(report.counts_by_kind) == list(LoginEventKind), (
        "종류의 차례는 일의 종류의 목록과 같다"
    )
    assert set(report.counts_by_kind.values()) == {0}


async def test_줄은_최근_것부터_다섯_칸을_그대로_싣는다(engine: AsyncEngine) -> None:
    older = _event(NOW - timedelta(days=2), LoginEventKind.LOGIN_FAILED, address="10.0.0.7")
    newer = _event(
        NOW - timedelta(hours=1),
        LoginEventKind.ACCOUNT_DISABLED,
        target="lee",
        actor="root",
        address=None,
    )
    await _add(engine, older, newer)

    report = await _report(engine)

    assert list(report.rows) == [newer, older]
    assert report.omitted_count == 0


async def test_같은_시각의_줄은_나중에_적은_것이_먼저다(engine: AsyncEngine) -> None:
    first = _event(NOW, target="first")
    second = _event(NOW, target="second")
    await _add(engine, first)
    await _add(engine, second)

    report = await _report(engine)

    assert [row.target_account for row in report.rows] == ["second", "first"]


async def test_삼십_일_전보다_앞선_줄은_줄에도_건수에도_들지_않는다(engine: AsyncEngine) -> None:
    await _add(
        engine,
        _event(SINCE - timedelta(seconds=1)),
        _event(SINCE),
        _event(NOW - timedelta(days=1)),
    )

    report = await _report(engine)

    assert len(report.rows) == 2
    failed = report.counts_by_kind[LoginEventKind.LOGIN_FAILED]
    assert failed == 2, f"기간 안의 실패는 2건인데 {failed}건으로 센다"


async def test_상한을_넘으면_최근_것만_싣고_빠진_줄의_수를_적고_종류별_건수는_빠진_줄도_센다(
    engine: AsyncEngine,
) -> None:
    # 가장 최근 셋은 login_failed이고 오래된 둘은 잠김과 계정 변경이다.
    await _add(
        engine,
        _event(NOW - timedelta(days=20), LoginEventKind.LOCKED),
        _event(NOW - timedelta(days=19), LoginEventKind.ACCOUNT_CREATED, actor="root"),
        _event(NOW - timedelta(hours=3)),
        _event(NOW - timedelta(hours=2)),
        _event(NOW - timedelta(hours=1)),
    )

    report = await _report(engine, limit=3)

    assert len(report.rows) == 3
    assert {row.kind for row in report.rows} == {LoginEventKind.LOGIN_FAILED}
    assert report.omitted_count == 2, f"빠진 줄의 수가 {report.omitted_count}건이다"
    assert report.counts_by_kind[LoginEventKind.LOGIN_FAILED] == 3
    assert report.counts_by_kind[LoginEventKind.LOCKED] == 1
    assert report.counts_by_kind[LoginEventKind.ACCOUNT_CREATED] == 1
    assert sum(report.counts_by_kind.values()) == len(report.rows) + report.omitted_count


async def test_진짜_상한인_이천_줄을_넘는_한_줄은_빠진_줄로_센다(engine: AsyncEngine) -> None:
    total = LOGIN_EVENTS_ROW_LIMIT + 1
    await _add(engine, *[_event(NOW - timedelta(seconds=second)) for second in range(total)])

    report = await _report(engine)

    assert len(report.rows) == LOGIN_EVENTS_ROW_LIMIT, f"싣은 줄이 {len(report.rows)}개이다"
    assert report.omitted_count == 1, f"빠진 줄의 수가 {report.omitted_count}건이다"
    assert report.rows[0].occurred_at == NOW
    assert report.counts_by_kind[LoginEventKind.LOGIN_FAILED] == total


async def test_상한은_이천_줄이고_삼십_일이다() -> None:
    assert (LOGIN_EVENTS_ROW_LIMIT, LOGIN_EVENTS_DAYS) == (2000, 30)
