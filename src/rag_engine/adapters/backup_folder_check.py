"""백업 폴더(`RAG_BACKUP_DIR`)를 쓸 수 있는지 보는 기동 확인(backup-upgrade 명세 "설정").

서버와 작업자는 뜰 때 이 확인을 지난다. 폴더가 없거나 폴더가 아니거나 열어 볼 수 없거나 쓸 수 없으면
까닭을 알리고 뜨지 않는다. 백업이 조용히 만들어지지 않는 설치를 두지 않으려는 것이다.

쓸 수 있는지는 운영체제에 묻지 않고 폴더 안에 임시 파일을 만들어 본다. 권한 비트를 읽는 방법은
Windows와 컨테이너의 마운트에서 실제 쓰기 결과와 어긋난다. 오류 메시지는 칸 이름과 까닭만 싣고
경로는 싣지 않는다 (`load_settings`와 같은 규칙이다).

못 보는 것. 값이 빈 문자열이면 설정이 현재 폴더(`.`)로 읽어 이 확인을 지난다(`RAG_DATA_DIR`도 같다).
"""

import tempfile
from pathlib import Path

from rag_engine.domain.errors import ConfigurationError


def _create_probe_file(folder: Path) -> None:
    """폴더 안에 파일 하나를 만들었다가 바로 지운다(닫으면 사라지는 임시 파일이다)."""
    with tempfile.TemporaryFile(dir=folder):
        pass


def require_writable_backup_dir(folder: Path) -> None:
    """백업 폴더가 있고 폴더이며 쓸 수 있으면 아무것도 하지 않고 끝나고, 아니면
    `ConfigurationError`를 올린다."""
    try:
        exists = folder.exists()
        is_folder = folder.is_dir()
    except OSError:
        # 상위 폴더를 탐색할 권한이 없으면 "없다"가 아니라 운영체제 오류가 난다.
        raise ConfigurationError("RAG_BACKUP_DIR이 가리키는 폴더를 열어 볼 수 없다") from None
    if not exists:
        raise ConfigurationError("RAG_BACKUP_DIR이 가리키는 폴더가 없다")
    if not is_folder:
        raise ConfigurationError("RAG_BACKUP_DIR이 가리키는 것이 폴더가 아니다")
    try:
        _create_probe_file(folder)
    except OSError:
        raise ConfigurationError("RAG_BACKUP_DIR 폴더에 쓸 수 없다") from None
