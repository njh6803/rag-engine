"""`rag-engine backup restore <이름> [--yes]`의 조립(backup-upgrade 명세 "관리 명령", "복원").

백업 폴더의 다 된 백업 파일로 서버 기계의 데이터베이스와 파일 저장소를 되돌린다. 차례는 읽기만
하는 확인 여덟(`prepare_restore`), 덮어쓸 것을 보이고 `y`를 받는 일, 데이터베이스와 원본을 바꾸는
일(`apply_restore`), 끝에 "확인할 것" 여섯을 찍는 일이다. 종료 코드는 0(복원함), 1(거절, 실패,
취소)이고 인자가 틀린 2는 인자 해석이 낸다.

진행과 까닭과 덮어쓸 것은 표준 오류로 간다. 끝에 찍는 "확인할 것"만 표준 출력으로 간다. 복원이 일시
중지한 원천과 꺼 둔 예약의 이름이 거기 있고, 복원을 끝낸 운영자가 읽는 글이기 때문이다. 도구가
표준 오류에 낸 글은 명령을 친 사람의 터미널에 그대로 보이고 로그에는 싣지 않는다(원칙 V).

복원은 `migrate`를 돌리지 않는다. 옛 릴리스의 백업이면 그 뒤 `docker compose up`이 먼저 돌리는
`migrate`가 데이터베이스를 지금 릴리스의 모양으로 올린다(ADR 0028).
"""

import logging
import sys
import time
from collections.abc import Callable
from typing import Final

from rag_engine.adapters.backup_folder import LocalBackupFolder
from rag_engine.adapters.blob_store import LocalBlobTarget
from rag_engine.adapters.log_format import configure_logging, log_event
from rag_engine.adapters.pg_tools import PgTools
from rag_engine.adapters.postgres.migrate import head_revision, revision_chain
from rag_engine.adapters.postgres.restore_probe import PostgresRestoreProbe
from rag_engine.adapters.postgres.restore_touch import PostgresRestoreTouch
from rag_engine.adapters.release_number import release_number
from rag_engine.adapters.settings import Settings
from rag_engine.app.restore_backup import (
    RestoreBlobsFailed,
    RestoreDatabaseFailed,
    RestoreDeps,
    RestorePlan,
    RestoreRefused,
    apply_restore,
    prepare_restore,
)
from rag_engine.domain.backup_restore import DatabaseState, RestoreTouched
from rag_engine.domain.errors import DatabaseUnreachableError

EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
_LOGGER = logging.getLogger(__name__)

_UNREACHABLE: Final = (
    "데이터베이스에 닿지 못했습니다. `docker compose up -d --wait postgres`로 데이터베이스를 먼저"
    " 띄우세요."
)
_NOT_A_TERMINAL: Final = (
    "표준 입력이 터미널이 아니라서 확인을 물을 수 없습니다. 스크립트에서 부를 때는 `--yes`를 주세요"
)
_DECLINED: Final = "복원하지 않았습니다. 아무것도 바꾸지 않았습니다"
_PROMPT: Final = "이 백업으로 덮어쓸까요? 계속하려면 y를 입력하세요: "
_ROTATE_COMMAND: Final = "docker compose exec server rag-engine rotate-signing-key"
_REISSUE_COMMAND: Final = (
    "docker compose exec -T server rag-engine create-reader-token <이름> --replace"
)


def _note(text: str) -> None:
    print(text, file=sys.stderr, flush=True)


def _ask_on_stderr(prompt: str) -> str:
    """물음을 표준 오류에 찍고 한 줄을 읽는다. `input(prompt)`는 물음을 표준 출력에 써서, 표준
    출력만 파일로 돌리면 물음이 사람에게 보이지 않은 채 입력을 기다린다."""
    sys.stderr.write(prompt)
    sys.stderr.flush()
    return input()


def _database_text(state: DatabaseState, head: str) -> str:
    """덮어쓸 데이터베이스의 지금 모습. 모양 번호가 이 서버의 것과 다르면 문서의 수를 세지
    않았으므로 그 자리에 까닭을 적는다."""
    if state.revision is None:
        return "비어 있음"
    if state.revision != head or state.document_count is None:
        return f"이 서버와 다른 모양({state.revision})"
    return f"문서 {state.document_count}개"


def overview_lines(plan: RestorePlan, head: str) -> list[str]:
    """덮어쓸 것과 되돌릴 백업을 사람이 읽는 줄로 낸다."""
    started = plan.header.started_at.strftime("%Y-%m-%d %H:%M:%S UTC")
    return [
        "덮어쓸 것:",
        f"  데이터베이스 {plan.database.name}: {_database_text(plan.database, head)}",
        f"  파일 저장소: 원본 {plan.current_blobs.count}개",
        "되돌릴 백업:",
        f"  이름: {plan.stem.backup_name}",
        f"  만든 릴리스: {plan.header.release}",
        f"  만든 때: {started}",
        f"  모양 번호: {plan.header.schema_revision}",
        f"  원본: {plan.backup_blob_count}개",
    ]


def _names(names: tuple[str, ...]) -> str:
    return ", ".join(names)


def _sources_lines(touched: RestoreTouched | None) -> list[str]:
    if touched is None:
        return [
            "1. 복원이 일시 중지한 원천을 읽지 못했습니다. 원천의 목록을 보고 일정이 있는 원천이"
            " 일시 중지인지 확인하세요."
        ]
    lines: list[str] = []
    if touched.paused_sources:
        lines.append(
            f"1. 복원이 일시 중지한 원천: {_names(touched.paused_sources)}."
            " 원천 폴더가 붙었는지 본 뒤 원천마다 '지금 동기화'를 한 번 돌리고 '다시 시작'을"
            " 누르세요."
        )
        lines.append(
            "   '지금 동기화'가 실패하면 원천 폴더가 붙었는지 다시 보세요. 백업한 뒤에 폴더를"
            " 일부러 비운 원천이면 '빈 목록도 반영'을 켜고 다시 돌리세요."
        )
    else:
        lines.append("1. 복원이 일시 중지한 원천이 없습니다.")
    if touched.already_paused_sources:
        lines.append(
            f"   전부터 일시 중지였던 원천: {_names(touched.already_paused_sources)}."
            " 복원이 바꾸지 않았습니다."
        )
    return lines


def _schedules_lines(touched: RestoreTouched | None) -> list[str]:
    if touched is None:
        return [
            "2. 복원이 꺼 둔 백업 예약을 읽지 못했습니다. 백업 화면에서 예약이 모두 꺼져 있는지"
            " 확인하세요.",
            "   평가 일정도 모두 꺼져 있는지 확인하세요.",
        ]
    lines: list[str] = []
    if touched.disabled_schedules:
        lines.append(
            f"2. 복원이 꺼 둔 백업 예약: {_names(touched.disabled_schedules)}. 백업 화면에서 예약과"
            " 보관 개수를 본 뒤 켜세요."
        )
    else:
        lines.append("2. 복원이 꺼 둔 백업 예약이 없습니다.")
    if touched.already_disabled_schedules:
        lines.append(
            f"   전부터 꺼져 있던 백업 예약: {_names(touched.already_disabled_schedules)}."
            " 복원이 바꾸지 않았습니다."
        )
    if touched.disabled_evaluation_schedules:
        lines.append(
            "   복원이 꺼 둔 평가 일정(평가 세트 / 지식베이스):"
            f" {_names(touched.disabled_evaluation_schedules)}. 살펴본 뒤 켜세요."
        )
    return lines


def checklist_lines(touched: RestoreTouched | None) -> list[str]:
    """복원을 끝낸 운영자가 확인할 것 여섯."""
    return [
        "확인할 것:",
        *_sources_lines(touched),
        *_schedules_lines(touched),
        "3. 밀어 넣는 원천에서 백업한 뒤에 지운 문서는 되살아납니다. 지울 문서는 다시 지우세요.",
        "4. 백업한 뒤에 막은 계정과 회수한 인증 토큰은 되살아납니다. 다시 막거나 회수하세요."
        " 백업한 뒤에 발급한 인증 토큰은 사라졌습니다. 다시 발급해 그 토큰을 쓰던 프로그램에"
        f" 적으세요. 읽기 토큰은 서버를 띄운 뒤 `{_REISSUE_COMMAND}`로 다시 만듭니다."
        " 지식베이스 범위나 만료를 정했던 토큰은 이 명령 대신 관리자 페이지에서 다시 발급하세요.",
        # 복원 명령이 이 글을 찍을 때 서버는 멈춰 있어, `exec`로 치는 명령은 띄운 뒤에야 통한다.
        f"5. 백업이 새었다고 보면 서버를 띄운 뒤 서명 키를 바꾸세요: `{_ROTATE_COMMAND}`",
        # 백업에 Qdrant의 컬렉션이 없어 복원한 서버가 사본을 새로 채운다. 말해 두지 않으면 검색이
        # 안 되는 동안 복원이 잘못된 줄 안다(qdrant-search 명세 "백업, 복원, 업그레이드").
        "6. 검색 사본을 다시 채우는 동안에는 검색이 되지 않습니다. 작업자가 뜨면 저절로 채우고,"
        " 진행은 대시보드에서 봅니다.",
    ]


def _print_checklist(touched: RestoreTouched | None) -> None:
    print("\n".join(checklist_lines(touched)), flush=True)


def _confirmed(*, assume_yes: bool, stdin_is_terminal: bool, ask: Callable[[str], str]) -> bool:
    """덮어쓰기를 받았는지 본다. `--yes`가 있으면 묻지 않는다. 터미널이 아니면 `--yes`가 없을 때
    거절하고, 터미널이면 `y`만 받는다."""
    if assume_yes:
        return True
    if not stdin_is_terminal:
        _note(_NOT_A_TERMINAL)
        return False
    try:
        answer = ask(_PROMPT)
    except (EOFError, KeyboardInterrupt):
        _note(_DECLINED)
        return False
    if answer.strip().lower() != "y":
        _note(_DECLINED)
        return False
    return True


async def restore_backup_command(
    settings: Settings,
    name: str,
    *,
    assume_yes: bool,
    stdin_is_terminal: bool,
    ask: Callable[[str], str] = _ask_on_stderr,
) -> int:
    """`backup restore`를 돌려 종료 코드를 낸다."""
    configure_logging(settings.log_format, stream="stderr")
    head = head_revision()
    deps = RestoreDeps(
        folder=LocalBackupFolder(settings.backup_dir),
        tools=PgTools(settings.database_url, prefix=settings.pg_tools_prefix),
        blobs=LocalBlobTarget(settings.data_dir, keep_out=settings.backup_dir),
        probe=PostgresRestoreProbe(settings.database_url),
        touch=PostgresRestoreTouch(),
        head_revision=head,
        revision_chain=revision_chain(),
        server_release=release_number(),
    )
    try:
        plan = await prepare_restore(deps, name)
    except DatabaseUnreachableError:
        _note(_UNREACHABLE)
        return EXIT_FAILED
    except RestoreRefused as refused:
        _note(f"복원하지 않습니다: {refused}")
        return EXIT_FAILED
    _note("\n".join(overview_lines(plan, head)))
    if not _confirmed(assume_yes=assume_yes, stdin_is_terminal=stdin_is_terminal, ask=ask):
        return EXIT_FAILED
    return await _apply(deps, plan)


async def _apply(deps: RestoreDeps, plan: RestorePlan) -> int:
    backup = plan.stem.backup_name
    _note("복원하는 중입니다. 데이터베이스를 바꾼 뒤 원본을 채웁니다")
    log_event(_LOGGER, "restore_started", backup=backup)
    started = time.monotonic()
    try:
        result = await apply_restore(deps, plan)
    except RestoreDatabaseFailed as failed:
        log_event(_LOGGER, "restore_failed", level=logging.ERROR, backup=backup, stage="database")
        _note(f"복원하지 못했습니다: {failed}")
        return EXIT_FAILED
    except RestoreBlobsFailed as failed:
        log_event(_LOGGER, "restore_failed", level=logging.ERROR, backup=backup, stage="blobs")
        _note(f"복원을 끝내지 못했습니다: {failed}")
        return EXIT_FAILED
    log_event(
        _LOGGER,
        "restore_finished",
        duration_ms=(time.monotonic() - started) * 1000,
        backup=backup,
        blob_count=result.blob_count,
        blob_bytes=result.blob_bytes,
    )
    _note(f"복원했습니다: {backup} (원본 {result.blob_count}개)")
    _print_checklist(result.touched)
    return EXIT_OK
