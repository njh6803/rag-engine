"""길이를 먼저 보는 유니코드 정규화(NFC). 이름(`resource_names`), 평가 세트의 질의, 글귀,
꼬리표(`evaluation_queries`), CSV의 문체 칸(`evaluation_csv`)이 함께 쓴다.

순서가 어긋난 결합 문자가 길게 이어진 글의 NFC는 파이썬의 판에 따라 글자 수의 제곱만큼 걸린다(프로브
`.scratch/eval-screen/probes/nfc-long-cells/run.py`). 그래서 상한이 있는 글은 NFC를 하기 전에 길이를
본다.
"""

import unicodedata
from typing import Final

# NFC가 글자 수를 가장 많이 줄이는 배수. 유니코드의 글자 하나는 풀어(NFD) 많아야 네 글자다.
MAX_NFC_SHRINK: Final = 4


def compose_within(text: str, max_length: int) -> str:
    """NFC로 맞춘다. 맞춰도 `max_length` 안에 들 수 없게 긴 글은 그대로 돌려준다. 그 글은
    `max_length`보다 길다."""
    if len(text) > max_length * MAX_NFC_SHRINK:
        return text
    return unicodedata.normalize("NFC", text)
