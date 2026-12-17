"""릴리스 번호와 계약마다의 버전을 짓는 곳(diag-bundle 명세 "층과 의존성").

`rag-engine --version`이 찍는 줄과 `GET /api/v1/admin/release`의 응답이 같은 값과 차례를 갖도록 둘이
이 모듈의 함수를 부른다. 서버 층에 두는 까닭은 계약 둘(관리 API의 경로 버전, 검색 도구의 형식
버전)이 서버 층에서 정해지기 때문이다. 응용 층과 도메인 층은 서버 층을 import하지 못한다.

계약의 이름은 사람이 읽는 한국어이고 릴리스 노트의 "계약 버전" 절이 그대로 옮긴다. 싣는 것은 원칙
VII이 드는 계약 가운데 버전을 정한 코드가 있는 다섯이다. 변환 인터페이스는 버전을 정한 코드가 아직
없어 싣지 않는다. 계약에 버전이 더 붙으면 `read_release_info`의 목록에 한 줄을 더한다.
"""

from dataclasses import dataclass

from rag_engine.adapters.index_elements import SCHEMA_VERSION
from rag_engine.adapters.release_number import release_number
from rag_engine.domain.connectors import CONNECTOR_INTERFACE_VERSION
from rag_engine.domain.parsing import PARSER_INTERFACE_VERSION
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.tool_models import FORMAT_VERSION


@dataclass(frozen=True, slots=True)
class ContractVersion:
    """계약 하나의 이름과 지금 버전. 버전은 계약마다 꼴이 달라(semver, `v1`, 정수) 글로 둔다."""

    name: str
    version: str


@dataclass(frozen=True, slots=True)
class ReleaseInfo:
    release: str
    contracts: tuple[ContractVersion, ...]


def read_release_info() -> ReleaseInfo:
    """설치된 패키지의 릴리스 번호와, 계약마다의 이름과 그 계약을 정한 코드의 값을 정해 둔 차례로
    낸다. 필수 설정을 읽지 않는다(`--version`이 설정 없는 이미지에서도 돌아야 한다)."""
    return ReleaseInfo(
        release=release_number(),
        contracts=(
            ContractVersion("검색 도구의 형식", FORMAT_VERSION),
            ContractVersion("수집 API와 관리 API의 경로", API_VERSION),
            ContractVersion("파서 인터페이스", PARSER_INTERFACE_VERSION),
            ContractVersion("커넥터 인터페이스", CONNECTOR_INTERFACE_VERSION),
            ContractVersion("색인 형식의 스키마", str(SCHEMA_VERSION)),
        ),
    )


def version_lines(info: ReleaseInfo) -> list[str]:
    """`--version`이 찍는 줄. 첫 줄이 `rag-engine <릴리스 번호>`이고, 이어서 계약마다
    `<계약의 이름> <버전>`을 한 줄씩 적는다."""
    return [
        f"rag-engine {info.release}",
        *(f"{contract.name} {contract.version}" for contract in info.contracts),
    ]
