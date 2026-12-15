"""`rag-engine diag list`와 `rag-engine diag delete <이름>`의 조립(diag-bundle 명세 "관리 명령",
"묶음 폴더가 없거나 쓸 수 없을 때").

두 명령은 묶음 폴더의 파일만 다루므로 데이터베이스에 붙지 않고 백업 폴더도 보지 않는다. 그래서
데이터베이스가 꺼져 있거나 백업 폴더가 고장 난 설치에서도 돈다. 묶음 폴더는 설정 `RAG_DIAG_DIR`에서
읽고, 쓸 수 없다고 보면(설정이 없다, 경로가 없다, 폴더가 아니다, 쓸 수 없다) 까닭과 고치는 법을 한
줄 알리고 1로 끝난다. 폴더의 경로와 예외의 글은 찍지 않는다(원칙 V). 진행과 까닭은 표준 오류로 가고,
표준 출력은 `list`가 찍는 줄만의 것이다. 종료 코드는 0(성공), 1(실패나 거절)이고, 인자가 틀린 2는
인자 해석이 낸다.

`list`는 줄마다 이름과 바이트 수를 탭으로 갈라 최근 것부터 찍는다. 머리 줄은 없고, 묶음이 없으면
아무것도 찍지 않고 0으로 끝난다. 꼴에 맞지 않는 파일과 `.partial`은 찍지 않는다. `delete`는 그
묶음을 지우고 아무것도 찍지 않으며 확인을 묻지 않는다(지운 이름은 로그에 남는다). 꼴이 틀린 이름은
폴더에 닿기 전에 거절한다.
"""

import sys
from typing import Final

from rag_engine.adapters.diag_bundle_folder import LocalDiagBundleFolder
from rag_engine.adapters.log_format import configure_logging
from rag_engine.adapters.settings import Settings
from rag_engine.domain.diag_bundles import (
    DiagBundleNotFoundError,
    DiagFolderError,
    DiagFolderUnavailableError,
    parse_diag_bundle_name,
)

EXIT_OK: Final = 0
EXIT_FAILED: Final = 1

FOLDER_UNAVAILABLE: Final = (
    "진단 묶음을 둘 폴더가 없습니다. compose.yaml을 새 배포 파일 묶음의 것으로 바꾸세요."
    " 이미 바꿨다면 서버가 진단 묶음 볼륨에 쓸 수 있는지 보세요."
)
_NOT_A_NAME: Final = (
    "진단 묶음 이름의 꼴이 아닙니다. `rag-engine diag list`가 찍는 이름을 그대로 적으세요"
    " (예: rag-engine-diag-20261213T012005Z-command.json)"
)
_NOT_FOUND: Final = "그 이름의 진단 묶음이 없습니다. `rag-engine diag list`로 이름을 확인하세요"
_FOLDER_FAILED: Final = "진단 묶음 폴더를 읽거나 지우지 못했습니다. 폴더의 권한을 확인하세요"


def note(text: str) -> None:
    """진행과 까닭을 표준 오류에 한 줄 알린다. 표준 출력은 스크립트가 받는 값의 몫이다."""
    print(text, file=sys.stderr, flush=True)


def writable_folder(settings: Settings) -> LocalDiagBundleFolder | None:
    """묶음 폴더를 쓸 수 있으면 어댑터를 내고, 아니면 까닭을 알리고 `None`을 낸다. 진단 명령 셋이
    함께 쓴다."""
    folder = LocalDiagBundleFolder(settings.diag_dir)
    try:
        folder.check_writable()
    except DiagFolderUnavailableError:
        note(FOLDER_UNAVAILABLE)
        return None
    return folder


def list_diag_command(settings: Settings) -> int:
    """`diag list`를 돌려 종료 코드를 낸다."""
    configure_logging(settings.log_format, stream="stderr")
    folder = writable_folder(settings)
    if folder is None:
        return EXIT_FAILED
    try:
        entries = folder.scan()
    except DiagFolderError:
        note(_FOLDER_FAILED)
        return EXIT_FAILED
    for entry in entries:
        print(f"{entry.name.text}\t{entry.size}", flush=True)
    return EXIT_OK


def delete_diag_command(settings: Settings, name: str) -> int:
    """`diag delete`를 돌려 종료 코드를 낸다. 이름 꼴은 폴더에 닿기 전에 본다."""
    parsed = parse_diag_bundle_name(name)
    if parsed is None:
        note(_NOT_A_NAME)
        return EXIT_FAILED
    configure_logging(settings.log_format, stream="stderr")
    folder = writable_folder(settings)
    if folder is None:
        return EXIT_FAILED
    try:
        folder.delete(parsed)
    except DiagBundleNotFoundError:
        note(_NOT_FOUND)
        return EXIT_FAILED
    except DiagFolderError:
        note(_FOLDER_FAILED)
        return EXIT_FAILED
    return EXIT_OK
