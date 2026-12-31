"""로그인 서버의 공개 키 묶음(JWKS)을 `PyJWKClient` 대신 직접 받아 쓰면, 서명된 증명의 거부를
까닭마다 가를 수 있는지 본다.

ADR 0034는 "키 묶음에 없는 번호의 키로 서명한 증명"과 "로그인 서버에 닿지 못했다"를 다른 오류로
내라고 했고, `PyJWKClient`는 두 때에 같은 예외를 올린다(`../jwt-assertion/run_out.txt` 135행과
160행). 여기서는 httpx로 받고 `jwt.PyJWKSet`으로 읽는 시험용 코드를 둔다. 제품은 명세의 규칙으로
따로 짓는다.

하는 일(출력의 머리글 차례)
1. 여러 모양의 키가 섞인 묶음에서 `PyJWKSet`이 무엇을 남기고 무엇에 예외를 내는지.
2. 서명 방식(`alg`)이 적히지 않은 키로, 다른 방식으로 서명한 증명을 확인하면 어떻게 되는지.
3. 키가 바뀌었을 때, 빠졌을 때, 서버가 꺼졌을 때, 이상한 답을 낼 때 무엇으로 갈리는지. 답이 늦은
   서버를 기다리는 동안 이미 아는 키의 증명은 바로 확인되는지.
4. 증명의 칸이 저마다 다른 모양일 때 PyJWT가 무엇을 올리는지. 만료를 보는 여유는 60초다.
5. 접근 그룹이 1,000개 든 증명의 길이와 확인에 걸리는 시간.

바깥 네트워크를 쓰지 않는다(127.0.0.1의 빈 포트만 연다). 키와 증명은 돌 때마다 새로 만들고 찍지
않는다. 쓰는 법: key_set.py
"""

import asyncio
import json
import statistics
import threading
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cryptography
import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa

ISSUER, AUDIENCE = "https://login.example.test", "rag-engine"
ALGORITHMS = [
    *("RS256", "RS384", "RS512", "PS256", "PS384", "PS512"),
    *("ES256", "ES384", "ES512", "EdDSA"),
]
LEEWAY = 60


def jwk(private: object, kid: str | None, **more: str) -> dict[str, str]:
    """공개 키의 JWK. `alg`는 주지 않으면 적지 않는다."""
    public = private.public_key()
    if isinstance(public, rsa.RSAPublicKey):
        made = jwt.algorithms.RSAAlgorithm.to_jwk(public, as_dict=True)
    elif isinstance(public, ec.EllipticCurvePublicKey):
        made = jwt.algorithms.ECAlgorithm.to_jwk(public, as_dict=True)
    else:
        made = jwt.algorithms.OKPAlgorithm.to_jwk(public, as_dict=True)
    made.pop("key_ops", None)
    return {**made, **({} if kid is None else {"kid": kid}), **more}


def sign(private: object, algorithm: str, kid: str | None, **claims: object) -> str:
    now = int(time.time())
    given = {"iss": ISSUER, "aud": AUDIENCE, "sub": "20231234", "exp": now + 300, "iat": now}
    given |= claims
    return jwt.encode(
        {name: value for name, value in given.items() if value is not None},
        private,
        algorithm,
        headers={} if kid is None else {"kid": kid},
    )


class KeyServer:
    """공개 키 묶음을 내는 HTTP 서버. 낼 답을 바꿀 수 있다."""

    def __init__(self) -> None:
        self.answer: Callable[[], tuple[int, bytes]] = lambda: (200, b"{}")
        self.delay, self.asked = 0.0, 0
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                outer.asked += 1
                time.sleep(outer.delay)
                status, body = outer.answer()
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", "/other")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_: object) -> None:
                return

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_port}/keys"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def keys(self, *given: dict[str, str]) -> None:
        body = json.dumps({"keys": list(given)}).encode()
        self.answer = lambda: (200, body)

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()


class Keys:
    """받아 둔 키 묶음. `verify`는 확인됨, 증명이 틀림, 지금은 확인할 수 없음 가운데 하나를 낸다."""

    def __init__(self, url: str) -> None:
        self.url, self.kept = url, dict[str | None, dict[str, object]]()
        self._client = httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=1.0)
        self._lock = asyncio.Lock()

    async def fetch(self) -> bool:
        """받아 왔는지를 낸다. 실패하면 받아 둔 키를 그대로 둔다."""
        async with self._lock:
            try:
                answer = await self._client.get(self.url)
                found = json.loads(answer.content) if answer.status_code == 200 else None
                usable = [one for one in found["keys"] if one.get("use", "sig") == "sig"]
                readable = [one.key_id for one in jwt.PyJWKSet(usable)]
            except (httpx.HTTPError, ValueError, TypeError, KeyError, jwt.PyJWTError):
                return False
            self.kept = {one.get("kid"): one for one in usable if one.get("kid") in readable}
            return True

    async def verify(self, token: str) -> str:
        try:
            head = jwt.get_unverified_header(token)
        except jwt.PyJWTError as error:
            return f"증명이 틀림({type(error).__name__})"
        kid = head.get("kid")
        if kid not in self.kept and not await self.fetch():
            return "지금은 확인할 수 없음"
        if kid not in self.kept:
            return "증명이 틀림(키 묶음에 그 번호의 키가 없다)"
        return check(token, self.kept[kid], str(head.get("alg")))


def check(token: str, key: dict[str, object], algorithm: str, **options: object) -> str:
    try:
        # 키에 서명 방식이 적혀 있지 않으면 증명의 머리가 적은 방식으로 짓는다. 그 방식은 아래의
        # `algorithms`에 든 것이어야 지난다.
        made = jwt.PyJWK(key, None if key.get("alg") else algorithm)
        claims = jwt.decode(
            token,
            made,
            algorithms=ALGORITHMS,
            audience=[AUDIENCE, "rag-engine-second"],
            issuer=ISSUER,
            leeway=LEEWAY,
            options={"require": ["exp", "iss", "aud"], "verify_sub": False, **options},
        )
    except jwt.ExpiredSignatureError:
        return "기한이 지남(ExpiredSignatureError)"
    except jwt.PyJWTError as error:
        return f"증명이 틀림({type(error).__name__})"
    return f"확인됨(sub={claims.get('sub')!r})"


def mixed_sets(rsa_key: object, ec_key: object, ed_key: object) -> None:
    print("\n== 1. 섞인 키 묶음 ==")
    good = jwk(rsa_key, "rsa-1")
    cases = {
        "RSA, EC, Ed25519": [good, jwk(ec_key, "ec-1"), jwk(ed_key, "ed-1")],
        "모르는 종류(kty=AKP)가 섞임": [good, {"kty": "AKP", "kid": "x", "alg": "ML-DSA-65"}],
        "암호화용 키(use=enc)가 섞임": [good, {**good, "kid": "enc-1", "use": "enc"}],
        "비밀 키(kty=oct)가 섞임": [good, {"kty": "oct", "kid": "o", "k": "c2VjcmV0"}],
        "번호(kid)가 없는 키 하나": [jwk(rsa_key, None)],
        "모르는 종류만": [{"kty": "AKP", "kid": "x", "alg": "ML-DSA-65"}],
        "빈 목록": [],
    }
    for label, keys in cases.items():
        try:
            found = [(one.key_id, one.algorithm_name) for one in jwt.PyJWKSet(keys)]
        except jwt.PyJWTError as error:
            print(f"{label}: {type(error).__name__}")
        else:
            print(f"{label}: {found}")


def algorithms(rsa_key: object, ec_key: object, ed_key: object) -> None:
    print("\n== 2. 키에 서명 방식이 적혀 있지 않을 때 ==")
    signers = (
        *((rsa_key, name) for name in ("RS256", "RS512", "PS256")),
        (ec_key, "ES256"),
        (ec.generate_private_key(ec.SECP384R1()), "ES384"),
        (ed_key, "EdDSA"),
    )
    for private, name in signers:
        token = sign(private, name, "k")
        bare = jwk(private, "k")
        try:
            jwt.decode(
                token,
                jwt.PyJWK(bare),
                algorithms=ALGORITHMS,
                audience=AUDIENCE,
                issuer=ISSUER,
            )
        except jwt.PyJWTError as error:
            plain = type(error).__name__
        else:
            plain = "확인됨"
        print(
            f"{name}: 키만으로 지으면 {plain}, 머리의 방식을 주고 지으면 {check(token, bare, name)}"
        )
    written = jwk(rsa_key, "k", alg="RS256")
    told = check(sign(rsa_key, "PS256", "k"), written, "PS256")
    print(f"키에 RS256이 적혀 있는데 PS256으로 서명: {told}")
    other = check(sign(rsa_key, "RS256", "k"), jwk(ec_key, "k"), "RS256")
    print(f"EC 키인데 머리가 RS256: {other}")
    public = jwk(rsa_key, "k")["n"]
    forged = jwt.encode({"sub": "x"}, public, "HS256", headers={"kid": "k"})
    print(f"공개 키의 글자를 비밀로 쓴 HS256: {check(forged, jwk(rsa_key, 'k'), 'HS256')}")


async def fetching(first: object, second: object) -> None:
    print("\n== 3. 키를 받는 길 ==")
    server = KeyServer()
    keys = Keys(server.url)
    server.keys(jwk(first, "one"))
    old, new = sign(first, "RS256", "one"), sign(second, "RS256", "two")
    print(f"처음 보는 증명: {await keys.verify(old)} (주소를 부른 횟수 {server.asked})")
    print(f"묶음에 없는 번호: {await keys.verify(new)} (횟수 {server.asked})")
    server.keys(jwk(second, "two"))
    print(f"키를 바꾼 뒤 새 키의 증명: {await keys.verify(new)} (횟수 {server.asked})")
    print(f"빠진 옛 키의 증명: {await keys.verify(old)} (횟수 {server.asked})")
    odd: dict[str, tuple[int, bytes]] = {
        "500": (500, b"oops"),
        "302": (302, b""),
        "JSON이 아닌 글": (200, b"<html></html>"),
        "keys가 없는 JSON": (200, b"{}"),
        "keys가 목록이 아닌 JSON": (200, b'{"keys": 1}'),
        "쓸 키가 없는 묶음": (200, b'{"keys": [{"kty": "AKP", "kid": "z", "alg": "ML-DSA-65"}]}'),
    }
    for label, given in odd.items():
        server.answer = lambda given=given: given
        answers = (await keys.verify(old), await keys.verify(new))
        print(f"서버가 {label}: 모르는 번호 {answers[0]}, 아는 번호 {answers[1]}")
    server.keys(jwk(second, "two"))
    server.delay = 0.6
    began = time.perf_counter()

    async def timed(token: str) -> tuple[str, float]:
        return await keys.verify(token), time.perf_counter() - began

    slow, fast = await asyncio.gather(timed(old), timed(new))
    print(
        f"답이 0.6초 걸리는 서버: 모르는 번호 {slow[0]} {slow[1]:.2f}초, 같은 때에 온 아는 번호"
        f" {fast[0]} {fast[1]:.2f}초"
    )
    server.delay = 3.0
    began = time.perf_counter()
    late = await timed(old)
    print(f"답이 3초 걸리는 서버(기다리는 시간 1초): {late[0]} {late[1]:.2f}초")
    server.delay = 0.0
    server.stop()
    print(f"서버를 끈 뒤: 모르는 번호 {await keys.verify(old)}, 아는 번호 {await keys.verify(new)}")


def shapes(private: object) -> None:
    print("\n== 4. 증명의 칸 ==")
    key, now = jwk(private, "k"), int(time.time())
    cases: dict[str, dict[str, object]] = {
        "모두 맞음": {},
        "기한이 30초 지남": {"exp": now - 30},
        "기한이 90초 지남": {"exp": now - 90},
        "기한(exp)이 없음": {"exp": None},
        "기한이 글자": {"exp": "tomorrow"},
        "기한이 소수": {"exp": now + 300.5},
        "기한이 아주 먼 값(10의 30제곱)": {"exp": 10**30},
        "기한이 무한대(Infinity)": {"exp": float("inf")},
        "기한이 목록": {"exp": [now + 300]},
        "쓸 수 있는 때(nbf)가 5분 뒤": {"nbf": now + 300},
        "낸 때(iat)가 5분 뒤": {"iat": now + 300},
        "낸 때가 없음": {"iat": None},
        "발급자가 다름": {"iss": "https://other.example.test"},
        "발급자가 없음": {"iss": None},
        "대상이 둘째 이름": {"aud": "rag-engine-second"},
        "대상이 목록이고 하나가 맞음": {"aud": ["other", AUDIENCE]},
        "대상이 다름": {"aud": "other"},
        "대상이 없음": {"aud": None},
        "대상이 숫자": {"aud": 5},
        "sub가 숫자": {"sub": 20231234},
        "sub가 없음": {"sub": None},
    }
    for label, claims in cases.items():
        token = sign(private, "RS256", "k", **claims)
        try:
            print(f"{label}: {check(token, key, 'RS256')}")
        except (TypeError, OverflowError) as error:
            print(f"{label}: PyJWT의 예외가 아닌 {type(error).__name__}가 그대로 올라옴")
    strict = check(sign(private, "RS256", "k", sub=20231234), key, "RS256", verify_sub=True)
    print(f"sub가 숫자, PyJWT의 sub 검사를 켬: {strict}")
    print(f"점이 없는 글자: {check('abc', key, 'RS256')}")


def size(private: object) -> None:
    print("\n== 5. 접근 그룹이 많은 증명 ==")
    key = jwk(private, "k")
    for amount in (5, 200, 1_000):
        groups = [f"{at:08x}-1111-2222-3333-444444444444" for at in range(amount)]
        token = sign(private, "RS256", "k", groups=groups)
        times = []
        for _ in range(50):
            began = time.perf_counter()
            check(token, key, "RS256")
            times.append((time.perf_counter() - began) * 1000)
        print(
            f"36글자 이름 {amount:,}개: 증명의 길이 {len(token):,}글자,"
            f" 확인 가운데값 {statistics.median(times):.2f}ms, 가장 느린 것 {max(times):.2f}ms"
        )


def main() -> None:
    print(f"PyJWT {jwt.__version__}, cryptography {cryptography.__version__}")
    print(f"httpx {httpx.__version__}")
    first, second = (rsa.generate_private_key(65537, 2048) for _ in range(2))
    ec_key, ed_key = ec.generate_private_key(ec.SECP256R1()), ed25519.Ed25519PrivateKey.generate()
    mixed_sets(first, ec_key, ed_key)
    algorithms(first, ec_key, ed_key)
    asyncio.run(fetching(first, second))
    shapes(first)
    size(first)


if __name__ == "__main__":
    main()
