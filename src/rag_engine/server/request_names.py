"""받는다고 적히지 않은 이름과 본문을 거절한다(ADR 0031, 명세 "모르는 이름을 거절한다").

모르는 이름을 조용히 버리면 적은 사람의 뜻과 다른 일이 벌어진다. 지울 원천을 `sorce`로 적으면 기본
원천의 문서가 지워진다. 그래서 라우터마다 거는 의존성 `check_request_names` 하나가 권한 검사
뒤에서 요청을 보고 422 `validation_error`로 거절한다.

- 주소 뒤에 붙는 값(쿼리): 경로가 받는다고 적은 이름만 받는다. 여러 번 적을 수 있다고 적은(목록
  꼴의) 이름이 아니면 두 번 적어도 거절한다.
- 본문을 받지 않는 경로: 내용이 한 바이트라도 실리면 거절한다. 빈 본문은 지나간다.
- 폼 본문: 한 번만 받는 칸을 두 번 적거나, 문서 넣기의 글 칸을 빈 채로 보내면 거절한다.
  FastAPI는 겹친 값 가운데 마지막 것만 넘기고 빈 값을 "안 보냄"으로 바꾸므로 본문 모델은
  볼 수 없는 일이다.

폼과 JSON 본문의 모르는 칸은 여기서 보지 않는다. 본문 모델의 `extra="forbid"`가 거절한다.

받는 이름은 FastAPI가 경로에 대해 들고 있는 정보에서 읽는다. 계약 파일 `openapi.json`을 만드는
정보와 같은 것이다. 계약에 적힌 주소 뒤의 이름이 모두 지나가는지는 시험이 훑는다. 주소 뒤의 값을
모델 하나로 받는 선언(`Annotated[Model, Query()]`)이나 `Sequence[str]`처럼 지금 쓰지 않는 꼴은
여기서 풀지 못해, 그런 경로를 더하면 그 시험이 빨개진다.
"""

from contextlib import aclosing
from types import UnionType
from typing import Union, get_args, get_origin

from fastapi import Request, params
from fastapi.dependencies.utils import get_flat_params
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from pydantic import BaseModel

from rag_engine.server.ingest_models import IngestFields

_Refusal = dict[str, object]


def _refusal(kind: str, loc: tuple[str, ...], msg: str) -> _Refusal:
    return {"type": kind, "loc": loc, "msg": msg}


def _unknown(loc: tuple[str, ...]) -> _Refusal:
    return _refusal("extra_forbidden", loc, "Extra inputs are not permitted")


def _repeated(loc: tuple[str, ...]) -> _Refusal:
    return _refusal("repeated", loc, "Input is accepted only once")


def _takes_many(annotation: object) -> bool:
    """여러 번 적을 수 있다고 선언한 이름인가(`list[X]`, `list[X] | None`)."""
    origin = get_origin(annotation)
    if origin in (Union, UnionType):
        return any(_takes_many(option) for option in get_args(annotation))
    return origin in (list, set, frozenset, tuple)


def _query_refusals(request: Request, route: APIRoute) -> list[_Refusal]:
    repeatable = {
        field.alias: _takes_many(field.field_info.annotation)
        for field in get_flat_params(route.dependant)
        if isinstance(field.field_info, params.Query)
    }
    refusals = [
        _unknown(("query", name)) for name in request.query_params if name not in repeatable
    ]
    refusals += [
        _repeated(("query", name))
        for name, many in repeatable.items()
        if not many and len(request.query_params.getlist(name)) > 1
    ]
    return refusals


async def _has_content(request: Request) -> bool:
    """본문에 내용이 있는가. 첫 바이트에서 그만 읽는다."""
    async with aclosing(request.stream()) as stream:
        async for chunk in stream:
            if chunk:
                return True
    return False


async def _form_refusals(request: Request, model: type[BaseModel]) -> list[_Refusal]:
    # FastAPI가 의존성보다 먼저 읽어 둔 폼이다. 다시 읽지 않는다.
    form = await request.form()
    refusals = [
        _repeated(("body", name))
        for name, field in model.model_fields.items()
        if not _takes_many(field.annotation) and len(form.getlist(name)) > 1
    ]
    if issubclass(model, IngestFields):
        refusals += [
            _refusal("empty", ("body", name), "Input should not be empty")
            for name in IngestFields.model_fields
            if form.get(name) == ""
        ]
    return refusals


async def check_request_names(request: Request) -> None:
    """라우터에 거는 의존성. `check_permission` 뒤에 둔다(권한이 없는 요청에는 이름을 알리지
    않는다). 어긋난 곳을 모아 한 번에 거절한다."""
    route = request.scope.get("route")
    if not isinstance(route, APIRoute):
        raise TypeError("이 의존성은 APIRoute에만 건다")
    refusals = _query_refusals(request, route)
    body = route.body_field
    if body is None:
        if await _has_content(request):
            refusals.append(_unknown(("body",)))
    elif isinstance(body.field_info, params.Form):
        model = body.field_info.annotation
        if isinstance(model, type) and issubclass(model, BaseModel):
            refusals += await _form_refusals(request, model)
    if refusals:
        raise RequestValidationError(refusals)
