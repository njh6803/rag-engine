"""경로 인자에 pattern 을 주면 OpenAPI 문서(계약 파일이 되는 것)의 그 인자 스키마에 pattern 이
실리는지 본다. 이름 꼴은 명세(커밋 a5c67ab) 139행의 백업 파일 이름이다.

돌리기: uv run python .scratch/backup-upgrade/probes/contract-patterns/path_pattern.py
"""

import json
from typing import Annotated

import fastapi
from fastapi import FastAPI, Path
from fastapi.testclient import TestClient

BACKUP = r"^rag-engine-[0-9]{8}T[0-9]{6}Z-[a-z0-9][a-z0-9-]{0,31}\.backup$"
app = FastAPI()


@app.delete("/backups/{name}", operation_id="delete_backup", status_code=204)
def delete_backup(name: Annotated[str, Path(pattern=BACKUP)]) -> None:
    return None


print("fastapi", fastapi.__version__)
parameter = app.openapi()["paths"]["/backups/{name}"]["delete"]["parameters"][0]
print(json.dumps(parameter["schema"], ensure_ascii=False))
client = TestClient(app)
for name in [
    "rag-engine-20261206T170000Z-daily.backup",
    "..%2Fetc",
    "rag-engine-20261206T170000Z-now.backup.partial",
]:
    print(name, client.delete(f"/backups/{name}").status_code)
