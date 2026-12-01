"""Argon2id 해시(admin 명세 "운영자 계정과 비밀번호"). 해시의 글에 적힌 매개변수로 m=19456, t=2,
p=1인지 본다."""

import pytest
from argon2 import PasswordHasher as Argon2Hasher

from rag_engine.adapters.password_hasher import Argon2PasswordHasher

PASSWORD = "Abcdef1!"


def test_해시는_Argon2id이고_매개변수가_m_19456_t_2_p_1이다() -> None:
    password_hash = Argon2PasswordHasher().hash(PASSWORD)

    assert password_hash.startswith("$argon2id$v=19$m=19456,t=2,p=1$")


def test_같은_비밀번호도_해시를_만들_때마다_소금이_달라_해시가_다르다() -> None:
    hasher = Argon2PasswordHasher()

    assert hasher.hash(PASSWORD) != hasher.hash(PASSWORD)


def test_해시에_비밀번호가_들지_않는다() -> None:
    assert PASSWORD not in Argon2PasswordHasher().hash(PASSWORD)


def test_맞는_비밀번호는_참이고_틀린_비밀번호는_거짓이다() -> None:
    hasher = Argon2PasswordHasher()
    password_hash = hasher.hash(PASSWORD)

    assert hasher.verify(password_hash, PASSWORD) is True
    assert hasher.verify(password_hash, PASSWORD + "x") is False


@pytest.mark.parametrize("broken", ["", "not-a-hash", "$argon2id$v=19$m=19456,t=2,p=1$bad"])
def test_읽을_수_없는_해시와_견주면_오류가_아니라_거짓이다(broken: str) -> None:
    assert Argon2PasswordHasher().verify(broken, PASSWORD) is False


def test_짝_없는_서로게이트가_든_비밀번호와_견주면_오류가_아니라_거짓이다() -> None:
    # 로그인 본문의 비밀번호는 규칙 검사를 거치지 않아 JSON의 `\ud800`이 그대로 들어올 수 있다.
    hasher = Argon2PasswordHasher()
    password_hash = hasher.hash(PASSWORD)

    assert hasher.verify(password_hash, PASSWORD + "\ud800") is False


def test_지금_매개변수로_만든_해시는_다시_해시할_필요가_없다() -> None:
    hasher = Argon2PasswordHasher()

    assert hasher.needs_rehash(hasher.hash(PASSWORD)) is False


def test_매개변수가_다른_해시는_다시_해시할_필요가_있다() -> None:
    older = Argon2Hasher(time_cost=1, memory_cost=8, parallelism=1).hash(PASSWORD)

    assert Argon2PasswordHasher().needs_rehash(older) is True


def test_읽을_수_없는_해시는_다시_해시할_필요가_있다() -> None:
    assert Argon2PasswordHasher().needs_rehash("not-a-hash") is True
