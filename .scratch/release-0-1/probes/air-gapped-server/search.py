"""MCP search 를 부르고 문서, 근거 위치, 갱신일만 간추려 찍는다.

쓰는 법: python3 search.py <설치 폴더> <토큰 파일>
"""

import json
import ssl
import sys
import urllib.request
from pathlib import Path

QUERIES = [
    "최저임금위원회의 위원은 어떻게 구성하는가",
    "최저임금의 적용을 받지 않는 사람",
    "자료실 도서는 며칠 동안 빌릴 수 있는가",
    "주 단위로 정해진 임금을 시간급 최저임금액과 비교하려고 환산하는 방법",
]


def short(value):
    if isinstance(value, str):
        return value if len(value) <= 40 else value[:40] + "…"
    if isinstance(value, dict):
        return {key: short(item) for key, item in value.items()}
    if isinstance(value, list):
        return [short(item) for item in value]
    return value


def main() -> None:
    install, token_file = Path(sys.argv[1]), Path(sys.argv[2])
    context = ssl.create_default_context(cafile=str(install / "tls" / "fullchain.pem"))
    token = token_file.read_text().strip()
    for query in QUERIES:
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "search", "arguments": {"query": query, "top_k": 2}},
        }
        request = urllib.request.Request(
            "https://rag.example.com/mcp",
            data=json.dumps(body).encode(),
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
            },
        )
        with urllib.request.urlopen(request, context=context, timeout=60) as response:
            text = response.read().decode()
        lines = [line[5:] for line in text.splitlines() if line.startswith("data:")]
        message = json.loads(lines[-1] if lines else text)
        result = message.get("result", message)
        print(f"질의: {query}")
        payload = result.get("structuredContent")
        if payload is None or result.get("isError"):
            print("  오류:", short(result))
            continue
        print(f"  지식베이스: {payload['knowledge_base']}, 결과 {len(payload['results'])}건")
        for item in payload["results"]:
            shown = {k: v for k, v in item.items() if k not in ("text", "content")}
            print("  -", json.dumps(short(shown), ensure_ascii=False))


main()
