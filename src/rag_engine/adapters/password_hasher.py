"""Argon2id 비밀번호 해시(`PasswordHasher` 포트의 구현. admin 명세 "운영자 계정과 비밀번호", ADR
0025).

매개변수는 m=19456(KiB), t=2, p=1이다. 해시의 글에 매개변수가 적혀 있어, 로그인에 성공했을 때
저장된 해시의 매개변수가 지금과 다르면(`needs_rehash`) 그 자리에서 다시 해시한다. 해시는 CPU를
오래 쓰므로 부르는 쪽이 트랜잭션 밖에서 부른다.
"""

from typing import Final

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

MEMORY_COST_KIB: Final = 19456
TIME_COST: Final = 2
PARALLELISM: Final = 1


class Argon2PasswordHasher:
    def __init__(self) -> None:
        self._hasher = PasswordHasher(
            time_cost=TIME_COST, memory_cost=MEMORY_COST_KIB, parallelism=PARALLELISM
        )

    def hash(self, password: str) -> str:
        return self._hasher.hash(password)

    def verify(self, password_hash: str, password: str) -> bool:
        """틀린 비밀번호도 읽을 수 없는 해시도 `False`다. 라이브러리의 예외 글은 옮기지 않는다.

        로그인 본문의 비밀번호는 규칙 검사를 거치지 않아 짝 없는 서로게이트가 든 글이 올 수 있다.
        그 글은 UTF-8로 바꾸지 못하므로(`UnicodeEncodeError`) 틀린 비밀번호로 다룬다."""
        try:
            return self._hasher.verify(password_hash, password)
        except (VerificationError, InvalidHashError, UnicodeEncodeError):
            return False

    def needs_rehash(self, password_hash: str) -> bool:
        try:
            return self._hasher.check_needs_rehash(password_hash)
        except InvalidHashError:
            return True
