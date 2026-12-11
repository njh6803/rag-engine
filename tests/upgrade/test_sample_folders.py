"""업그레이드 견본 폴더의 저장소 상태 시험(backup-upgrade 티켓 15, 명세 "Testing Decisions").

견본 폴더(`tests/upgrade/samples/<릴리스 번호>/`)마다 만든 방법을 적은 `README.md`와 질의 파일이
있는지 본다. 이 저장소가 지금 통과함을 재는 시험과, 빠뜨림을 잡는 변이 시험을 하나씩 둔다. 훑은
범위가 비면 실패한다. 경로를 잘못 가리키면 빠뜨림 0으로 조용히 초록이기 때문이다.
"""

from pathlib import Path

from tests.support.upgrade_samples import (
    QUERIES,
    README,
    SAMPLES_DIR,
    load_queries,
    sample_folders,
    sample_problems,
)


def _folder(samples: Path, name: str, *files: str) -> None:
    (samples / name).mkdir(parents=True)
    for file in files:
        (samples / name / file).write_text("x", encoding="utf-8")


def test_이_저장소의_견본_폴더는_모두_README와_질의_파일을_갖는다() -> None:
    folders = sample_folders()

    assert folders, f"훑은 견본 폴더가 하나도 없다: {SAMPLES_DIR}"
    assert sample_problems() == []


def test_README나_질의_파일이_빠진_견본_폴더를_잡는다(tmp_path: Path) -> None:
    _folder(tmp_path, "0.1.0", README, QUERIES)
    _folder(tmp_path, "0.2.0", QUERIES)
    _folder(tmp_path, "0.3.0", README)
    _folder(tmp_path, "0.4.0")

    assert sample_problems(tmp_path) == [
        f"0.2.0/{README}",
        f"0.3.0/{QUERIES}",
        f"0.4.0/{README}",
        f"0.4.0/{QUERIES}",
    ]


def test_이_저장소의_견본_질의_파일은_벡터_길이가_차원과_같고_질의마다_기대가_있다() -> None:
    for folder in sample_folders():
        queries = load_queries(folder)

        assert queries.queries, folder.name
        for query in queries.queries:
            assert len(query.vector) == queries.dimensions, (folder.name, query.text)
            assert query.expected, (folder.name, query.text)
