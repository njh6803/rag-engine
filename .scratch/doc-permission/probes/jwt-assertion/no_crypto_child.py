"""jwt-assertion 프로브의 자식. `cryptography`를 import하지 못하는 설치를 흉내 내어 같은 확인을 해
본다.

`run.py`의 6이 띄운다. 홀로 돌리지 않는다. `cryptography`를 지우지 않고, import를 찾는 길의 맨 앞에
`cryptography`만 "없는 모듈"로 답하는 찾개를 끼운 뒤 `jwt`를 import한다. 실제로 지운 설치와 같은지는
재지 않았다. PyJWT가 `cryptography`의 유무를 가르는 자리는 import가 `ModuleNotFoundError`를 내는지
하나라(설치된 `jwt/algorithms.py`의 35~123행을 읽었다), 그 자리만 흉내 낸다.

입력은 표준 입력의 JSON 객체 하나다. `token`(RS256 토큰), `pem`(그 공개 키의 PEM), `jwks`(그 공개
키가 든 공개 키 묶음의 글). 개인 키는 받지 않는다. 결과는 표준 출력에 한 줄씩 찍는다.
"""

import importlib
import importlib.abc
import json
import sys
from collections.abc import Callable, Sequence
from functools import partial
from importlib.machinery import ModuleSpec
from types import ModuleType

BLOCKED = "cryptography"


class Blocker(importlib.abc.MetaPathFinder):
    """`cryptography`와 그 하위 모듈을 없는 모듈로 답한다."""

    def find_spec(
        self, fullname: str, path: Sequence[str] | None, target: ModuleType | None = None
    ) -> ModuleSpec | None:
        if fullname.split(".")[0] == BLOCKED:
            raise ModuleNotFoundError(f"No module named {fullname!r}", name=fullname)
        return None


def attempt(action: Callable[[], str]) -> str:
    try:
        return action()
    except Exception as error:
        # 어떤 예외가 나는지가 재려는 값이라 넓게 잡아 이름을 찍는다.
        kind = type(error)
        name = (
            kind.__name__ if kind.__module__ == "builtins" else f"{kind.__module__}.{kind.__name__}"
        )
        return f"거부 {name} 글: {' '.join(str(error).split())}"


def imported(name: str) -> str:
    importlib.import_module(name)
    return "import됨"


def main() -> int:
    sys.meta_path.insert(0, Blocker())
    import jwt
    from jwt import algorithms

    def decoded(token: str, key: str, allowed: Sequence[str]) -> str:
        payload: dict[str, object] = jwt.decode(
            token, key, algorithms=allowed, options={"verify_aud": False}
        )
        return f"통과 sub={payload.get('sub')}"

    def key_set_read(text: str) -> str:
        return f"읽음. 키 {len(jwt.PyJWKSet.from_json(text).keys)}개"

    request: dict[str, str] = json.loads(sys.stdin.read())
    token, pem, jwks = request["token"], request["pem"], request["jwks"]
    print(f"import cryptography: {attempt(partial(imported, BLOCKED))}")
    print(f"jwt.__version__={jwt.__version__}, jwt.algorithms.has_crypto={algorithms.has_crypto}")
    print(f"등록된 알고리즘: {sorted(algorithms.get_default_algorithms())}")
    print(f"jwt.algorithms에 RSAAlgorithm이 있는가: {hasattr(algorithms, 'RSAAlgorithm')}")
    result = attempt(partial(decoded, token, pem, ("RS256", "ES256")))
    print(f"RS256 토큰을 PEM 공개 키로 확인(algorithms=['RS256', 'ES256']): {result}")
    print(f"공개 키 묶음 읽기(PyJWKSet.from_json): {attempt(partial(key_set_read, jwks))}")
    secret = "s" * 32
    hs_token = jwt.encode({"sub": "user-1"}, secret, algorithm="HS256")
    result = attempt(partial(decoded, hs_token, secret, ("HS256",)))
    print(f"대조. HS256으로 서명하고 확인: {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
