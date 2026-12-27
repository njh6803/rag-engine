# permission-test-request-timeout: 권한 시험이 응답을 30초까지 기다려, 이름 조회가 늦어도 상관없는 PR의 CI를 막지 않게 한다

**What to build:** `tests/server/test_permission_table.py`는 관리 API의 요청을 하나씩 실제로 보내 권한을 확인한다. 요청마다 응답을 5초까지만 기다리는데(HTTP 도구 httpx의 기본값), 그 가운데 "진단 묶음 만들기"(`POST /api/v1/admin/diagnostic-bundles`)는 서버가 정상이어도 5초를 넘길 수 있다. 그때 시험이 먼저 끊어 `ReadTimeout`으로 실패하고, 필수 검사 `verify`가 빨개져 상관없는 PR의 병합이 막힌다.

**왜 5초를 넘기나.** 진단 묶음 만들기는 임베딩 서버와 리랭커에 닿아 보는 점검을 함께 돌린다. 시험 설정의 두 주소는 `http://tei:80`과 `http://reranker:80`이고(`tests/conftest.py`), 이 시험의 서버는 가짜 연결을 쓰지 않아 그 이름의 주소를 네트워크에 실제로 묻는다(DNS 조회). 답이 늦으면 서버는 점검 하나의 한도 5초(`REACH_LIMIT_SECONDS`)를 다 쓴 뒤 201을 낸다. 화면이 부르는 묶음 만들기의 점검 전체 한도는 20초다(`SCREEN_TOTAL_LIMIT_SECONDS`). 코드는 커밋 `37073d98`의 `src/rag_engine/adapters/service_reach.py`, `src/rag_engine/domain/service_reach.py`, `src/rag_engine/domain/diag_checks.py`, `src/rag_engine/app/create_diag_bundle.py`, `src/rag_engine/server/app.py`에서 읽었다.

**사건.** [njh6803/rag-engine#270](https://github.com/njh6803/rag-engine/pull/270)의 실행 52059917894에서 `python` 잡의 첫 시도가 이 시험 하나로 실패했다(8999개 통과). 서버 로그에서 마지막으로 끝난 요청은 계약에서 바로 앞인 진단 묶음 목록이고, 5.3초 뒤에 서버가 내려가기 시작했다. CI에서 이름 조회가 실제로 늦었는지는 로그에 남지 않아 보지 못했다. 원인은 아래 재현으로 미루어 본 것이다.

**재현(2026-12-27 클라우드 컨테이너에서 손으로 봤다).** 두 이름의 `socket.getaddrinfo`만 정한 초만큼 늦추는 pytest 플러그인(커밋하지 않은 스크래치)을 얹어 `test_표대로_시스템_관리자의_쿠키는_모든_줄을_연다`를 돌렸다.

| 이름 조회를 늦춘 시간 | 고치기 전의 시험 | 묶음 만들기 요청이 걸린 시간 |
|---|---|---|
| 0초 | 통과 | 0.2초 |
| 3초 | 통과 | 3.2초 |
| 8초 | 같은 자리에서 `ReadTimeout` | 5.2초(서버는 201) |

고친 뒤에는 8초를 늦춰도 통과했다. 플러그인(`slow_dns_plugin.py`)과 친 명령은 이렇다. `<폴더>`는 플러그인을 둔 폴더이고, 테스트 데이터베이스는 `compose.test.yml`로 띄웠다.

```python
import os, socket, time

_real = socket.getaddrinfo


def _slow(host, *args, **kwargs):
    if host in {"tei", "reranker"}:
        time.sleep(float(os.environ["SLOW_DNS_SECONDS"]))
    return _real(host, *args, **kwargs)


socket.getaddrinfo = _slow
```

```bash
SLOW_DNS_SECONDS=8 PYTHONPATH=<폴더> uv run pytest -q -p no:cacheprovider -p slow_dns_plugin "tests/server/test_permission_table.py::test_표대로_시스템_관리자의_쿠키는_모든_줄을_연다"
```

**고치는 곳.** 계약의 요청을 하나씩 보내는 도우미 `_send`가 기다리는 시간을 `SCREEN_TOTAL_LIMIT_SECONDS + 10`(지금 30초)으로 둔다. 같은 파일의 로그인과 로그아웃 요청은 이름 조회를 타지 않아 기본값 5초 그대로다. 숫자 30을 바로 적지 않는 것은 묶음 만들기의 한도가 바뀌면 함께 따라가게 하려는 것이다. 제품 코드는 바꾸지 않는다.

**사용자의 결정.** 실패한 시험을 고치는 일이라(원칙 I) 먼저 보고하고 물었다. 물음은 권한 시험이 응답을 기다리는 시간을 5초에서 30초로 늘리는 수정을 별도 PR로 할지였고 답은 이렇다(2026-12-27).

> 별도 PR로 고치기

**대기열:** 없음. 증상이 같은 `server-test-readtimeout-under-load`는 닫지 않고 이 원인을 본문에 적는다.

**Status:** done

- [x] 고치기 전에 이름 조회를 8초 늦추면 `test_표대로_시스템_관리자의_쿠키는_모든_줄을_연다`가 `ReadTimeout`으로 실패하고, 고친 뒤 같은 조건에서 통과한다
- [x] 기다리는 시간이 묶음 만들기의 점검 전체 한도보다 길고, 그 한도의 상수에서 셈한다
- [x] 권한의 판정(어느 요청이 401, 403인지)은 그대로다
- [x] 손으로 치는 검사 다섯(테스트, 린트, 포맷 검사, 타입체크, import 경계)이 초록이다(테스트는 커밋의 pre-commit이 갈음한다)

## Comments

- **고르지 않은 길.** 이 시험에 가짜 연결(`tests/server/test_admin_diag_bundles.py`의 `FakeReach`)을 넣으면 네트워크를 보지 않는다. 사용자에게 물은 것은 시간을 늘리는 길이고, 이 시험은 실제로 조립한 서버를 부르는 시험이라 그대로 두었다.
- **남긴 위험.** 점검의 한도 20초에는 묶음 파일을 쓰는 시간이 들지 않는다. 점검과 쓰기를 더해 30초를 넘기면 다시 끊긴다. 서버가 정말로 멈추면 시험이 5초가 아니라 30초 뒤에 실패한다.
- **가려지는 것.** 30초는 `_send`가 보내는 모든 요청에 걸린다. 그래서 묶음 만들기가 아닌 요청이 부하로 5초를 넘겨도 이 시험은 이제 통과한다. 대기열 `server-test-readtimeout-under-load`의 4회차가 적은 대시보드 요청(11,398ms)이 그런 예다. 느려진 것을 재는 일은 그 항목에 남긴다.
- **검사로 막지 않는다.** 기본값 5초로 오래 걸리는 요청을 부르는 일을 막는 검사는 더하지 않는다. 진단 묶음을 만드는 다른 서버 시험(`tests/server/test_admin_diag_bundles.py`)은 `FakeReach`를 쓴다.
