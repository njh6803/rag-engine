"""doc-permission 설계의 프로브. 확인할 때 대상(`aud`)을 주는지에 따라 `aud`가 든 증명과 없는
증명이 통과하는지를 잰다.

    uv run python .scratch/doc-permission/probes/jwt-audience-unset/run.py [--out <출력 파일>]

ADR 0034의 처음 안은 증명의 대상을 설정에 적었을 때만 검사하는 것이었다(그 뒤 꼭 적게 바뀌었다.
이 폴더의 README). PR 직전 리뷰가, 확인할 때 대상을 주지
않으면 `aud`가 든 증명이 거부된다고 짚었다. 이 프로브는 증명에 `aud`가 있는 것과 없는 것을, 확인할
때 대상을 준 호출과 주지 않은 호출과 주지 않고 대상 검사를 끈 호출로 확인해 결과를 그대로 찍는다.
미리 적은 기대와 견주지 않는다.

필요한 것: 이 저장소의 `uv` 환경. 네트워크를 쓰지 않는다.

만드는 것: 없다. RSA 키와 토큰은 돌 때마다 새로 만들어 메모리에만 두고 찍지 않는다.
"""

import argparse
import importlib.metadata
import platform
import subprocess
import time
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Final

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey

HERE: Final = Path(__file__).resolve().parent
ROOT: Final = HERE.parents[3]
ISSUER: Final = "https://login.example.test"
AUDIENCE: Final = "rag-engine"
ALLOWED: Final = ("RS256",)


class Log:
    """줄마다 화면과 출력 파일에 함께 쓴다."""

    def __init__(self, handle: IO[str]) -> None:
        self._handle = handle

    def line(self, text: str = "") -> None:
        print(text, flush=True)
        self._handle.write(text + "\n")
        self._handle.flush()


def claims(*, audience: str | list[str] | None) -> dict[str, object]:
    now = int(time.time())
    payload: dict[str, object] = {"iss": ISSUER, "sub": "user-1", "iat": now, "exp": now + 300}
    if audience is not None:
        payload["aud"] = audience
    return payload


def attempt(action: Callable[[], object]) -> str:
    try:
        action()
    except Exception as error:
        # 어떤 예외로 거부되는지가 재려는 값이라 넓게 잡아 이름을 찍는다.
        kind = type(error)
        family = (
            "InvalidTokenError 계열"
            if isinstance(error, jwt.InvalidTokenError)
            else "InvalidTokenError 계열 아님"
        )
        return f"거부 {kind.__module__}.{kind.__name__} [{family}] 글: {error}"
    return "통과"


def with_audience(token: str, key: RSAPublicKey) -> object:
    return jwt.decode(token, key, algorithms=ALLOWED, issuer=ISSUER, audience=AUDIENCE)


def without_audience(token: str, key: RSAPublicKey) -> object:
    return jwt.decode(token, key, algorithms=ALLOWED, issuer=ISSUER)


def without_audience_check_off(token: str, key: RSAPublicKey) -> object:
    return jwt.decode(token, key, algorithms=ALLOWED, issuer=ISSUER, options={"verify_aud": False})


CALLS: Final[Mapping[str, Callable[[str, RSAPublicKey], object]]] = {
    f"대상을 준다(audience={AUDIENCE!r})": with_audience,
    "대상을 주지 않는다": without_audience,
    "대상을 주지 않고 대상 검사를 끈다(options={'verify_aud': False})": without_audience_check_off,
}

TOKENS: Final[Mapping[str, str | list[str] | None]] = {
    "aud가 설정과 같은 증명": AUDIENCE,
    "aud가 다른 값인 증명": "another-service",
    "aud가 목록이고 설정의 값이 든 증명": ["another-service", AUDIENCE],
    "aud가 없는 증명": None,
}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="확인할 때 대상을 주는지에 따라 aud가 든 증명과 없는 증명의 확인을 재는 프로브"
    )
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    arguments = parser.parse_args()
    out: Path = arguments.out
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    with out.open("w", encoding="utf-8", newline="\n") as handle:
        log = Log(handle)
        log.line("== 0. 환경 ==")
        log.line(f"  잰 때: {datetime.now(UTC).isoformat(timespec='seconds')}")
        log.line(f"  운영체제: {platform.platform()}")
        log.line(f"  파이썬: {platform.python_version()}")
        log.line(f"  PyJWT: {importlib.metadata.version('pyjwt')}")
        log.line(f"  cryptography: {importlib.metadata.version('cryptography')}")
        log.line(f"  저장소 커밋: {commit}")
        log.line()
        log.line("== 1. 증명의 aud와 확인할 때 준 대상 ==")
        log.line(
            f"  공통 인자: algorithms={list(ALLOWED)}, issuer={ISSUER!r}. 키는 RSA 공개 키 객체"
        )
        for token_label, audience in TOKENS.items():
            token = jwt.encode(claims(audience=audience), private_key, algorithm="RS256")
            log.line(f"-- {token_label} --")
            for call_label, call in CALLS.items():
                result = attempt(lambda call=call, token=token: call(token, public_key))
                log.line(f"  {call_label}: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
