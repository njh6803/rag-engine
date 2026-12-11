"""백업 폴더가 든 디스크의 남은 자리를 운영체제에 묻는 함수(`FreeSpaceReader`).

백업 폴더를 다루는 어댑터가 이 함수를 생성자의 인자로 받는다. 시험은 정한 값을 내는 함수를 넣어
디스크를 채우지 않고 자리가 모자란 백업을 만든다(backup-upgrade 명세 "층과 의존성"). 남은 자리보다
큰 파일을 실제로 만들어 시험하는 길은 쓰지 않는다. Windows에서는 큰 빈 파일이 실제로 디스크를
채우기 때문이다.
"""

import shutil
from pathlib import Path


def free_bytes(folder: Path) -> int:
    """`folder`가 든 디스크에서 일반 사용자가 쓸 수 있는 남은 바이트 수. 폴더가 없으면
    `FileNotFoundError`다."""
    return shutil.disk_usage(folder).free
