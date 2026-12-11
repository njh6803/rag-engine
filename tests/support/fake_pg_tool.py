"""데이터베이스 도구(`pg_dump`, `pg_restore`, `psql`) 대신 앞머리 낱말에 끼우는 가짜 도구.

어댑터는 `[*앞머리, 도구 이름, 인자…]`로 띄우므로 앞머리가 `[파이썬, 이 파일]`이면 이 파일이 받는
첫 인자가 도구 이름이다. 동작은 환경 변수로 정한다. 어댑터가 자식에게 부모의 환경을 그대로 넘기므로
시험이 `monkeypatch.setenv`로 준다.

- `FAKE_PG_DIR`: 있으면 그 폴더에 `<도구>.json`(인자 목록, `PGPASSWORD`의 값, `PG`로 시작하는 환경
  변수)을 쓰고, 표준 입력을
  읽은 도구는 `<도구>.stdin`에 받은 바이트를 쓴다.
- `FAKE_PG_STDERR`: 있으면 그 글을 표준 오류에 낸다.
- `FAKE_PG_DUMP_EXIT`, `FAKE_PG_RESTORE_EXIT`, `FAKE_PG_PSQL_EXIT`: 그 도구의 종료 코드(기본 0).
- `FAKE_PG_DUMP_DIE_AFTER`: `pg_dump`가 `DEFAULT_DUMP`(`PGDMP`로 시작하는 짧은 값)의 앞에서 이
  바이트 수만 내고 종료 코드 `FAKE_PG_DUMP_EXIT`로 죽는다.
- `FAKE_PG_DUMP_GATE`: 파일 경로. `pg_dump`가 앞 다섯 바이트를 낸 뒤 그 파일이 생길 때까지 점을
  하나씩 내며 기다리고, 생기면 나머지를 내고 끝낸다(도는 중인 백업을 만드는 시험).
- `FAKE_PG_DUMP_SILENT`: `pg_dump`가 앞 다섯 바이트를 낸 뒤 아무것도 내지 않고 기다린다(잠금을
  기다리는 도구처럼 조각을 안 내는 동안을 만든다). 죽이면 끝나고, 60초 안에 죽지 않으면 종료 코드
  8로 끝낸다.
- `FAKE_PG_SQL`: `pg_restore`가 표준 출력에 내는 SQL. 기본은 `-- restored` 한 줄.
- `FAKE_PG_PSQL_OUT`: `psql`이 표준 입력을 다 읽은 뒤 표준 출력에 내는 글(기본은 아무것도 내지
  않는다).
- `FAKE_PG_PSQL_FLOOD`: `psql`이 `FAKE_PG_PSQL_OUT`보다 먼저 표준 출력에 내는 군더더기의 바이트 수.
- `FAKE_PG_SLEEP`: 있으면 표준 출력을 다 내고 이 초만큼 잔다(도구를 멈추는 시험).
- `FAKE_PG_READ_TIMEOUT`: 표준 입력의 끝(EOF)을 이 초 안에 못 보면 기록 없이 종료 코드 7로 끝난다.
- `FAKE_PG_NO_READ`: 있으면 `pg_restore`가 표준 입력을 읽지 않고 끝낸다(필요한 만큼만 읽고 0으로
  끝나는 도구).
"""

import json
import os
import sys
import threading
import time
from pathlib import Path

DEFAULT_DUMP = b"PGDMP\x01\x02\x03\r\n\x1a\x00tail"


def _read_stdin() -> bytes:
    """표준 입력을 끝까지 읽는다. `FAKE_PG_READ_TIMEOUT`이 있으면 그 초 안에 끝(EOF)을 못 볼 때
    아무것도 기록하지 않고 종료 코드 7로 바로 끝난다(입력을 닫지 않는 쪽을 멈추지 않고 가르는
    시험)."""
    limit = os.environ.get("FAKE_PG_READ_TIMEOUT")
    if limit is None:
        return sys.stdin.buffer.read()
    box: list[bytes] = []
    reader = threading.Thread(target=lambda: box.append(sys.stdin.buffer.read()), daemon=True)
    reader.start()
    reader.join(float(limit))
    if reader.is_alive():
        os._exit(7)
    return box[0]


def _write_until_gate(payload: bytes, gate: Path) -> None:
    """덤프의 앞 다섯 바이트를 낸 뒤 `gate` 파일이 생길 때까지 점을 하나씩 내고, 생기면 나머지를
    낸다. 시험이 파일을 만들 때까지 덤프가 끝나지 않고, 그동안에도 조각이 계속 나와 읽는 쪽이
    멈추라는 신호를 볼 수 있다. 60초 안에 생기지 않으면 종료 코드 8로 끝낸다."""
    head, rest = payload[:5], payload[5:]
    sys.stdout.buffer.write(head)
    sys.stdout.buffer.flush()
    deadline = time.monotonic() + 60
    while not gate.exists():
        if time.monotonic() > deadline:
            os._exit(8)
        sys.stdout.buffer.write(b".")
        sys.stdout.buffer.flush()
        time.sleep(0.05)
    sys.stdout.buffer.write(rest)
    sys.stdout.buffer.flush()


def _write_psql_output() -> None:
    """`FAKE_PG_PSQL_FLOOD` 바이트의 군더더기 뒤에 `FAKE_PG_PSQL_OUT`의 글을 표준 출력에 낸다.
    군더더기는 64KiB씩 써서 읽는 쪽이 비우지 않으면 파이프가 차 막히게 한다."""
    remaining = int(os.environ.get("FAKE_PG_PSQL_FLOOD", "0"))
    while remaining > 0:
        step = min(65536, remaining)
        sys.stdout.buffer.write(b"x" * step)
        sys.stdout.buffer.flush()
        remaining -= step
    text = os.environ.get("FAKE_PG_PSQL_OUT")
    if text is not None:
        sys.stdout.buffer.write(text.encode("utf-8"))
        sys.stdout.buffer.flush()


def main() -> int:
    tool, *arguments = sys.argv[1:]
    directory = os.environ.get("FAKE_PG_DIR")
    if directory is not None:
        pg_environment = {k: v for k, v in os.environ.items() if k.startswith("PG")}
        record = {
            "args": arguments,
            "password": os.environ.get("PGPASSWORD"),
            "pg_environment": pg_environment,
        }
        Path(directory, f"{tool}.json").write_text(json.dumps(record), encoding="utf-8")
    message = os.environ.get("FAKE_PG_STDERR")
    if message is not None:
        sys.stderr.write(message + "\n")
        sys.stderr.flush()
    exit_code = int(os.environ.get(f"FAKE_PG_{tool.removeprefix('pg_').upper()}_EXIT", "0"))
    if tool == "pg_dump":
        payload = DEFAULT_DUMP
        die_after = os.environ.get("FAKE_PG_DUMP_DIE_AFTER")
        if die_after is not None:
            payload = payload[: int(die_after)]
        gate = os.environ.get("FAKE_PG_DUMP_GATE")
        if "FAKE_PG_DUMP_SILENT" in os.environ:
            sys.stdout.buffer.write(payload[:5])
            sys.stdout.buffer.flush()
            time.sleep(60)
            os._exit(8)
        if gate is not None:
            _write_until_gate(payload, Path(gate))
        else:
            sys.stdout.buffer.write(payload)
            sys.stdout.buffer.flush()
    else:
        skip_read = tool == "pg_restore" and "FAKE_PG_NO_READ" in os.environ
        received = b"" if skip_read else _read_stdin()
        if directory is not None:
            Path(directory, f"{tool}.stdin").write_bytes(received)
        if tool == "pg_restore":
            sql = os.environ.get("FAKE_PG_SQL", "-- restored\n")
            sys.stdout.buffer.write(sql.encode("utf-8"))
            sys.stdout.buffer.flush()
        if tool == "psql":
            _write_psql_output()
    sleep = os.environ.get("FAKE_PG_SLEEP")
    if sleep is not None:
        time.sleep(float(sleep))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
