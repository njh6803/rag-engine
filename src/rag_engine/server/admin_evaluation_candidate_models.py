"""빠진 정답 후보의 관리 API 요청과 응답 모델(eval-screen 티켓 25, 명세 "빠진 정답 후보")."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.evaluation_candidates import CandidateView
from rag_engine.domain.evaluation_queries import EvidenceKind, ExpectedEvidence, QueryStyle
from rag_engine.server.admin_evaluation_run_models import RunStarterResponse
from rag_engine.server.admin_models import UtcTime


class PassageCandidateEvidenceRequest(BaseModel):
    """후보를 글귀로 추가한다."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["passage"]
    passage: Annotated[
        str,
        Field(
            description="그 조각의 글과 지금의 문서에 모두 있어야 하는 글귀. 앞뒤 공백을 떼고 1자 "
            "이상 2,000자 이하다"
        ),
    ]


class DocumentCandidateEvidenceRequest(BaseModel):
    """후보를 문서만으로 추가한다."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["document"]


type CandidateEvidenceRequest = Annotated[
    PassageCandidateEvidenceRequest | DocumentCandidateEvidenceRequest,
    Field(discriminator="kind"),
]


class CandidateEvidenceResponse(BaseModel):
    """후보의 질의에 지금 있는 기대 근거 하나."""

    model_config = ConfigDict(frozen=True)

    kind: EvidenceKind = Field(description="정하는 방식")
    source: str = Field(description="문서를 가진 원천의 이름")
    key: str = Field(description="그 원천 안의 문서 키")
    passage: str | None = Field(description="글귀. 글귀 방식이 아니면 null")
    page: int | None = Field(description="쪽. 쪽 방식이 아니면 null")
    document_id: UUID | None = Field(
        description="그 원천의 그 키의 문서가 지금 있으면 그 UUID. 원천이나 문서가 삭제됐거나 "
        "없으면 null"
    )

    @staticmethod
    def of(evidence: ExpectedEvidence, document_id: UUID | None) -> "CandidateEvidenceResponse":
        return CandidateEvidenceResponse(
            kind=evidence.kind,
            source=evidence.source,
            key=evidence.key,
            passage=evidence.passage,
            page=evidence.page,
            document_id=document_id,
        )


class CandidateAdditionResponse(BaseModel):
    """기대 근거에 추가한 기록. 뒤에 세트에서 그 기대 근거를 지워도 남는다."""

    model_config = ConfigDict(frozen=True)

    at: UtcTime = Field(description="추가한 때(UTC)")
    by: RunStarterResponse = Field(description="추가한 사람이나 관리 토큰")


class EvaluationCandidateResponse(BaseModel):
    """빠진 정답 후보 하나. 그때 검색한 조각의 글을 담는다."""

    model_config = ConfigDict(frozen=True)

    id: UUID = Field(description="후보의 UUID. 기대 근거에 추가할 때 쓴다")
    run_query_id: UUID = Field(description="이 실행의 질의 UUID. 질의 하나를 읽을 때 쓴다")
    query: str = Field(description="시작할 때의 질의의 글")
    style: QueryStyle = Field(description="문체")
    tags: list[str] = Field(description="꼬리표")
    stage: Literal["rerank", "fused"] = Field(description="순위를 낸 마지막 단계")
    rank: int = Field(description="그 단계의 순위. 1부터 센다")
    source: str = Field(description="문서를 가진 원천의 이름")
    key: str = Field(description="그 원천 안의 문서 키")
    document_name: str = Field(description="평가할 때의 문서 이름")
    section: list[str] | None = Field(
        description="절 경로의 제목 글을 바깥에서 안쪽 순으로. 문서를 완전히 삭제해 비웠으면 null"
    )
    text: str | None = Field(
        description="그때의 조각 글. 문서를 완전히 삭제해 비웠으면 null이고 추가할 수 없다"
    )
    document_id: UUID | None = Field(
        description="평가할 때의 그 문서가 지금도 있으면 그 UUID. 삭제됐거나 없으면 null"
    )
    target_evidence: list[CandidateEvidenceResponse] | None = Field(
        description="지금 추가하면 기대 근거가 더해질 평가 세트 질의의 기대 근거. 그 질의를 찾지 "
        "못하거나 글이 바뀌었으면 null"
    )
    added: CandidateAdditionResponse | None = Field(
        description="기대 근거에 추가한 기록. 추가한 적이 없으면 null"
    )

    @staticmethod
    def of(view: CandidateView) -> "EvaluationCandidateResponse":
        candidate = view.candidate
        hit, query, added = candidate.hit, candidate.query, candidate.added
        return EvaluationCandidateResponse(
            id=candidate.hit_id,
            run_query_id=query.id,
            query=query.query,
            style=query.style,
            tags=list(query.tags),
            stage=candidate.stage,
            rank=candidate.rank,
            source=hit.source,
            key=hit.key,
            document_name=hit.document_name,
            section=None if hit.section is None else list(hit.section),
            text=hit.text,
            document_id=view.document_id,
            target_evidence=None
            if view.target is None
            else [
                CandidateEvidenceResponse.of(item, view.document_id_of(item.source, item.key))
                for item in view.target.evidence
            ],
            added=None
            if added is None
            else CandidateAdditionResponse(
                at=added.at,
                by=RunStarterResponse(kind=added.by.kind, name=added.by.name),
            ),
        )


class EvaluationCandidateListResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    evaluation_candidates: list[EvaluationCandidateResponse]
