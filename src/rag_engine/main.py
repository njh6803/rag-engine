"""관리 명령의 입구. `rag-engine serve` 가 HTTP 서버를 띄우고 `rag-engine worker` 가 수집 작업자를
띄우며 `rag-engine migrate` 가 데이터베이스를 올리고 `rag-engine bootstrap-token` 이 첫 관리 토큰을
내며 `rag-engine create-reader-token` 이 검색만 할 수 있는 토큰을 만들거나 바꾸고
`rag-engine ingest` 가 파일이나 폴더를 서버 없이 수집하고 `rag-engine create-system-admin` 이
첫 운영자 계정을 만들거나 비밀번호를 다시 정하며 `rag-engine rotate-signing-key` 가 로그인 증표의
서명 키를 바꾸고 `rag-engine backup create` 가 서버 기계에서 백업 파일 하나를 만들며
`rag-engine backup restore` 가 백업 파일로 데이터베이스와 원본 문서를 되돌리고
`rag-engine backup list` 가 백업 폴더의 백업을 찍고 `rag-engine backup delete` 가 백업 하나를
지우며 `rag-engine diag create` 가 서버 기계에서 설치를 점검해 진단 묶음 하나를 만들고
`rag-engine diag list` 가 묶음 폴더의 진단 묶음을 찍고 `rag-engine diag delete` 가 진단 묶음 하나를
지운다."""

import argparse
import asyncio
import getpass
import io
import math
import sys
from collections.abc import Callable, Coroutine, Sequence
from pathlib import Path
from typing import TextIO
from uuid import UUID

import uvicorn
from sqlalchemy.exc import SQLAlchemyError

from rag_engine.adapters.backup_command import create_backup_command
from rag_engine.adapters.backup_folder_check import require_writable_backup_dir
from rag_engine.adapters.backup_manage_command import (
    delete_backup_command,
    is_backup_name,
    list_backups_command,
    refuse_bad_name,
)
from rag_engine.adapters.diag_create_command import create_diag_command, interrupted
from rag_engine.adapters.diag_manage_command import delete_diag_command, list_diag_command
from rag_engine.adapters.ingest_command import ingest_path
from rag_engine.adapters.postgres.bootstrap import (
    OperatorSchemaNotReady,
    ensure_operator_schema,
    ensure_signing_key_present,
    issue_bootstrap_token,
    migrate_database,
    read_reindex_reasons,
    rotate_signing_key_in_database,
    set_system_admin_account,
)
from rag_engine.adapters.postgres.engine import run_in_selector_loop
from rag_engine.adapters.reader_token_command import (
    create_reader_token_command,
    interrupted_reader_token,
    replace_reader_token_command,
)
from rag_engine.adapters.restore_command import restore_backup_command
from rag_engine.adapters.settings import Settings, load_settings
from rag_engine.app.signing_key import SIGNING_KEY_MISSING_MESSAGE, SigningKeyMissing
from rag_engine.app.system_admin import (
    SystemAdminConflict,
    SystemAdminConflictReason,
    SystemAdminOutcome,
)
from rag_engine.domain.entities import (
    TOKEN_NAME_MAX_LENGTH,
    ReindexReason,
    reindex_reasons_text,
)
from rag_engine.domain.errors import ConfigurationError
from rag_engine.domain.operators import (
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
    InvalidAccountName,
    OperatorAccountConflict,
    PasswordRule,
    PasswordRuleViolation,
    validate_account_name,
)
from rag_engine.server import create_app
from rag_engine.server.release_info import read_release_info, version_lines
from rag_engine.worker.assembly import run_worker
from rag_engine.worker.signals import stop_on_signals


def _uuid(text: str) -> UUID:
    """`--group`은 그룹의 UUID만 받는다. 이름을 적으면 조용히 다른 그룹에 넣지 않고 인자 오류로
    끝난다. 오류 글에 입력 값을 싣지 않는다."""
    try:
        return UUID(text)
    except ValueError:
        raise argparse.ArgumentTypeError("UUID 모양으로 적는다(이름은 받지 않는다)") from None


def _seconds(text: str) -> float:
    """`nan`은 모든 비교가 거짓이라 제한 시간이 영영 오지 않으므로 인자 단계에서 거른다."""
    try:
        seconds = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"초를 숫자로 적는다: {text}") from None
    if math.isnan(seconds):
        raise argparse.ArgumentTypeError(f"초를 숫자로 적는다: {text}")
    return seconds


def _token_name(text: str) -> str:
    """토큰 이름은 다듬지 않는다. 관리 API와 같은 길이 규칙을 보고, 데이터베이스에 담지 못하는
    글자(윈도가 아닌 곳에서 UTF-8이 아닌 인자를 받으면 생긴다)를 거른다. 오류 글에 입력 값을 싣지
    않는다."""
    refused = argparse.ArgumentTypeError(
        f"이름은 UTF-8 글자로 1자에서 {TOKEN_NAME_MAX_LENGTH}자까지 적으세요"
    )
    if not 0 < len(text) <= TOKEN_NAME_MAX_LENGTH:
        raise refused
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise refused from None
    return text


class _VersionAction(argparse.Action):
    """`--version`은 필수 설정을 읽지 않고 번호와 계약 버전을 찍은 뒤 종료 코드 0으로 끝난다. 하위
    명령이 없어도 되고, 다른 명령은 모두 필수 설정을 검증하지만 이 옵션은 데이터베이스 주소 같은
    설정이 없는 이미지에서도 돌아야 한다(릴리스 워크플로가 이미지에서 번호를 읽는다). 줄을 짓는 일은
    서버 층의 `version_lines`가 하고, 릴리스 정보의 관리 API가 같은 값을 쓴다."""

    def __init__(self, option_strings: Sequence[str], dest: str, help: str | None = None) -> None:
        super().__init__(option_strings, dest, nargs=0, default=argparse.SUPPRESS, help=help)

    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: str | Sequence[object] | None,
        option_string: str | None = None,
    ) -> None:
        print("\n".join(version_lines(read_release_info())))
        parser.exit()


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="rag-engine")
    parser.add_argument(
        "--version", action=_VersionAction, help="릴리스 번호와 계약 버전을 찍고 끝낸다"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="HTTP 서버를 띄운다")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    commands.add_parser("migrate", help="스키마를 올리고 기본 레코드를 보장한다")
    commands.add_parser("worker", help="수집 작업자를 띄운다")
    bootstrap = commands.add_parser("bootstrap-token", help="첫 admin 토큰을 발급한다")
    bootstrap.add_argument("--name", default="bootstrap")
    reader = commands.add_parser(
        "create-reader-token",
        help="검색만 할 수 있는 토큰을 만들고 토큰 한 줄만 표준 출력에 찍는다",
    )
    reader.add_argument("name", type=_token_name, help="토큰 이름")
    reader.add_argument(
        "--replace",
        action="store_true",
        help="같은 이름의 읽기 토큰을 회수하고 새로 만든다",
    )
    system_admin = commands.add_parser(
        "create-system-admin",
        help="시스템 관리자 계정을 만들거나 그 계정의 비밀번호를 다시 정한다",
    )
    system_admin.add_argument("name", help="계정 이름")
    commands.add_parser("rotate-signing-key", help="로그인 증표의 서명 키를 새로 바꾼다")
    ingest = commands.add_parser("ingest", help="파일이나 폴더를 서버 없이 수집한다")
    ingest.add_argument("path", type=Path, help="수집할 파일이나 폴더")
    ingest.add_argument(
        "--group",
        type=_uuid,
        default=None,
        help="문서를 넣을 그룹의 UUID. 적지 않으면 기본 그룹이다",
    )
    ingest.add_argument(
        "--wait", action="store_true", help="색인이 끝나고 검색 사본에 반영될 때까지 기다린다"
    )
    ingest.add_argument(
        "--timeout",
        type=_seconds,
        default=0.0,
        help="--wait와 함께 쓰는 제한 시간(초). 0 이하면 끝까지 기다린다",
    )
    backup = commands.add_parser("backup", help="백업을 다룬다")
    backup_commands = backup.add_subparsers(dest="backup_command", required=True)
    backup_commands.add_parser(
        "create",
        help="서버 기계에서 백업 파일 하나를 만들고 그 이름을 한 줄 찍는다",
    )
    restore = backup_commands.add_parser(
        "restore",
        help="백업 폴더의 백업 파일로 데이터베이스와 원본 문서를 되돌린다",
    )
    restore.add_argument("name", help="백업 폴더의 백업 파일 이름(경로가 아니다)")
    restore.add_argument(
        "--yes",
        action="store_true",
        help="덮어쓸 것을 보인 뒤 묻지 않고 나아간다(터미널 없이 부를 때 필요하다)",
    )
    backup_commands.add_parser(
        "list",
        help="백업 폴더의 백업을 최근 것부터 줄마다 이름, 바이트 수, 상태로 찍는다",
    )
    backup_delete = backup_commands.add_parser(
        "delete", help="다 된 백업이나 실패 기록을 이름으로 지운다(만드는 중인 백업은 거절한다)"
    )
    backup_delete.add_argument("name", help="`backup list`가 찍은 백업의 이름")
    diag = commands.add_parser("diag", help="진단 묶음을 다룬다")
    diag_commands = diag.add_subparsers(dest="diag_command", required=True)
    diag_commands.add_parser(
        "create",
        help="서버 기계에서 설치를 점검해 진단 묶음 하나를 만들고 그 이름을 한 줄 찍는다",
    )
    diag_commands.add_parser(
        "list", help="묶음 볼륨의 진단 묶음을 최근 것부터 줄마다 이름과 바이트 수로 찍는다"
    )
    diag_delete = diag_commands.add_parser("delete", help="진단 묶음 하나를 이름으로 지운다")
    diag_delete.add_argument("name", help="`diag list`가 찍은 진단 묶음의 이름")
    args = parser.parse_args(argv)
    if args.command == "diag":
        if args.diag_command == "delete":
            diag_name: str = args.name
            _exit_unless_ok(
                _with_settings(lambda settings: delete_diag_command(settings, diag_name))
            )
        elif args.diag_command == "create":
            _exit_unless_ok(_diag_create())
        else:
            _exit_unless_ok(_with_settings(list_diag_command))
        return
    if args.command == "backup":
        if args.backup_command == "list":
            _exit_unless_ok(_backup_list())
        elif args.backup_command == "delete":
            backup_name: str = args.name
            _exit_unless_ok(_backup_delete(backup_name))
        elif args.backup_command == "restore":
            restored_name: str = args.name
            assume_yes: bool = args.yes
            _exit_unless_ok(_backup_restore(restored_name, assume_yes=assume_yes))
        else:
            _exit_unless_ok(_backup_create())
        return
    if args.command == "ingest":
        path: Path = args.path
        group: UUID | None = args.group
        wait: bool = args.wait
        timeout: float = args.timeout
        _exit_unless_ok(_ingest(path, group, timeout if wait else None))
        return
    if args.command == "migrate":
        _exit_unless_ok(_migrate())
        return
    if args.command == "worker":
        _exit_unless_ok(_worker())
        return
    if args.command == "bootstrap-token":
        name: str = args.name
        _exit_unless_ok(_bootstrap_token(name))
        return
    if args.command == "create-reader-token":
        token_name: str = args.name
        command = replace_reader_token_command if args.replace else create_reader_token_command
        _exit_unless_ok(_reader_token(command, token_name))
        return
    if args.command == "create-system-admin":
        account_name: str = args.name
        _exit_unless_ok(_create_system_admin(account_name))
        return
    if args.command == "rotate-signing-key":
        _exit_unless_ok(_rotate_signing_key())
        return
    host: str = args.host
    port: int = args.port
    _exit_unless_ok(_serve(host, port))


def _exit_unless_ok(exit_code: int) -> None:
    if exit_code != 0:
        sys.exit(exit_code)


def _with_settings(command: Callable[[Settings], int]) -> int:
    """설정을 읽어 명령을 돌린다. 설정 오류는 칸 이름과 오류 유형(또는 고정 글의 까닭)을 알리고
    종료 코드 1로 끝낸다(오류 메시지는 입력 값을 싣지 않는다, `load_settings`)."""
    try:
        return command(load_settings())
    except ConfigurationError as error:
        print(f"설정 오류: {error}", file=sys.stderr)
        return 1


def _serve(host: str, port: int) -> int:
    def run(settings: Settings) -> int:
        # 백업 폴더가 없거나 쓸 수 없으면 백업이 조용히 만들어지지 않는 서버가 되므로 띄우지 않는다.
        require_writable_backup_dir(settings.backup_dir)
        # 서명 키가 없으면 로그인 증표를 낼 수 없으므로 서버를 띄우기 전에 멈춘다. 키는 `migrate`가
        # 넣는다. 앱의 수명 주기도 같은 판정을 하지만 uvicorn은 그 실패를 종료 코드 3으로 끝낸다.
        try:
            ensure_signing_key_present(settings)
        except SigningKeyMissing:
            print(SIGNING_KEY_MISSING_MESSAGE, file=sys.stderr)
            return 1
        except OperatorSchemaNotReady:
            print(_MIGRATE_FIRST, file=sys.stderr)
            return 1
        except (SQLAlchemyError, OSError):
            # 연결 정보가 든 오류 글을 옮기지 않는다(원칙 V).
            print("데이터베이스에 닿지 못해 서버를 띄우지 않는다", file=sys.stderr)
            return 1
        # 접근 로그는 쿼리 문자열이 든 경로를 남기므로 끄고(요청마다 `http_request` 이벤트가 경로
        # 템플릿으로 남긴다), uvicorn의 로그 설정은 로거를 자기 핸들러로 바꾸므로 끄고 우리
        # 포매터(`create_app`)를 쓴다. psycopg 비동기는 Windows의 기본 ProactorEventLoop과 맞지
        # 않아 Selector 루프를 고른다(ADR 0011).
        uvicorn.run(
            create_app(settings),
            host=host,
            port=port,
            access_log=False,
            log_config=None,
            loop="asyncio:SelectorEventLoop",
        )
        return 0

    return _with_settings(run)


def _worker() -> int:
    def run(settings: Settings) -> int:
        # 서버와 같은 까닭으로 백업 폴더를 쓸 수 없으면 띄우지 않는다.
        require_writable_backup_dir(settings.backup_dir)
        # psycopg 비동기는 Windows의 기본 ProactorEventLoop과 맞지 않아 Selector 루프를 고른다
        # (ADR 0011).
        return run_in_selector_loop(run_worker(settings))

    return _with_settings(run)


async def _create_backup_with_signals(settings: Settings) -> int:
    """종료 신호를 받으면 `stop`을 세워 만들던 백업을 그 자리에서 닫게 한다. 신호 처리기는 이벤트
    루프 안에서만 달 수 있다."""
    stop = asyncio.Event()
    with stop_on_signals(stop):
        return await create_backup_command(settings, stop)


def _backup_create() -> int:
    def run(settings: Settings) -> int:
        # 폴더를 쓸 수 없으면 만들다 실패하기 전에 까닭부터 알린다.
        require_writable_backup_dir(settings.backup_dir)
        # psycopg 비동기는 Windows의 기본 ProactorEventLoop과 맞지 않아 Selector 루프를 고른다
        # (ADR 0011).
        return run_in_selector_loop(_create_backup_with_signals(settings))

    return _with_settings(run)


def _diag_create() -> int:
    def run(settings: Settings) -> int:
        # 줄을 짓는 일은 서버 층의 몫이라 입구가 넘긴다(`adapters`는 `server`를 import하지 못한다).
        # psycopg 비동기는 Windows의 기본 ProactorEventLoop과 맞지 않아 Selector 루프를 고른다
        # (ADR 0011). Ctrl+C는 `asyncio.Runner`가 만들던 일을 취소하고 `KeyboardInterrupt`로 올린다.
        try:
            return run_in_selector_loop(
                create_diag_command(settings, version_lines(read_release_info()))
            )
        except KeyboardInterrupt:
            return interrupted()

    return _with_settings(run)


def _backup_restore(name: str, *, assume_yes: bool) -> int:
    def run(settings: Settings) -> int:
        # 폴더가 없거나 쓸 수 없으면 데이터베이스에 손대기 전에 까닭부터 알린다(`backup create`와
        # 같다). psycopg 비동기는 Windows의 기본 ProactorEventLoop과 맞지 않아 Selector 루프를
        # 고른다(ADR 0011).
        require_writable_backup_dir(settings.backup_dir)
        return run_in_selector_loop(
            restore_backup_command(
                settings, name, assume_yes=assume_yes, stdin_is_terminal=sys.stdin.isatty()
            )
        )

    return _with_settings(run)


def _backup_list() -> int:
    def run(settings: Settings) -> int:
        require_writable_backup_dir(settings.backup_dir)
        return run_in_selector_loop(list_backups_command(settings))

    return _with_settings(run)


def _backup_delete(name: str) -> int:
    def run(settings: Settings) -> int:
        # 꼴이 틀린 이름은 폴더를 건드리기 전에 거절한다(폴더 점검은 임시 파일을 만든다).
        if not is_backup_name(name):
            return refuse_bad_name()
        require_writable_backup_dir(settings.backup_dir)
        return run_in_selector_loop(delete_backup_command(settings, name))

    return _with_settings(run)


def reindex_notice_line(
    name: str, knowledge_base_id: UUID, reasons: Sequence[ReindexReason]
) -> str:
    """`migrate`가 지식베이스마다 끝에 찍는 한 줄. 업그레이드가 스스로 재색인을 시작하지 않으므로
    필요하면 운영자가 어디서 누르는지를 알린다(명세 "업그레이드와 재색인 알림"). 재색인이 필요한
    줄은 이름 뒤에 UUID를 괄호로 붙인다. 지식베이스를 화면에서 고쳐 이름이 겹쳐 보이거나 바뀌어도
    어느 지식베이스인지 가리게 하려는 것이다(group-kb 명세 "이름과 식별자")."""
    if not reasons:
        return f"색인을 그대로 씁니다: {name}"
    codes = reindex_reasons_text(reasons)
    return (
        f"재색인 필요: {name} ({knowledge_base_id}) ({codes})."
        " 관리자 페이지의 대시보드에서 '재색인 시작'을 누르세요."
    )


def _migrate() -> int:
    def run(settings: Settings) -> int:
        migrate_database(settings)
        for name, knowledge_base_id, reasons in read_reindex_reasons(settings):
            print(reindex_notice_line(name, knowledge_base_id, reasons))
        return 0

    return _with_settings(run)


def _ingest(path: Path, group: UUID | None, wait_timeout_seconds: float | None) -> int:
    def run(settings: Settings) -> int:
        return ingest_path(settings, path, group=group, wait_timeout_seconds=wait_timeout_seconds)

    return _with_settings(run)


_MIGRATE_FIRST = "`rag-engine migrate`를 먼저 돌린다"

_PASSWORD_RULE_TEXT = {
    PasswordRule.TOO_SHORT: f"{PASSWORD_MIN_LENGTH}자 이상이어야 한다",
    PasswordRule.TOO_LONG: f"{PASSWORD_MAX_LENGTH}자 이하여야 한다",
    PasswordRule.NO_UPPERCASE: "영문 대문자가 1자 이상 있어야 한다",
    PasswordRule.NO_DIGIT: "숫자가 1자 이상 있어야 한다",
    PasswordRule.NO_SPECIAL: "특수문자(한글 포함)가 1자 이상 있어야 한다",
    PasswordRule.FORBIDDEN_CHARACTER: "제어 문자와 짝 없는 서로게이트는 쓸 수 없다",
}


def _read_new_password() -> str | None:
    """터미널이면 글자가 보이지 않게 두 번 묻고, 터미널이 아니면 표준 입력의 첫 줄을
    읽는다(스크립트로 설치하는 길이다). 줄바꿈만 떼고 그 밖의 공백은 비밀번호로 센다. 두 번이 다르면
    `None`이다.

    표준 입력은 UTF-8로 읽는다. 브라우저가 비밀번호를 UTF-8로 보내므로, 시스템 기본
    인코딩(PYTHONUTF8을 끈 윈도 한글판의 cp949)으로 읽으면 같은 글이 다른 비밀번호로 저장된다."""
    stdin: TextIO = sys.stdin
    if not stdin.isatty():
        if isinstance(stdin, io.TextIOWrapper):
            stdin.reconfigure(encoding="utf-8")
        line = stdin.readline()
        if line == "":
            print("표준 입력에서 비밀번호를 읽지 못했다. 아무것도 바꾸지 않았다", file=sys.stderr)
            return None
        return line.rstrip("\r\n")
    first = getpass.getpass("새 비밀번호: ")
    second = getpass.getpass("새 비밀번호를 한 번 더: ")
    if first != second:
        print("두 번 입력한 비밀번호가 다르다. 아무것도 바꾸지 않았다", file=sys.stderr)
        return None
    return first


def _set_system_admin(settings: Settings, name: str, password: str) -> int:
    """비밀번호를 정하고 결과를 알린다. 알리는 글에 비밀번호를 싣지 않는다."""
    try:
        outcome = set_system_admin_account(settings, name, password)
    except PasswordRuleViolation as error:
        reasons = ", ".join(_PASSWORD_RULE_TEXT[rule] for rule in error.rules)
        print(f"비밀번호가 규칙에 맞지 않는다: {reasons}", file=sys.stderr)
        return 1
    except SystemAdminConflict as conflict:
        print(_conflict_text(conflict), file=sys.stderr)
        return 1
    except OperatorAccountConflict:
        print(
            "같은 때에 다른 계정이 만들어졌다. 아무것도 바꾸지 않았다. 다시 친다", file=sys.stderr
        )
        return 1
    if outcome is SystemAdminOutcome.CREATED:
        print(f"시스템 관리자 계정 {name}을 만들었다")
    else:
        print(f"시스템 관리자 계정 {name}의 비밀번호를 다시 정했다. 그 계정의 로그인을 모두 끊었다")
    return 0


def _conflict_text(conflict: SystemAdminConflict) -> str:
    if conflict.reason is SystemAdminConflictReason.OTHER_SYSTEM_ADMIN_EXISTS:
        return (
            f"다른 이름의 시스템 관리자가 이미 있다({conflict.existing_name})."
            " 아무것도 바꾸지 않았다"
        )
    return "그 이름의 관리자 계정이 이미 있다. 아무것도 바꾸지 않았다"


def _create_system_admin(name: str) -> int:
    def run(settings: Settings) -> int:
        try:
            normalized = validate_account_name(name)
        except InvalidAccountName as error:
            print(f"계정 이름 오류: {error}", file=sys.stderr)
            return 1
        try:
            ensure_operator_schema(settings)
        except OperatorSchemaNotReady:
            print(_MIGRATE_FIRST, file=sys.stderr)
            return 1
        password = _read_new_password()
        if password is None:
            return 1
        return _set_system_admin(settings, normalized, password)

    return _with_settings(run)


def _rotate_signing_key() -> int:
    def run(settings: Settings) -> int:
        try:
            rotate_signing_key_in_database(settings)
        except OperatorSchemaNotReady:
            print(_MIGRATE_FIRST, file=sys.stderr)
            return 1
        print("서명 키를 바꿨다")
        print(
            "도는 서버는 키를 다시 읽으면 길어야 10초 안에 새 키를 씁니다."
            " 다시 읽지 못하는 동안은 옛 키를 쓰고 서버 로그에 경고를 남깁니다"
        )
        return 0

    return _with_settings(run)


def _reader_token(
    command: Callable[[Settings, str], Coroutine[object, object, int]], name: str
) -> int:
    def run(settings: Settings) -> int:
        # psycopg 비동기는 Windows의 기본 ProactorEventLoop과 맞지 않아 Selector 루프를 고른다
        # (ADR 0011). Ctrl+C는 `asyncio.Runner`가 만들던 일을 취소하고 `KeyboardInterrupt`로 올린다.
        try:
            return run_in_selector_loop(command(settings, name))
        except KeyboardInterrupt:
            return interrupted_reader_token()

    return _with_settings(run)


def _bootstrap_token(name: str) -> int:
    def run(settings: Settings) -> int:
        issued = issue_bootstrap_token(settings, name)
        if issued is None:
            print(
                "살아 있는 admin 토큰이 이미 있어 발급하지 않았다. 잃어버렸다면 데이터베이스의"
                " tokens 표에서 그 토큰의 revoked_at을 적고 다시 돌린다",
                file=sys.stderr,
            )
            return 1
        print(issued.raw)
        print("이 토큰은 다시 볼 수 없다. 안전한 곳에 보관한다", file=sys.stderr)
        return 0

    return _with_settings(run)
