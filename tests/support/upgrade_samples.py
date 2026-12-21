"""업그레이드 견본(`tests/upgrade/samples/<릴리스 번호>/`)을 읽고 시험 데이터베이스와 파일 저장소에
넣는 도우미(backup-upgrade 티켓 15, 명세 "Testing Decisions").

견본 폴더 하나는 옛 릴리스의 설치가 만든 데이터다.

- `database.dump`: 그 설치의 데이터베이스를 `pg_dump -Fc`로 뜬 파일. 역할 `rag`의 것이다.
- `data/`: 그 설치의 파일 저장소(`RAG_DATA_DIR`)의 내용. 원본이 `blobs/` 아래에 든다.
- `queries.json`: 질의마다 글, 그 설치의 임베딩 서버가 낸 벡터, 그 설치가 낸 조각의 차례.
- `expectations.json`: 지금 코드가 그 데이터를 읽은 결과. `migrate`가 찍는 줄과 `reindex_reasons`.
- `README.md`: 만든 방법과 견본을 더하는 규칙.

덤프는 복원 명령과 같은 꼴(`pg_restore --no-owner`)로 넣는다. 시험 데이터베이스의 역할은
`rag_test`라 주인 표시를 빼지 않으면 넣기가 실패한다(프로브 `cross-role-restore`). 도구는 테스트
데이터베이스 컨테이너 안에서 띄운다(`tests/support/pg_container_tools.py`).

시험은 임베딩 서버 없이 돈다. 검색의 임베딩 포트에는 질의 파일의 벡터를 돌려주는 `VectorEmbedder`를
끼운다.
"""

import shutil
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict
from tests.support.database_snapshot import CONTAINER_PREFIX

from rag_engine.adapters.pg_tools import PgTools

SAMPLES_DIR: Final = Path(__file__).resolve().parents[1] / "upgrade" / "samples"
README: Final = "README.md"
QUERIES: Final = "queries.json"
EXPECTATIONS: Final = "expectations.json"
DUMP: Final = "database.dump"
DATA: Final = "data"


class _Frozen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ExpectedChunk(_Frozen):
    """그 설치가 낸 조각. 원천 이름, 문서 키, 조각 글의 sha256이다."""

    source: str
    key: str
    text_sha256: str


class QueryEntry(_Frozen):
    text: str
    vector: tuple[float, ...]
    expected: tuple[ExpectedChunk, ...]


class QueriesFile(_Frozen):
    embedding_model: str
    dimensions: int
    queries: tuple[QueryEntry, ...]


class ExpectationsFile(_Frozen):
    """지금 코드가 견본을 읽은 결과. 색인 버전의 요소(조각 나누기의 구현, 낱말 분석기, 색인의
    형식)를 바꾸는 PR이 모든 견본의 이 파일을 함께 고친다."""

    migrate_lines: tuple[str, ...]
    reindex_reasons: Mapping[str, tuple[str, ...]]


def sample_folders(samples_dir: Path = SAMPLES_DIR) -> list[Path]:
    """견본 폴더를 이름 차례로 낸다. 폴더가 없으면 빈 목록이다."""
    if not samples_dir.is_dir():
        return []
    return sorted(entry for entry in samples_dir.iterdir() if entry.is_dir())


def sample_problems(samples_dir: Path = SAMPLES_DIR) -> list[str]:
    """견본 폴더마다 `README.md`와 질의 파일이 있는지 본다. 빠진 것을 `폴더/파일`로 낸다."""
    return [
        f"{folder.name}/{name}"
        for folder in sample_folders(samples_dir)
        for name in (README, QUERIES)
        if not (folder / name).is_file()
    ]


def load_queries(folder: Path) -> QueriesFile:
    return QueriesFile.model_validate_json((folder / QUERIES).read_bytes())


def load_expectations(folder: Path) -> ExpectationsFile:
    return ExpectationsFile.model_validate_json((folder / EXPECTATIONS).read_bytes())


def restore_dump(folder: Path, database_url: str) -> None:
    """견본의 덤프를 빈 데이터베이스에 복원과 같은 꼴로 넣는다."""
    PgTools(database_url, prefix=CONTAINER_PREFIX).restore([(folder / DUMP).read_bytes()])


def place_originals(folder: Path, data_dir: Path) -> None:
    """견본의 원본 폴더를 파일 저장소(`RAG_DATA_DIR`)에 놓는다."""
    shutil.copytree(folder / DATA, data_dir, dirs_exist_ok=True)


class VectorEmbedder:
    """질의 글마다 견본이 적어 둔 벡터를 돌려주는 임베딩 포트. 적어 두지 않은 글이 오면
    `KeyError`다(시험이 모르는 질의를 보냈다는 뜻이다)."""

    def __init__(self, queries: QueriesFile) -> None:
        self._vectors = {entry.text: entry.vector for entry in queries.queries}

    async def embed(self, texts: Sequence[str]) -> list[tuple[float, ...]]:
        return [self._vectors[text] for text in texts]

    async def count_tokens(self, texts: Sequence[str]) -> list[int]:
        raise AssertionError("검색은 질의를 임베딩만 한다")

    async def special_token_count(self) -> int:
        raise AssertionError("검색은 질의를 임베딩만 한다")

    async def token_spans(self, text: str) -> list[tuple[int, int]]:
        raise AssertionError("검색은 질의를 임베딩만 한다")
