"""백업 폴더가 든 디스크의 남은 자리를 읽는 함수(backup-upgrade 티켓 03)."""

import shutil
from pathlib import Path

import pytest

from rag_engine.adapters.disk_space import free_bytes
from rag_engine.domain.ports import FreeSpaceReader


def test_폴더가_든_디스크의_남은_바이트_수를_낸다(tmp_path: Path) -> None:
    reader: FreeSpaceReader = free_bytes

    free = reader(tmp_path)

    # 다른 프로세스가 디스크를 쓰므로 같은 값이 아니라 0보다 크고 디스크 전체 크기 이하인지를 본다.
    assert isinstance(free, int)
    assert 0 < free <= shutil.disk_usage(tmp_path).total


def test_없는_폴더는_FileNotFoundError다(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        free_bytes(tmp_path / "없는-폴더")
