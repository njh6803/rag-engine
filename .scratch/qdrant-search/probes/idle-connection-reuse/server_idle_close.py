"""서버가 쉬는 HTTP 연결을 언제 닫는지 잰다.

연결 하나에 GET을 한 번 보내 답을 다 읽고, 서버가 연결을 닫을 때까지(EOF) 걸린 시간을 찍는다.
`--wait` 초 안에 닫히지 않으면 닫지 않았다고 찍는다. `--count`가 2 이상이면 연결을 0.13초 간격으로
그 수만큼 열고, 걸린 시간을 작은 차례로 한 줄씩 찍는다.

    uv run python .scratch/qdrant-search/probes/idle-connection-reuse/server_idle_close.py \\
        127.0.0.1 56333 /collections --wait 60 --api-key rag-test-qdrant-key --count 40

Qdrant는 `compose.test.yml`의 것이다. TEI는 아래처럼 띄운다(모델 캐시 볼륨이 있는 GPU 개발 PC).

    docker run -d --rm --name idle-probe-tei --gpus all -p 127.0.0.1:18095:80 \\
        -v search-eval-tei-probe-data:/data \\
        ghcr.io/huggingface/text-embeddings-inference:turing-1.9.4 \\
        --model-id BAAI/bge-m3 --port 80 --max-batch-tokens 4096
"""

import argparse
import io
import socket
import sys
import threading
import time


def receive(connection: socket.socket) -> bytes:
    """다음 조각을 받는다. 답을 다 받기 전에 서버가 닫으면 실패한다."""
    received = connection.recv(65536)
    if not received:
        raise EOFError("답을 다 받기 전에 서버가 연결을 닫았다")
    return received


def measure(host: str, port: int, request: bytes, wait: float) -> tuple[str, float | None]:
    """요청 하나를 보내 답의 첫 줄과, 서버가 닫을 때까지 걸린 초(안 닫았으면 `None`)를 낸다."""
    with socket.create_connection((host, port), timeout=10) as connection:
        connection.sendall(request)
        answer = b""
        while b"\r\n\r\n" not in answer:
            answer += receive(connection)
        head, _, body = answer.partition(b"\r\n\r\n")
        length = next(
            int(line.split(b":", 1)[1])
            for line in head.split(b"\r\n")
            if line.lower().startswith(b"content-length:")
        )
        while len(body) < length:
            body += receive(connection)
        answered = time.monotonic()
        status = head.split(b"\r\n", 1)[0].decode()
        connection.settimeout(wait)
        try:
            connection.recv(65536)
        except TimeoutError:
            return status, None
        return status, time.monotonic() - answered


def main() -> None:
    # Windows에서 파일로 돌리면 줄 끝이 CRLF가 된다. 저장소는 LF만 쓴다.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(newline="\n")
    parser = argparse.ArgumentParser()
    parser.add_argument("host")
    parser.add_argument("port", type=int)
    parser.add_argument("path")
    parser.add_argument("--wait", type=float, default=60.0)
    parser.add_argument("--api-key")
    parser.add_argument("--count", type=int, default=1)
    options = parser.parse_args()
    host, port, path = str(options.host), int(options.port), str(options.path)
    wait, count = float(options.wait), int(options.count)
    key = "" if options.api_key is None else f"api-key: {options.api_key}\r\n"
    request = f"GET {path} HTTP/1.1\r\nHost: {host}\r\n{key}\r\n".encode()

    results: list[tuple[str, float | None]] = []

    def run() -> None:
        results.append(measure(host, port, request, wait))

    threads = [threading.Thread(target=run) for _ in range(count)]
    for thread in threads:
        thread.start()
        time.sleep(0.13)
    for thread in threads:
        thread.join()
    if len(results) != count:
        sys.exit(f"{count}번 가운데 {count - len(results)}번을 재지 못했다")

    statuses = sorted({status for status, _ in results})
    print(f"{host}:{port} {path} {len(results)}번, 답: {', '.join(statuses)}")
    for waited in sorted(waited for _, waited in results if waited is not None):
        print(f"{waited:.2f}초 뒤에 닫았다")
    never = sum(1 for _, waited in results if waited is None)
    if never:
        print(f"{never}번은 {wait:.0f}초 동안 닫지 않았다")


main()
