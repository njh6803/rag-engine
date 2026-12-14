"""릴리스 정보의 관리 API(diag-bundle 명세 "관리 API", "권한", 스토리 2, 31). 경로의 `v1`이 버전이다
(원칙 VII).

`GET /api/v1/admin/release`는 `rag-engine --version`이 찍는 것과 같은 릴리스 번호와 계약마다의
버전을 같은 차례로 낸다. 묶음 폴더를 보지 않으므로 실패 응답이 없다. 시스템 관리자의 쿠키 요청만
지난다(`manage_system`. 토큰 요청은 403이다).
"""

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from rag_engine.server.api_version import API_VERSION
from rag_engine.server.release_info import ReleaseInfo, read_release_info


class ContractVersionResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str = Field(description="계약의 이름. `rag-engine --version`이 찍는 한국어 이름 그대로다")
    version: str


class ReleaseInfoResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    release: str = Field(description="릴리스 번호의 글")
    contracts: list[ContractVersionResponse] = Field(
        description="계약마다의 이름과 버전. `rag-engine --version`이 찍는 차례와 같다"
    )

    @staticmethod
    def of(info: ReleaseInfo) -> "ReleaseInfoResponse":
        return ReleaseInfoResponse(
            release=info.release,
            contracts=[
                ContractVersionResponse(name=contract.name, version=contract.version)
                for contract in info.contracts
            ],
        )


def build_admin_release_router() -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.get("/release", operation_id="get_release_info")
    async def release_info() -> ReleaseInfoResponse:
        return ReleaseInfoResponse.of(read_release_info())

    return router
