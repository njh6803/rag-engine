"""릴리스 번호와 계약마다의 버전을 짓는 서버 층의 함수(diag-bundle 티켓 02, 명세 "층과 의존성").

`rag-engine --version`과 릴리스 정보 경로가 같은 함수를 부른다. 데이터베이스 없이 돈다. 지금 값을
글자로 고정하는 시험은 `tests/test_version_command.py`가 이미 하므로 여기서는 되풀이하지 않는다.
"""

from rag_engine.adapters.index_elements import SCHEMA_VERSION
from rag_engine.domain.connectors import CONNECTOR_INTERFACE_VERSION
from rag_engine.domain.parsing import PARSER_INTERFACE_VERSION
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.release_info import (
    ContractVersion,
    ReleaseInfo,
    read_release_info,
    version_lines,
)
from rag_engine.server.tool_models import FORMAT_VERSION


def test_릴리스_번호는_설치된_패키지의_번호다(marker_release_number: str) -> None:
    assert read_release_info().release == marker_release_number


def test_계약은_이름과_값의_짝으로_정해_둔_차례대로_나온다() -> None:
    assert read_release_info().contracts == (
        ContractVersion("검색 도구의 형식", FORMAT_VERSION),
        ContractVersion("수집 API와 관리 API의 경로", API_VERSION),
        ContractVersion("파서 인터페이스", PARSER_INTERFACE_VERSION),
        ContractVersion("커넥터 인터페이스", CONNECTOR_INTERFACE_VERSION),
        ContractVersion("색인 형식의 스키마", str(SCHEMA_VERSION)),
    )


def test_줄은_첫_줄이_릴리스_번호이고_이어서_계약마다_이름과_값을_한_칸_띄워_적는다() -> None:
    info = ReleaseInfo(
        "1.2.3", (ContractVersion("가나 형식", "1.0.0"), ContractVersion("다라", "v2"))
    )

    assert version_lines(info) == ["rag-engine 1.2.3", "가나 형식 1.0.0", "다라 v2"]
