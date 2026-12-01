"""돌아오지 않는 폴더를 흉내 내는 시험 도우미.

폴더를 여는 호출(`os.open`과 `os.lstat`)을 이름으로 붙잡아, 풀어 줄 때까지 돌아오지 않는 폴더를
만든다. 시험 서버는 같은 프로세스의 스레드에서 돌아 `monkeypatch`가 서버 쪽 호출에도 닿는다. 이름이
`STUCK`인 폴더는 붙잡고, `DENIED`는 권한 오류로 만든다.
"""

import os
import threading
from collections.abc import Callable

import pytest

STUCK = "끊김"
DENIED = "잠김"


class Gate:
    """이름이 `STUCK`인 폴더를 여는 호출을 풀어 줄 때까지 붙잡고, `DENIED`는 권한 오류로 만든다."""

    def __init__(self) -> None:
        self.armed = False
        self.denied = False
        self.entered = threading.Event()
        self._released = threading.Event()
        self.threads: list[threading.Thread] = []

    def arm(self) -> None:
        self.armed = True

    def deny(self) -> None:
        self.denied = True

    def release(self) -> None:
        self._released.set()

    def touch(self, path: str | os.PathLike[str]) -> None:
        name = os.fsdecode(path).replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
        if self.armed and name == STUCK:
            self.threads.append(threading.current_thread())
            self.entered.set()
            self._released.wait(60)
        if self.denied and name == DENIED:
            raise PermissionError(13, "권한 없음")


def install_gate(monkeypatch: pytest.MonkeyPatch) -> Gate:
    """`os.open`과 `os.lstat`에 붙잡는 장치를 건다. 시험이 끝나면 `monkeypatch`가 되돌리므로 부른
    쪽이 `release()`로 붙잡힌 호출도 풀어 준다."""
    holder = Gate()

    def guarded(original: Callable[..., object]) -> Callable[..., object]:
        def wrapper(path: str | os.PathLike[str], *args: object, **kwargs: object) -> object:
            holder.touch(path)
            return original(path, *args, **kwargs)

        return wrapper

    for name in ("open", "lstat"):
        monkeypatch.setattr(os, name, guarded(getattr(os, name)))
    return holder
