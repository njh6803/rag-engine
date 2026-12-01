"""서버의 경로와 칸을 적은 계약 파일 `openapi.json`(admin 02, 명세 "웹 워크스페이스"와 "권한 표").

커밋된 파일이 지금의 서버와 같은지, 모든 경로에 사람이 정한 `operation_id`가 있는지 본다.
데이터베이스를 쓰지 않아 언제나 돈다.
"""

import json
import re
from pathlib import Path

from fastapi.routing import APIRoute
from pydantic import TypeAdapter

from rag_engine.server.contract import (
    FIXED_PRODUCT_NUMBER,
    build_contract_assembly,
    contract_document,
    render_contract,
)

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_FILE = ROOT / "openapi.json"
HTTP_METHODS = {"get", "put", "post", "delete", "patch"}
# 지금 서버가 여는 REST 오퍼레이션의 수다. 경로를 더하거나 지우면 이 수와 웹의
# `contract.test-d.ts`를 함께 고친다.
OPERATION_COUNT = 33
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
