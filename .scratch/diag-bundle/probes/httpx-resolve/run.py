"""httpx 비동기 클라이언트가 호스트 이름을 다시 푸는지 잰다(diag-bundle 티켓 03).

1. 이름(`localhost`)으로 요청하면 `socket.getaddrinfo`를 어느 스레드에서 부르는지.
2. 푼 주소(`127.0.0.1`)로 요청하고 `Host` 머리만 원래 이름으로 주면 `getaddrinfo`를 부르는지.
3. `https`에서 푼 주소로 잇고 TLS 서버 이름(`sni_hostname`)을 원래 이름으로 주면 인증서 검증이
   되는지, 주지 않으면 어떻게 되는지, 서버가 본 SNI가 무엇인지.

일회용 인증서를 만들려고 `cryptography`를 쓴다. 이 저장소가 선언한 의존성이 아니라 다른 의존성이
끌고 온 것이라 제품 코드와 시험은 쓰지 않는다.
"""

import asyncio
import datetime
import socket
import ssl
import sys
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

calls: list[tuple[str, str]] = []
real_getaddrinfo = socket.getaddrinfo


def spy(
    host: str | bytes | None,
    port: str | bytes | int | None,
    family: int = 0,
    type: int = 0,  # noqa: A002 - socket.getaddrinfo의 인자 이름이다
    proto: int = 0,
    flags: int = 0,
):  # noqa: ANN202 - 반환 형식은 socket.getaddrinfo의 것을 그대로 따른다
    calls.append((str(host), threading.current_thread().name))
    return real_getaddrinfo(host, port, family, type, proto, flags)


def main() -> None:
    asyncio.run(probe())
    print("python", sys.version.split()[0], "httpx", httpx.__version__)


ANSWER = b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"


async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    await reader.readuntil(b"\r\n\r\n")
    writer.write(ANSWER)
    await writer.drain()
    writer.close()


def make_certificate(name: str, directory: Path) -> tuple[Path, Path]:
    key = ec.generate_private_key(ec.SECP256R1())
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = datetime.datetime.now(datetime.UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]), critical=False)
        .sign(key, hashes.SHA256())
    )
    certificate_path = directory / "cert.pem"
    key_path = directory / "key.pem"
    certificate_path.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return certificate_path, key_path


def record_sni(
    seen: list[str | None],
) -> Callable[[ssl.SSLObject, str | None, ssl.SSLContext], None]:
    def callback(_socket: ssl.SSLObject, name: str | None, _context: ssl.SSLContext) -> None:
        seen.append(name)

    return callback


async def probe() -> None:
    setattr(socket, "getaddrinfo", spy)  # noqa: B010 - 호출을 세려고 바꾼다
    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = int(server.sockets[0].getsockname()[1])

    print("-- 1. 이름 그대로 요청(localhost):")
    async with httpx.AsyncClient(trust_env=False) as client:
        response = await client.get(f"http://localhost:{port}/")
    print("   상태", response.status_code, "getaddrinfo 호출", calls)
    calls.clear()

    print("-- 2. 푼 주소로 요청, Host는 원래 이름:")
    async with httpx.AsyncClient(trust_env=False) as client:
        response = await client.get(
            f"http://127.0.0.1:{port}/", headers={"Host": f"localhost:{port}"}
        )
    print("   상태", response.status_code, "getaddrinfo 호출", calls)
    server.close()

    print("-- 3. https: 푼 주소로 잇고 SNI와 인증서 검증은 원래 이름(svc.reach.test):")
    with tempfile.TemporaryDirectory() as directory:
        certificate_path, key_path = make_certificate("svc.reach.test", Path(directory))
        server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_context.load_cert_chain(certificate_path, key_path)
        seen_sni: list[str | None] = []
        server_context.sni_callback = record_sni(seen_sni)
        tls_server = await asyncio.start_server(handle, "127.0.0.1", 0, ssl=server_context)
        tls_port = int(tls_server.sockets[0].getsockname()[1])
        verify = ssl.create_default_context(cafile=str(certificate_path))
        cases: tuple[tuple[str, dict[str, str]], ...] = (
            ("SNI를 원래 이름으로", {"sni_hostname": "svc.reach.test"}),
            ("SNI를 주지 않음(주소로 검증)", {}),
        )
        for label, extensions in cases:
            async with httpx.AsyncClient(trust_env=False, verify=verify) as client:
                try:
                    response = await client.get(
                        f"https://127.0.0.1:{tls_port}/",
                        headers={"Host": f"svc.reach.test:{tls_port}"},
                        extensions=extensions,
                    )
                    print(f"   {label}: 상태", response.status_code)
                except httpx.HTTPError as error:
                    print(f"   {label}: 실패", type(error).__name__)
        print("   서버가 본 SNI", seen_sni)
        tls_server.close()


main()
