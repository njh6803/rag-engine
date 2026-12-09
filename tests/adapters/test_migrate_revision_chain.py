"""이 체크아웃이 올리는 마이그레이션 번호의 사슬(backup-upgrade 티켓 07).

복원은 백업의 모양 번호가 이 서버의 사슬에 있는지(없으면 더 새 릴리스의 백업이다)와 예약 표를
만드는 번호 이후인지를 가린다. 번호는 데이터베이스에 묻지 않고 마이그레이션 파일에서 읽는다.
"""

from pathlib import Path

from rag_engine.adapters.postgres.migrate import MIGRATIONS_DIRECTORY, head_revision, revision_chain


def test_사슬은_오래된_것부터_머리까지_차례로_모든_번호를_낸다() -> None:
    chain = revision_chain()

    assert chain[0] == "0001"
    assert chain[-1] == head_revision()
    assert chain == sorted(chain)
    assert len(set(chain)) == len(chain)


def test_사슬의_번호는_마이그레이션_파일과_하나씩_맞는다() -> None:
    files = sorted(
        path.name.split("_", maxsplit=1)[0]
        for path in Path(MIGRATIONS_DIRECTORY, "versions").glob("[0-9]*.py")
    )

    assert revision_chain() == files
