"""서버의 경로와 칸을 적은 계약 파일 `openapi.json`(admin 02, 명세 "웹 워크스페이스"와 "권한 표").

커밋된 파일이 지금의 서버와 같은지, 모든 경로에 사람이 정한 `operation_id`가 있는지 본다.
데이터베이스를 쓰지 않아 언제나 돈다.
"""

import json
import re
from pathlib import Path

from fastapi import FastAPI
from fastapi.routing import APIRoute
from pydantic import TypeAdapter

from rag_engine.server.contract import (
    FIXED_PRODUCT_NUMBER,
    build_contract_assembly,
    contract_document,
    render_contract,
)
from rag_engine.server.openapi_problems import install_problem_contract

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_FILE = ROOT / "openapi.json"
HTTP_METHODS = {"get", "put", "post", "delete", "patch"}
# 지금 서버가 여는 REST 오퍼레이션의 수다. 경로를 더하거나 지우면 이 수와 웹의
# `contract.test-d.ts`를 함께 고친다.
OPERATION_COUNT = 108
# 동사와 대상의 소문자 밑줄 꼴이다(`list_tokens`, `create_source`).
NAME_SHAPE = re.compile(r"^[a-z][a-z0-9]*(_[a-z0-9]+)+$")


_PATHS = TypeAdapter(dict[str, dict[str, dict[str, object]]])


def _paths(document: dict[str, object]) -> dict[str, dict[str, dict[str, object]]]:
    return _PATHS.validate_python(document["paths"])


def _operations(document: dict[str, object]) -> list[tuple[str, str, dict[str, object]]]:
    return [
        (path, method, operation)
        for path, item in _paths(document).items()
        for method, operation in item.items()
        if method in HTTP_METHODS
    ]


def test_커밋된_openapi_json은_지금의_서버와_같다() -> None:
    assert CONTRACT_FILE.is_file(), "저장소 뿌리에 openapi.json이 없다"

    assert CONTRACT_FILE.read_text(encoding="utf-8") == render_contract(), (
        "openapi.json이 지금의 서버와 다르다. `uv run python tools/export_openapi.py`로 "
        "다시 내보내고 만든 API 코드도 `pnpm -C web run generate:api-client`로 다시 만든다"
    )


def test_계약_파일은_글자_그대로_json이고_끝에_줄바꿈이_하나다() -> None:
    text = render_contract()

    assert text.endswith("}\n")
    assert not text.endswith("\n\n")
    assert json.loads(text) == contract_document()


def test_제품_번호_칸은_고정_값이다() -> None:
    info = contract_document()["info"]

    assert isinstance(info, dict)
    assert info["version"] == FIXED_PRODUCT_NUMBER


def test_계약_문서의_오퍼레이션_수가_서버의_라우트_수와_같다() -> None:
    operations = _operations(contract_document())

    assert len(operations) == OPERATION_COUNT


def test_모든_경로가_사람이_정한_operation_id를_가진다() -> None:
    # 포함한 라우터의 경로는 앱의 `routes`에 펼쳐지지 않아 조립이 모은 목록에서 본다.
    routes = [route for route in build_contract_assembly().routes if isinstance(route, APIRoute)]

    assert len(routes) == OPERATION_COUNT
    # FastAPI가 지은 자동 이름은 `operation_id`를 비워 둔 라우트에서만 난다.
    unnamed = [
        f"{sorted(route.methods or [])} {route.path}" for route in routes if not route.operation_id
    ]

    assert unnamed == []


def test_operation_id는_동사와_대상의_소문자_밑줄_꼴이고_서로_다르다() -> None:
    names = [str(operation["operationId"]) for _, _, operation in _operations(contract_document())]

    assert [name for name in names if not NAME_SHAPE.fullmatch(name)] == []
    assert len(set(names)) == len(names)


def test_자동_이름처럼_경로와_메서드가_붙은_이름이_남지_않는다() -> None:
    suffixes = tuple(f"_{method}" for method in HTTP_METHODS)

    for path, method, operation in _operations(contract_document()):
        name = str(operation["operationId"])
        assert not name.endswith(suffixes), f"{method} {path}: 자동 이름 같다 ({name})"


def test_수집_경로는_바뀌지_않은_문서의_200과_받은_문서의_202를_모두_계약에_적는다() -> None:
    ingest = [
        operation
        for _, _, operation in _operations(contract_document())
        if operation["operationId"] == "ingest_document"
    ]

    assert len(ingest) == 1
    responses = TypeAdapter(dict[str, object]).validate_python(ingest[0]["responses"])
    # 같은 본문을 다시 올리면 서버가 200으로 바꿔 돌려준다(`ingest_api.py`).
    assert {"200", "202"} <= set(responses)


def test_건너뜀_까닭의_설명은_지운_문서에도_남는다는_뜻을_말한다() -> None:
    schemas = TypeAdapter(dict[str, dict[str, object]]).validate_python(
        TypeAdapter(dict[str, object]).validate_python(contract_document()["components"])["schemas"]
    )

    description = str(schemas["SkipReason"]["description"])

    assert "일 때만" not in description
    assert "지워도 남는다" in description


def test_mcp는_하위_앱의_마운트라_계약_파일에_오퍼레이션이_없다() -> None:
    paths = _paths(contract_document())

    assert not [path for path in paths if path.startswith("/mcp")]


# 아래 시험은 admin 10이 더했다. 화면의 공통 요청 층이 오류 본문을 읽으므로
# 계약의 오류 응답이 실제 응답과 같아야 한다.
# 실제 오류 본문은 `application/problem+json`이고 422는 `ValidationProblem`이다.
PROBLEM_MEDIA_TYPE = "application/problem+json"


def _error_responses(
    document: dict[str, object],
) -> list[tuple[str, str, str, dict[str, object]]]:
    """(경로, 메서드, 상태, 응답) 가운데 4xx와 5xx만."""
    found: list[tuple[str, str, str, dict[str, object]]] = []
    for path, method, operation in _operations(document):
        responses = TypeAdapter(dict[str, dict[str, object]]).validate_python(
            operation["responses"]
        )
        found.extend(
            (path, method, status, response)
            for status, response in responses.items()
            if status[:1] in {"4", "5"}
        )
    return found


def _content(response: dict[str, object]) -> dict[str, dict[str, object]]:
    return TypeAdapter(dict[str, dict[str, object]]).validate_python(response.get("content", {}))


def _schemas(document: dict[str, object]) -> dict[str, dict[str, object]]:
    components = TypeAdapter(dict[str, object]).validate_python(document["components"])
    return TypeAdapter(dict[str, dict[str, object]]).validate_python(components["schemas"])


def test_오류_응답의_본문은_모두_problem_json이다() -> None:
    wrong = [
        f"{method} {path} {status}: {sorted(_content(response))}"
        for path, method, status, response in _error_responses(contract_document())
        if set(_content(response)) != {PROBLEM_MEDIA_TYPE}
    ]

    assert wrong == []


# 칸의 규칙(`validation_error`) 말고 리랭커 규칙의 거부(`min_score_requires_reranker`,
# `reranker_not_installed`)도 422로 내는 경로. 본문은 두 모양 가운데 하나다(409의
# `EXTENDED_PROBLEMS`와 같은 방식이다).
EXTENDED_422: set[tuple[str, str]] = {
    ("post", "/api/v1/admin/evaluation-runs"),
    ("post", "/api/v1/admin/knowledge-bases"),
    ("patch", "/api/v1/admin/knowledge-bases/{knowledge_base_id}"),
}
# 평가 세트의 질의를 저장하는 경로. 상한 거절(`too_many_queries`)은 상한과 넘은 수를, 문서와 맞지
# 않는 기대 근거의 거절은 어느 기대 근거인지를 싣는 모델이다.
QUERY_REFUSALS_422: dict[tuple[str, str], list[str]] = {
    ("post", "/api/v1/admin/evaluation-sets/{set_id}/queries"): [
        "TooManyQueriesProblem",
        "EvidenceRefusedProblem",
        "ValidationProblem",
    ],
    ("put", "/api/v1/admin/evaluation-sets/{set_id}/queries/{query_id}"): [
        "EvidenceRefusedProblem",
        "ValidationProblem",
    ],
    # 빠진 정답 후보를 더하는 경로도 문서와 맞지 않는 기대 근거를 거절하고, 상한
    # 거절(`too_many_evidence`)을 더 낸다.
    ("post", "/api/v1/admin/evaluation-runs/{run_id}/candidates/{hit_id}/evidence"): [
        "EvidenceRefusedProblem",
        "ValidationProblem",
        "ProblemDetails",
    ],
}
# CSV를 올리는 경로. 틀린 줄은 틀린 곳의 목록을 싣고, 상한 거절은 상한과 넘은 수를 싣는다. 글자를
# 읽지 못한 것은 `ProblemDetails`다.
for _path in (
    "/api/v1/admin/evaluation-sets/imports",
    "/api/v1/admin/evaluation-sets/{set_id}/imports",
):
    QUERY_REFUSALS_422["post", _path] = [
        "CsvInvalidProblem",
        "TooManyQueriesProblem",
        "ValidationProblem",
        "ProblemDetails",
    ]


def test_422는_모두_검증_문제_모델이고_FastAPI_기본_모델이_남지_않는다() -> None:
    document = contract_document()
    responses_422 = [
        (path, method, response)
        for path, method, status, response in _error_responses(document)
        if status == "422"
    ]

    assert responses_422, "422를 적은 경로가 없다"
    for path, method, response in responses_422:
        schema = _schema_without_title(_content(response)[PROBLEM_MEDIA_TYPE]["schema"])
        if (method, path) in EXTENDED_422:
            assert schema == {"anyOf": [_ref("ValidationProblem"), _ref("ProblemDetails")]}
        elif (method, path) in QUERY_REFUSALS_422:
            models = QUERY_REFUSALS_422[method, path]
            assert schema == {"anyOf": [_ref(name) for name in models]}
        else:
            assert schema == {"$ref": "#/components/schemas/ValidationProblem"}
    schemas = _schemas(document)
    assert "HTTPValidationError" not in schemas
    assert "ValidationError" not in schemas


def test_422_본문_모델은_errors_배열과_code와_request_id를_가진다() -> None:
    schemas = _schemas(contract_document())

    properties = TypeAdapter(dict[str, object]).validate_python(
        schemas["ValidationProblem"]["properties"]
    )
    issue = TypeAdapter(dict[str, object]).validate_python(schemas["ValidationIssue"]["properties"])

    assert {"errors", "code", "request_id"} <= set(properties)
    assert set(issue) == {"loc", "type", "msg"}


def _ref(name: str) -> dict[str, object]:
    return {"$ref": f"#/components/schemas/{name}"}


_OBJECT = TypeAdapter(dict[str, object])
_OBJECTS = TypeAdapter(dict[str, dict[str, object]])


def test_CSV를_올리는_둘은_multipart이고_내려받기는_text_csv다() -> None:
    paths = _paths(contract_document())
    bodies = {
        path: list(_content(_OBJECT.validate_python(paths[path]["post"]["requestBody"])))
        for path in (
            "/api/v1/admin/evaluation-sets/imports",
            "/api/v1/admin/evaluation-sets/{set_id}/imports",
        )
    }
    export = paths["/api/v1/admin/evaluation-sets/{set_id}/export"]["get"]
    success = _OBJECTS.validate_python(export["responses"])["200"]

    assert set(map(tuple, bodies.values())) == {("multipart/form-data",)}
    assert list(_content(success)) == ["text/csv"]


# 코드에 따라 본문이 다른 오류 응답. 그 밖의 오류 응답은 모두 `ProblemDetails`다. 그룹 삭제의 409는
# 남은 것이 있으면(`group_not_empty`) 수를 더 싣고 기본 그룹이면(`group_protected`) 싣지 않는다.
# 지식베이스와 평가 세트의 삭제는 평가가 남았으면(`evaluation_in_progress`) 실행의 UUID를 싣는다.
# 검색 시험의 503은 코드가 하나지만 까닭을 가를 수 있으면 `cause`를 더 싣는다.
EXTENDED_PROBLEMS: dict[tuple[str, str, str], dict[str, object]] = {
    ("delete", "/api/v1/admin/groups/{group_id}", "409"): {
        "anyOf": [_ref("GroupNotEmptyProblem"), _ref("ProblemDetails")]
    },
    ("delete", "/api/v1/admin/knowledge-bases/{knowledge_base_id}", "409"): {
        "anyOf": [_ref("ProblemDetails"), _ref("EvaluationInProgressProblem")]
    },
    ("delete", "/api/v1/admin/evaluation-runs/{run_id}", "409"): _ref(
        "EvaluationInProgressProblem"
    ),
    ("delete", "/api/v1/admin/evaluation-sets/{set_id}", "409"): _ref(
        "EvaluationInProgressProblem"
    ),
    ("post", "/api/v1/admin/search", "503"): _ref("SearchUnavailableProblem"),
}


def _schema_without_title(schema: object) -> dict[str, object]:
    # 모델이 둘 이상이면 FastAPI가 응답마다 제목을 스스로 붙인다. 제목은 계약이 아니다.
    fields = TypeAdapter(dict[str, object]).validate_python(schema)
    return {key: value for key, value in fields.items() if key != "title"}


def test_422_밖의_오류_응답의_본문은_ProblemDetails다() -> None:
    wrong = [
        f"{method} {path} {status}"
        for path, method, status, response in _error_responses(contract_document())
        if status != "422"
        and _schema_without_title(_content(response)[PROBLEM_MEDIA_TYPE]["schema"])
        != EXTENDED_PROBLEMS.get((method, path, status), _ref("ProblemDetails"))
    ]

    assert wrong == []


def test_경로_수준의_키는_오퍼레이션으로_읽지_않고_그대로_둔다() -> None:
    path_parameters = [{"name": "token_id", "in": "path", "required": True}]
    built: dict[str, object] = {
        "openapi": "3.1.0",
        "paths": {
            "/x/{token_id}": {
                "summary": "경로 수준의 요약",
                "parameters": path_parameters,
                "get": {
                    "responses": {
                        "404": {"content": {"application/json": {"schema": {"type": "object"}}}},
                    },
                },
            },
        },
        "components": {"schemas": {}},
    }
    app = FastAPI()
    app.openapi = lambda: built
    install_problem_contract(app)

    document = app.openapi()

    paths = TypeAdapter(dict[str, dict[str, object]]).validate_python(document["paths"])
    item = paths["/x/{token_id}"]
    assert item["summary"] == "경로 수준의 요약"
    assert item["parameters"] == path_parameters
    operation = TypeAdapter(dict[str, dict[str, dict[str, object]]]).validate_python(item["get"])
    assert set(_content(operation["responses"]["404"])) == {PROBLEM_MEDIA_TYPE}


def test_api_v1의_모든_오퍼레이션은_422를_적는다() -> None:
    missing = [
        f"{method} {path}"
        for path, method, operation in _operations(contract_document())
        if path.startswith("/api/v1/")
        and "422" not in _OBJECT.validate_python(operation["responses"])
    ]

    assert missing == []


def _referenced(value: object) -> list[str]:
    """값 안의 `$ref`가 가리키는 스키마 이름."""
    if isinstance(value, dict):
        found: list[str] = []
        for key, inner in _OBJECT.validate_python(value).items():
            if key == "$ref":
                found.append(str(inner).rsplit("/", 1)[-1])
            else:
                found.extend(_referenced(inner))
        return found
    if isinstance(value, list):
        items = TypeAdapter(list[object]).validate_python(value)
        return [name for inner in items for name in _referenced(inner)]
    return []


def _request_schemas(document: dict[str, object]) -> dict[str, dict[str, object]]:
    """요청 본문에서 참조를 따라 닿는 스키마."""
    schemas = _schemas(document)
    waiting = [
        name
        for _, _, operation in _operations(document)
        for name in _referenced(operation.get("requestBody"))
    ]
    reached: dict[str, dict[str, object]] = {}
    while waiting:
        name = waiting.pop()
        if name not in reached:
            reached[name] = schemas[name]
            waiting.extend(_referenced(schemas[name]))
    return reached


def _takes_any_name(
    schema: object,
    schemas: dict[str, dict[str, object]],
    seen: frozenset[str] = frozenset(),
) -> bool:
    """이 칸의 값에 문서에 적지 않은 이름을 실을 수 있는가. `$ref`는 가리키는 스키마로 판정하고,
    따라오던 스키마로 되돌아오면 그 갈래에서는 더 찾지 않는다."""
    fields = _OBJECT.validate_python(schema)
    if "$ref" in fields:
        name = str(fields["$ref"]).rsplit("/", 1)[-1]
        return name not in seen and _takes_any_name(schemas[name], schemas, seen | {name})
    if "const" in fields or "enum" in fields:
        return False
    for key in ("anyOf", "oneOf", "allOf"):
        if key in fields:
            options = TypeAdapter(list[object]).validate_python(fields[key])
            return any(_takes_any_name(option, schemas, seen) for option in options)
    if fields.get("type") == "object":
        return fields.get("additionalProperties") is not False
    if fields.get("type") == "array":
        return _takes_any_name(fields.get("items"), schemas, seen)
    return "type" not in fields


def test_모든_요청_본문은_모르는_칸을_거절한다고_적는다() -> None:
    bodies = _request_schemas(contract_document())
    assert len(bodies) > 20, len(bodies)

    open_models = sorted(
        name
        for name, schema in bodies.items()
        if "properties" in schema and schema.get("additionalProperties") is not False
    )

    assert open_models == []


def test_아무_이름이나_받는_칸은_셋뿐이다() -> None:
    schemas = _schemas(contract_document())
    open_fields = sorted(
        f"{name}.{field}"
        for name, schema in _request_schemas(contract_document()).items()
        for field, value in _OBJECT.validate_python(schema.get("properties", {})).items()
        if _takes_any_name(value, schemas)
    )

    assert open_fields == [
        "Body_ingest_document.metadata",
        "CreatePullSourceRequest.config",
        "UpdateSourceRequest.config",
    ]


def test_참조로_적은_칸은_가리키는_스키마로_판정한다() -> None:
    schemas: dict[str, dict[str, object]] = {
        "AnyValue": {},
        "Color": {"type": "string", "enum": ["red"]},
        "Nested": {"type": "array", "items": _ref("Nested")},
    }

    assert _takes_any_name(_ref("AnyValue"), schemas)
    assert not _takes_any_name(_ref("Color"), schemas)
    assert not _takes_any_name(_ref("Nested"), schemas)


def test_계약의_설명은_응답의_낱말이_늘_수_있다고_말한다() -> None:
    info = _OBJECT.validate_python(contract_document()["info"])

    description = info.get("description")
    assert isinstance(description, str)
    assert "낱말도 늘 수 있다" in description
    assert "errors[].loc" in description
