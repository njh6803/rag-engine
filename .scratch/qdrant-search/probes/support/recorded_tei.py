"""임베딩 서버 자리에 세우는 흉내 서버. 토큰 나누기를 진짜 낱말표로 한다.

조각의 경계는 토큰 수로 정해진다. bge-m3와 낱말표가 같은 XLM-R의 sentencepiece 모델로 나누면, 색인한
조각의 글이 저장소의 추론 기록(`evals/public-docs/records`)과 같아져 기록된 실제 벡터를 그대로 쓴다.
기록에 없는 글의 임베딩을 물으면 실패로 답하고 그 수를 센다(`/__state`의 `missed`). 지어낸 벡터가
섞이지 않게 하려는 것이다.

쓰는 법: uv run --with sentencepiece==0.2.3 --with tokenizers==0.22.2 \
    --with protobuf==7.37.1 python .scratch/qdrant-search/probes/support/recorded_tei.py \
    <포트> <sentencepiece 모델 파일>
버전을 적지 않으면 뜨지 않는다. tokenizers 1.0.0에는 여기서 쓰는 `Metaspace`가 그 자리에 없다.
"""

import sys
from pathlib import Path

import tokenizers.normalizers as normalizers
import tokenizers.pre_tokenizers as pre_tokenizers
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from sentencepiece import sentencepiece_model_pb2
from tokenizers import Regex, Tokenizer
from tokenizers.models import Unigram

PROTO = sentencepiece_model_pb2.ModelProto()
PROTO.ParseFromString(Path(sys.argv[2]).read_bytes())
VOCAB = [("<s>", 0.0), ("<pad>", 0.0), ("</s>", 0.0), ("<unk>", 0.0)]
VOCAB += [(piece.piece, piece.score) for piece in PROTO.pieces[3:]] + [("<mask>", 0.0)]
MODEL = Tokenizer(Unigram(VOCAB, unk_id=3, byte_fallback=False))
MODEL.normalizer = normalizers.Sequence(
    [
        normalizers.Precompiled(PROTO.normalizer_spec.precompiled_charsmap),
        normalizers.Replace(Regex(" {2,}"), " "),
    ]
)
MODEL.pre_tokenizer = pre_tokenizers.Metaspace(prepend_scheme="always")
STATE = {"missed": 0, "tokenized": 0}
app = FastAPI()


def tokens(text: str, *, special: bool) -> list[dict[str, object]]:
    offsets = [0]
    for letter in text:
        offsets.append(offsets[-1] + len(letter.encode()))
    encoded = MODEL.encode(text, add_special_tokens=False)
    found: list[dict[str, object]] = [
        {"id": i, "text": piece, "special": False, "start": offsets[start], "stop": offsets[stop]}
        for i, piece, (start, stop) in zip(
            encoded.ids, encoded.tokens, encoded.offsets, strict=True
        )
    ]
    if special:
        edge = {"id": 0, "text": "<s>", "special": True, "start": None, "stop": None}
        return [edge, *found, edge]
    return found


@app.get("/__state")
async def state() -> Response:
    return JSONResponse(STATE)


@app.get("/info")
async def info() -> Response:
    return JSONResponse(
        {
            "model_id": "BAAI/bge-m3",
            "model_dtype": "float32",
            "served_model_name": "BAAI/bge-m3",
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


@app.post("/tokenize")
async def tokenize(request: Request) -> Response:
    body = await request.json()
    texts = body["inputs"] if isinstance(body["inputs"], list) else [body["inputs"]]
    STATE["tokenized"] += len(texts)
    special = body.get("add_special_tokens", True)
    return JSONResponse([tokens(text, special=special) for text in texts])


@app.post("/v1/embeddings")
async def embeddings(request: Request) -> Response:
    body = await request.json()
    STATE["missed"] += len(body["input"]) if isinstance(body["input"], list) else 1
    return JSONResponse({"error": "not recorded", "error_type": "x"}, status_code=422)


uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
