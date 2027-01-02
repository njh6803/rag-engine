"""0.1.0에 실려 굳을 형식을 훑을 때 볼 것을 늘 같은 차례로 찍는다.

계약 파일(`openapi.json`)과, 제품이 등록하는 MCP 도구의 입력과 출력을 읽는다. 데이터베이스,
Qdrant, 추론 서버에 닿지 않는다. 찍는 것은 여섯이다.

1. 동작, 스키마, 도구의 수
2. 이름을 모르는 칸을 거절하지 않는 요청 본문, 본문 안쪽에서 아무 이름이나 받는 칸, 주소 뒤에 붙는
   값(쿼리 매개변수)을 받는 요청
3. 정해진 값의 목록(열거형)과, 값이 늘 수 있다고 설명에 적었는지
4. 목록을 내는 응답의 칸 이름
5. 설명에 "지금은", "늘", "아직", "앞으로"가 든 칸
6. MCP 도구마다의 칸과 형식과 설명

두 커밋에서 돌려 출력을 견주면 그 사이에 새로 볼 것이 나온다. 칸의 뜻이 맞는지는 사람이 읽는다.

    uv run python .scratch/release-0-1/probes/contract-sweep/sweep.py
"""

import asyncio
import json
import re
from collections.abc import Iterator
from pathlib import Path

import httpx
from mcp.server import MCPServer
from pydantic import JsonValue, TypeAdapter

from rag_engine.adapters.kiwi import tokenize_keywords
from rag_engine.adapters.postgres.engine import create_engine
from rag_engine.adapters.postgres.unit_of_work import PostgresUnitOfWork
from rag_engine.adapters.qdrant import QdrantSearchCopy
from rag_engine.adapters.tei import TeiEmbedderPool, TeiRerankerPool
from rag_engine.app.search import SearchDeps
from rag_engine.server.read_tools import register_read_tools
from rag_engine.server.search_tool import register_search_tool

ROOT = Path(__file__).resolve().parents[4]
METHODS = ("get", "post", "put", "patch", "delete")
MAY_GROW = re.compile(r"늘 수 있|늘어날 수|더해질 수|더할 수 있")
PROVISIONAL = re.compile(r"지금은|(?<![가-힣])늘 |아직|앞으로")

type Json = dict[str, JsonValue]


def as_object(value: JsonValue | None) -> Json:
    return value if isinstance(value, dict) else {}


def as_list(value: JsonValue | None) -> list[JsonValue]:
    return value if isinstance(value, list) else []


def one_line(value: JsonValue | None) -> str:
    return " ".join(value.split()) if isinstance(value, str) else ""


def kind(value: JsonValue | None) -> str:
    """칸의 형식을 한 낱말로 줄인다."""
    schema = as_object(value)
    if "$ref" in schema:
        return str(schema["$ref"]).rsplit("/", 1)[-1]
    for key in ("anyOf", "oneOf", "allOf"):
        if key in schema:
            return "|".join(sorted(kind(option) for option in as_list(schema[key])))
    if "const" in schema:
        return json.dumps(schema["const"], ensure_ascii=False)
    if "enum" in schema:
        return "정해진 값" + json.dumps(schema["enum"], ensure_ascii=False)
    name = str(schema.get("type", "?"))
    if name == "array":
        return f"[{kind(schema.get('items'))}]"
    return f"{name}:{schema['format']}" if "format" in schema else name


def references(value: JsonValue | None) -> Iterator[str]:
    if isinstance(value, dict):
        for key, inner in value.items():
            if key == "$ref":
                yield str(inner).rsplit("/", 1)[-1]
            else:
                yield from references(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from references(inner)


def reachable(start: list[JsonValue], schemas: Json) -> set[str]:
    """`start`에서 참조를 따라 닿는 스키마의 이름."""
    seen: set[str] = set()
    waiting = [name for value in start for name in references(value)]
    while waiting:
        name = waiting.pop()
        if name not in seen:
            seen.add(name)
            waiting += references(schemas.get(name))
    return seen


def operations(document: Json) -> list[tuple[str, str, Json]]:
    return [
        (path, method, as_object(as_object(item)[method]))
        for path, item in as_object(document["paths"]).items()
        for method in METHODS
        if method in as_object(item)
    ]


def refuses_unknown(schema: JsonValue | None, schemas: Json) -> bool:
    body = as_object(schema)
    if "$ref" in body:
        return refuses_unknown(schemas.get(kind(body)), schemas)
    for key in ("anyOf", "oneOf"):
        if key in body:
            options = [option for option in as_list(body[key]) if kind(option) != "null"]
            return all(refuses_unknown(option, schemas) for option in options)
    return body.get("additionalProperties") is False


def takes_any_name(value: JsonValue | None) -> bool:
    schema = as_object(value)
    if any(takes_any_name(option) for option in as_list(schema.get("anyOf"))):
        return True
    return schema.get("type") == "object" and schema.get("additionalProperties") is not False


def open_fields(operation: Json, schemas: Json) -> list[str]:
    """본문이 쓰는 스키마에서 아무 이름이나 받는 칸."""
    return [
        f"{name}.{field}"
        for name in sorted(reachable([operation.get("requestBody")], schemas))
        for field, value in as_object(as_object(schemas.get(name)).get("properties")).items()
        if takes_any_name(value)
    ]


def sweep_requests(document: Json, schemas: Json) -> None:
    print("== 2. 이름을 모르는 칸을 거절하지 않는 요청")
    refusing, silent = 0, 0
    for path, method, operation in operations(document):
        content = as_object(as_object(operation.get("requestBody")).get("content"))
        for media, body in content.items():
            schema = as_object(body).get("schema")
            if refuses_unknown(schema, schemas):
                refusing += 1
                continue
            silent += 1
            print(f"  {operation['operationId']}: {method} {path} {media} {kind(schema)}")
    print(f"  거절하는 본문 {refusing}개, 거절하지 않는 본문 {silent}개")
    for _, _, operation in operations(document):
        if fields := open_fields(operation, schemas):
            print(f"  {operation['operationId']}: 아무 이름이나 받는 칸 {', '.join(fields)}")
    for _, method, operation in operations(document):
        parameters = [as_object(one) for one in as_list(operation.get("parameters"))]
        if names := [str(one["name"]) for one in parameters if one["in"] == "query"]:
            print(f"  {operation['operationId']}: {method}, 주소 뒤의 값 {', '.join(names)}")


def sweep_values(document: Json, schemas: Json) -> None:
    print("== 3. 정해진 값의 목록")
    everything = operations(document)
    answered = reachable([operation.get("responses") for _, _, operation in everything], schemas)
    asked = reachable(
        [operation.get("requestBody") for _, _, operation in everything]
        + [operation.get("parameters") for _, _, operation in everything],
        schemas,
    )
    in_answers = 0
    growing: list[str] = []
    for name in sorted(schemas):
        schema = as_object(schemas[name])
        if "enum" not in schema:
            continue
        places = [word for word, names in (("응답", answered), ("요청", asked)) if name in names]
        in_answers += "응답" in places
        if MAY_GROW.search(one_line(schema.get("description"))):
            growing.append(name)
        print(f"  {name} [{', '.join(places)}] {json.dumps(schema['enum'], ensure_ascii=False)}")
    for name in sorted(schemas):
        for field, value in as_object(as_object(schemas[name]).get("properties")).items():
            if MAY_GROW.search(one_line(as_object(value).get("description"))):
                growing.append(f"{name}.{field}")
            if "정해진 값" in (found := kind(value)):
                in_answers += name in answered
                print(f"  {name}.{field} [{'응답' if name in answered else '요청'}] {found}")
    print(f"  응답에 나오는 목록 {in_answers}개")
    print(f"  값이 늘 수 있다고 적은 곳 {len(growing)}개: {', '.join(growing)}")


def sweep_lists(document: Json, schemas: Json) -> None:
    print("== 4. 목록을 내는 응답의 칸 이름")
    for _, _, operation in operations(document):
        if not str(operation["operationId"]).startswith("list_"):
            continue
        content = as_object(as_object(as_object(operation["responses"]).get("200")).get("content"))
        name = kind(as_object(content.get("application/json")).get("schema"))
        fields = as_object(as_object(schemas.get(name)).get("properties"))
        arrays = [field for field, value in fields.items() if kind(value).startswith("[")]
        others = [field for field in fields if field not in arrays]
        print(f"  {operation['operationId']}: 목록 {arrays}, 나머지 {others}")


def sweep_provisional(schemas: Json) -> None:
    print("== 5. 설명에 '지금은', '늘', '아직', '앞으로'가 든 칸")
    for name in sorted(schemas):
        for field, value in as_object(as_object(schemas[name]).get("properties")).items():
            text = one_line(as_object(value).get("description"))
            if PROVISIONAL.search(MAY_GROW.sub("", text)):
                print(f"  {name}.{field}: {text}")


async def tool_schemas() -> list[tuple[str, Json, Json]]:
    """제품이 등록하는 도구의 입력과 출력 형식. 주소는 닿지 않는 값이고 연결은 열리지 않는다."""

    def client(endpoint: str) -> httpx.AsyncClient:
        return httpx.AsyncClient(base_url=endpoint)

    unit_of_work = PostgresUnitOfWork(create_engine("postgresql://sweep@127.0.0.1:1/sweep"))
    mcp = MCPServer(name="contract-sweep")
    register_search_tool(
        mcp,
        SearchDeps(
            unit_of_work=unit_of_work,
            embedder_for=TeiEmbedderPool(client, batch_size=1),
            reranker_for=TeiRerankerPool(client, batch_size=1),
            tokenize_keywords=tokenize_keywords,
            search_copy=QdrantSearchCopy("http://127.0.0.1:1", "sweep", "sweep"),
            candidates=1,
            max_top_k=1,
            timeout_seconds=1,
        ),
        default_top_k=1,
    )
    register_read_tools(mcp, unit_of_work, max_text_chars=1)
    objects = TypeAdapter[Json](Json)
    return [
        (
            tool.name,
            objects.validate_python(tool.input_schema),
            objects.validate_python(tool.output_schema or {}),
        )
        for tool in sorted(await mcp.list_tools(), key=lambda tool: tool.name)
    ]


def sweep_tools(tools: list[tuple[str, Json, Json]]) -> None:
    print("== 6. MCP 도구의 칸")
    for name, asked, answered in tools:
        for word, schema in (("입력", asked), ("출력", answered)):
            print(f"  {name} {word}")
            for title, part in [("", schema), *sorted(as_object(schema.get("$defs")).items())]:
                body = as_object(part)
                if "enum" in body:
                    print(f"    {title}: {json.dumps(body['enum'], ensure_ascii=False)}")
                for field, value in as_object(body.get("properties")).items():
                    text = one_line(as_object(value).get("description"))
                    print(f"    {title}.{field}: {kind(value)} {text}".rstrip())


def main() -> None:
    document = TypeAdapter[Json](Json).validate_json((ROOT / "openapi.json").read_bytes())
    schemas = as_object(as_object(document["components"])["schemas"])
    tools = asyncio.run(tool_schemas())
    print("== 1. 수")
    print(f"  동작 {len(operations(document))}개, 스키마 {len(schemas)}개, MCP 도구 {len(tools)}개")
    sweep_requests(document, schemas)
    sweep_values(document, schemas)
    sweep_lists(document, schemas)
    sweep_provisional(schemas)
    sweep_tools(tools)


if __name__ == "__main__":
    main()
