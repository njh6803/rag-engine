"""jwt-assertion 프로브의 타입 조각. 돌리지 않고 pyright로만 읽힌다(`run.py`의 5가 pyright를
돌린다).

PyJWT가 선언한 타입을 pyright가 무엇으로 읽는지를 `reveal_type`으로 찍게 한다. pyright는 그 줄마다
"Type of ... is ..." 알림을 내고, `run.py`가 그 알림을 출력 파일에 옮긴다. 끝의 두 함수는
`jwt.decode`가 돌려준 값에서 `sub`와 `groups`를 꺼내는 모양 둘을 타입 검사에 건다.
"""

from collections.abc import Mapping
from typing import reveal_type

import jwt

from rag_engine.domain.entities import JsonValue


def declared(token: str, key: jwt.PyJWK, key_set: jwt.PyJWKSet, client: jwt.PyJWKClient) -> None:
    reveal_type(jwt.decode(token, key, algorithms=["RS256"]))
    reveal_type(jwt.decode_complete(token, key, algorithms=["RS256"]))
    reveal_type(jwt.get_unverified_header(token))
    reveal_type(key.key)
    reveal_type(key.key_id)
    reveal_type(key.algorithm_name)
    reveal_type(key_set.keys)
    reveal_type(key_set["kid"])
    reveal_type(client.get_signing_key_from_jwt(token))
    reveal_type(client.get_signing_key("kid"))
    reveal_type(client.get_jwk_set())
    reveal_type(client.fetch_data())


def narrowed_from_json_value(token: str, key: jwt.PyJWK) -> tuple[str, list[str]] | None:
    """돌려준 값을 `dict[str, JsonValue]`로 받는 모양. `groups`의 원소가 `JsonValue`로 좁혀진다."""
    payload: dict[str, JsonValue] = jwt.decode(token, key, algorithms=["RS256"])
    subject = payload.get("sub")
    groups = payload.get("groups")
    reveal_type(groups)
    if not isinstance(subject, str) or not isinstance(groups, list):
        return None
    reveal_type(groups)
    names = [name for name in groups if isinstance(name, str)]
    reveal_type(names)
    return (subject, names) if len(names) == len(groups) else None


def subject_from_object(payload: Mapping[str, object]) -> str | None:
    """운영자 로그인의 코덱처럼 `dict[str, object]`로 받는 모양. 문자열 칸 하나는 이대로
    좁혀진다."""
    subject = payload.get("sub")
    reveal_type(subject)
    return subject if isinstance(subject, str) else None


def decoded_as_object(token: str, key: jwt.PyJWK) -> str | None:
    payload: dict[str, object] = jwt.decode(token, key, algorithms=["RS256"])
    return subject_from_object(payload)
