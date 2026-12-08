"""사람이 둔 파일이 너무 깊게 겹친 JSON일 때(backup-upgrade 티켓 05 셀프 리뷰).

넣기 명령이 백업 폴더에 임의의 파일을 들일 수 있다. 머리 정보와 실패 기록이 파이썬의 재귀 한도를
넘겨 `RecursionError`로 죽으면 닫는 쪽이 같은 자리에서 되풀이해 죽는다. 읽을 수 없는 파일의 하나로
다뤄야 한다.
"""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from tests.support.backup_world import write_backup

from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.domain.backups import BackupHeaderError, BackupStem
from rag_engine.domain.errors import ErrorCode

STEM = BackupStem(datetime(2026, 12, 6, 17, 0, 0, tzinfo=UTC), "now")


def test_너무_깊게_겹친_머리_정보는_읽을_수_없는_머리_정보로_다룬다(tmp_path: Path) -> None:
    write_backup(tmp_path / STEM.backup_name, b"[" * 4000)

    with pytest.raises(BackupHeaderError):
        LocalBackupFolder(tmp_path).read_header(STEM)


def test_너무_깊게_겹친_실패_기록은_내부_오류로_읽는다(tmp_path: Path) -> None:
    (tmp_path / STEM.failure_name).write_bytes(b"[" * 200_000)

    assert LocalBackupFolder(tmp_path).read_failure_code(STEM) == ErrorCode.INTERNAL_ERROR.value


def test_너무_큰_실패_기록은_내부_오류로_읽는다(tmp_path: Path) -> None:
    (tmp_path / STEM.failure_name).write_bytes(b'{"code": "interrupted"}' + b" " * 1_000_000)

    code = LocalBackupFolder(tmp_path).read_failure_code(STEM)

    assert code == ErrorCode.INTERNAL_ERROR.value, f"상한을 넘는 기록에서 읽은 코드: {code}"
