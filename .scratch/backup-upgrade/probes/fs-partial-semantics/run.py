"""닫는 쪽이 `.partial`을 지우는 길과 이미 있으면 실패하는 놓기가 기대는 파일 시스템의 동작을 잰다.

명세(커밋 a5c67ab의 182행, 닫는 쪽이 `.partial`을 지운다)와 명세 검토가 제안한 규칙(실패 기록을 이미
있으면 실패하는 꼴로 놓는다)을 받친다. 같은 스크립트를 Windows 호스트와 리눅스 컨테이너에서 돌려
견준다.

돌리기(Windows): uv run --no-project python run.py
돌리기(리눅스): docker run --rm -i --entrypoint python <서버 이미지> - < run.py
"""

import os
import platform
import sys
import tempfile
from collections.abc import Callable


def attempt(label: str, action: Callable[[], object]) -> None:
    try:
        action()
        print(f"{label}: ok")
    except OSError as error:
        winerror = getattr(error, "winerror", None)
        print(f"{label}: {type(error).__name__} errno={error.errno} winerror={winerror}")


print(f"platform={platform.system()} python={sys.version.split()[0]}")
with tempfile.TemporaryDirectory() as root:
    partial = os.path.join(root, "s.backup.partial")
    complete = os.path.join(root, "s.backup")
    # 1. 만드는 쪽이 .partial 을 연 채 쓰는 동안 닫는 쪽이 지운다
    handle = open(partial, "wb")
    handle.write(b"x" * 1000)
    attempt("1. 열린 .partial 을 지우기", lambda: os.remove(partial))
    handle.write(b"y" * 1000)
    handle.close()
    attempt("1b. 그 뒤 만드는 쪽의 이름 바꾸기", lambda: os.rename(partial, complete))
    print(f"1c. 남은 파일: {sorted(os.listdir(root))}")
    for name in os.listdir(root):
        os.remove(os.path.join(root, name))
    # 2. 이름 바꾸기가 먼저, 지우기가 뒤 / 지우기가 먼저, 이름 바꾸기가 뒤 (파일은 닫힌 채)
    with open(partial, "wb") as f:
        f.write(b"z")
    attempt("2a. 이름 바꾸기 먼저", lambda: os.rename(partial, complete))
    attempt("2b. 그 뒤 .partial 지우기", lambda: os.remove(partial))
    os.remove(complete)
    with open(partial, "wb") as f:
        f.write(b"z")
    attempt("2c. 지우기 먼저", lambda: os.remove(partial))
    attempt("2d. 그 뒤 이름 바꾸기", lambda: os.rename(partial, complete))
    # 3. 실패 기록을 임시 파일에 쓴 뒤 최종 이름에 놓기. 이미 있으면 실패해야 한다
    failed = os.path.join(root, "s.failed.json")
    tmp1 = os.path.join(root, "s.failed.json.tmp-1")
    tmp2 = os.path.join(root, "s.failed.json.tmp-2")
    for tmp, body in ((tmp1, b'{"code":"interrupted"}'), (tmp2, b'{"code":"no_space"}')):
        with open(tmp, "wb") as f:
            f.write(body)
    attempt("3a. 첫째 기록 os.link", lambda: os.link(tmp1, failed))
    attempt("3b. 둘째 기록 os.link(이미 있다)", lambda: os.link(tmp2, failed))
    with open(failed, "rb") as f:
        print(f"3c. 남은 기록: {f.read().decode()}")
    attempt("3d. 둘째 기록 open(x)", lambda: open(failed, "xb").close())
    print(f"3e. 남은 파일: {sorted(os.listdir(root))}")
