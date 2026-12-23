"""복원이 백업 파일을 믿기 전에 대 보는 규칙의 꼴(backup-upgrade 티켓 07).

원천은 명세의 "복원"(확인 2~5)과 "복원이 데이터에 손대는 것"이다. 이 모듈은 파일 시스템도 zip도
모른다. 이름과 글과 번호만 본다.
"""

import json

import pytest

from rag_engine.domain.backup_restore import (
    MIN_RESTORE_REVISION,
    RevisionVerdict,
    backup_is_newer_release,
    is_blob_member,
    is_known_member,
    judge_revision,
    parse_checksums,
)

DOC = "11111111-1111-1111-1111-111111111111"
BLOB = "aaaaaaaa-0000-0000-0000-000000000001"


@pytest.mark.parametrize(
    "name",
    ["manifest.json", "database.pgdump", "checksums.json", f"blobs/{DOC}/{BLOB}"],
)
def test_아는_멤버_이름이다(name: str) -> None:
    assert is_known_member(name)


@pytest.mark.parametrize(
    "name",
    [
        "../manifest.json",
        "/etc/passwd",
        "manifest.json ",
        "Manifest.json",
        "database.pgdump\n",
        "blobs/../../x",
        f"blobs/{DOC}",
        f"blobs/{DOC}/{BLOB}/extra",
        f"blobs/{DOC}/{BLOB}\n",
        f"blobs/{DOC}/{BLOB.upper()}",
        f"blobs/{DOC}/..",
        f"blobs\\{DOC}\\{BLOB}",
        f"blobs//{BLOB}",
        "notes.txt",
        "",
    ],
)
def test_꼴에_맞지_않는_멤버_이름은_모른다(name: str) -> None:
    assert not is_known_member(name)


def test_원본_멤버는_blobs_아래의_두_UUID_꼴만이다() -> None:
    assert is_blob_member(f"blobs/{DOC}/{BLOB}")
    assert not is_blob_member("manifest.json")
    assert not is_blob_member(f"blobs/{DOC}/{BLOB}\n")


@pytest.mark.parametrize(
    ("backup", "server", "newer"),
    [
        ("0.2.0", "0.1.0", True),
        ("0.1.1", "0.1.0", True),
        ("1.0.0", "0.9.9", True),
        ("0.1.0", "0.1.0", False),
        ("0.1.0", "0.2.0", False),
        ("0.10.0", "0.9.0", True),
        # 같은 X.Y.Z에서는 출시 후보가 정식 릴리스보다 옛것이다.
        ("0.1.0", "0.1.0-rc.3", True),
        ("0.1.0-rc.3", "0.1.0", False),
        ("0.1.0-rc.4", "0.1.0-rc.3", True),
        ("0.1.0-rc.10", "0.1.0-rc.9", True),
        ("0.1.0-rc.3", "0.1.0-rc.3", False),
        # 패키지 정보가 정규화한 꼴(PEP 440)도 같은 번호로 읽는다.
        ("0.1.0rc4", "0.1.0-rc.3", True),
        ("0.1.0rc3", "0.1.0-rc.3", False),
        # 개발 체크아웃의 번호는 견주지 않는다.
        ("9.9.9", "0.0.0", False),
        ("0.0.0", "0.1.0", False),
        ("0.0.0", "0.0.0", False),
    ],
)
def test_릴리스_번호를_수로_견준다(backup: str, server: str, *, newer: bool) -> None:
    assert backup_is_newer_release(backup, server) is newer


@pytest.mark.parametrize("backup", ["", "abc", "1.2", "1.2.3.4", "v1.2.3", "1.2.3-beta"])
def test_백업의_릴리스_번호가_꼴에_맞지_않으면_견줄_수_없다(backup: str) -> None:
    with pytest.raises(ValueError, match="릴리스 번호"):
        backup_is_newer_release(backup, "0.1.0")


def test_이_서버의_번호가_꼴에_맞지_않으면_견주지_않는다() -> None:
    assert backup_is_newer_release("9.9.9", "dev-build") is False


CHAIN = ["0001", "0002", "0003", "0004", "0005", "0006", "0007", "0008", "0009"]


def test_사슬에_있고_예약_표를_만드는_번호_이후면_받는다() -> None:
    assert MIN_RESTORE_REVISION == "0007"
    assert judge_revision("0007", CHAIN) is RevisionVerdict.OK
    assert judge_revision("0008", CHAIN) is RevisionVerdict.OK


def test_예약_표보다_앞선_번호는_백업_명령이_없던_릴리스의_것이다() -> None:
    assert judge_revision("0006", CHAIN) is RevisionVerdict.BEFORE_BACKUPS
    assert judge_revision("0001", CHAIN) is RevisionVerdict.BEFORE_BACKUPS


def test_사슬에_없는_번호는_모른다() -> None:
    assert judge_revision("0099", CHAIN) is RevisionVerdict.UNKNOWN
    assert judge_revision("", CHAIN) is RevisionVerdict.UNKNOWN


def _checksums(**overrides: object) -> bytes:
    body: dict[str, object] = {
        "finished_at": "2026-12-06T17:00:01Z",
        "members": [
            {"name": "manifest.json", "sha256": "a" * 64, "bytes": 85},
            {"name": "database.pgdump", "sha256": "b" * 64, "bytes": 1234},
        ],
    }
    body.update(overrides)
    return json.dumps(body).encode()


def test_확인값_파일을_멤버_이름으로_찾을_수_있게_읽는다() -> None:
    parsed = parse_checksums(_checksums())

    assert parsed.members["manifest.json"].sha256 == "a" * 64
    assert parsed.members["manifest.json"].size == 85
    assert parsed.members["database.pgdump"].size == 1234
    assert list(parsed.members) == ["manifest.json", "database.pgdump"]


@pytest.mark.parametrize(
    "data",
    [
        b"not json",
        b"[]",
        _checksums(members="x"),
        _checksums(members=[{"name": "manifest.json", "sha256": "a" * 64}]),
        _checksums(members=[{"name": "manifest.json", "sha256": 5, "bytes": 1}]),
        _checksums(members=[{"name": "manifest.json", "sha256": "a" * 64, "bytes": True}]),
        _checksums(members=[{"name": "manifest.json", "sha256": "a" * 64, "bytes": -1}]),
        _checksums(
            members=[
                {"name": "manifest.json", "sha256": "a" * 64, "bytes": 1},
                {"name": "manifest.json", "sha256": "a" * 64, "bytes": 1},
            ]
        ),
        pytest.param(b"[" * 100000, id="너무-깊게-겹친-글"),
    ],
)
def test_꼴이_틀린_확인값_파일은_거절한다(data: bytes) -> None:
    with pytest.raises(ValueError, match="확인값"):
        parse_checksums(data)
