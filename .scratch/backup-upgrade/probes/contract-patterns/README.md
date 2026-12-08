# contract-patterns 프로브

backup-upgrade 명세 검토(2026-12-07, 티켓 단계)가 백업 이름과 일정 이름의 꼴을 계약 파일(`openapi.json`)에 박을 수 있는지 보려고 임시 스크립트로 돌렸고, 티켓 단계 세션이 저장소로 옮겨 다시 돌렸다. 아래 둘을 본다.

- `path_pattern.py`: FastAPI의 경로 인자(`/backups/{name}`)에 `Path(pattern=...)`를 주면 OpenAPI 문서의 그 인자 스키마에 `pattern`이 실리는가. 꼴에 맞는 이름, `..%2Fetc`, `.backup.partial`로 끝나는 이름에 무엇을 돌려주는가.
- `model_pattern.py`: pydantic 모델의 칸에 같은 꼴을 `Field(pattern=...)`로 주면 맞는 이름과 `../`이 든 이름을 어떻게 가르는가. 일정 이름에서 `now`와 `command`를 빼려고 앞보기(`(?!...)`)를 쓴 꼴로 모델을 만들 수 있는가.

이 저장소의 파이썬 환경에서 돈다. 제품의 라우터가 아니라 프로브가 지은 작은 앱과 모델로 쟀다.

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 다시 돌 때 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `path_pattern.py`(출력은 `path_pattern_out.txt`) | 경로 인자의 `pattern`이 OpenAPI 스키마에 실리는지, 세 이름에 돌려주는 상태 코드 | 명세 `.scratch/backup-upgrade/spec.md`의 "관리 API"(백업 이름의 꼴을 경로 인자와 `after`에 둔다) | 이 저장소의 `uv` 환경 | FastAPI 0.162.2(출력 1행), CPython 3.12.10, Windows 10 |
| `model_pattern.py`(출력은 `model_pattern_out.txt`) | 모델 칸의 `pattern`이 이름을 가르는지, 앞보기 꼴로 모델을 만들 수 있는지 | 명세의 "관리 API"(일정 이름에서 `now`와 `command`를 검사 함수로 거부한다) | 이 저장소의 `uv` 환경 | pydantic 2.14.3(출력 1행), CPython 3.12.10, Windows 10 |

## 다시 도는 법

```
uv run python .scratch/backup-upgrade/probes/contract-patterns/path_pattern.py > .scratch/backup-upgrade/probes/contract-patterns/path_pattern_out.txt
uv run python .scratch/backup-upgrade/probes/contract-patterns/model_pattern.py > .scratch/backup-upgrade/probes/contract-patterns/model_pattern_out.txt
```

## 판정할 실행

두 출력 파일은 2026-12-08에 저장소의 스크립트로 돈 실행의 것이다(파일이 마지막으로 고쳐진 때가 01:43:43Z와 01:43:44Z인 것을 `ls -l --time-style=full-iso`로 손으로 봤다). 명세 검토의 임시 스크립트는 출력을 파일로 남기지 않았으므로 근거는 이 실행으로만 든다. 스크립트에 남은 "명세 139행과 202행"은 커밋 `a5c67ab`의 명세다.

## 결과

- 경로 인자의 `pattern`은 OpenAPI 스키마에 `"pattern"`으로 실린다(`path_pattern_out.txt` 2행). 그래서 계약 파일에 이름의 꼴이 박히고, 화면의 API 코드를 만드는 도구도 그 꼴을 본다.
- 꼴에 맞는 이름은 204, `.backup.partial`로 끝나는 이름은 422다(`path_pattern_out.txt` 3행, 5행). `..%2Fetc`는 404다(4행). 이 404는 꼴 검사가 아니라 라우팅이 낸 것으로 보이며(어림), 어느 쪽이든 그 이름이 처리 함수에 닿지 않는다.
- 모델 칸의 `pattern`은 맞는 이름을 받고 `../x.backup`을 `string_pattern_mismatch`로 거부한다(`model_pattern_out.txt` 2~3행).
- 앞보기를 쓴 꼴은 모델을 만들 때 `SchemaError`가 난다(`model_pattern_out.txt` 4행). pydantic의 기본 정규식 엔진이 앞보기를 받지 않는 것으로 보인다(어림). 그래서 명세는 `now`와 `command`를 꼴이 아니라 검사 함수로 거부한다.

## 재지 않은 것

- pydantic의 `regex_engine="python-re"` 설정으로 앞보기를 받게 하는 길. 명세가 검사 함수를 골라 재지 않았다.
- 제품의 계약 파일을 만드는 길(`tests/server/test_openapi_contract.py`)에 이 꼴이 그대로 실리는지. 경로를 짓는 서버 티켓이 계약 파일을 고칠 때 본다.
