"""진단 묶음의 사실 칸 `settings`가 싣는 값(diag-bundle 명세 "사실 칸").

어느 설정을 어떻게 싣는지의 분류는 설정을 읽는 어댑터 옆에 있다(`adapters/diag_settings.py`). 이
모듈은 분류를 거친 결과의 모양과, 그 결과를 묶음의 글로 옮기는 일만 맡는다. 응용 층은 설정
라이브러리를 import하지 못하므로 이 값만 받는다.
"""

from dataclasses import dataclass

from rag_engine.domain.entities import JsonValue

# 묶음에 싣는 환경 변수는 설정의 목록에 있는 것과 이 하나뿐이다(명세 "사실 칸"). 서버 경로 커넥터가
# 환경 변수에서 직접 읽는 값이라 설정의 목록에 없다.
SOURCES_DIR_VARIABLE = "RAG_SOURCES_DIR"


@dataclass(frozen=True, slots=True)
class SettingValue:
    """설정 하나. `name`은 환경 변수의 이름이다. 호스트와 포트만 싣는 설정은 `value`와 `default`가
    `<호스트>:<포트>` 꼴의 글이고 주소로 읽히지 않으면 `None`이다. 기본값이 없는 설정은 `default`와
    `changed`가 `None`이다. `changed`는 줄이기 전의 값끼리 견준 결과다."""

    name: str
    value: JsonValue
    default: JsonValue
    changed: bool | None


@dataclass(frozen=True, slots=True)
class SettingsReport:
    """분류를 거친 설정. `values`는 싣는 설정이고 `withheld`는 싣지 않은 설정의 이름이다."""

    values: tuple[SettingValue, ...]
    withheld: tuple[str, ...]


def settings_document(report: SettingsReport) -> JsonValue:
    """사실 칸 `settings`의 값. `values`와 `withheld`를 이름 차례로 적는다."""
    return {
        "values": [
            {
                "name": entry.name,
                "value": entry.value,
                "default": entry.default,
                "changed": entry.changed,
            }
            for entry in sorted(report.values, key=lambda entry: entry.name)
        ],
        "withheld": sorted(report.withheld),
    }
