"""임베딩 서버 자리에 세우는 흉내 서버. 토큰을 글자 둘씩 센다.

임베딩은 저장소에 기록된 실제 bge-m3 조각 벡터 가운데 하나를 글의 해시로 골라 작은 잡음을 더해 낸다.
모델은 돌리지 않는다. `speed/build_many_chunks.py`가 불릴 바탕을 색인할 때만 쓴다. 여기서 낸 벡터는
저장소의 추론 기록에 없으므로 `tools/search_eval.py index`에 `--records off`를 붙인다.

쓰는 법: uv run python .scratch/qdrant-search/probes/support/two_letter_tei.py <포트>
"""

import asyncio
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

DIMENSIONS = 1024
RECORDS = Path("evals/public-docs/records/chunk-embeddings.f32")
BASE = np.fromfile(RECORDS, dtype="<f4").reshape(-1, DIMENSIONS)
UNIT = re.compile(r"\w{1,2}|[^\w\s]")
STATE = {"delay": 0.0, "status": 200, "model": "BAAI/bge-m3", "calls": 0}

app = FastAPI()


def vector(text: str) -> list[float]:
    digest = hashlib.sha256(text.encode()).digest()
    rng = np.random.default_rng(int.from_bytes(digest[:8]))
    base = BASE[int.from_bytes(digest[8:12]) % len(BASE)]
    value = base + rng.normal(0.0, 0.35 / np.sqrt(DIMENSIONS), DIMENSIONS)
    return (value / np.linalg.norm(value)).astype(float).tolist()


def tokens(text: str, *, special: bool) -> list[dict[str, object]]:
    found: list[dict[str, object]] = []
    cursor_chars = 0
    cursor_bytes = 0
    for match in UNIT.finditer(text):
        cursor_bytes += len(text[cursor_chars : match.start()].encode())
        start = cursor_bytes
        cursor_bytes += len(match.group().encode())
        cursor_chars = match.end()
        found.append(
            {"id": 7, "text": match.group(), "special": False, "start": start, "stop": cursor_bytes}
        )
    if special:
        edge = {"id": 0, "text": "<s>", "special": True, "start": None, "stop": None}
        return [edge, *found, edge]
    return found


async def gate() -> Response | None:
    if STATE["delay"]:
        await asyncio.sleep(float(STATE["delay"]))
    if STATE["status"] != 200:
        return JSONResponse({"error": "down", "error_type": "x"}, status_code=int(STATE["status"]))
    return None


@app.post("/__control")
async def control(request: Request) -> Response:
    STATE.update(json.loads(await request.body()))
    return JSONResponse(STATE)


@app.get("/info")
async def info() -> Response:
    if (blocked := await gate()) is not None:
        return blocked
    return JSONResponse(
        {
            "model_id": STATE["model"],
            "model_dtype": "float32",
            "served_model_name": STATE["model"],
            "model_type": {"embedding": {"pooling": "cls"}},
            "max_concurrent_requests": 128,
            "max_input_length": 8192,
            "max_batch_tokens": 4096,
            "max_client_batch_size": 32,
            "auto_truncate": True,
            "tokenization_workers": 4,
            "version": "1.9.4",
        }
    )


@app.get("/health")
async def health() -> Response:
    return JSONResponse({}, status_code=int(STATE["status"]))


@app.post("/v1/embeddings")
async def embeddings(request: Request) -> Response:
    body = json.loads(await request.body())
    STATE["calls"] = int(STATE["calls"]) + 1
    if (blocked := await gate()) is not None:
        return blocked
    texts = body["input"] if isinstance(body["input"], list) else [body["input"]]
    data = [
        {"object": "embedding", "index": i, "embedding": vector(t)} for i, t in enumerate(texts)
    ]
    return JSONResponse(
        {
            "object": "list",
            "data": data,
            "model": STATE["model"],
            "usage": {"prompt_tokens": 0, "total_tokens": 0},
        }
    )


@app.post("/tokenize")
async def tokenize(request: Request) -> Response:
    body = json.loads(await request.body())
    if (blocked := await gate()) is not None:
        return blocked
    texts = body["inputs"] if isinstance(body["inputs"], list) else [body["inputs"]]
    special = body.get("add_special_tokens", True) is True
    return JSONResponse([tokens(t, special=special) for t in texts])


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
