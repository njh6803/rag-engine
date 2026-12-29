"""서버의 경로와 칸을 적은 계약 파일(`openapi.json`)의 내용을 만든다(admin 명세 "웹 워크스페이스").

화면의 API 코드는 저장소 뿌리에 커밋된 이 파일에서 만들어진다. 이 모듈은 실제 서버와 같은
조립(`assemble_app`)에서 계약을 뽑고, 파일에 적을 글을 정한다. 데이터베이스나 추론 서버에 닿지
않는다. 파일로 쓰는 일은 `tools/export_openapi.py`가, 파일이 서버와 같은지 보는 일은 파이썬 시험이
한다.

못 보는 것: 조립이 `configure_logging`으로 루트 로거의 핸들러를 하나 더하는 전역 부작용은 이 모듈이
막지 않는다. 같은 프로세스에서 서버를 따로 띄우는 호출자가 있으면 그 로그 설정이 바뀐다.
"""

import json
from pathlib import Path
from typing import Final

from rag_engine.adapters.settings import Settings
from rag_engine.server.app import RestAssembly, assemble_app

# 제품 번호 칸(`info.version`)에 싣는 고정 값이다. 제품 번호는 릴리스가 계산하는 것이라(ADR 0020) 그
# 칸에 실으면 파일이 릴리스마다 낡는다. 헌법 원칙 VII의 "계약 버전"과는 다른 말이다.
FIXED_PRODUCT_NUMBER: Final = "0.0.0"


def _contract_settings() -> Settings:
    """계약에 영향을 주는 설정을 고정한다. 환경 변수와 `.env`를 읽지 않아 어느 환경에서 내보내도
    같은 파일이 나온다. 주소는 닿지 않는 값이고 엔진은 연결을 늦게 연다."""
    return Settings(
        _env_file=None,
        _env_prefix="RAG_CONTRACT_UNUSED_",
        database_url="postgresql://contract:contract@127.0.0.1:1/contract",
        data_dir=Path("contract-data"),
        backup_dir=Path("contract-backups"),
        allowed_hosts=["localhost"],
        qdrant_url="http://127.0.0.1:1",
        qdrant_api_key="contract",
    )


def build_contract_assembly() -> RestAssembly:
    """실제 서버와 같은 조립이다. 미들웨어는 씌우지 않는다."""
    assembly = assemble_app(_contract_settings())
    assembly.app.version = FIXED_PRODUCT_NUMBER
    return assembly


def contract_document() -> dict[str, object]:
    return build_contract_assembly().app.openapi()


def render_contract() -> str:
    """`openapi.json`에 적을 글. 들여쓰기 둘, 한글은 그대로, 끝에 줄바꿈 하나다."""
    return json.dumps(contract_document(), ensure_ascii=False, indent=2) + "\n"
