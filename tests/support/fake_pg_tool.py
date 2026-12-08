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
- `FAKE_PG_SQL`: `pg_restore`가 표준 출력에 내는 SQL. 기본은 `-- restored` 한 줄.
- `FAKE_PG_SLEEP`: 있으면 표준 출력을 다 내고 이 초만큼 잔다(도구를 멈추는 시험).
- `FAKE_PG_READ_TIMEOUT`: 표준 입력의 끝(EOF)을 이 초 안에 못 보면 기록 없이 종료 코드 7로 끝난다.
- `FAKE_PG_NO_READ`: 있으면 `pg_restore`가 표준 입력을 읽지 않고 끝낸다(필요한 만큼만 읽고 0으로
  끝나는 도구).
"""

import json
import os
import sys
import threading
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
    sleep = os.environ.get("FAKE_PG_SLEEP")
    if sleep is not None:
        import time

        time.sleep(float(sleep))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
