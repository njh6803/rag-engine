"""Qdrant, 임베딩 서버, 리랭커로 가는 요청은 환경 변수의 프록시로 나가지 않는다(qdrant-search 티켓
08, 명세 "설정"). 프록시를 따르면 비밀 키와 질의의 글이 프록시로 나간다.

셋을 부른 뒤 프록시 자리의 작은 서버가 요청을 하나도 받지 않았는지로 본다. 임베딩 서버와 리랭커의
클라이언트를 만드는 곳 넷(서버, 작업자, 평가 도구 둘)은 모두 `model_server_client`를 거치고, 아래
시험이 `src`의 다른 httpx 클라이언트와 요청 함수도 환경 변수를 따르지 않는지 본다.
"""

import ast
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import pytest
from tests.support.local_services import answering, serve
from tests.support.tei_server import serve_stub
from tests.support.tei_stub import TeiStub

from rag_engine.adapters.qdrant import QdrantSearchCopy
from rag_engine.adapters.tei import TeiEmbedder, TeiReranker, model_server_client

SRC = Path(__file__).resolve().parents[2] / "src"
_PROXY_VARIABLES = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")


def _use_proxy(monkeypatch: pytest.MonkeyPatch, address: str) -> None:
    for name in _PROXY_VARIABLES:
        monkeypatch.setenv(name, address)
        monkeypatch.setenv(name.lower(), address)
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)


async def test_임베딩과_리랭커와_Qdrant_요청은_프록시로_나가지_않는다(
    monkeypatch: pytest.MonkeyPatch,
    make_search_copy: Callable[..., QdrantSearchCopy],
) -> None:
    async with serve(answering("502 Bad Gateway")) as (port, proxy):
        _use_proxy(monkeypatch, f"http://127.0.0.1:{port}")
        with (
            serve_stub(TeiStub()) as embedding_url,
            serve_stub(TeiStub(model_id="reranker")) as reranker_url,
        ):
            embedding = model_server_client(embedding_url, timeout_seconds=10)
            reranking = model_server_client(reranker_url, timeout_seconds=10)
            embedder = TeiEmbedder(
                embedding,
                model="BAAI/bge-m3",
                dimensions=16,
                max_chunk_tokens=512,
                batch_size=8,
            )
            reranker = TeiReranker(reranking, model="reranker", batch_size=8, max_chunk_tokens=512)

            vectors = await embedder.embed(["휴가"])
            scores = await reranker.rerank("휴가", ["휴가 규정"])

            await embedding.aclose()
            await reranking.aclose()
        copy = make_search_copy()
        await copy.create_collection(uuid4(), 4)

    assert (len(vectors), len(scores)) == (1, 1)
    assert proxy.requests == []


# 없는 인증서 파일의 이름이다. `tmp_path`에는 한글 시험 이름이 들어 Windows의 `ssl`이 그 경로를 열지
# 못하므로, 영문으로만 된 상대 경로를 준다.
_MISSING_CERTIFICATE = "no-such-certificate.pem"


async def test_Qdrant의_https_주소는_SSL_CERT_FILE을_읽는다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SSL_CERT_FILE", _MISSING_CERTIFICATE)

    with pytest.raises(FileNotFoundError):
        QdrantSearchCopy("https://qdrant.example.test", "key", "rag_test_cert")


def test_모델_서버의_클라이언트도_SSL_CERT_FILE을_읽는다(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SSL_CERT_FILE", _MISSING_CERTIFICATE)

    with pytest.raises(FileNotFoundError):
        model_server_client("https://tei.example.test", timeout_seconds=10)


# 요청을 보내거나 보내는 객체를 만드는 `httpx`의 이름.
_SENDERS = frozenset(
    {"AsyncClient", "Client", "request", "stream", "get", "post", "put", "patch", "delete"}
    | {"head", "options"}
)


def _closes_environment(call: ast.Call) -> bool:
    return any(
        keyword.arg == "trust_env"
        and isinstance(keyword.value, ast.Constant)
        and keyword.value.value is False
        for keyword in call.keywords
    )


def _clients_following_environment(source: str) -> list[int]:
    """`httpx`의 클라이언트를 만들거나 함수로 요청을 보내면서 `trust_env=False`를 적지 않은 줄과, 그
    이름을 `from httpx import`로 들여와 이 검사를 비켜 가는 줄."""
    lines: list[int] = []
    for node in ast.walk(ast.parse(source)):
        match node:
            case ast.ImportFrom(module="httpx", names=names):
                if any(alias.name in _SENDERS for alias in names):
                    lines.append(node.lineno)
            case ast.Call(func=ast.Attribute(value=ast.Name(id="httpx"), attr=attr)):
                if attr in _SENDERS and not _closes_environment(node):
                    lines.append(node.lineno)
            case _:
                pass
    return sorted(lines)


def test_이_저장소의_httpx_클라이언트는_환경_변수를_따르지_않는다() -> None:
    files = sorted(SRC.rglob("*.py"))
    assert files

    found = {
        f"{path.relative_to(SRC).as_posix()}:{line}"
        for path in files
        for line in _clients_following_environment(path.read_text(encoding="utf-8"))
    }

    assert found == set()


def test_환경_변수를_따르는_클라이언트를_잡는다() -> None:
    source = (
        "import httpx\n"
        "a = httpx.AsyncClient(base_url='x')\n"
        "b = httpx.Client(trust_env=True)\n"
        "c = httpx.AsyncClient(trust_env=False)\n"
        "d = httpx.get('x')\n"
        "from httpx import AsyncClient\n"
        "from httpx import HTTPError\n"
    )

    assert _clients_following_environment(source) == [2, 3, 5, 6]
