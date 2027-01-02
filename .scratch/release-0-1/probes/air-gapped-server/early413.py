"""상한보다 큰 파일을 길이를 적지 않고(chunked) API 포트로 보내며, 언제 답이 오는지 본다.

쓰는 법: python3 early413.py <설치 폴더> <토큰 파일>
조각 하나(1MiB)를 보낼 때마다 잠깐 쉬며 답을 읽어 본다. 다 보내기 전에 413 이 오면 지난 것이다.
"""

import select
import socket
import ssl
import sys
import time
from pathlib import Path

HOST = "rag.example.com"
PIECE = 1024 * 1024
TOTAL_PIECES = 400  # 기본 상한 100MiB 의 네 배
BOUNDARY = "check413boundary"


def chunk(data: bytes) -> bytes:
    return f"{len(data):X}\r\n".encode() + data + b"\r\n"


def read_if_ready(sock: ssl.SSLSocket) -> bytes:
    """TLS 의 세션 티켓처럼 HTTP 가 아닌 것은 답으로 치지 않는다. 글자를 읽었을 때만 답이다."""
    if not (select.select([sock], [], [], 0)[0] or sock.pending()):
        return b""
    sock.settimeout(0.05)
    try:
        return sock.recv(4096)
    except (TimeoutError, ssl.SSLWantReadError):
        return b""
    finally:
        sock.settimeout(30)


def send_until_answer(sock: ssl.SSLSocket) -> tuple[int, bytes]:
    for sent in range(1, TOTAL_PIECES + 1):
        sock.sendall(chunk(b"0" * PIECE))
        time.sleep(0.01)
        received = read_if_ready(sock)
        if received:
            return sent, received
    return TOTAL_PIECES, b""


def request_head(token: str) -> bytes:
    return (
        "POST /api/v1/ingest/documents HTTP/1.1\r\n"
        f"Host: {HOST}\r\n"
        f"Authorization: Bearer {token}\r\n"
        f"Content-Type: multipart/form-data; boundary={BOUNDARY}\r\n"
        "Transfer-Encoding: chunked\r\n\r\n"
    ).encode()


def file_part() -> bytes:
    return (
        f"--{BOUNDARY}\r\n"
        'Content-Disposition: form-data; name="key"\r\n\r\ncheck/too-large.pdf\r\n'
        f"--{BOUNDARY}\r\n"
        'Content-Disposition: form-data; name="file"; filename="too-large.pdf"\r\n'
        "Content-Type: application/pdf\r\n\r\n"
    ).encode()


def main() -> None:
    install, token_file = Path(sys.argv[1]), Path(sys.argv[2])
    context = ssl.create_default_context(cafile=str(install / "tls" / "fullchain.pem"))
    token = token_file.read_text().strip()
    with (
        socket.create_connection((HOST, 443), timeout=30) as raw,
        context.wrap_socket(raw, server_hostname=HOST) as sock,
    ):
        sock.sendall(request_head(token) + chunk(file_part()))
        sent, received = send_until_answer(sock)
        print(f"보낸 파일: {sent}MiB / {TOTAL_PIECES}MiB, 답을 읽었다: {bool(received)}")
        if received:
            response = received.decode(errors="replace")
            print(response.split("\r\n")[0])
            print(response.split("\r\n\r\n")[-1][:400])


main()
