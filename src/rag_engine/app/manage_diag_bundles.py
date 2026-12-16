"""진단 묶음을 다루는 관리 API의 유스케이스(diag-bundle 명세 "묶음 폴더와 묶음의 생애", "묶음 폴더가
없거나 쓸 수 없을 때", "관리 API").

목록, 내려받기, 삭제와 서버 프로세스 안의 생성 잠금이다. 묶음을 만드는 일은 `create_diag_bundle`이
한다. 폴더의 포트는 파일 시스템을 읽고 쓰는 동안 스레드가 막히므로 모두 스레드에서 부른다. 폴더의
오류는 요청 오류로 바꾼다. 폴더를 쓸 수 없거나 훑고 읽고 지우지 못하면 503
`diagnostic_folder_unavailable`이고, 그 이름의 묶음이 없으면 404 `diagnostic_bundle_not_found`다.
목록은 하나 다르다. 가장 최근 묶음을 열다 폴더 오류가 나도 목록은 그대로 내고 그 묶음의 `checks`만
`None`으로 둔다(명세가 `null`로 답하는 경우로 든 넷에 이 경우는 없다. 폴더는 `check_writable`이
먼저 본 뒤라 이 한 묶음의 읽기 실패로 목록 전체를 막지 않으려는 것이다).
"""

import asyncio
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass

from rag_engine.domain.diag_bundle_reading import ReadCheck, read_checks
from rag_engine.domain.diag_bundles import (
    DiagBundleEntry,
    DiagBundleName,
    DiagBundleNotFoundError,
    DiagFolderError,
    DiagFolderUnavailableError,
)
from rag_engine.domain.errors import ErrorCode, RequestError
from rag_engine.domain.ports import DiagBundleFolder

_UNAVAILABLE = "진단 묶음 폴더를 쓸 수 없다"


@dataclass(frozen=True, slots=True)
class LatestBundle:
    """가장 최근 묶음과 그 점검 결과. 읽지 못한 묶음이면 `checks`가 `None`이다."""

    entry: DiagBundleEntry
    checks: tuple[ReadCheck, ...] | None


@dataclass(frozen=True, slots=True)
class DiagBundleListing:
    """묶음 목록(최근 것부터)과 가장 최근 묶음. 묶음이 없으면 `latest`가 `None`이다."""

    items: tuple[DiagBundleEntry, ...]
    latest: LatestBundle | None


async def ensure_folder_writable(folder: DiagBundleFolder) -> None:
    """진단 묶음의 요청을 받을 때마다 부른다. 폴더를 쓸 수 없으면 503이다. 읽을 수만 있고 쓸 수
    없는 폴더도 같다(명세 "묶음 폴더가 없거나 쓸 수 없을 때")."""
    try:
        await asyncio.to_thread(folder.check_writable)
    except DiagFolderUnavailableError:
        raise RequestError(ErrorCode.DIAGNOSTIC_FOLDER_UNAVAILABLE, _UNAVAILABLE) from None


async def list_diag_bundles(folder: DiagBundleFolder) -> DiagBundleListing:
    """묶음을 최근 것부터 낸다. 가장 최근 묶음 하나를 열어 점검 결과를 읽고, 열려는 사이에
    사라졌으면 그 묶음을 목록에서 빼고 그다음 묶음을 연다. 읽지 못하면 그 묶음의 `checks`만
    `None`이고 목록은 그대로다."""
    try:
        entries = await asyncio.to_thread(folder.scan)
    except DiagFolderError:
        raise _unavailable() from None
    remaining = list(entries)
    while remaining:
        newest = remaining[0]
        try:
            content = await asyncio.to_thread(folder.read, newest.name)
        except DiagBundleNotFoundError:
            remaining.pop(0)  # 목록을 훑은 뒤 열기 전에 사라졌다.
            continue
        except DiagFolderError:
            return DiagBundleListing(tuple(remaining), LatestBundle(newest, None))
        # 사람이 폴더에 넣은 아주 큰 파일을 파싱하는 동안 이벤트 루프가 막히지 않게 스레드에서
        # 읽는다.
        checks = await asyncio.to_thread(read_checks, content)
        return DiagBundleListing(tuple(remaining), LatestBundle(newest, checks))
    return DiagBundleListing((), None)


async def read_diag_bundle(folder: DiagBundleFolder, name: DiagBundleName) -> bytes:
    """묶음 파일을 끝까지 읽는다. 읽기 전에 지워졌으면 404다."""
    try:
        return await asyncio.to_thread(folder.read, name)
    except DiagBundleNotFoundError:
        raise _not_found() from None
    except DiagFolderError:
        raise _unavailable() from None


async def delete_diag_bundle(folder: DiagBundleFolder, name: DiagBundleName) -> None:
    """묶음 하나를 지운다. 없으면 404다."""
    try:
        await asyncio.to_thread(folder.delete, name)
    except DiagBundleNotFoundError:
        raise _not_found() from None
    except DiagFolderError:
        raise _unavailable() from None


def _unavailable() -> RequestError:
    return RequestError(ErrorCode.DIAGNOSTIC_FOLDER_UNAVAILABLE, _UNAVAILABLE)


def _not_found() -> RequestError:
    return RequestError(ErrorCode.DIAGNOSTIC_BUNDLE_NOT_FOUND, "그 이름의 진단 묶음이 없다")


class CreationGate:
    """서버 프로세스 안에서 묶음 생성을 한 번에 하나만 돌게 하는 잠금(명세 "묶음 폴더와 묶음의
    생애"). 서버는 프로세스 하나로 도므로 프로세스 안의 표지 하나로 된다. 앞선 생성이 끝나기 전에 온
    생성은 기다리지 않고 409 `diagnostic_bundle_in_progress`다. 처리가 끊겨 취소돼도 `finally`가
    잠금을 푼다. 표지를 보고 세우는 사이에 기다림이 없어(`await`가 없다) 이벤트 루프 하나에서는
    겹치지 않는다. 명령의 생성은 다른 컨테이너에서 돌아 이 잠금에 걸리지 않는다."""

    def __init__(self) -> None:
        self._held = False

    @contextmanager
    def hold(self) -> Generator[None]:
        if self._held:
            raise RequestError(
                ErrorCode.DIAGNOSTIC_BUNDLE_IN_PROGRESS, "이미 진단 묶음을 생성하는 중이다"
            )
        self._held = True
        try:
            yield
        finally:
            self._held = False
