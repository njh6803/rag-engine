"""release-0-1 명세의 프로브. 폼으로 받는 요청과 주소 뒤에 값을 붙이는 요청에서, 서버가 모르는
이름을 거절하게 하는 방법을 설치된 FastAPI로 견준다.

    uv run python .scratch/release-0-1/probes/unknown-form-fields/run.py [--out <출력 파일>]

문서 넣기(`POST /api/v1/ingest/documents`)는 파일 칸 `file`과 나머지 칸의 모델 `IngestFields`를 따로
받는다. 이 프로브는 제품의 `IngestFields`를 그대로 가져와 받는 꼴 셋을 만든다.

- 지금: 제품과 같은 꼴이다. 파일 칸과 모델을 따로 받고 모델은 모르는 칸을 막지 않는다.
- 막기만 함: 같은 꼴에서 모델에 `extra="forbid"`만 더한다.
- 파일도 모델에: 파일 칸을 모델 안으로 옮기고 `extra="forbid"`를 더한다.

꼴마다 요청 넷을 보낸다. 맞는 요청, 칸 이름을 잘못 적은 요청(`grop`), 이 서버가 아직 모르는 뒤
기능의 칸(`targets`)을 실은 요청, 파일을 두 번 실은 요청이다. 계약 파일에 실릴
`additionalProperties`도 함께 찍는다.

문서 지우기(`DELETE /api/v1/ingest/documents`)는 본문 없이 주소 뒤에 붙는 값(쿼리 매개변수) `key`와
`source`를 받는다. 꼴 셋에 맞는 요청과 `source`를 `sorce`로 잘못 적은 요청을 보내고, 계약 파일에
실릴 매개변수를 견준다. 본문을 받지 않는 요청에 본문이 오면 어떻게 되는지도 같은 꼴 셋으로 본다.
`source`를 본문에 실은 요청, 빈 객체 `{}`를 실은 요청, 길이를 적지 않은 빈 본문의 요청이다.

- 지금: 제품처럼 값마다 따로 받는다.
- 모델에 모아 막음: 두 값을 모델 하나에 모아 `extra="forbid"`를 더한다.
- 확인 하나를 건다: 받는 꼴은 지금 그대로 두고, 라우터에 거는 의존성 하나가 그 경로가 받는 이름을
  FastAPI에서 읽어 그 밖의 이름을 422로 거절한다. 본문을 받지 않는 경로이면 본문을 읽어 보다가
  한 바이트라도 오면 거기서 멈추고 422로 거절한다.

셋째 꼴이 제품의 모든 경로에 맞는지도 본다. 제품과 같은 조립에서 경로마다 받는 이름과
본문을 받는지를 같은 방법으로 읽어 계약 파일과 견준다.

앱은 이 프로세스 안에서 부르고 데이터베이스와 네트워크를 쓰지 않는다.
"""

import argparse
import asyncio
from collections import Counter
from collections.abc import AsyncIterator
from contextlib import aclosing
from importlib.metadata import version
from pathlib import Path
from typing import Annotated, Final

import httpx2
from fastapi import APIRouter, Depends, FastAPI, File, Form, Query, Request, UploadFile
from fastapi.dependencies.utils import get_flat_params
from fastapi.exceptions import RequestValidationError
from fastapi.params import Query as QueryParam
from fastapi.routing import APIRoute
from pydantic import BaseModel, ConfigDict

from rag_engine.server.contract import build_contract_assembly
from rag_engine.server.ingest_models import DocumentKey, IngestFields
from rag_engine.server.source_name import SourceName

HERE: Final = Path(__file__).resolve().parent
GROUP: Final = "01890a5d-ac96-774b-bcce-b302099a8057"
PDF: Final = ("규정.pdf", b"%PDF-1.7", "application/pdf")


class StrictFields(IngestFields):
    model_config = ConfigDict(frozen=True, extra="forbid")


class StrictFieldsWithFile(IngestFields):
    model_config = ConfigDict(frozen=True, extra="forbid")

    file: UploadFile


class StrictDeleteQuery(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    key: DocumentKey
    source: SourceName | None = None


def query_names(route: APIRoute) -> set[str]:
    return {
        field.alias
        for field in get_flat_params(route.dependant)
        if isinstance(field.field_info, QueryParam)
    }


async def has_content(request: Request) -> bool:
    async with aclosing(request.stream()) as stream:
        async for chunk in stream:
            if chunk:
                return True
    return False


async def refuse_unknown_names(request: Request) -> None:
    route: object = request.scope.get("route")
    assert isinstance(route, APIRoute)
    unknown = sorted(set(request.query_params) - query_names(route))
    if unknown:
        raise RequestValidationError(
            [
                {
                    "type": "extra_forbidden",
                    "loc": ("query", name),
                    "msg": "Extra inputs are not permitted",
                }
                for name in unknown
            ]
        )
    if route.body_field is None and await has_content(request):
        raise RequestValidationError(
            [{"type": "extra_forbidden", "loc": ("body",), "msg": "Extra inputs are not permitted"}]
        )


def build() -> FastAPI:
    app = FastAPI()

    async def now(
        file: Annotated[UploadFile, File()], fields: Annotated[IngestFields, Form()]
    ) -> dict[str, str | None]:
        return {"파일": file.filename, "그룹": None if fields.group is None else str(fields.group)}

    async def forbid(
        file: Annotated[UploadFile, File()], fields: Annotated[StrictFields, Form()]
    ) -> dict[str, str | None]:
        return {"파일": file.filename, "그룹": None if fields.group is None else str(fields.group)}

    async def inside(
        fields: Annotated[StrictFieldsWithFile, Form(media_type="multipart/form-data")],
    ) -> dict[str, str | None]:
        return {
            "파일": fields.file.filename,
            "그룹": None if fields.group is None else str(fields.group),
        }

    async def delete_now(
        key: Annotated[DocumentKey, Query()],
        source: Annotated[SourceName | None, Query()] = None,
    ) -> dict[str, str | None]:
        return {"키": key, "원천": source}

    async def delete_strict(
        query: Annotated[StrictDeleteQuery, Query()],
    ) -> dict[str, str | None]:
        return {"키": query.key, "원천": query.source}

    app.delete("/delete-now")(delete_now)
    app.delete("/delete-strict")(delete_strict)
    guarded = APIRouter()
    guarded.delete("/delete-guard")(delete_now)
    app.include_router(guarded, dependencies=[Depends(refuse_unknown_names)])
    app.post("/now")(now)
    app.post("/forbid")(forbid)
    app.post("/inside")(inside)
    return app


SHAPES: Final = (("now", "지금"), ("forbid", "막기만 함"), ("inside", "파일도 모델에"))
DELETE_SHAPES: Final = (
    ("delete-now", "지금"),
    ("delete-strict", "모델에 모아 막음"),
    ("delete-guard", "확인 하나를 건다"),
)
DELETE_QUERIES: Final = (
    ("맞는 요청", {"key": "규정.pdf", "source": "hr"}),
    ("이름을 잘못 적은 값 sorce", {"key": "규정.pdf", "sorce": "hr"}),
)


async def nothing() -> AsyncIterator[bytes]:
    for chunk in tuple[bytes, ...]():
        yield chunk


type Part = tuple[str, tuple[str | None, bytes, str] | tuple[None, str]]
REQUESTS: Final[tuple[tuple[str, tuple[Part, ...]], ...]] = (
    ("맞는 요청", (("file", PDF), ("group", (None, GROUP)))),
    ("이름을 잘못 적은 칸 grop", (("file", PDF), ("grop", (None, GROUP)))),
    ("뒤 기능의 칸 targets", (("file", PDF), ("targets", (None, '{"people": ["kim"]}')))),
    ("파일을 두 번", (("file", PDF), ("file", PDF))),
)


def compare_with_the_contract() -> list[str]:
    assembly = build_contract_assembly()
    documented = assembly.app.openapi()["paths"]
    same, different = Counter[str](), list[str]()
    without_body, body_differs = Counter[str](), list[str]()
    for route in assembly.routes:
        if not isinstance(route, APIRoute):
            continue
        for method in route.methods:
            operation = documented[route.path][method.lower()]
            expected = {
                one["name"] for one in operation.get("parameters", []) if one["in"] == "query"
            }
            under = "/api/v1" if route.path.startswith("/api/v1/") else "그 밖"
            if query_names(route) == expected:
                same[under] += 1
            else:
                different.append(f"{method} {route.path}")
            if (route.body_field is None) is ("requestBody" in operation):
                body_differs.append(f"{method} {route.path}")
            if route.body_field is None and under == "/api/v1":
                without_body[method] += 1
    by_method = ", ".join(f"{method} {count}" for method, count in sorted(without_body.items()))
    return [
        "== 제품의 경로마다 읽은 이름과 계약 파일의 매개변수",
        f"  이름이 같은 동작 {same.total()}개(/api/v1 아래 {same['/api/v1']}개,"
        f" 그 밖 {same['그 밖']}개), 다른 동작 {len(different)}개 {different}",
        "== 제품의 경로 가운데 본문을 받지 않는 것(/api/v1 아래)",
        f"  {without_body.total()}개({by_method}), 본문을 받는지가 계약 파일과 다른 동작"
        f" {len(body_differs)}개 {body_differs}",
    ]


async def measure() -> list[str]:
    app = build()
    lines = [f"fastapi {version('fastapi')}, pydantic {version('pydantic')}"]
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://probe.test") as client:
        for path, shape in SHAPES:
            lines.append(f"== {shape}")
            for label, parts in REQUESTS:
                response = await client.post(f"/{path}", files=list(parts))
                lines.append(f"  {label}: {response.status_code} {response.text[:230]}")
        for path, shape in DELETE_SHAPES:
            lines.append(f"== 문서 지우기, {shape}")
            for label, query in DELETE_QUERIES:
                response = await client.delete(f"/{path}", params=query)
                lines.append(f"  {label}: {response.status_code} {response.text[:230]}")
            key_only = {"key": "규정.pdf"}
            in_body = await client.request(
                "DELETE", f"/{path}", params=key_only, json={"source": "hr"}
            )
            empty_object = await client.request("DELETE", f"/{path}", params=key_only, json={})
            no_length = await client.request(
                "DELETE", f"/{path}", params=key_only, content=nothing()
            )
            for label, response in (
                ("source를 본문에 실음", in_body),
                ("빈 객체 {}를 실음", empty_object),
                ("빈 본문", no_length),
            ):
                sent = response.request.headers
                length = sent.get("content-length", "적지 않음")
                lines.append(
                    f"  {label}(길이 {length}): {response.status_code} {response.text[:230]}"
                )
    components = app.openapi()["components"]["schemas"]
    lines.append("== 계약 파일에 실릴 본문의 additionalProperties와 칸")
    for path, shape in SHAPES:
        content = app.openapi()["paths"][f"/{path}"]["post"]["requestBody"]["content"]
        for media_type, body in content.items():
            name = body["schema"]["$ref"].rsplit("/", 1)[-1]
            schema = components[name]
            parents = [part["$ref"].rsplit("/", 1)[-1] for part in schema.get("allOf", [])]
            inherited = [field for parent in parents for field in components[parent]["properties"]]
            lines.append(
                f"  {shape}: {media_type} {name}"
                f" additionalProperties={schema.get('additionalProperties')}"
                f" 물려받는 모델={parents} 칸={sorted([*schema['properties'], *inherited])}"
            )
    lines.append("== 계약 파일에 실릴 문서 지우기의 매개변수")
    for path, shape in DELETE_SHAPES:
        parameters = app.openapi()["paths"][f"/{path}"]["delete"]["parameters"]
        shown = [f"{one['name']}({one['in']}, 필수 {one['required']})" for one in parameters]
        lines.append(f"  {shape}: {', '.join(shown)}")
    lines.extend(compare_with_the_contract())
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--out", type=Path, default=HERE / "run_out.txt")
    arguments = parser.parse_args()
    text = "\n".join(asyncio.run(measure())) + "\n"
    print(text, end="")
    arguments.out.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
