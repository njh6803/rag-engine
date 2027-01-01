"""계약 문서의 오류 응답을 실제 응답과 같게 고친다(admin 10).

FastAPI가 짓는 계약은 오류 응답을 `application/json`으로 적고, 422에는 자기 기본 모델
(`HTTPValidationError`)을 붙인다. 이 서버의 실제 오류 본문은 `application/problem+json`이고 422는
`ValidationProblem`(`errors` 배열, `code`, `request_id`)이다(`problem_response.py`). 화면의 공통
요청 층이 계약의 타입으로 오류 본문을 읽으므로 문서를 실제와 맞춘다.

`/api/v1`의 오퍼레이션은 모두 422를 적는다. 받는다고 적히지 않은 이름과 본문을 어느 경로나 422로
거절하기 때문이다(`request_names.py`). FastAPI는 칸이 있는 경로에만 422를 붙이므로 없는 곳에 여기서
더한다.

고치는 곳은 문서를 처음 지을 때 한 번이다. 라우트마다 `responses`에 적지 않고 한 자리에서 고쳐,
새 경로가 오류 응답을 적으면 자동으로 같은 꼴이 된다.
"""

from typing import Final

from fastapi import FastAPI
from pydantic import TypeAdapter
from pydantic.json_schema import models_json_schema

from rag_engine.server.api_version import API_VERSION
from rag_engine.server.problems import PROBLEM_MEDIA_TYPE, ValidationProblem

_OBJECT: Final = TypeAdapter(dict[str, object])
_JSON: Final = "application/json"
_API_PREFIX: Final = f"/api/{API_VERSION}/"
_DEFAULT_422_SCHEMA: Final = {"$ref": "#/components/schemas/HTTPValidationError"}
_VALIDATION_PROBLEM_SCHEMA: Final = {"$ref": "#/components/schemas/ValidationProblem"}
_FASTAPI_VALIDATION_SCHEMAS: Final = ("HTTPValidationError", "ValidationError")
# 경로 항목에는 오퍼레이션(HTTP 메서드 키) 말고도 `parameters`와 `summary` 같은
# 경로 수준의 키가 올 수 있다. 오퍼레이션만 고친다.
_HTTP_METHODS: Final = frozenset(
    {"get", "put", "post", "delete", "options", "head", "patch", "trace"},
)


def install_problem_contract(app: FastAPI) -> None:
    """`app.openapi()`가 오류 응답을 `problem+json`으로 적은 문서를 내게 한다."""
    build = app.openapi

    def openapi() -> dict[str, object]:
        if app.openapi_schema is not None:
            return app.openapi_schema
        document = _rewritten(build())
        app.openapi_schema = document
        return document

    app.openapi = openapi


def _rewritten(document: dict[str, object]) -> dict[str, object]:
    result = dict(document)
    paths = _OBJECT.validate_python(document["paths"])
    result["paths"] = {
        path: _rewritten_item(path, _OBJECT.validate_python(item)) for path, item in paths.items()
    }
    result["components"] = _rewritten_components(_OBJECT.validate_python(document["components"]))
    return result


def _rewritten_item(path: str, item: dict[str, object]) -> dict[str, object]:
    operations = {
        key: _rewritten_operation(_OBJECT.validate_python(value))
        for key, value in item.items()
        if key in _HTTP_METHODS
    }
    if path.startswith(_API_PREFIX):
        operations = {key: _declaring_422(value) for key, value in operations.items()}
    return {**item, **operations}


def _rewritten_operation(operation: dict[str, object]) -> dict[str, object]:
    responses = {
        status: _rewritten_response(status, _OBJECT.validate_python(response))
        for status, response in _OBJECT.validate_python(operation["responses"]).items()
    }
    return {**operation, "responses": responses}


def _declaring_422(operation: dict[str, object]) -> dict[str, object]:
    """422를 적지 않은 오퍼레이션에 더한다."""
    responses = _OBJECT.validate_python(operation["responses"])
    if "422" in responses:
        return operation
    refusal = {
        "description": "Validation Error",
        "content": {PROBLEM_MEDIA_TYPE: {"schema": _VALIDATION_PROBLEM_SCHEMA}},
    }
    return {**operation, "responses": {**responses, "422": refusal}}


def _rewritten_response(status: str, response: dict[str, object]) -> dict[str, object]:
    if not status.startswith(("4", "5")) or "content" not in response:
        return response
    content = _OBJECT.validate_python(response["content"])
    if _JSON not in content:
        return response
    body = _OBJECT.validate_python(content[_JSON])
    if body.get("schema") == _DEFAULT_422_SCHEMA:
        body = {**body, "schema": _VALIDATION_PROBLEM_SCHEMA}
    others = {media: value for media, value in content.items() if media != _JSON}
    return {**response, "content": {**others, PROBLEM_MEDIA_TYPE: body}}


def _rewritten_components(components: dict[str, object]) -> dict[str, object]:
    schemas = {
        name: schema
        for name, schema in _OBJECT.validate_python(components["schemas"]).items()
        if name not in _FASTAPI_VALIDATION_SCHEMAS
    }
    _, definitions = models_json_schema(
        [(ValidationProblem, "serialization")],
        ref_template="#/components/schemas/{model}",
    )
    for name, schema in _OBJECT.validate_python(definitions.get("$defs", {})).items():
        schemas.setdefault(name, schema)
    return {**components, "schemas": dict(sorted(schemas.items()))}
