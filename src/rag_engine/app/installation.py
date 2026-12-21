"""설치가 정하는 값의 조회(group-kb 명세 "관리 API"의 `installation`).

지식베이스의 목록과 하나의 응답이 함께 싣는다. 화면의 "설치가 정하는 것" 절과 생성 창이 이 값을
쓴다. 임베딩 모델과 차원은 기본 지식베이스에 적힌 값이다. 준비 명령이 모든 지식베이스의 그 값을
설정 파일의 값으로 맞추므로 기본 지식베이스의 값이 곧 설치의 값이다. 리랭커 서버가 있는지와 그
모델은 서버가 읽는 설정에서 오고, 청킹 처음 값과 고를 수 있는 전략은 제품이 정한 값이다.
"""

from dataclasses import dataclass

from rag_engine.domain.entities import ChunkingConfig
from rag_engine.domain.knowledge_base_rules import CHUNKING_STRATEGIES, DEFAULT_CHUNKING
from rag_engine.domain.ports import UnitOfWork


@dataclass(frozen=True, slots=True)
class RerankerServer:
    """서버가 읽는 설정의 리랭커 서버. 주소가 있으면 설치에 리랭커 서버가 있는 것이다."""

    url: str | None
    model: str | None

    @property
    def installed(self) -> bool:
        return self.url is not None


@dataclass(frozen=True, slots=True)
class Installation:
    embedding_model: str
    embedding_dimensions: int
    reranker_installed: bool
    reranker_model: str | None
    default_chunking: ChunkingConfig
    chunking_strategies: tuple[str, ...]


async def read_installation(unit_of_work: UnitOfWork, reranker: RerankerServer) -> Installation:
    async with unit_of_work.begin() as transaction:
        default = await transaction.catalog.get_default_knowledge_base()
    if default is None:
        raise RuntimeError("기본 지식베이스가 없다")
    return Installation(
        embedding_model=default.embedding_model,
        embedding_dimensions=default.embedding_dimensions,
        reranker_installed=reranker.installed,
        reranker_model=reranker.model if reranker.installed else None,
        default_chunking=DEFAULT_CHUNKING,
        chunking_strategies=CHUNKING_STRATEGIES,
    )
