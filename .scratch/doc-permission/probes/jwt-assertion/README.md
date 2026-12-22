# jwt-assertion 프로브

doc-permission(문서 권한) 설계 인터뷰(2026-12-22)가 정한 것을 ADR에 적기 전에 돌린 프로브다. 정한 것은 이렇다. 로그인 서버가 서명한 증명(JWT)을 이 서버가 공개 키로 확인하고, 그 공개 키는 로그인 서버의 공개 키 주소에서 공개 키 묶음(JWKS)으로 받아 오거나 운영자가 넣어 둔 파일에서 읽는다. 이 프로브는 그 일이 지금 설치된 PyJWT와 cryptography로 되는지, 되면 어떤 예외와 어떤 요청 횟수로 움직이는지를 본다.

측정은 클라우드 세션의 리눅스 컨테이너에서 했다(출력 3행). 개발 PC(Windows)나 배포 이미지에서 한 것이 아니다. 로그인 서버 자리에는 실제 제품이 아니라 이 스크립트가 127.0.0.1의 빈 포트에 띄운 HTTP 서버를 두었다. HTTPS가 아니다. 키는 돌 때마다 새로 만든 RSA 2048비트와 EC P-256이고, 공개 키 묶음의 항목은 PyJWT의 `to_jwk`를 거치지 않고 공개 키의 수에서 손으로 지었다. 결과는 미리 적은 기대와 견주지 않고 그대로 찍었다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `run.py`(출력 `run_out.txt`. 함께 쓰는 파일은 `no_crypto_child.py`, `reveal_types.py`, `pyrightconfig.json`) | RS256과 ES256 토큰의 공개 키 확인과 거부 예외, 알고리즘 혼동 토큰의 거부, 공개 키 묶음 파일과 PEM 파일에서 읽기, `jwt.PyJWKClient`로 주소에서 받을 때의 요청 횟수와 키 교체와 서버 장애, 이 폴더의 파이썬 파일의 타입 검사, `cryptography`의 import를 막았을 때의 동작 | ADR 0034의 "까닭"(지금 설치된 라이브러리로 된다)과 Consequences(공개 키를 주소에서 받을 때 알아 둘 것, 의존성) | 이 저장소의 `uv` 환경. 바깥 네트워크를 쓰지 않는다(127.0.0.1만). pyright는 이미 받아져 있어야 한다. 50초쯤 걸린다(기본 설정의 30초 대기를 그대로 기다린다). 명령은 `uv run python .scratch/doc-permission/probes/jwt-assertion/run.py [--out <출력 파일>]` | PyJWT 2.15.1(출력 5행), cryptography 50.0.2(6행), 파이썬 3.12.3(4행), pyright 1.1.414(186행), mcp 2.3.0(213행), 저장소 커밋 `5bf1c0d`(7행) |

## 판정한 실행

`run_out.txt`를 낸 실행 하나다(출력 2행의 시각). 그 앞에 출력을 세션 스크래치패드에만 둔 시험 실행이 한 번 있었다. 그때 pyright가 `run.py`에서 오류 2건을 냈다. `@contextmanager`를 붙인 함수 둘의 반환 주해를 `Iterator`로 적은 것이 낡은 표기라는 오류였다. `Generator`로 고치고 다시 돌린 것이 이 출력이다. 아래 값은 모두 이 출력의 것이고 괄호 안이 그 줄이다. 두 실행의 1~4와 6은 걸린 시간과 메모리 주소 말고 같았다(두 출력을 그 값들만 지우고 `diff`로 손으로 봤다).

두 실행 사이에 같은 체크아웃의 브랜치가 이 프로브를 맡긴 설계 세션의 손으로 바뀌었다(합의를 확인받은 뒤 `docs/doc-permission`을 땄다). 시험 실행과 소스 읽기는 커밋 `d64de40`에서 했고, 이 출력은 커밋 `5bf1c0d`에서 나왔다(7행). 이 프로브가 기대는 저장소 파일은 두 커밋에서 같다(아래 "소스를 읽은 것"의 마지막 항목).

## 결과

### 1. 공개 키로 서명 확인

확인의 인자는 12~13행에 있다. 허용 알고리즘은 RS256과 ES256 둘, 대상(`audience`)과 발급자(`issuer`)를 주었고, 꼭 있어야 하는 칸은 `exp`, `iss`, `aud`, `sub`다.

- **통과.** 맞는 키로 서명한 토큰은 RS256과 ES256 모두 통과했다(15행, 26행).
- **거부되는 예외.** 두 알고리즘이 같았다. 다른 키로 서명한 토큰은 `InvalidSignatureError`(16행, 27행), 만료된 토큰은 `ExpiredSignatureError`(17행, 28행), 발급자가 다른 토큰은 `InvalidIssuerError`(18행, 29행), 대상이 다른 토큰은 `InvalidAudienceError`(19행, 30행), `exp`가 없는 토큰은 `MissingRequiredClaimError`(20행, 31행)다. `aud`, `iss`, `sub`가 없는 토큰도 `MissingRequiredClaimError`다(21~23행, 32~34행). 여덟 가지 모두 `jwt.InvalidTokenError` 계열이다.
- **꼭 있어야 하는 칸을 주지 않으면 `exp`가 없는 토큰이 통과한다**(24행, 35행). 만료 검사는 `exp`가 있을 때만 걸린다.
- **`groups`의 모양은 라이브러리가 보지 않는다.** `groups`가 문자열 하나이거나 숫자가 섞였거나 칸이 없어도 `jwt.decode`는 통과했고, 모양은 프로브의 `requester_of`가 걸렀다(37행, 38행, 40행). 빈 목록은 통과했다(39행).
- **키의 종류와 토큰 머리의 `alg`가 엇갈리면 키를 주는 모양에 따라 예외가 갈린다.** RS256 토큰을 EC 공개 키로, ES256 토큰을 RSA 공개 키로 확인했다. 키를 cryptography의 키 객체로 주면 내장 `TypeError`였다(42행, 45행). PyJWT의 예외 계열이 아니다. PEM 바이트로 주면 `InvalidKeyError`였다(43행, 46행). PyJWT의 예외 계열이지만 `InvalidTokenError` 계열은 아니다. `PyJWK`로 주면 `InvalidAlgorithmError`였다(44행, 47행). `InvalidTokenError` 계열이다.

### 2. 알고리즘 혼동

두 토큰은 라이브러리의 서명 길을 거치지 않고 손으로 지었다(`run.py`의 `craft`).

- **허용 알고리즘이 RS256과 ES256뿐일 때.** 머리의 `alg`가 `none`인 토큰은 키를 어느 모양으로 주든 `InvalidAlgorithmError`로 거부됐다(51~53행). 공개 키의 PEM 글자를 비밀로 써서 HS256으로 서명한 토큰도 같았다(54~56행).
- **허용 알고리즘에 HS256을 잘못 넣었을 때.** 같은 HS256 토큰이 어느 모양에서도 통과하지 않았다. 키 객체는 `TypeError`(58행), PEM 바이트는 `InvalidKeyError`(59행), `PyJWK`는 `InvalidAlgorithmError`(60행)다.
- **허용 알고리즘을 주지 않았을 때.** 키 객체와 PEM 바이트는 맞는 토큰도 `DecodeError`로 거부됐다(62행, 63행). `PyJWK`는 그 키의 알고리즘으로 확인해 맞는 토큰이 통과했고(64행) `none` 토큰은 거부됐다(67행).

### 3. 공개 키 묶음과 PEM 공개 키를 파일에서 읽기

- **묶음 파일.** 키 둘(`kid`가 `rsa-1`, `ec-1`)을 쓴 파일을 `jwt.PyJWKSet.from_json`으로 읽으면 둘 다 읽혔다(73행, 74행). EC 항목에는 `alg` 칸을 넣지 않았는데(71행) ES256으로 읽혔다(74행). 토큰 머리의 `kid`로 키를 골라(`jwt.get_unverified_header`, 묶음의 `[kid]`) 확인하면 RS256과 ES256 모두 통과했다(75행, 76행). `from_dict`로 읽어도 통과했다(78행).
- **키를 고르지 못하는 토큰.** 묶음에 없는 `kid`는 내장 `KeyError`였다(80행). PyJWT의 예외 계열이 아니다. RS256 토큰의 `kid`가 EC 키를 가리키면 `InvalidAlgorithmError`였다(82행). 머리에 `kid`가 없는 토큰은 프로브가 키를 고르지 않았다(81행).
- **읽을 수 없는 묶음.** 빈 묶음, `keys` 칸이 없는 객체, 모르는 종류의 키만 든 묶음은 `PyJWKSetError`였다(84~86행). 쓸 수 있는 키 하나와 모르는 종류의 키 하나가 섞이면 오류 없이 쓸 수 있는 키 하나만 읽혔다(87행). 객체가 아닌 JSON(`[]`)은 내장 `AttributeError`였고(88행) JSON이 아닌 글은 `json.decoder.JSONDecodeError`였다(89행).
- **PEM 파일.** `-----BEGIN PUBLIC KEY-----`로 시작하는 PEM 파일(91행, 94행)의 바이트를 그대로 `key`로 주어도 통과했고(92행, 95행), `load_pem_public_key`로 읽은 키 객체로도 통과했다(93행, 96행).
- 임시 폴더는 끝나고 남지 않았다(97행).

### 4. 공개 키 묶음을 주소에서 받기

- **생성자 인자와 기본값.** `cache_keys` False, `max_cached_keys` 16, `cache_jwk_set` True, `lifespan` 300, `headers` None, `timeout` 30, `ssl_context` None, `cooldown_duration` 30이다(102~109행). 소스의 자리는 아래 "소스를 읽은 것"에 있다.
- **호출은 동기다.** `fetch_data`, `get_jwk_set`, `get_signing_key`, `get_signing_key_from_jwt` 넷 모두 코루틴 함수가 아니다(110~113행).
- **요청 횟수(기본 설정).** 클라이언트를 만든 직후에는 요청이 없다(115행). 처음 확인할 때 한 번 간다(116행). 같은 `kid`의 새 토큰과 같은 묶음의 다른 `kid`는 요청 없이 확인됐다(117행, 118행). 서버가 본 요청의 `User-Agent`는 `Python-urllib/3.12`였다(119행).
- **캐시 설정마다.** `rsa-1`, `rsa-1`, `ec-1`, `rsa-1` 차례로 확인한 뒤의 누적 요청은 기본 설정이 1, 1, 1, 1(121행), 묶음 캐시를 끄면 1, 2, 3, 4(122행), 묶음 캐시를 끄고 키 캐시를 켜면 1, 1, 2, 2(123행), 둘 다 켜면 1, 1, 1, 1(124행)이다.
- **묶음 캐시의 수명.** `lifespan`을 1초로 줄여서 봤다. 1.2초 뒤의 확인은 다시 받아 왔다(128행). 서버를 내린 직후(받아 온 지 1초 안)에는 통과했고(130행), 서버를 내린 채 수명이 지나면 `PyJWKClientConnectionError`로 거부됐다(131행). 기본값 300초를 그대로 기다려 보지는 않았다.
- **키 교체(기본 설정).** 서버가 내는 묶음을 새 `kid` 하나로 바꾼 직후, 새 키로 서명한 토큰은 `PyJWKClientError`로 거부됐고 서버로 요청이 가지 않았다(135행). 옛 `kid`의 토큰은 그대로 통과했다(136행). 서버에 없는 `kid`의 토큰 셋도 요청 없이 거부됐다(137~139행). 처음 받아 온 때부터 31.0초가 지난 뒤(140행)에는 새 `kid`의 토큰이 요청 한 번과 함께 통과했고(141행), 그 뒤 옛 `kid`의 토큰은 거부됐다(142행).
- **키 교체(`cooldown_duration=0`).** 옛 키와 새 키를 함께 내면 새 `kid`의 토큰이 요청 한 번과 함께 바로 통과했고(146행) 옛 `kid`도 통과했다(147행). 그 뒤 묶음에서 옛 `kid`를 빼도, 클라이언트가 묶음을 다시 받기 전에는 옛 `kid`의 토큰이 통과했다(150행). 서버에 없는 `kid`의 토큰은 올 때마다 요청이 한 번씩 갔다(151~153행). 그렇게 묶음을 다시 받은 뒤에는 뺀 옛 `kid`가 거부됐다(154행).
- **서버를 내린 뒤.** 기본 설정에서 캐시에 있는 `kid`는 통과했고(159행), 캐시에 없는 `kid`는 `PyJWKClientError`였다(160행). `cooldown_duration=0`에서는 캐시에 없는 `kid`가 `PyJWKClientConnectionError`였고(166행), 그 실패 뒤에도 캐시에 있는 `kid`는 통과했다(167행). 한 번도 받아 오지 못한 클라이언트는 `PyJWKClientConnectionError`였다(169행). 두 예외 모두 PyJWT의 예외 계열이지만 `InvalidTokenError` 계열은 아니다.
- **답하지 않는 서버.** 연결은 받되 답하지 않는 소켓에 `timeout=1`로 물으면 1.01초 뒤 `PyJWKClientConnectionError`였다(171행).
- **프록시 환경 변수.** `http_proxy`를 둘째 로컬 서버로 두면 요청이 묶음 서버가 아니라 둘째 서버로 갔다(173행). 둘째 서버가 받은 요청 줄은 묶음 서버의 전체 주소였다(176행). `no_proxy=127.0.0.1`을 함께 두면 묶음 서버로 바로 갔다(174행). 대문자 `HTTP_PROXY`도 따랐다(175행).
- **asyncio 루프 안에서.** 답을 0.5초 늦추는 서버에 루프에서 바로 물으면 0.01초마다 도는 틱이 0.519초 멈췄다(178행). `asyncio.to_thread`로 물으면 가장 긴 간격이 0.013초였다(179행). 캐시가 빈 클라이언트 하나를 `asyncio.to_thread` 다섯이 한꺼번에 불러도 서버로 간 요청은 하나였고 전체가 0.513초였다(180행).

### 5. 타입 검사

- **pyright.** 같은 폴더의 `pyrightconfig.json`(184행. strict, 파이썬 3.12)으로 이 폴더의 파이썬 파일 셋(183행)을 검사해 오류 0, 경고 0이었다(187행).
- **선언된 타입.** pyright는 `jwt.decode`가 돌려주는 값을 `dict[str, Any]`로(188행), `PyJWK.key`를 `Any`로(191행), `jwt.get_unverified_header`를 `dict[str, Any]`로(190행), `PyJWKClient.get_signing_key_from_jwt`를 `PyJWK`로(196행), `PyJWKClient.fetch_data`를 `Any`로(199행) 읽었다.
- **`sub`와 `groups`를 꺼내는 모양.** `jwt.decode`가 돌려준 값을 `dict[str, JsonValue]`(`JsonValue`는 `src/rag_engine/domain/entities.py` 16행의 타입 별칭)로 받으면, `isinstance(groups, list)` 뒤의 `groups`가 `JsonValue`의 목록으로 좁혀지고(201행) 문자열만 고른 목록이 `list[str]`이 된다(202행). `run.py`의 `requester_of`와 `verified`가 이 모양이다. 운영자 로그인의 코덱처럼 `dict[str, object]`로 받으면 문자열 칸 하나는 좁혀진다(203행).
- **원칙 II의 판정자.** `tools/check_type_escapes.py`의 `escapes_in`을 이 폴더의 파이썬 파일 셋에 걸어 모두 0건이었다(204~206행). 같은 판정자를 설치된 `jwt/api_jwt.py`에 걸면 26건이다(207행).

### 6. `cryptography`가 없을 때

- **설치된 메타데이터.** PyJWT의 추가 묶음은 `crypto` 하나이고(211행), 그 묶음이 요구하는 것은 `cryptography>=3.4.0`이다(212행). 설치된 mcp 2.3.0은 `pyjwt[crypto]>=2.10.1`을 요구한다(213행).
- **흉내 낸 조건.** `cryptography`를 지우지 않고, 자식 프로세스에서 그 import만 막았다(215행). 실제로 지운 설치에서 본 것이 아니다. 그 조건에서 `has_crypto`는 False였고(216행), 등록된 알고리즘은 `HS256`, `HS384`, `HS512`, `none` 넷이었다(217행). RS256 토큰의 확인은 `InvalidAlgorithmError`로 거부됐고(219행), 공개 키 묶음 읽기는 `MissingCryptographyError`였다(220행). HS256의 서명과 확인은 그대로 통과했다(221행).

## 소스를 읽은 것

설치된 PyJWT 2.15.1의 소스(`.venv/lib/python3.12/site-packages/jwt/`)와 파이썬 3.12.3의 표준 라이브러리(`/usr/lib/python3.12/urllib/request.py`)를 읽은 것이다.

- **생성자.** `jwks_client.py` 35~46행이 인자와 기본값이다. 주소의 scheme이 http나 https가 아니면 `PyJWKClientError`다(106~111행). `cache_keys`를 켜면 `get_signing_key`에 `lru_cache`를 씌우고(141~145행) 그 캐시에는 시간 만료가 없다(독스트링 70~78행).
- **받아 오는 길.** `fetch_data`(147~188행)가 `urllib.request.Request`를 만들고(162행) `urllib.request.build_opener`로 연 뒤(166행) `timeout`을 주어 연다(167행). `ssl_context`를 주면 `HTTPSHandler`에 싣는다(164~165행). 리다이렉트는 따르지 않는다(`_NoRedirectHandler`, 21~31행과 163행). 연결 오류, 시간 초과, HTTP 오류는 `PyJWKClientConnectionError`로 바뀐다(169~174행). 받아 오기에 실패하면 캐시를 건드리지 않는다(181~187행).
- **프록시.** `build_opener`가 기본으로 `ProxyHandler`를 넣고(`urllib/request.py` 565~599행), `ProxyHandler`는 인자가 없으면 `getproxies()`를 부르며(791~793행), 리눅스에서 그 함수는 환경 변수만 읽는다(2510~2545행, 2800행). Windows에서는 환경 변수에 없으면 레지스트리를 읽는다(2756~2763행). `PyJWKClient`에는 프록시를 끄는 인자가 없다.
- **모르는 `kid`와 대기 시간.** `get_signing_key`(263~298행)는 잠금을 쥐고(277행. `threading.RLock`, 128행) 캐시된 묶음에서 `kid`를 찾는다. 없으면 마지막으로 받아 온 지 `cooldown_duration`이 지났을 때만 다시 받아 온다(282~291행). 묶음 캐시는 `jwk_set_cache.py` 35~47행이고 수명이 지나면 없는 것으로 답한다.
- **`jwt.decode`의 타입.** `api_jwt.py` 305~323행이 선언이고 반환 주해는 323행의 `dict[str, Any]`다. `key` 인자는 308행이다.
- **`PyJWK.key`의 타입.** `api_jwk.py` 83행이 주해 없이 `self.Algorithm.from_jwk(...)`의 결과를 넣고, `Algorithm.from_jwk`는 `algorithms.py` 269~274행에서 `Any`를 돌려준다고 선언한다.
- **`cryptography`의 유무.** `algorithms.py` 35~110행이 `cryptography`를 import하고 `has_crypto = True`를 두며(110행), `ModuleNotFoundError`면 `has_crypto = False`다(111~123행). `get_default_algorithms`(142~173행)는 `none`과 HS 셋을 먼저 넣고(146~151행) `has_crypto`일 때만 RS256, ES256 등을 더한다(153~171행). `RSAAlgorithm`과 `ECAlgorithm` 클래스도 `has_crypto`일 때만 정의된다(500행부터). 없는 알고리즘은 `api_jws.py` 432~435행에서 `InvalidAlgorithmError`가 되고, `PyJWK`는 `api_jwk.py` 68~71행에서 `MissingCryptographyError`를 낸다.
- **키 종류가 엇갈릴 때의 `TypeError`.** `algorithms.py` 537~538행(RSA)과 734~735행(EC)이 PEM 글자가 아닌 다른 종류의 키 객체에 `TypeError`를 낸다. `PyJWK`를 주면 그 앞의 `api_jws.py` 418~428행이 `InvalidAlgorithmError`를 낸다.
- **메타데이터 파일.** `pyjwt-2.15.1.dist-info/METADATA` 28행이 `Provides-Extra: crypto`, 29행이 `Requires-Dist: cryptography>=3.4.0; extra == "crypto"`다. `mcp-2.3.0.dist-info/METADATA` 31행이 `Requires-Dist: pyjwt[crypto]>=2.10.1`이다.
- **이 저장소.** `pyproject.toml` 39행이 `pyjwt>=2.15.1`을 `crypto` 없이 선언하고, `cryptography`를 직접 선언한 줄은 없다. `[tool.pyright]`의 `include`는 `src`, `tests`, `tools`다(102~107행). 운영자 로그인의 코덱은 `src/rag_engine/adapters/login_token_codec.py` 72행에서 `jwt.decode`의 결과를 `dict[str, object]`로 받고 83행에서 `jwt.PyJWTError`를 잡는다. 읽은 커밋은 `d64de40`이고, 출력을 낸 실행의 커밋 `5bf1c0d`와 이 파일들이 같다(`git diff --stat d64de40 5bf1c0d -- pyproject.toml uv.lock src/rag_engine/adapters/login_token_codec.py tools/check_type_escapes.py`가 비어 있는 것을 손으로 봤다). `src/rag_engine/domain/entities.py`는 두 커밋 사이에 바뀌었지만 `JsonValue`의 줄은 바뀌지 않았다(같은 `git diff`를 그 파일에 걸어 손으로 봤다).

## 손으로 본 것

- **`uv run pyright <이 폴더의 파일>`은 그 파일을 검사하지 않는다.** `uv run pyright .scratch/doc-permission/probes/jwt-assertion/run.py`는 `0 errors, 0 warnings, 0 informations`를 찍고 0으로 끝났지만, `--outputjson`을 붙이면 `filesAnalyzed`가 0이었다. pyright가 기본으로 `.`으로 시작하는 폴더를 건너뛰기 때문으로 읽는다(기본 `exclude`의 `**/.*`. `.scratch/core/probes/sqlalchemy-async/probe.py`의 독스트링이 같은 까닭을 적고, `exclude`를 비운 설정에서는 파일 셋이 검사됐다. pyright의 문서나 소스로 따로 확인하지는 않았다). 그래서 이 프로브는 `exclude`를 비운 `pyrightconfig.json`을 같은 폴더에 두고 `-p`로 준다.
- **그 설정에서 strict가 걸린다.** 주해 없는 인자를 받는 함수와, `dict[str, object]`로 받은 값의 `groups`를 `isinstance(groups, list)`로 좁혀 쓰는 함수를 임시 파일에 써서 같은 명령(`uv run pyright -p .scratch/doc-permission/probes/jwt-assertion/pyrightconfig.json --outputjson`)을 돌렸다. 검사한 파일이 4개였고 오류 6건이 모두 그 임시 파일에서 났다. 앞 함수에서 `reportMissingParameterType` 등 넷, 뒤 함수에서 `reportUnknownVariableType`과 `reportUnknownArgumentType`(`list[Unknown]`)이다. 임시 파일은 지웠다. `dict[str, object]`로 받으면 `groups`의 원소가 좁혀지지 않는다는 뜻이다.
- **`tools/check_type_escapes.py`는 파일 인자를 받지 않는다.** 인자 없이 돌리면 0으로 끝났다. 그 도구는 `[tool.pyright]`의 `include`만 훑어(독스트링과 `scanned_roots`) `.scratch/`를 보지 않는다. 파일 경로를 인자로 주면 그 경로를 검사 루트로 읽어 `NotADirectoryError`로 끝났다. 그래서 `run.py`의 5가 그 도구의 `escapes_in` 함수를 가져다 건다. Grep 도구로 이 폴더의 `*.py`에서 네 낱말(`\bAny\b`, `\bcast\b`, `type:\s*ignore`, `pyright:\s*ignore`)을 찾아 0건인 것도 봤다.
- **`cryptography`를 끌어오는 것.** `uv tree --invert --package cryptography`가 `pdfminer-six`(`pdfplumber`를 거쳐)와 `pyjwt`의 `crypto` 추가 묶음(`mcp`를 거쳐) 둘을 냈다.

## 알아 둘 것

출력에서 바로 읽히는 것과 그 해석을 가려 적는다.

- **키를 `PyJWK`로 주면 이 프로브가 넣은, 알고리즘이 어긋난 토큰이 모두 `InvalidTokenError` 계열로 거부됐다**(44행, 47행, 53행, 56행, 60행, 67행, 82행). 키 객체로 주면 `TypeError`가 나는 입력이 있었다(42행, 45행, 58행). `jwt.PyJWTError`만 잡는 코드는 그 `TypeError`를 잡지 못한다(해석).
- **묶음에서 `kid`를 직접 고르면 없는 `kid`가 `KeyError`다**(80행). `PyJWKClient`를 거치면 같은 경우가 `PyJWKClientError`다(137행).
- **기본 설정의 클라이언트는 교체된 키를 스스로 받아 오지만 바로는 아니다.** 마지막으로 받아 온 지 30초가 지나야 한다(135행, 141행과 `jwks_client.py` 282~291행). 그 사이 새 키의 토큰은 거부된다.
- **`cooldown_duration=0`이면 모르는 `kid`의 토큰마다 로그인 서버로 요청이 간다**(151~153행). 토큰을 보낼 수 있는 누구나 그 요청을 일으킬 수 있다(해석).
- **묶음에서 뺀 키는 클라이언트가 묶음을 다시 받기 전까지 통한다**(136행, 150행). 기본 설정에서 다시 받는 때는 수명 300초가 지났을 때와, 대기 시간이 지난 뒤 모르는 `kid`가 왔을 때다(코드를 읽었다. `jwks_client.py` 203~208행, 282~291행).
- **수명이 지난 묶음은 로그인 서버가 내려가 있으면 쓰이지 않는다**(131행). 수명을 1초로 줄여 본 값이다.
- **`PyJWKClient`가 내는 예외는 `InvalidTokenError` 계열이 아니다**(131행, 135행, 166행). 토큰이 틀린 것과 로그인 서버에 닿지 못한 것을 가르려면 따로 잡아야 한다(해석).
- **받아 오는 호출은 동기이고 잠금 하나로 줄을 선다.** 루프에서 바로 부르면 답이 올 때까지 루프가 멈춘다(178행).
- **`cryptography`가 없어도 `import jwt`는 실패하지 않고, 토큰을 확인할 때에야 거부된다**(216행, 219행. 흉내 낸 조건). 그때의 예외는 `alg`가 허용되지 않은 토큰과 같은 `InvalidAlgorithmError`다(51행과 219행).
- 43행과 46행의 글에 든 `<generator object …>`는 PyJWT가 예외 글을 지으며 생성기 객체를 그대로 찍은 것이다. 주소는 돌 때마다 다르다.

## 재지 않은 것

- HTTPS 주소, 사설 인증 기관의 인증서(`ssl_context`), `https_proxy`를 거치는 길은 재지 않았다. 띄운 서버가 HTTP다.
- 실제 로그인 서버 제품이 내는 공개 키 묶음으로는 재지 않았다.
- Windows 개발 PC와 배포 이미지에서는 돌리지 않았다. Windows의 레지스트리 프록시 설정은 코드를 읽은 것뿐이다.
- 묶음 캐시의 기본 수명 300초를 그대로 기다려 보지 않았다.
- 주소가 200이 아닌 답, 리다이렉트, JSON이 아닌 본문을 낼 때는 재지 않았다. 코드를 읽은 것만 위에 적었다.
- RS256과 ES256 밖의 알고리즘, RSA 2048비트와 P-256 밖의 키, 짧은 키를 막는 옵션(`enforce_minimum_key_length`)은 재지 않았다.
- `nbf`, `iat`, `jti` 칸과 시계 차이의 여유(`leeway`)는 재지 않았다.
- `cryptography`를 실제로 지운 설치에서는 재지 않았다.
- 확인 한 번에 걸리는 시간과 요청이 몰릴 때의 동작은 재지 않았다. 다섯을 한꺼번에 부른 한 번뿐이다.
- `max_cached_keys`와 `headers` 인자가 하는 일은 재지 않았다.
