"""명세(커밋 a5c67ab) 139행과 202행의 이름 꼴을 pydantic 모델의 pattern으로 둘 때 되는지 본다.

돌리기: uv run python .scratch/backup-upgrade/probes/contract-patterns/model_pattern.py
"""

from typing import Annotated

import pydantic
from pydantic import BaseModel, Field, ValidationError

print("pydantic", pydantic.VERSION)
BACKUP = r"^rag-engine-[0-9]{8}T[0-9]{6}Z-[a-z0-9][a-z0-9-]{0,31}\.backup$"
SCHEDULE_LOOKAHEAD = r"^(?!(now|command)$)[a-z0-9][a-z0-9-]{0,31}$"


class Backup(BaseModel):
    name: Annotated[str, Field(pattern=BACKUP)]


for value in ["rag-engine-20261206T170000Z-daily.backup", "../x.backup"]:
    try:
        Backup(name=value)
        print("backup ok", value)
    except ValidationError as error:
        print("backup rejected", value, error.errors()[0]["type"])

try:

    class Schedule(BaseModel):
        name: Annotated[str, Field(pattern=SCHEDULE_LOOKAHEAD)]

    Schedule(name="now")
    print("lookahead: model built and accepted 'now'")
except Exception as error:  # noqa: BLE001
    print("lookahead:", type(error).__name__, str(error).splitlines()[0])
