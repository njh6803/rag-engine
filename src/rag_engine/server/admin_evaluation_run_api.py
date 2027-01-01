"""평가 실행의 관리 API(eval-screen 티켓 09, 10, 11, 12, 명세 "관리 API"). 관리자, 시스템 관리자,
관리 토큰이 부른다(`operate`). 평가는 MCP로 열지 않는다.

`POST /evaluation-runs`는 평가를 대기열에 넣고 202다. 작업자가 뒤에서 돌고, 진행은 실행을 다시 읽어
본다. `GET /evaluation-runs`는 최근에 요청한 것부터 내고 평가 세트, 지식베이스, 상태로 거른다.
`GET /evaluation-runs/{run_id}`는 그때의 조건, 상태, 진행, 끝났으면 지표를 낸다. 조각의 글은 싣지
않는다. `POST /evaluation-runs/{run_id}/cancel`은 대기 중이거나 도는 평가를 그 자리에서 취소하고,
`DELETE /evaluation-runs/{run_id}`는 끝난 실행 하나를 삭제한다.
`PUT /evaluation-runs/{run_id}/baseline`은 끝까지 돈 실행을 그 짝의 기준 실행으로 정한다. 실행
하나와 목록의 응답에는 기준 실행과 견준 오르내림이 붙는다.

`POST /evaluation-runs/{run_id}/judgment`는 끝까지 돈 실행에 LLM 관련성 판정을 걸고 202, `POST
…/judgment/cancel`은 대기 중이거나 도는 판정을 그 자리에서 취소한다. 판정의 상태와 진행과 숫자는
실행 하나의 응답에 실린다. 서버는 판정기를 부르지 않는다(작업자가 한다).

끝까지 돈 실행의 `GET …/{run_id}/queries`는 질의를 세트 안의 차례로 내고 결과, 문체, 꼬리표,
떨어진 곳으로 거르며 조각의 글은 싣지 않는다. `GET …/{run_id}/queries/{run_query_id}`는 질의
하나와 그때 검색한 조각의 글을 낸다.

`GET /evaluation-runs/{run_id}/candidates`는 판정이 끝난 실행의 빠진 정답 후보를 순위가 위인
것부터 내고 문체와 꼬리표로 거른다. `POST …/candidates/{hit_id}/evidence`는 후보 하나를 그 질의의
기대 근거에 글귀나 문서만으로 더한다(티켓 25). 조각의 글은 질의 하나를 읽는 경로와 후보의 두
경로에서만 나온다.
"""

from collections.abc import Callable
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from rag_engine.app.evaluation_candidates import (
    add_candidate_evidence,
    list_evaluation_candidates,
)
from rag_engine.app.evaluation_runs import (
    Rerank,
    StartRequest,
    cancel_evaluation,
    cancel_evaluation_judgment,
    delete_evaluation_run,
    get_evaluation_run,
    get_evaluation_run_query,
    list_evaluation_run_queries,
    list_evaluation_runs,
    set_evaluation_baseline,
    start_evaluation,
    start_evaluation_judgment,
)
from rag_engine.domain.evaluation_judgments import JudgeIdentity
from rag_engine.domain.evaluation_queries import EvidenceKind, QueryStyle, TagPresence
from rag_engine.domain.evaluation_runs import (
    RunFilter,
    RunOutcome,
    RunQueryFilter,
    RunStatus,
    Starter,
    StarterKind,
)
from rag_engine.domain.evaluation_scores import MissCause
from rag_engine.domain.ports import UnitOfWork
from rag_engine.server.admin_api import DEFAULT_LIMIT, After, Limit
from rag_engine.server.admin_evaluation_candidate_models import (
    CandidateEvidenceRequest,
    EvaluationCandidateListResponse,
    EvaluationCandidateResponse,
    PassageCandidateEvidenceRequest,
)
from rag_engine.server.admin_evaluation_run_models import (
    EvaluationRunDetailResponse,
    EvaluationRunListResponse,
    EvaluationRunQueryDetailResponse,
    EvaluationRunQueryListResponse,
    EvaluationRunQueryResponse,
    EvaluationRunResponse,
)
from rag_engine.server.api_version import API_VERSION
from rag_engine.server.principal import login_claims_of, token_of
from rag_engine.server.problems import (
    EvaluationInProgressProblem,
    EvidenceRefusedProblem,
    ProblemDetails,
    ValidationProblem,
)
from rag_engine.server.request_context import request_id_of

_START_PROBLEMS: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그런 평가 세트(`evaluation_set_not_found`)나 지식베이스"
        "(`knowledge_base_not_found`)가 없다",
    },
    409: {
        "model": ProblemDetails,
        "description": "평가 세트에 질의가 없거나(`evaluation_set_empty`) 지식베이스에 현재 색인 "
        "버전이 없다(`knowledge_base_not_indexed`). 판정까지 걸 때는 지식베이스가 LLM으로 "
        "내보내기를 허용하지 않거나(`llm_export_not_allowed`) 판정기가 설정되어 있지 않다"
        "(`judge_not_configured`)",
    },
    422: {
        "model": ValidationProblem | ProblemDetails,
        "description": "리랭크를 재려는데 설치에 리랭커 서버가 없거나(`reranker_not_installed`) "
        "입력이 올바르지 않다(`validation_error`)",
    },
}
_NOT_FOUND: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그런 평가 실행이 없다(`evaluation_run_not_found`)",
    }
}
_NOT_COMPLETED: dict[int | str, dict[str, object]] = {
    409: {
        "model": ProblemDetails,
        "description": "끝까지 돌지 않은 평가다(`evaluation_not_completed`)",
    }
}
_QUERY_NOT_FOUND: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그런 평가 실행이 없거나(`evaluation_run_not_found`) 그 실행에 그런 질의가 "
        "없다(`evaluation_query_not_found`)",
    }
}
_NOT_RUNNING: dict[int | str, dict[str, object]] = {
    409: {
        "model": ProblemDetails,
        "description": "끝났거나 이미 취소한 평가다(`evaluation_not_running`)",
    }
}
_JUDGMENT_PROBLEMS: dict[int | str, dict[str, object]] = {
    409: {
        "model": ProblemDetails,
        "description": "끝까지 돌지 않은 평가이거나(`evaluation_not_completed`), 지식베이스가 "
        "LLM으로 내보내기를 허용하지 않거나(`llm_export_not_allowed`), 판정기가 설정되어 있지 "
        "않거나(`judge_not_configured`), 대기 중이거나 도는 판정이 있다(`judgment_in_progress`)",
    }
}
_JUDGMENT_NOT_RUNNING: dict[int | str, dict[str, object]] = {
    409: {
        "model": ProblemDetails,
        "description": "대기 중이거나 도는 판정이 아니다(`judgment_not_running`)",
    }
}
_IN_PROGRESS: dict[int | str, dict[str, object]] = {
    409: {
        "model": EvaluationInProgressProblem,
        "description": "대기 중이거나 도는 평가다(`evaluation_in_progress`)",
    }
}


_CANDIDATE_PROBLEMS: dict[int | str, dict[str, object]] = {
    404: {
        "model": ProblemDetails,
        "description": "그런 평가 실행이 없거나(`evaluation_run_not_found`) 그 실행에 그런 빠진 "
        "정답 후보가 없다(`evaluation_candidate_not_found`)",
    },
    409: {
        "model": ProblemDetails,
        "description": "끝까지 돌지 않은 평가이거나(`evaluation_not_completed`) 추가할 질의를 평가 "
        "세트에서 찾지 못했거나 그 글이 바뀌었다(`evaluation_query_changed`)",
    },
    422: {
        "model": EvidenceRefusedProblem | ValidationProblem | ProblemDetails,
        "description": "문서가 없거나 삭제됐거나(`evidence_document_not_found`) 글귀가 지금의 "
        "문서에 없거나(`passage_not_in_document`) 질의의 기대 근거가 상한을 넘거나"
        "(`too_many_evidence`) 글귀가 비었거나 조각의 글에 없다(`validation_error`)",
    },
}


class StartEvaluationRequest(BaseModel):
    """평가 시작의 본문."""

    model_config = ConfigDict(extra="forbid")

    evaluation_set_id: Annotated[UUID, Field(description="잴 평가 세트")]
    knowledge_base_id: Annotated[UUID, Field(description="잴 지식베이스")]
    rerank: Annotated[
        bool | None,
        Field(description="리랭크 뒤까지 잴지. 적지 않으면 지식베이스의 리랭커 사용 설정을 따른다"),
    ] = None
    judge: Annotated[
        bool,
        Field(strict=True, description="평가가 끝나면 LLM으로 관련성을 판정할지"),
    ] = False

    def rerank_choice(self) -> Rerank:
        if self.rerank is None:
            return Rerank.SETTING
        return Rerank.ON if self.rerank else Rerank.OFF


def _requester(request: Request) -> Starter:
    token = token_of(request.scope)
    if token is not None:
        return Starter(StarterKind.TOKEN, token.name)
    claims = login_claims_of(request.scope)
    if claims is None:
        raise RuntimeError("인증을 지나지 않은 요청이다")
    return Starter(StarterKind.ACCOUNT, claims.name)


def build_admin_evaluation_run_router(
    unit_of_work: UnitOfWork,
    clock: Callable[[], datetime],
    *,
    reranker_installed: bool,
    judge_identity: JudgeIdentity | None,
) -> APIRouter:
    router = APIRouter(prefix=f"/api/{API_VERSION}/admin")

    @router.post(
        "/evaluation-runs",
        status_code=202,
        responses=_START_PROBLEMS,
        operation_id="start_evaluation",
    )
    async def start(body: StartEvaluationRequest, request: Request) -> EvaluationRunDetailResponse:
        run_id = await start_evaluation(
            unit_of_work,
            StartRequest(
                eval_set_id=body.evaluation_set_id,
                knowledge_base_id=body.knowledge_base_id,
                rerank=body.rerank_choice(),
                started_by=_requester(request),
                judge=body.judge,
            ),
            reranker_installed=reranker_installed,
            judge_configured=judge_identity is not None,
            request_id=request_id_of(request.scope),
            now=clock(),
        )
        return EvaluationRunDetailResponse.of_report(await get_evaluation_run(unit_of_work, run_id))

    @router.get("/evaluation-runs", operation_id="list_evaluation_runs")
    async def evaluation_runs(
        evaluation_set_id: Annotated[
            UUID | None, Query(description="이 평가 세트의 실행만")
        ] = None,
        knowledge_base_id: Annotated[
            UUID | None, Query(description="이 지식베이스의 실행만")
        ] = None,
        status: Annotated[RunStatus | None, Query(description="이 상태의 실행만")] = None,
        limit: Limit = DEFAULT_LIMIT,
        after: After = None,
    ) -> EvaluationRunListResponse:
        found = await list_evaluation_runs(
            unit_of_work,
            RunFilter(
                eval_set_id=evaluation_set_id,
                knowledge_base_id=knowledge_base_id,
                status=status,
            ),
            limit,
            after,
        )
        return EvaluationRunListResponse(
            evaluation_runs=[
                EvaluationRunResponse.of(item.run, item.baseline_comparison) for item in found
            ]
        )

    @router.get(
        "/evaluation-runs/{run_id}", responses=_NOT_FOUND, operation_id="get_evaluation_run"
    )
    async def evaluation_run(run_id: UUID) -> EvaluationRunDetailResponse:
        return EvaluationRunDetailResponse.of_report(await get_evaluation_run(unit_of_work, run_id))

    @router.get(
        "/evaluation-runs/{run_id}/queries",
        responses={**_NOT_FOUND, **_NOT_COMPLETED},
        operation_id="list_evaluation_run_queries",
    )
    async def run_queries(
        run_id: UUID,
        *,
        outcome: Annotated[RunOutcome | None, Query(description="이 결과의 질의만")] = None,
        style: Annotated[QueryStyle | None, Query(description="이 문체의 질의만")] = None,
        tag: Annotated[
            str | None,
            Query(description="이 꼬리표가 붙은 질의만", min_length=1, pattern=r"^[^\x00]+$"),
        ] = None,
        untagged: Annotated[bool, Query(description="꼬리표가 없는 질의만")] = False,
        miss_cause: Annotated[
            MissCause | None, Query(description="이 떨어진 곳의 놓친 질의만")
        ] = None,
        limit: Limit = DEFAULT_LIMIT,
        after: After = None,
    ) -> EvaluationRunQueryListResponse:
        found = await list_evaluation_run_queries(
            unit_of_work,
            run_id,
            RunQueryFilter(
                outcome=outcome,
                style=style,
                tag=tag,
                presence=TagPresence.UNTAGGED if untagged else TagPresence.ANY,
                miss_cause=miss_cause,
            ),
            limit,
            after,
        )
        return EvaluationRunQueryListResponse(
            evaluation_run_queries=[EvaluationRunQueryResponse.of(item) for item in found]
        )

    @router.get(
        "/evaluation-runs/{run_id}/queries/{run_query_id}",
        responses={**_QUERY_NOT_FOUND, **_NOT_COMPLETED},
        operation_id="get_evaluation_run_query",
    )
    async def run_query(run_id: UUID, run_query_id: UUID) -> EvaluationRunQueryDetailResponse:
        return EvaluationRunQueryDetailResponse.of_detail(
            await get_evaluation_run_query(unit_of_work, run_id, run_query_id)
        )

    @router.get(
        "/evaluation-runs/{run_id}/candidates",
        responses={**_NOT_FOUND, **_NOT_COMPLETED},
        operation_id="list_evaluation_candidates",
    )
    async def candidates(
        run_id: UUID,
        *,
        style: Annotated[
            QueryStyle | None, Query(description="이 문체의 질의에서 나온 것만")
        ] = None,
        tag: Annotated[
            str | None,
            Query(
                description="이 꼬리표가 붙은 질의에서 나온 것만",
                min_length=1,
                pattern=r"^[^\x00]+$",
            ),
        ] = None,
        untagged: Annotated[bool, Query(description="꼬리표가 없는 질의에서 나온 것만")] = False,
        limit: Limit = DEFAULT_LIMIT,
        after: After = None,
    ) -> EvaluationCandidateListResponse:
        found = await list_evaluation_candidates(
            unit_of_work,
            run_id,
            RunQueryFilter(
                style=style,
                tag=tag,
                presence=TagPresence.UNTAGGED if untagged else TagPresence.ANY,
            ),
            limit,
            after,
        )
        return EvaluationCandidateListResponse(
            evaluation_candidates=[EvaluationCandidateResponse.of(item) for item in found]
        )

    @router.post(
        "/evaluation-runs/{run_id}/candidates/{hit_id}/evidence",
        responses=_CANDIDATE_PROBLEMS,
        operation_id="add_evaluation_candidate_evidence",
    )
    async def add_evidence(
        run_id: UUID, hit_id: UUID, body: CandidateEvidenceRequest, request: Request
    ) -> EvaluationCandidateResponse:
        passage = body.passage if isinstance(body, PassageCandidateEvidenceRequest) else None
        added = await add_candidate_evidence(
            unit_of_work,
            run_id,
            hit_id,
            kind=EvidenceKind(body.kind),
            passage=passage,
            added_by=_requester(request),
            now=clock(),
        )
        return EvaluationCandidateResponse.of(added)

    @router.post(
        "/evaluation-runs/{run_id}/cancel",
        responses={**_NOT_FOUND, **_NOT_RUNNING},
        operation_id="cancel_evaluation",
    )
    async def cancel(run_id: UUID, request: Request) -> EvaluationRunDetailResponse:
        report = await cancel_evaluation(
            unit_of_work, run_id, cancelled_by=_requester(request), now=clock()
        )
        return EvaluationRunDetailResponse.of_report(report)

    @router.post(
        "/evaluation-runs/{run_id}/judgment",
        status_code=202,
        responses={**_NOT_FOUND, **_JUDGMENT_PROBLEMS},
        operation_id="start_evaluation_judgment",
    )
    async def start_judgment(run_id: UUID, request: Request) -> EvaluationRunDetailResponse:
        report = await start_evaluation_judgment(
            unit_of_work,
            run_id,
            identity=judge_identity,
            request_id=request_id_of(request.scope),
            now=clock(),
        )
        return EvaluationRunDetailResponse.of_report(report)

    @router.post(
        "/evaluation-runs/{run_id}/judgment/cancel",
        responses={**_NOT_FOUND, **_JUDGMENT_NOT_RUNNING},
        operation_id="cancel_evaluation_judgment",
    )
    async def cancel_judgment(run_id: UUID) -> EvaluationRunDetailResponse:
        return EvaluationRunDetailResponse.of_report(
            await cancel_evaluation_judgment(unit_of_work, run_id, now=clock())
        )

    @router.put(
        "/evaluation-runs/{run_id}/baseline",
        responses={**_NOT_FOUND, **_NOT_COMPLETED},
        operation_id="set_evaluation_baseline",
    )
    async def set_baseline(run_id: UUID) -> EvaluationRunDetailResponse:
        return EvaluationRunDetailResponse.of_report(
            await set_evaluation_baseline(unit_of_work, run_id, now=clock())
        )

    @router.delete(
        "/evaluation-runs/{run_id}",
        status_code=204,
        responses={**_NOT_FOUND, **_IN_PROGRESS},
        operation_id="delete_evaluation_run",
    )
    async def delete(run_id: UUID) -> Response:
        await delete_evaluation_run(unit_of_work, run_id)
        return Response(status_code=204)

    return router
