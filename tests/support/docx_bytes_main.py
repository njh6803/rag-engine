"""DOCX 하나를 지어 표준 출력에 base64로 낸다. 브라우저 e2e가 올릴 문서를 만들 때 프로세스로
부른다(`web/apps/admin/e2e/stack.ts`의 `docxBytes`).

`python -m tests.support.docx_bytes_main`을 저장소 루트에서 치고, 표준 입력으로 JSON 배열을
준다. 항목은 문단의 글이거나 `[수준, 글]` 꼴의 제목이다(`docx_outline`). 명령줄이 아니라 표준
입력으로 받는 것은 윈도우에서 한글 인자가 깨질 수 있어서다.
"""

import base64
import json
import sys

from tests.support.docx_files import docx_outline


def main() -> None:
    entries: list[str | tuple[int, str]] = [
        item if isinstance(item, str) else (item[0], item[1])
        for item in json.loads(sys.stdin.buffer.read().decode("utf-8"))
    ]
    sys.stdout.write(base64.b64encode(docx_outline(*entries)).decode("ascii"))


if __name__ == "__main__":
    main()
