"""시험용 Qdrant는 비밀 키 없는 요청을 거절한다(qdrant-search 티켓 07, ADR 0046 "설치와 보안").

`RAG_TEST_QDRANT_URL`과 `RAG_TEST_QDRANT_API_KEY`로 받는다. 없거나 답하지 않으면 픽스처가 skip이
아니라 실패시킨다(원칙 I).
"""

import httpx


def _컬렉션_목록(url: str, headers: dict[str, str]) -> int:
    response = httpx.get(f"{url}/collections", headers=headers, trust_env=False, timeout=10)
    return response.status_code


def test_비밀_키가_없으면_401이다(qdrant_url: str) -> None:
    assert _컬렉션_목록(qdrant_url, {}) == 401


def test_비밀_키가_있으면_컬렉션_목록을_준다(qdrant_url: str, qdrant_api_key: str) -> None:
    assert _컬렉션_목록(qdrant_url, {"api-key": qdrant_api_key}) == 200
