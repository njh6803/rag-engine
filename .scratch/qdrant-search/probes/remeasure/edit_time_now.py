"""조각 3,000개인 문서를 고치는 시간을 다시 잰다(qdrant-search 24).

티켓 13의 `edit/edit_time.py`를 그대로 돌린다. 그 스크립트가 준비에서 부르는
`create_version_index`는 티켓 19가 검색 색인과 함께 지운 메서드라, 아무것도 하지 않는 것으로 바꿔
끼운다.

쓰는 법: edit_time_now.py
환경 변수는 `edit/edit_time.py`와 같다(PROBE_POSTGRES_URL, PROBE_QDRANT_URL, PROBE_QDRANT_API_KEY).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "edit"))

import edit_time

from rag_engine.adapters.postgres.vector_index import PostgresVectorIndex

# 티켓 19가 지운 메서드의 이름.
_REMOVED = "create_version_index"


async def _nothing(self: PostgresVectorIndex, version: object) -> None:
    del self, version


def main() -> None:
    setattr(PostgresVectorIndex, _REMOVED, _nothing)
    edit_time.main()


if __name__ == "__main__":
    main()
