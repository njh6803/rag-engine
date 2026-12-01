"""로그인 쿠키 줄의 글(admin 04, 05). 속성의 순서와 대소문자는 계약이라 글자 그대로 본다."""

from datetime import timedelta

from rag_engine.server.login_cookies import session_cookie_lines


def _refresh_line(max_age: timedelta) -> str:
    return session_cookie_lines("access", "refresh", max_age)[1]


def test_갱신용_번호의_Max_Age는_남은_시간을_초로_내린다() -> None:
    assert "; Max-Age=1800; " in _refresh_line(timedelta(minutes=30, milliseconds=900))


def test_남은_시간이_1초_미만이어도_Max_Age는_1이다() -> None:
    # 0이면 브라우저가 쿠키를 지운다. 총 시간이 막 끝나려는 갱신이 번호를 심자마자 잃지 않는다.
    assert "; Max-Age=1; " in _refresh_line(timedelta(milliseconds=400))
    assert "; Max-Age=1; " in _refresh_line(timedelta(0))
