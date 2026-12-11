"""backup-upgrade 명세가 백업 파일의 꼴을 "압축하지 않는 zip 하나"로 정하기 전에 잰다.

파이썬 표준 라이브러리 `zipfile`만 쓴다. Docker도 데이터베이스도 쓰지 않는다. 찍는 차례는 이렇다.

0. 버전과 작업 폴더.
1. 쓰기. `manifest.json`을 먼저 쓰고, 크기를 미리 모르는 흐름(자식 프로세스의 표준 출력)을
   `database.pgdump` 멤버로 흘려 넣고, `blobs/` 멤버 둘과 `checksums.json`을 차례로 쓴다.
2. 읽기. 목차의 차례와 멤버마다의 sha256을 쓴 것과 견주고, 멤버 하나를 자식 프로세스의 표준
   입력으로 흘려 넣어 그쪽이 센 sha256과 견준다.
3. 앞머리만 읽기. 파일의 앞 64KiB만 읽어 목차 없이 첫 멤버(`manifest.json`)를 얻는다.
4. 덜 된 파일. 끝 100바이트를 뗀 사본과 가운데서 끊긴 사본을 `zipfile`이 여는지 본다.
5. 속이 바뀐 파일. 멤버의 바이트 하나를 바꾼 사본을 읽을 때 무엇이 나는지 본다.
6. 멤버 이름. `../`이 든 이름과 절대 경로 이름이 목차에 그대로 나오는지 본다.
7. `--big`을 주면 4GiB를 넘는 멤버를 흘려 넣고 다시 읽는다.

출력은 표준 출력과 같은 폴더의 `run_out.txt`에 같은 글로 쓴다. 작업 폴더는 끝날 때 지운다.
"""

import argparse
import hashlib
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Final

HERE: Final = Path(__file__).resolve().parent
BLOCK: Final = 1 << 20
HEAD_LIMIT: Final = 64 * 1024
LOCAL_HEADER: Final = struct.Struct("<IHHHHHIIIHH")
SMALL_STREAM_BLOCKS: Final = 37
BIG_STREAM_BLOCKS: Final = 4608  # 4.5GiB. 4GiB(zip64의 문턱)를 넘긴다.


class Out:
    def __init__(self, path: Path) -> None:
        self._file = path.open("w", encoding="utf-8", newline="\n")

    def line(self, text: str = "") -> None:
        print(text)
        self._file.write(text + "\n")

    def close(self) -> None:
        self._file.close()


def block(index: int) -> bytes:
    """`index`번째 1MiB 덩이. 덩이마다 내용이 다르고 줄바꿈과 NUL과 0x1a가 섞인다."""
    seed = hashlib.sha256(index.to_bytes(8, "little")).digest()
    return (seed + b"\r\n\x00\x1a") * (BLOCK // 36) + seed[: BLOCK % 36]


def child_generate(blocks: int) -> int:
    """자식 프로세스. 덩이 `blocks`개를 표준 출력에 쓰고, 쓴 바이트의 sha256을 표준 오류에
    찍는다."""
    digest = hashlib.sha256()
    for index in range(blocks):
        data = block(index)
        digest.update(data)
        sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()
    sys.stderr.write(digest.hexdigest())
    return 0


def child_hash() -> int:
    """자식 프로세스. 표준 입력을 끝까지 읽어 sha256과 바이트 수를 표준 출력에 찍는다."""
    digest = hashlib.sha256()
    total = 0
    while True:
        data = sys.stdin.buffer.read(BLOCK)
        if not data:
            break
        digest.update(data)
        total += len(data)
    sys.stdout.write(f"{digest.hexdigest()} {total}")
    return 0


def copy_hashing(source: IO[bytes], target: IO[bytes]) -> tuple[str, int]:
    digest = hashlib.sha256()
    total = 0
    while True:
        data = source.read(BLOCK)
        if not data:
            break
        digest.update(data)
        target.write(data)
        total += len(data)
    return digest.hexdigest(), total


def hash_stream(source: IO[bytes]) -> tuple[str, int]:
    digest = hashlib.sha256()
    total = 0
    while True:
        data = source.read(BLOCK)
        if not data:
            break
        digest.update(data)
        total += len(data)
    return digest.hexdigest(), total


def write_archive(path: Path, stream_blocks: int, out: Out) -> dict[str, tuple[str, int]]:
    """백업 파일 하나를 쓴다. 멤버 이름마다 (sha256, 바이트 수)를 돌려준다."""
    written: dict[str, tuple[str, int]] = {}
    manifest = json.dumps(
        {"format": 1, "product": "rag-engine", "release": "0.0.0", "schema_revision": "0006"},
        sort_keys=True,
    ).encode()
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
        archive.writestr("manifest.json", manifest)
        written["manifest.json"] = (hashlib.sha256(manifest).hexdigest(), len(manifest))

        child = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "--child-generate", str(stream_blocks)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if child.stdout is None or child.stderr is None:
            raise RuntimeError("자식 프로세스의 파이프가 없다")
        info = zipfile.ZipInfo("database.pgdump")
        with archive.open(info, "w", force_zip64=True) as member:
            received = copy_hashing(child.stdout, member)
        child_digest = child.stderr.read().decode()
        code = child.wait()
        out.line(f"child_generate exit={code} blocks={stream_blocks}")
        out.line(f"child_sha256={child_digest}")
        out.line(f"received_sha256={received[0]} bytes={received[1]}")
        out.line(f"child_and_received_equal={child_digest == received[0]}")
        written["database.pgdump"] = received

        for name, index in (
            (
                "blobs/0193a6c0-0000-7000-8000-000000000001/0193a6c0-0000-7000-8000-00000000000a",
                900,
            ),
            (
                "blobs/0193a6c0-0000-7000-8000-000000000002/0193a6c0-0000-7000-8000-00000000000b",
                901,
            ),
        ):
            data = block(index)[:300_000]
            with archive.open(zipfile.ZipInfo(name), "w", force_zip64=True) as member:
                member.write(data)
            written[name] = (hashlib.sha256(data).hexdigest(), len(data))

        sums = json.dumps(
            {name: {"sha256": digest, "bytes": size} for name, (digest, size) in written.items()},
            sort_keys=True,
        ).encode()
        archive.writestr("checksums.json", sums)
        written["checksums.json"] = (hashlib.sha256(sums).hexdigest(), len(sums))
    return written


def read_first_member(path: Path) -> tuple[str, bytes, int, int, int]:
    """목차를 읽지 않고 파일의 앞 `HEAD_LIMIT`바이트에서 첫 멤버를 얻는다."""
    with path.open("rb") as file:
        head = file.read(HEAD_LIMIT)
    fields = LOCAL_HEADER.unpack(head[: LOCAL_HEADER.size])
    signature, flags, method = fields[0], fields[2], fields[3]
    compressed, name_length, extra_length = fields[7], fields[9], fields[10]
    if signature != 0x04034B50:
        raise ValueError(f"zip 멤버의 머리가 아니다: {signature:#x}")
    name_end = LOCAL_HEADER.size + name_length
    name = head[LOCAL_HEADER.size : name_end].decode("utf-8")
    start = name_end + extra_length
    return name, head[start : start + compressed], flags, method, compressed


def local_header_fields(path: Path, offset: int) -> tuple[int, int, int, int]:
    """멤버의 머리에 적힌 (깃발, 압축 크기, 원래 크기, 머리 전체 길이)."""
    with path.open("rb") as file:
        file.seek(offset)
        raw = file.read(LOCAL_HEADER.size)
    fields = LOCAL_HEADER.unpack(raw)
    return fields[2], fields[7], fields[8], LOCAL_HEADER.size + fields[9] + fields[10]


def try_open(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as archive:
            return f"opened members={len(archive.namelist())}"
    except zipfile.BadZipFile as error:
        return f"BadZipFile: {error}"


def section_small(work: Path, out: Out) -> None:
    path = work / "small.backup"
    out.line("== 1. 쓰기(흐름 37MiB)")
    started = time.perf_counter()
    written = write_archive(path, SMALL_STREAM_BLOCKS, out)
    out.line(f"write_seconds={time.perf_counter() - started:.2f}")
    out.line(f"file_bytes={path.stat().st_size}")
    payload = sum(size for _, size in written.values())
    out.line(f"payload_bytes={payload} overhead_bytes={path.stat().st_size - payload}")

    out.line()
    out.line("== 2. 읽기")
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        out.line(f"order_equal={names == list(written)}")
        for position, name in enumerate(names):
            info = archive.getinfo(name)
            with archive.open(name) as member:
                digest, size = hash_stream(member)
            flags, header_compressed, header_size, _ = local_header_fields(path, info.header_offset)
            short = name if len(name) < 30 else name[:14] + "…" + name[-12:]
            out.line(
                f"member[{position}] {short} bytes={size} compress_type={info.compress_type}"
                f" sha_equal={(digest, size) == written[name]}"
                f" header_flags={flags:#06x} header_sizes={header_compressed}/{header_size}"
            )
        hasher = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "--child-hash"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
        if hasher.stdin is None or hasher.stdout is None:
            raise RuntimeError("자식 프로세스의 파이프가 없다")
        with archive.open("database.pgdump") as member:
            shutil.copyfileobj(member, hasher.stdin, BLOCK)
        hasher.stdin.close()
        answer = hasher.stdout.read().decode()
        out.line(f"child_hash exit={hasher.wait()}")
        expected = written["database.pgdump"]
        out.line(f"piped_to_child_equal={answer == f'{expected[0]} {expected[1]}'}")

    out.line()
    out.line("== 3. 앞머리만 읽기(앞 65536바이트, 목차 없이)")
    name, data, flags, method, compressed = read_first_member(path)
    out.line(f"first_member_name={name} flags={flags:#06x} method={method} bytes={compressed}")
    out.line(f"first_member_sha_equal={hashlib.sha256(data).hexdigest() == written[name][0]}")
    out.line(f"first_member_json={json.loads(data)}")

    out.line()
    out.line("== 4. 덜 된 파일")
    size = path.stat().st_size
    for label, keep in (("끝 100바이트를 뗀 사본", size - 100), ("가운데서 끊긴 사본", size // 2)):
        cut = work / "cut.backup"
        with path.open("rb") as source, cut.open("wb") as target:
            target.write(source.read(keep))
        out.line(f"{label}: bytes={keep} zipfile={try_open(cut)}")
        head_name, head_data, _, _, _ = read_first_member(cut)
        out.line(
            f"{label}: 앞머리 읽기 name={head_name}"
            f" sha_equal={hashlib.sha256(head_data).hexdigest() == written[head_name][0]}"
        )
    out.line(f"온전한 파일: bytes={size} zipfile={try_open(path)}")

    out.line()
    out.line("== 5. 속이 바뀐 파일")
    flipped = work / "flipped.backup"
    shutil.copyfile(path, flipped)
    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo("database.pgdump")
    _, _, _, header_length = local_header_fields(path, info.header_offset)
    target_offset = info.header_offset + header_length + 5 * BLOCK + 123
    with flipped.open("r+b") as file:
        file.seek(target_offset)
        original = file.read(1)
        file.seek(target_offset)
        file.write(bytes([original[0] ^ 0x01]))
    out.line(f"flipped_offset={target_offset} zipfile={try_open(flipped)}")
    with zipfile.ZipFile(flipped) as archive:
        try:
            with archive.open("database.pgdump") as member:
                digest, size_read = hash_stream(member)
            out.line(
                f"read_ok bytes={size_read} sha_equal={digest == written['database.pgdump'][0]}"
            )
        except zipfile.BadZipFile as error:
            out.line(f"read BadZipFile: {error}")
        with archive.open("manifest.json") as member:
            out.line(
                f"other_member_read_ok={hash_stream(member)[0] == written['manifest.json'][0]}"
            )

    out.line()
    out.line("== 6. 멤버 이름")
    odd = work / "odd.backup"
    odd_names = ["manifest.json", "blobs/../../etc/passwd", "/abs/path", "blobs\\win\\style"]
    with zipfile.ZipFile(odd, "w", compression=zipfile.ZIP_STORED) as archive:
        for odd_name in odd_names:
            with archive.open(zipfile.ZipInfo(odd_name), "w") as member:
                member.write(b"x")
    with zipfile.ZipFile(odd) as archive:
        out.line(f"written_names={odd_names}")
        out.line(f"namelist={archive.namelist()}")
        with archive.open(archive.namelist()[1]) as member:
            out.line(f"open_and_read_bytes={len(member.read())}")
    out.line(f"work_dir_entries_after_read={sorted(p.name for p in work.iterdir())}")


def section_big(work: Path, out: Out) -> None:
    out.line()
    out.line("== 7. 4GiB를 넘는 멤버(흐름 4608MiB)")
    free = shutil.disk_usage(work).free
    out.line(f"free_bytes_before={free}")
    path = work / "big.backup"
    started = time.perf_counter()
    written = write_archive(path, BIG_STREAM_BLOCKS, out)
    out.line(f"write_seconds={time.perf_counter() - started:.1f}")
    out.line(f"file_bytes={path.stat().st_size} over_4GiB={path.stat().st_size > 4 * 1024**3}")
    started = time.perf_counter()
    out.line(f"zipfile={try_open(path)}")
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        out.line(f"order_equal={names == list(written)}")
        for position, name in enumerate(names):
            info = archive.getinfo(name)
            with archive.open(name) as member:
                digest, size = hash_stream(member)
            short = name if len(name) < 30 else name[:14] + "…" + name[-12:]
            out.line(
                f"member[{position}] {short} bytes={size} header_offset={info.header_offset}"
                f" sha_equal={(digest, size) == written[name]}"
            )
    out.line(f"read_seconds={time.perf_counter() - started:.1f}")
    name, data, _, _, _ = read_first_member(path)
    out.line(
        f"앞머리 읽기 name={name} sha_equal={hashlib.sha256(data).hexdigest() == written[name][0]}"
    )
    cut = work / "big-cut.backup"
    keep = 4 * 1024**3 + 12345
    with path.open("rb") as source, cut.open("wb") as target:
        remaining = keep
        while remaining > 0:
            data_block = source.read(min(BLOCK, remaining))
            target.write(data_block)
            remaining -= len(data_block)
    out.line(f"가운데서 끊긴 사본: bytes={keep} zipfile={try_open(cut)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--work", type=Path, default=None, help="작업 폴더의 부모. 없으면 시스템 임시 폴더"
    )
    parser.add_argument(
        "--big", action="store_true", help="4GiB를 넘는 멤버도 잰다(디스크 10GiB쯤)"
    )
    parser.add_argument("--child-generate", type=int, default=None)
    parser.add_argument("--child-hash", action="store_true")
    args = parser.parse_args()
    if args.child_generate is not None:
        return child_generate(args.child_generate)
    if args.child_hash:
        return child_hash()

    parent: Path | None = args.work
    if parent is not None:
        parent.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix="rag-zip-probe-", dir=parent))
    out = Out(HERE / "run_out.txt")
    try:
        out.line("== 0. 버전")
        out.line(f"started_at={datetime.now(UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}")
        out.line(
            f"python={platform.python_version()} implementation={platform.python_implementation()}"
        )
        out.line(f"platform={platform.platform()}")
        out.line(f"big={args.big} os_name={os.name}")
        out.line()
        section_small(work, out)
        if args.big:
            section_big(work, out)
        out.line()
        out.line("== 끝")
    finally:
        shutil.rmtree(work, ignore_errors=True)
        out.line(f"work_dir_removed={not work.exists()}")
        out.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
