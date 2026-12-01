import httpx
from tests.harness import RunningServer


def test_서버의_health는_토큰_없이_ok를_돌려준다(server: RunningServer) -> None:
    # 앱은 뜰 때 로그인 서명 키를 읽으므로(admin 04) 닿는 데이터베이스가 있어야 뜬다. 그래서 실제
    # uvicorn 서버(Selector 루프, ADR 0011)로 띄운다. /health 의 응답은 데이터베이스를 보지 않는다.
    response = httpx.get(server.base_url + "/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
