"""백업 폴더 기동 확인(backup-upgrade 티켓 01, 명세 "설정"): 있고, 폴더이고, 쓸 수 있어야 한다."""

from pathlib import Path

import pytest

from rag_engine.adapters.backup_folder_check import require_writable_backup_dir
from rag_engine.domain.errors import ConfigurationError


def test_있고_쓸_수_있는_폴더는_지나고_흔적을_남기지_않는다(tmp_path: Path) -> None:
    require_writable_backup_dir(tmp_path)

    assert list(tmp_path.iterdir()) == []


def test_폴더가_없으면_칸_이름과_까닭을_알리고_경로는_싣지_않는다(tmp_path: Path) -> None:
    missing = tmp_path / "없는-백업-폴더"

    with pytest.raises(ConfigurationError) as caught:
        require_writable_backup_dir(missing)

    assert "RAG_BACKUP_DIR" in str(caught.value)
    assert "없는-백업-폴더" not in str(caught.value)
    assert not missing.exists()


def test_폴더가_아닌_파일을_가리키면_거부한다(tmp_path: Path) -> None:
    file = tmp_path / "backups"
    file.write_bytes(b"")

    with pytest.raises(ConfigurationError) as caught:
        require_writable_backup_dir(file)

    assert "RAG_BACKUP_DIR" in str(caught.value)
    assert "폴더가 아니다" in str(caught.value)


def test_상위_폴더를_탐색할_수_없으면_경로_없이_거부한다(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 상위 폴더의 탐색 권한이 없으면 `stat`이 "없다"가 아니라 PermissionError를 낸다. 그 오류가
    # 경로가 든 트레이스백으로 나가지 않고 같은 설정 오류가 되어야 한다.
    target = tmp_path / "탐색-불가"
    original = Path.exists

    def deny(self: Path, *, follow_symlinks: bool = True) -> bool:
        if self == target:
            raise PermissionError(f"{self} 탐색이 거절됐다")
        return original(self, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "exists", deny)

    with pytest.raises(ConfigurationError) as caught:
        require_writable_backup_dir(target)

    assert "RAG_BACKUP_DIR" in str(caught.value)
    assert "탐색-불가" not in str(caught.value)


def test_쓸_수_없는_폴더는_거부한다(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # 폴더에 쓰기를 막는 방법은 운영체제마다 다르고 Windows는 폴더의 읽기 전용 표지가 파일 만들기를
    # 막지 않는다. 쓰기가 거절된 것(PermissionError)을 파일을 만드는 자리에서 꾸며 낸다.
    def refuse(folder: Path) -> None:
        raise PermissionError(f"{folder} 쓰기가 거절됐다")

    monkeypatch.setattr("rag_engine.adapters.backup_folder_check._create_probe_file", refuse)

    with pytest.raises(ConfigurationError) as caught:
        require_writable_backup_dir(tmp_path)

    assert "RAG_BACKUP_DIR" in str(caught.value)
    assert "쓸 수 없다" in str(caught.value)
    assert str(tmp_path) not in str(caught.value)
