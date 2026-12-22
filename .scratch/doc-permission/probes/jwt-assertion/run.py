"""doc-permission 설계의 프로브. 로그인 서버가 서명한 증명(JWT)을 지금 설치된 PyJWT와 cryptography로
확인할 수 있는지, 확인에 쓸 공개 키 묶음(JWKS)을 파일과 주소에서 얻는 길이 어떻게 움직이는지를 잰다.

    uv run python .scratch/doc-permission/probes/jwt-assertion/run.py [--out <출력 파일>]

하는 일(출력의 머리글 차례)
0. 환경(운영체제, 파이썬, PyJWT와 cryptography의 버전, 저장소 커밋)을 찍는다.
1. RSA 키와 EC(P-256) 키를 새로 만들어 RS256과 ES256으로 서명하고 `jwt.decode`가 공개 키로
   확인하는지, 어긋난 토큰(다른 키, 만료, 발급자, 대상, 빠진 칸)이 어떤 예외로 거부되는지를 본다.
2. 허용 알고리즘을 RS256과 ES256만으로 주었을 때 머리의 `alg`가 `none`인 토큰과, 공개 키 글자를
   비밀로 써서 HS256으로 서명한 토큰이 거부되는지를 본다. 두 토큰은 라이브러리의 서명 길을 거치지
   않고 손으로 짓는다.
3. 공개 키 묶음(키 둘, `kid`가 다름)과 PEM 공개 키를 임시 폴더의 파일에 쓰고 다시 읽어 확인한다.
4. 127.0.0.1의 빈 포트에 공개 키 묶음을 내는 서버를 스레드로 띄우고 `jwt.PyJWKClient`로 받는다. 요청
   횟수(캐시), 키 교체, 서버를 내린 뒤, 시간 제한, 프록시 환경 변수, asyncio 루프를 막는지를 본다.
5. 이 폴더의 파이썬 파일을 pyright(strict, 같은 폴더의 `pyrightconfig.json`)로 검사하고, 원칙 II의
   판정자(`tools/check_type_escapes.py`의 `escapes_in`)를 같은 파일들에 건다.
6. `cryptography`를 import하지 못하게 막은 자식 프로세스(`no_crypto_child.py`)에서 같은 확인을 해
   본다. 지우지 않고 흉내 낸 조건이다.

결과는 미리 적은 기대와 견주지 않고 그대로 찍는다. 회차마다 키와 서버와 클라이언트를 새로 만들어, 앞
회차가 바꾼 상태(바꾼 키 묶음, 내린 서버)가 뒤 회차에 남지 않는다. 한 회차 안에서 상태를 바꾸는 곳은
`[상태를 바꿈]` 줄로 적는다.

필요한 것: 이 저장소의 `uv` 환경. 바깥 네트워크를 쓰지 않는다(127.0.0.1만). 프록시 환경 변수는 이
프로세스 안에서만 치우고 끝나면 되돌린다. 4-4가 기본 설정의 대기 시간(30초)을 그대로 기다려 전체가
50초쯤 걸린다. 5는 pyright를 돌리므로 pyright가 이미 받아져 있어야 바깥으로 나가지 않는다.

만드는 것: 임시 폴더 하나(공개 키 묶음 파일과 PEM 공개 키 파일). 끝나면 지운다. 키와 토큰은 돌
때마다 새로 만들어 메모리에만 두고, 개인 키와 토큰은 찍지 않는다.
"""

import argparse
import asyncio
import base64
import hashlib
import hmac
import importlib.metadata
import inspect
import json
import os
import platform
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Awaitable, Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import IO, Final

import cryptography
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.hazmat.primitives.asymmetric.ec import (
    EllipticCurvePrivateKey,
    EllipticCurvePublicKey,
)
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey, RSAPublicKey
from jwt import algorithms as jwt_algorithms

from rag_engine.domain.entities import JsonValue

HERE: Final = Path(__file__).resolve().parent
ROOT: Final = HERE.parents[3]
ISSUER: Final = "https://login.example.test"
AUDIENCE: Final = "rag-engine"
SUBJECT: Final = "user-1"
GROUPS: Final = ("eng", "ops")
ALLOWED: Final = ("RS256", "ES256")
REQUIRED: Final = ("exp", "iss", "aud", "sub")
PROXY_NAMES: Final = (
    "http_proxy",
    "HTTP_PROXY",
    "https_proxy",
    "HTTPS_PROXY",
    "all_proxy",
    "ALL_PROXY",
    "no_proxy",
    "NO_PROXY",
)
# 기본 설정의 클라이언트는 받아 온 뒤 30초 동안 모르는 kid로 다시 받아 오지 않는다. 그 시간을 넘겨
# 기다린다.
COOLDOWN_WAIT_SECONDS: Final = 31.0
SLOW_SECONDS: Final = 0.5

type PublicKey = RSAPublicKey | EllipticCurvePublicKey
type PrivateKey = RSAPrivateKey | EllipticCurvePrivateKey
type VerifyKey = jwt.PyJWK | PublicKey | bytes


class Log:
    """줄마다 화면과 출력 파일에 함께 쓴다."""

    def __init__(self, handle: IO[str]) -> None:
        self._handle = handle

    def line(self, text: str = "") -> None:
        print(text, flush=True)
        self._handle.write(text + "\n")
        self._handle.flush()


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_uint(value: int) -> str:
    return b64url(value.to_bytes((value.bit_length() + 7) // 8, "big"))


@dataclass(frozen=True, slots=True)
class Signer:
    """서명 키 하나. 개인 키는 이 프로세스의 메모리에만 있고 찍거나 파일에 쓰지 않는다."""

    kid: str
    algorithm: str
    private_key: PrivateKey

    def public_key(self) -> PublicKey:
        return self.private_key.public_key()

    def public_pem(self) -> bytes:
        return self.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )

    def public_jwk(self) -> dict[str, str]:
        """공개 키의 JWK. PyJWT의 `to_jwk`를 거치지 않고 공개 수에서 손으로 짓는다.

        RSA 항목에는 `alg`를 넣고 EC 항목에는 넣지 않는다. 로그인 서버마다 `alg`를 내기도 하고
        빼기도 해서 두 모양을 다 읽혀 본다.
        """
        key = self.public_key()
        if isinstance(key, RSAPublicKey):
            rsa_numbers = key.public_numbers()
            return {
                "kty": "RSA",
                "kid": self.kid,
                "use": "sig",
                "alg": self.algorithm,
                "n": b64url_uint(rsa_numbers.n),
                "e": b64url_uint(rsa_numbers.e),
            }
        ec_numbers = key.public_numbers()
        return {
            "kty": "EC",
            "kid": self.kid,
            "use": "sig",
            "crv": "P-256",
            "x": b64url(ec_numbers.x.to_bytes(32, "big")),
            "y": b64url(ec_numbers.y.to_bytes(32, "big")),
        }

    def sign(self, payload: Mapping[str, object], *, kid: str | None = None) -> str:
        return jwt.encode(
            dict(payload),
            self.private_key,
            algorithm=self.algorithm,
            headers={"kid": kid or self.kid},
        )

    def sign_without_kid(self, payload: Mapping[str, object]) -> str:
        return jwt.encode(dict(payload), self.private_key, algorithm=self.algorithm)


def new_rsa(kid: str) -> Signer:
    return Signer(kid, "RS256", rsa.generate_private_key(public_exponent=65537, key_size=2048))


def new_ec(kid: str) -> Signer:
    return Signer(kid, "ES256", ec.generate_private_key(ec.SECP256R1()))


def claims(**changes: object) -> dict[str, object]:
    now = int(time.time())
    payload: dict[str, object] = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": SUBJECT,
        "groups": list(GROUPS),
        "iat": now,
        "exp": now + 300,
    }
    payload.update(changes)
    return payload


def without(payload: Mapping[str, object], name: str) -> dict[str, object]:
    return {key: value for key, value in payload.items() if key != name}


def craft(
    header: Mapping[str, str], payload: Mapping[str, object], signature_of: Callable[[bytes], bytes]
) -> str:
    """라이브러리의 서명 길을 거치지 않고 토큰을 손으로 짓는다."""
    head = b64url(json.dumps(dict(header), separators=(",", ":")).encode("utf-8"))
    body = b64url(json.dumps(dict(payload), separators=(",", ":")).encode("utf-8"))
    signing_input = f"{head}.{body}"
    return f"{signing_input}.{b64url(signature_of(signing_input.encode('ascii')))}"


def no_signature(_: bytes) -> bytes:
    return b""


def hmac_sha256(secret: bytes, message: bytes) -> bytes:
    return hmac.new(secret, message, hashlib.sha256).digest()


@dataclass(frozen=True, slots=True)
class Requester:
    subject: str
    groups: tuple[str, ...]


def requester_of(payload: Mapping[str, JsonValue]) -> Requester | None:
    """서명이 맞은 칸에서 `sub`(문자열)와 `groups`(문자열 목록)를 꺼낸다. 모양이 어긋나면
    `None`이다."""
    subject = payload.get("sub")
    groups = payload.get("groups")
    if not isinstance(subject, str) or not isinstance(groups, list):
        return None
    names = [name for name in groups if isinstance(name, str)]
    if len(names) != len(groups):
        return None
    return Requester(subject, tuple(names))


def verified(
    token: str,
    key: VerifyKey,
    *,
    algorithms: Sequence[str] | None = ALLOWED,
    require: Sequence[str] = REQUIRED,
) -> str:
    payload: dict[str, JsonValue] = jwt.decode(
        token,
        key,
        algorithms=algorithms,
        audience=AUDIENCE,
        issuer=ISSUER,
        options={"require": list(require)},
    )
    requester = requester_of(payload)
    if requester is None:
        return "서명과 칸 확인은 통과, 요청자 모양이 어긋나 프로브의 requester_of가 None"
    return f"통과 sub={requester.subject} groups={list(requester.groups)}"


def error_line(error: Exception) -> str:
    kind = type(error)
    name = kind.__name__ if kind.__module__ == "builtins" else f"{kind.__module__}.{kind.__name__}"
    if isinstance(error, jwt.InvalidTokenError):
        family = "InvalidTokenError 계열"
    elif isinstance(error, jwt.PyJWTError):
        family = "PyJWTError 계열이고 InvalidTokenError 계열은 아님"
    else:
        family = "PyJWTError 계열 아님"
    return f"거부 {name} [{family}] 글: {' '.join(str(error).split())}"


def attempt(action: Callable[[], str]) -> str:
    try:
        return action()
    except Exception as error:
        # 어떤 예외로 거부되는지가 재려는 값이라 넓게 잡아 이름을 찍는다.
        return error_line(error)


def check(
    token: str,
    key: VerifyKey,
    *,
    algorithms: Sequence[str] | None = ALLOWED,
    require: Sequence[str] = REQUIRED,
) -> str:
    return attempt(partial(verified, token, key, algorithms=algorithms, require=require))


def key_forms(signer: Signer) -> list[tuple[str, VerifyKey]]:
    return [
        ("키 객체", signer.public_key()),
        ("PEM 바이트", signer.public_pem()),
        ("PyJWK", jwt.PyJWK(signer.public_jwk())),
    ]


def report_environment(log: Log, proxy_names: Sequence[str]) -> None:
    log.line("== 0. 환경 ==")
    log.line(f"  잰 때: {datetime.now(UTC).isoformat(timespec='seconds')}")
    log.line(f"  운영체제: {platform.platform()}")
    log.line(f"  파이썬: {platform.python_version()} ({sys.implementation.name})")
    log.line(
        f"  PyJWT: {jwt.__version__}"
        f" (배포판 메타데이터의 버전 {importlib.metadata.version('PyJWT')})"
    )
    log.line(f"  cryptography: {cryptography.__version__}")
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
        cwd=HERE,
        timeout=30,
    )
    log.line(f"  저장소 커밋: {commit.stdout.strip()}")
    log.line(f"  시작할 때 있던 프록시 환경 변수의 이름(값은 찍지 않는다): {list(proxy_names)}")
    log.line(
        "  이 프로세스 안에서는 그 변수를 치우고 no_proxy=127.0.0.1,localhost 로 돈다(4-7 제외)"
    )


def measure_signature(log: Log) -> None:
    log.line()
    log.line("== 1. 공개 키로 서명 확인 ==")
    log.line(
        f"  확인의 인자: algorithms={list(ALLOWED)}, audience={AUDIENCE!r}, issuer={ISSUER!r},"
    )
    log.line(f"  options={{'require': {list(REQUIRED)}}}. 키는 cryptography의 공개 키 객체로 준다")
    pairs = ((new_rsa("rsa-1"), new_rsa("rsa-x")), (new_ec("ec-1"), new_ec("ec-x")))
    for signer, stranger in pairs:
        key = signer.public_key()
        expired = int(time.time()) - 10
        cases = [
            ("맞는 키로 서명한 토큰", signer.sign(claims())),
            ("다른 키로 서명한 토큰", stranger.sign(claims(), kid=signer.kid)),
            ("만료된 토큰(exp가 10초 전)", signer.sign(claims(exp=expired))),
            ("발급자(iss)가 다른 토큰", signer.sign(claims(iss="https://other.example.test"))),
            ("대상(aud)이 다른 토큰", signer.sign(claims(aud="another-service"))),
            ("exp가 없는 토큰", signer.sign(without(claims(), "exp"))),
            ("aud가 없는 토큰", signer.sign(without(claims(), "aud"))),
            ("iss가 없는 토큰", signer.sign(without(claims(), "iss"))),
            ("sub가 없는 토큰", signer.sign(without(claims(), "sub"))),
        ]
        log.line(f"-- 1-{signer.algorithm} --")
        for label, token in cases:
            log.line(f"  {label}: {check(token, key)}")
        no_exp = signer.sign(without(claims(), "exp"))
        log.line(
            "  exp가 없는 토큰을 require 없이(options={'require': []}) 확인: "
            + check(no_exp, key, require=())
        )

    log.line("-- 1-요청자 칸의 모양(RS256. 서명과 표준 칸은 맞다) --")
    signer = new_rsa("rsa-1")
    shapes: list[tuple[str, dict[str, object]]] = [
        ("groups가 문자열 하나", claims(groups="eng")),
        ("groups에 숫자가 섞임", claims(groups=["eng", 7])),
        ("groups가 빈 목록", claims(groups=[])),
        ("groups 칸이 없음", without(claims(), "groups")),
    ]
    for label, payload in shapes:
        log.line(f"  {label}: {check(signer.sign(payload), signer.public_key())}")

    log.line("-- 1-키의 종류와 머리의 alg가 엇갈릴 때(허용 목록은 RS256과 ES256 둘 다) --")
    rsa_signer, ec_signer = new_rsa("rsa-1"), new_ec("ec-1")
    crossings = (("RS256 토큰을 EC 공개 키로", rsa_signer, ec_signer),) + (
        ("ES256 토큰을 RSA 공개 키로", ec_signer, rsa_signer),
    )
    for label, token_signer, key_signer in crossings:
        token = token_signer.sign(claims())
        for form, key in key_forms(key_signer):
            log.line(f"  {label}({form}): {check(token, key)}")


def measure_confusion(log: Log) -> None:
    log.line()
    log.line("== 2. 알고리즘 혼동 ==")
    signer = new_rsa("rsa-1")
    pem = signer.public_pem()
    none_token = craft({"alg": "none", "typ": "JWT", "kid": signer.kid}, claims(), no_signature)
    hs_token = craft(
        {"alg": "HS256", "typ": "JWT", "kid": signer.kid}, claims(), partial(hmac_sha256, pem)
    )
    real_token = signer.sign(claims())
    log.line(f"-- 2-1. 허용 목록 algorithms={list(ALLOWED)} --")
    for form, key in key_forms(signer):
        log.line(f"  머리의 alg가 none인 토큰({form}): {check(none_token, key)}")
    for form, key in key_forms(signer):
        log.line(f"  공개 키 PEM 글자를 비밀로 HS256 서명한 토큰({form}): {check(hs_token, key)}")
    wide = (*ALLOWED, "HS256")
    log.line(f"-- 2-2. 허용 목록에 HS256을 잘못 넣었을 때 algorithms={list(wide)} --")
    for form, key in key_forms(signer):
        log.line(
            f"  공개 키 PEM 글자를 비밀로 HS256 서명한 토큰({form}): "
            + check(hs_token, key, algorithms=wide)
        )
    log.line("-- 2-3. algorithms를 주지 않았을 때(None) --")
    for form, key in key_forms(signer):
        log.line(f"  맞는 RS256 토큰({form}): {check(real_token, key, algorithms=None)}")
    for form, key in key_forms(signer):
        log.line(f"  머리의 alg가 none인 토큰({form}): {check(none_token, key, algorithms=None)}")


def jwks_bytes(signers: Sequence[Signer]) -> bytes:
    return json.dumps({"keys": [signer.public_jwk() for signer in signers]}).encode("utf-8")


def kid_of(token: str) -> str | None:
    header: dict[str, JsonValue] = jwt.get_unverified_header(token)
    kid = header.get("kid")
    return kid if isinstance(kid, str) else None


def verified_by_kid(key_set: jwt.PyJWKSet, token: str) -> str:
    kid = kid_of(token)
    if kid is None:
        return "머리에 kid가 없어 프로브가 키를 고르지 않았다"
    return verified(token, key_set[kid])


def described_set(text: str) -> str:
    key_set = jwt.PyJWKSet.from_json(text)
    return f"읽음. 키 {len(key_set.keys)}개, kid {[key.key_id for key in key_set.keys]}"


def loaded_public_key(pem: bytes) -> PublicKey | None:
    key = serialization.load_pem_public_key(pem)
    if isinstance(key, RSAPublicKey | EllipticCurvePublicKey):
        return key
    return None


def verified_with_loaded_pem(token: str, pem: bytes) -> str:
    key = loaded_public_key(pem)
    if key is None:
        return "PEM이 RSA도 EC도 아니라 프로브가 쓰지 않았다"
    return f"{verified(token, key)} (읽은 키의 클래스 {type(key).__name__})"


def measure_files(log: Log) -> None:
    log.line()
    log.line("== 3. 공개 키 묶음과 PEM 공개 키를 파일에서 읽기 ==")
    rsa_signer, ec_signer = new_rsa("rsa-1"), new_ec("ec-1")
    signers = (rsa_signer, ec_signer)
    with tempfile.TemporaryDirectory(prefix="jwt-assertion-") as folder:
        jwks_file = Path(folder) / "jwks.json"
        jwks_file.write_bytes(jwks_bytes(signers))
        for signer in signers:
            log.line(f"  묶음에 쓴 항목 {signer.kid}의 칸 이름: {sorted(signer.public_jwk())}")
        text = jwks_file.read_text(encoding="utf-8")

        log.line("-- 3-1. PyJWKSet.from_json(파일의 글) --")
        key_set = jwt.PyJWKSet.from_json(text)
        for key in key_set.keys:
            log.line(
                f"  읽은 키: kid={key.key_id} kty={key.key_type}"
                f" algorithm_name={key.algorithm_name} use={key.public_key_use}"
            )
        for signer in signers:
            token = signer.sign(claims())
            result = attempt(partial(verified_by_kid, key_set, token))
            log.line(
                f"  머리의 kid({kid_of(token)})로 고른 PyJWK로 {signer.algorithm} 확인: {result}"
            )

        log.line("-- 3-2. PyJWKSet.from_dict(json.loads(파일의 글)) --")
        loaded: JsonValue = json.loads(text)
        if isinstance(loaded, dict):
            from_dict = jwt.PyJWKSet.from_dict(loaded)
            token = ec_signer.sign(claims())
            result = attempt(partial(verified_by_kid, from_dict, token))
            log.line(f"  머리의 kid({kid_of(token)})로 고른 PyJWK로 ES256 확인: {result}")

        log.line("-- 3-3. 묶음에서 키를 고르지 못하는 토큰 --")
        unknown = new_rsa("rsa-9").sign(claims())
        result = attempt(partial(verified_by_kid, key_set, unknown))
        log.line(f"  묶음에 없는 kid(rsa-9): {result}")
        bare = rsa_signer.sign_without_kid(claims())
        result = attempt(partial(verified_by_kid, key_set, bare))
        log.line(f"  머리에 kid가 없는 토큰: {result}")
        swapped = rsa_signer.sign(claims(), kid=ec_signer.kid)
        result = attempt(partial(verified_by_kid, key_set, swapped))
        log.line(f"  RS256 토큰의 kid가 EC 키(ec-1)를 가리킴: {result}")

        log.line("-- 3-4. 읽을 수 없는 묶음 파일의 글 --")
        mixed = json.dumps({"keys": [rsa_signer.public_jwk(), {"kty": "XYZ", "kid": "odd"}]})
        texts = [
            ("빈 묶음 {'keys': []}", '{"keys": []}'),
            ("keys 칸이 없는 객체 {}", "{}"),
            ("모르는 kty만 든 묶음", '{"keys": [{"kty": "XYZ", "kid": "odd"}]}'),
            ("쓸 수 있는 키 하나와 모르는 kty 하나", mixed),
            ("객체가 아닌 JSON []", "[]"),
            ("JSON이 아닌 글", "not json"),
        ]
        for label, bad in texts:
            log.line(f"  {label}: {attempt(partial(described_set, bad))}")

        log.line("-- 3-5. PEM 공개 키 파일 하나 --")
        for signer in signers:
            pem_file = Path(folder) / f"{signer.kid}.pem"
            pem_file.write_bytes(signer.public_pem())
            pem = pem_file.read_bytes()
            token = signer.sign(claims())
            first_line = pem.splitlines()[0].decode("ascii")
            log.line(f"  {signer.kid}.pem의 첫 줄: {first_line}")
            log.line(f"  PEM 바이트를 그대로 key로 {signer.algorithm} 확인: {check(token, pem)}")
            result = attempt(partial(verified_with_loaded_pem, token, pem))
            log.line(f"  load_pem_public_key로 읽은 키 객체로 {signer.algorithm} 확인: {result}")
    log.line(f"  임시 폴더가 남았는가: {Path(folder).exists()}")


class Origin:
    """127.0.0.1의 빈 포트에서 공개 키 묶음을 내는 서버. 받은 요청을 센다."""

    def __init__(self, signers: Sequence[Signer], *, delay: float = 0.0) -> None:
        self._lock = threading.Lock()
        self._body = jwks_bytes(signers)
        self._kids = [signer.kid for signer in signers]
        self._delay = delay
        self._seen: list[str] = []
        self._stopped = False
        origin = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                origin.answer(self)

            def log_message(self, format: str, *args: object) -> None:
                return

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(
            target=self._server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )
        self._thread.start()

    def answer(self, request: BaseHTTPRequestHandler) -> None:
        agent = str(request.headers.get("User-Agent", ""))
        with self._lock:
            self._seen.append(f"{request.command} {request.path} (User-Agent {agent})")
            body = self._body
        if self._delay:
            time.sleep(self._delay)
        request.send_response(200)
        request.send_header("Content-Type", "application/json")
        request.send_header("Content-Length", str(len(body)))
        request.end_headers()
        request.wfile.write(body)

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self._server.server_port}"

    @property
    def url(self) -> str:
        return f"{self.base}/jwks.json"

    @property
    def count(self) -> int:
        with self._lock:
            return len(self._seen)

    @property
    def seen(self) -> list[str]:
        with self._lock:
            return list(self._seen)

    @property
    def kids(self) -> list[str]:
        with self._lock:
            return list(self._kids)

    def serve(self, signers: Sequence[Signer]) -> None:
        with self._lock:
            self._body = jwks_bytes(signers)
            self._kids = [signer.kid for signer in signers]

    def stop(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)


@contextmanager
def serving(signers: Sequence[Signer], *, delay: float = 0.0) -> Generator[Origin]:
    origin = Origin(signers, delay=delay)
    try:
        yield origin
    finally:
        origin.stop()


@contextmanager
def proxy_environment(values: Mapping[str, str]) -> Generator[None]:
    """프록시 환경 변수 여덟을 치우고 `values`만 둔다. 끝나면 처음 값으로 되돌린다."""
    saved = {name: os.environ.get(name) for name in PROXY_NAMES}
    for name in PROXY_NAMES:
        os.environ.pop(name, None)
    os.environ.update(values)
    try:
        yield
    finally:
        for name in PROXY_NAMES:
            os.environ.pop(name, None)
        for name, value in saved.items():
            if value is not None:
                os.environ[name] = value


def lookup(client: jwt.PyJWKClient, token: str) -> str:
    """토큰 머리의 kid로 서명 키를 얻어(`get_signing_key_from_jwt`) 그 PyJWK로 확인한다."""
    return verified(token, client.get_signing_key_from_jwt(token))


def step(log: Log, origin: Origin, client: jwt.PyJWKClient, label: str, token: str) -> None:
    before = origin.count
    started = time.perf_counter()
    result = attempt(partial(lookup, client, token))
    elapsed_ms = (time.perf_counter() - started) * 1000
    log.line(
        f"  {label}: {result} | 서버가 받은 요청 {before} -> {origin.count} | {elapsed_ms:.0f}ms"
    )


def report_client_shape(log: Log) -> None:
    log.line("-- 4-0. PyJWKClient의 생성자 인자와 호출의 모양 --")
    signature = inspect.signature(jwt.PyJWKClient.__init__)
    for name, parameter in signature.parameters.items():
        if name == "self":
            continue
        has_default = parameter.default is not inspect.Parameter.empty
        default = repr(parameter.default) if has_default else "(없음, 필수)"
        log.line(f"  {name}: 기본값 {default}, 주해 {parameter.annotation}")
    functions = (
        jwt.PyJWKClient.fetch_data,
        jwt.PyJWKClient.get_jwk_set,
        jwt.PyJWKClient.get_signing_key,
        jwt.PyJWKClient.get_signing_key_from_jwt,
    )
    for function in functions:
        is_coroutine = inspect.iscoroutinefunction(function)
        log.line(f"  {function.__name__}: 코루틴 함수인가 {is_coroutine}")


def measure_fetch_counts(log: Log) -> None:
    log.line("-- 4-1. 기본 설정의 요청 횟수 --")
    rsa_signer, ec_signer = new_rsa("rsa-1"), new_ec("ec-1")
    with serving([rsa_signer, ec_signer]) as origin:
        client = jwt.PyJWKClient(origin.url)
        log.line(
            f"  서버가 내는 kid {origin.kids}."
            f" 클라이언트를 만든 직후 서버가 받은 요청 {origin.count}"
        )
        step(log, origin, client, "처음 확인(kid rsa-1)", rsa_signer.sign(claims()))
        step(log, origin, client, "같은 kid의 새 토큰으로 다시 확인", rsa_signer.sign(claims()))
        step(log, origin, client, "같은 묶음의 다른 kid(ec-1)", ec_signer.sign(claims()))
        seen = [entry.replace(origin.base, "http://127.0.0.1:<포트>") for entry in origin.seen]
        log.line(f"  서버가 본 요청: {seen}")


def measure_cache_settings(log: Log) -> None:
    log.line("-- 4-2. 캐시 설정마다의 누적 요청(확인 차례: rsa-1, rsa-1, ec-1, rsa-1) --")
    rsa_signer, ec_signer = new_rsa("rsa-1"), new_ec("ec-1")
    order = (rsa_signer, rsa_signer, ec_signer, rsa_signer)
    for cache_jwk_set, cache_keys in ((True, False), (False, False), (False, True), (True, True)):
        with serving([rsa_signer, ec_signer]) as origin:
            client = jwt.PyJWKClient(origin.url, cache_keys=cache_keys, cache_jwk_set=cache_jwk_set)
            counts: list[int] = []
            passed = 0
            for signer in order:
                result = attempt(partial(lookup, client, signer.sign(claims())))
                passed += result.startswith("통과")
                counts.append(origin.count)
        log.line(
            f"  cache_jwk_set={cache_jwk_set}, cache_keys={cache_keys}:"
            f" 누적 요청 {counts}, 통과 {passed}/{len(order)}"
        )


def measure_lifespan(log: Log) -> None:
    log.line("-- 4-3. 묶음 캐시의 수명(lifespan=1초로 줄여서) --")
    signer = new_rsa("rsa-1")
    with serving([signer]) as origin:
        client = jwt.PyJWKClient(origin.url, lifespan=1)
        step(log, origin, client, "처음 확인", signer.sign(claims()))
        step(log, origin, client, "바로 다시", signer.sign(claims()))
        time.sleep(1.2)
        step(log, origin, client, "1.2초 뒤(수명 1초가 지남)", signer.sign(claims()))
        origin.stop()
        log.line("  [상태를 바꿈] 서버를 내렸다(연결 거부)")
        step(log, origin, client, "서버를 내린 직후(받아 온 지 1초 안)", signer.sign(claims()))
        time.sleep(1.2)
        step(log, origin, client, "서버를 내린 채 1.2초 뒤(수명이 지남)", signer.sign(claims()))


def measure_rotation_default(log: Log) -> None:
    log.line("-- 4-4. 키 교체, 기본 설정(cooldown_duration 30초, lifespan 300초) --")
    old, new, absent = new_rsa("rsa-1"), new_rsa("rsa-2"), new_rsa("rsa-9")
    with serving([old]) as origin:
        client = jwt.PyJWKClient(origin.url)
        step(log, origin, client, "교체 전, 옛 kid(rsa-1)", old.sign(claims()))
        fetched = time.monotonic()
        origin.serve([new])
        log.line(f"  [상태를 바꿈] 서버가 내는 묶음을 {origin.kids}로 바꿨다(옛 kid rsa-1을 뺐다)")
        step(log, origin, client, "교체 직후, 새 kid(rsa-2)", new.sign(claims()))
        step(log, origin, client, "교체 직후, 옛 kid(rsa-1)", old.sign(claims()))
        for number in (1, 2, 3):
            label = f"교체 직후, 서버에 없는 kid(rsa-9) {number}번째"
            step(log, origin, client, label, absent.sign(claims()))
        time.sleep(max(0.0, COOLDOWN_WAIT_SECONDS - (time.monotonic() - fetched)))
        waited = time.monotonic() - fetched
        log.line(f"  [기다림] 처음 받아 온 때부터 {waited:.1f}초가 지났다")
        step(log, origin, client, "기다린 뒤, 새 kid(rsa-2)", new.sign(claims()))
        step(log, origin, client, "그 뒤, 옛 kid(rsa-1)", old.sign(claims()))


def measure_rotation_no_cooldown(log: Log) -> None:
    log.line("-- 4-5. 키 교체, cooldown_duration=0 --")
    old, new, absent = new_rsa("rsa-1"), new_rsa("rsa-2"), new_rsa("rsa-9")
    with serving([old]) as origin:
        client = jwt.PyJWKClient(origin.url, cooldown_duration=0)
        step(log, origin, client, "교체 전, 옛 kid(rsa-1)", old.sign(claims()))
        origin.serve([old, new])
        log.line(
            f"  [상태를 바꿈] 서버가 내는 묶음을 {origin.kids}로 바꿨다(옛 키와 새 키를 함께 낸다)"
        )
        step(log, origin, client, "새 kid(rsa-2)", new.sign(claims()))
        step(log, origin, client, "옛 kid(rsa-1)", old.sign(claims()))
        origin.serve([new])
        log.line(f"  [상태를 바꿈] 서버가 내는 묶음을 {origin.kids}로 바꿨다(옛 kid rsa-1을 뺐다)")
        step(log, origin, client, "새 kid(rsa-2)", new.sign(claims()))
        step(log, origin, client, "뺀 옛 kid(rsa-1)", old.sign(claims()))
        for number in (1, 2, 3):
            label = f"서버에 없는 kid(rsa-9) {number}번째"
            step(log, origin, client, label, absent.sign(claims()))
        step(log, origin, client, "그 뒤, 뺀 옛 kid(rsa-1)", old.sign(claims()))


def measure_server_down(log: Log) -> None:
    log.line("-- 4-6. 서버를 내린 뒤, 그리고 답하지 않는 서버 --")
    known, absent = new_rsa("rsa-1"), new_rsa("rsa-9")
    for label, cooldown in (
        ("기본 설정(cooldown_duration 30초)", 30.0),
        ("cooldown_duration=0", 0.0),
    ):
        with serving([known]) as origin:
            client = jwt.PyJWKClient(origin.url, cooldown_duration=cooldown)
            log.line(f"  [{label}]")
            step(log, origin, client, "서버가 떠 있을 때 처음 확인", known.sign(claims()))
            origin.stop()
            log.line("  [상태를 바꿈] 서버를 내렸다(연결 거부)")
            step(log, origin, client, "캐시에 있는 kid(rsa-1)", known.sign(claims()))
            step(log, origin, client, "캐시에 없는 kid(rsa-9)", absent.sign(claims()))
            step(log, origin, client, "그 뒤, 캐시에 있는 kid(rsa-1)", known.sign(claims()))
    with serving([known]) as origin:
        origin.stop()
        client = jwt.PyJWKClient(origin.url)
        log.line("  [한 번도 받아 오지 못한 클라이언트, 서버는 처음부터 내려 있다]")
        step(log, origin, client, "처음 확인", known.sign(claims()))
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port: int = listener.getsockname()[1]
        client = jwt.PyJWKClient(f"http://127.0.0.1:{port}/jwks.json", timeout=1)
        started = time.perf_counter()
        result = attempt(partial(lookup, client, known.sign(claims())))
        elapsed = time.perf_counter() - started
        log.line("  [연결은 받되 답하지 않는 소켓, timeout=1]")
        log.line(f"  처음 확인: {result} | {elapsed:.2f}초")


def measure_proxy_environment(log: Log) -> None:
    log.line("-- 4-7. 프록시 환경 변수(둘째 로컬 서버를 프록시 자리에 둔다) --")
    signer = new_rsa("rsa-1")
    with serving([signer]) as origin, serving([signer]) as second:
        settings: list[tuple[str, dict[str, str]]] = [
            ("http_proxy=둘째 서버, no_proxy 없음", {"http_proxy": second.base}),
            (
                "http_proxy=둘째 서버, no_proxy=127.0.0.1",
                {"http_proxy": second.base, "no_proxy": "127.0.0.1"},
            ),
            ("HTTP_PROXY(대문자)=둘째 서버, no_proxy 없음", {"HTTP_PROXY": second.base}),
        ]
        for label, values in settings:
            before = (origin.count, second.count)
            with proxy_environment(values):
                client = jwt.PyJWKClient(origin.url)
                result = attempt(partial(lookup, client, signer.sign(claims())))
            log.line(
                f"  {label}: {result} | 묶음 서버가 받은 요청 {before[0]} -> {origin.count},"
                f" 둘째 서버가 받은 요청 {before[1]} -> {second.count}"
            )
        seen = [
            entry.replace(origin.base, "http://127.0.0.1:<묶음 서버 포트>") for entry in second.seen
        ]
        log.line(f"  둘째 서버가 본 요청: {seen}")


async def longest_gap(work: Callable[[], Awaitable[None]]) -> float:
    """`work`가 도는 동안 0.01초마다 도는 틱 사이의 가장 긴 간격(초)."""
    gaps: list[float] = []
    done = asyncio.Event()

    async def tick() -> None:
        last = time.perf_counter()
        while not done.is_set():
            await asyncio.sleep(0.01)
            now = time.perf_counter()
            gaps.append(now - last)
            last = now

    ticker = asyncio.create_task(tick())
    await asyncio.sleep(0.05)
    await work()
    await asyncio.sleep(0.05)
    done.set()
    await ticker
    return max(gaps)


async def call_directly(client: jwt.PyJWKClient, kid: str) -> None:
    client.get_signing_key(kid)


async def call_in_thread(client: jwt.PyJWKClient, kid: str) -> None:
    await asyncio.to_thread(client.get_signing_key, kid)


async def call_together(client: jwt.PyJWKClient, kid: str, count: int) -> None:
    await asyncio.gather(*(call_in_thread(client, kid) for _ in range(count)))


def measure_event_loop(log: Log) -> None:
    log.line(f"-- 4-8. asyncio 루프 안에서 부를 때(서버가 답을 {SLOW_SECONDS}초 늦춘다) --")
    signer = new_rsa("rsa-1")
    with serving([signer], delay=SLOW_SECONDS) as origin:
        direct = jwt.PyJWKClient(origin.url)
        gap = asyncio.run(longest_gap(partial(call_directly, direct, signer.kid)))
        log.line(
            f"  루프에서 get_signing_key를 바로 부름: 0.01초 틱의 가장 긴 간격 {gap:.3f}초,"
            f" 서버가 받은 요청 {origin.count}"
        )
        threaded = jwt.PyJWKClient(origin.url)
        gap = asyncio.run(longest_gap(partial(call_in_thread, threaded, signer.kid)))
        log.line(
            f"  asyncio.to_thread로 부름: 0.01초 틱의 가장 긴 간격 {gap:.3f}초,"
            f" 서버가 받은 요청 {origin.count}"
        )
        shared = jwt.PyJWKClient(origin.url)
        before = origin.count
        started = time.perf_counter()
        asyncio.run(call_together(shared, signer.kid, 5))
        elapsed = time.perf_counter() - started
        log.line(
            "  캐시가 빈 클라이언트 하나를 asyncio.to_thread 다섯이 한꺼번에 부름:"
            f" 서버가 받은 요청 {before} -> {origin.count}, 전체 {elapsed:.3f}초"
        )


def measure_address(log: Log) -> None:
    log.line()
    log.line("== 4. 공개 키 묶음을 주소에서 받기(jwt.PyJWKClient) ==")
    report_client_shape(log)
    measure_fetch_counts(log)
    measure_cache_settings(log)
    measure_lifespan(log)
    measure_rotation_default(log)
    measure_rotation_no_cooldown(log)
    measure_server_down(log)
    measure_proxy_environment(log)
    measure_event_loop(log)


def diagnostic_line(item: Mapping[str, JsonValue]) -> str:
    file = item.get("file")
    message = item.get("message")
    line = 0
    span = item.get("range")
    if isinstance(span, dict):
        start = span.get("start")
        if isinstance(start, dict):
            number = start.get("line")
            line = number + 1 if isinstance(number, int) else 0
    name = Path(file).name if isinstance(file, str) else "?"
    text = " ".join(message.split()) if isinstance(message, str) else "?"
    return f"{name}:{line} [{item.get('severity')}] {text}"


def report_pyright(log: Log, output: str) -> None:
    try:
        report: JsonValue = json.loads(output)
    except ValueError:
        log.line(f"  pyright의 출력이 JSON이 아니다: {output[:300]!r}")
        return
    if not isinstance(report, dict):
        log.line("  pyright의 출력이 객체가 아니다")
        return
    log.line(f"  pyright 버전: {report.get('version')}")
    summary = report.get("summary")
    if isinstance(summary, dict):
        log.line(
            f"  검사한 파일 {summary.get('filesAnalyzed')}개, 오류 {summary.get('errorCount')},"
            f" 경고 {summary.get('warningCount')}, 알림 {summary.get('informationCount')}"
        )
    diagnostics = report.get("generalDiagnostics")
    if isinstance(diagnostics, list):
        for item in diagnostics:
            if isinstance(item, dict):
                log.line(f"  {diagnostic_line(item)}")


def measure_types(log: Log) -> None:
    log.line()
    log.line("== 5. 타입 검사 ==")
    sources = sorted(HERE.glob("*.py"))
    log.line(f"  이 폴더의 파이썬 파일: {[path.name for path in sources]}")
    config = json.dumps(json.loads((HERE / "pyrightconfig.json").read_text(encoding="utf-8")))
    log.line(f"  pyrightconfig.json: {config}")
    completed = subprocess.run(
        [sys.executable, "-m", "pyright", "-p", str(HERE / "pyrightconfig.json"), "--outputjson"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        cwd=ROOT,
        timeout=600,
    )
    log.line(
        "  명령: python -m pyright -p <이 폴더>/pyrightconfig.json --outputjson,"
        f" 종료 코드 {completed.returncode}"
    )
    report_pyright(log, completed.stdout)

    sys.path.insert(0, str(ROOT))
    from tools.check_type_escapes import escapes_in

    for path in sources:
        found = escapes_in(path.read_text(encoding="utf-8"))
        log.line(f"  원칙 II 판정자 escapes_in({path.name}): {len(found)}건 {found}")
    library = Path(jwt.__file__).with_name("api_jwt.py")
    found = escapes_in(library.read_text(encoding="utf-8"))
    log.line(f"  대조. 같은 판정자를 설치된 jwt/api_jwt.py에 걸면: {len(found)}건")


def measure_without_cryptography(log: Log) -> None:
    log.line()
    log.line("== 6. cryptography가 없을 때 ==")
    log.line(
        f"  이 프로세스(cryptography 있음): has_crypto={jwt_algorithms.has_crypto},"
        f" 등록된 알고리즘 {sorted(jwt_algorithms.get_default_algorithms())}"
    )
    extras = importlib.metadata.metadata("PyJWT").get_all("Provides-Extra")
    log.line(f"  설치된 PyJWT 메타데이터의 Provides-Extra: {extras}")
    log.line(f"  설치된 PyJWT 메타데이터의 Requires-Dist: {importlib.metadata.requires('PyJWT')}")
    from_mcp = [
        requirement
        for requirement in importlib.metadata.requires("mcp") or []
        if requirement.lower().startswith("pyjwt")
    ]
    log.line(
        f"  설치된 mcp {importlib.metadata.version('mcp')} 메타데이터의"
        f" Requires-Dist 가운데 pyjwt: {from_mcp}"
    )
    signer = new_rsa("rsa-1")
    request = {
        "token": signer.sign(claims()),
        "pem": signer.public_pem().decode("ascii"),
        "jwks": jwks_bytes([signer]).decode("utf-8"),
    }
    completed = subprocess.run(
        [sys.executable, "-X", "utf8", str(HERE / "no_crypto_child.py")],
        input=json.dumps(request),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )
    log.line(
        "  [자식 프로세스. cryptography를 지우지 않고 import만 막아 흉내 낸 조건]"
        f" 종료 코드 {completed.returncode}"
    )
    for line in completed.stdout.splitlines():
        log.line(f"    {line}")
    if completed.stderr.strip():
        log.line(f"    stderr: {completed.stderr.strip()[-500:]}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="로그인 서버가 서명한 증명(JWT)의 확인을 재는 프로브"
    )
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    arguments = parser.parse_args()
    out: Path = arguments.out
    present = [name for name in PROXY_NAMES if name in os.environ]
    with out.open("w", encoding="utf-8", newline="\n") as handle:
        log = Log(handle)
        with proxy_environment({"no_proxy": "127.0.0.1,localhost"}):
            report_environment(log, present)
            measure_signature(log)
            measure_confusion(log)
            measure_files(log)
            measure_address(log)
        measure_types(log)
        measure_without_cryptography(log)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
