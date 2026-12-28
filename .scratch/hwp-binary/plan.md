# hwp-binary: HWP 5.0과 옛 HWP 3.0을 읽어 본문과 표의 칸이 쪽 번호와 함께 검색되고, 표를 조각에 적는 모양을 지식베이스마다 고른다
**슬라이스:** 3
**Blocked by:** admin, release-0-1
**설계:** ADR 0037, 0044. 일지 `docs/journal/2026-12-24-0900-hwp-binary-design.md`

국내 기관 문서에는 HWPX가 아닌 `.hwp` 파일이 여전히 많다. 이 기능이 끝나면 `.hwp` 파일도 PDF, DOCX, HWPX처럼 올리고 수집한다. 읽는 것은 셋이다. 지금의 한글도 저장하는 HWP 5.0, 한글 97까지 쓰던 옛 형식인 HWP 3.0, 배포용 문서로 저장한 HWP(암호를 몰라도 열리지만 수정이나 복사를 막아 둔 파일)다. 검색 결과에는 HWP와 HWPX에서도 쪽 번호가 실린다. 글상자, 각주, 표와 그림의 제목, 한글이 자동으로 매긴 번호도 두 형식에서 함께 읽는다. 표는 합쳐진 칸의 정보를 남겨 두고(PDF는 어느 칸이 합쳐졌는지 알 수 없어 그 자리가 빈 칸으로 남는다), 조각(문서를 검색 단위로 자른 글의 토막)에 적는 모양을 지식베이스마다 고른다.

이 기능의 설계(ADR 0037, 0044, 2026-12-24)가 정한 것: 읽는 도구 둘과 쪽 번호와 읽는 글, 배포용과 암호와 옛 형식을 다루는 법, 제품에 넣는 것은 ADR 0037에 있다. 표를 보관하고 적는 모양, 표로 읽지 않는 표, 조각보다 긴 표, 표 제목과 행 범위는 ADR 0044에 있다. 고르지 않은 안과 명세에 넘긴 것도 두 ADR에 있고, 여기에는 범위와 차례만 적는다. 처음 적은 범위는 HWP 5.0의 본문과 표였고, 설계에서 이렇게 달라졌다. HWP 3.0과 배포용으로 저장한 HWP도 읽는다(HWP 3.0은 `docs/PRD.md`의 1.0 범위에도 더했다). 쪽 번호, 글상자, 각주, 표와 그림의 제목, 자동 번호는 HWPX에도 더한다. 표의 규칙은 PDF, DOCX, HWPX에도 적용하고, 표 모양을 지식베이스마다 고르는 설정이 는다. 키워드 검색은 같은 한자의 두 코드를 같은 글자로 본다. 상용 파서는 연동하지 않는다. 처음에 물은 재배포 라이선스는 고지를 함께 실으면 된다. python-hwpx는 Apache-2.0, rhwp는 MIT이고, rhwp 안에 든 글꼴 자료 하나는 AGPL과 OFL 가운데 OFL을 골라 쓴다(ADR 0037 "제품에 넣는 것").

차례: 이 기능은 화면이 있어 명세 전에 화면을 그린다(ADR 0026 "화면 그림을 명세 앞에 둔다"). 그릴 화면은 여섯이다.

1. 지식베이스 생성 창과 지식베이스 화면의 설정: '표 모양'을 고르는 칸.
2. 문서 목록: 일부만 읽은 문서의 한 줄 알림, 배포용으로 저장한 HWPX를 건너뛴 까닭.
3. 문서 화면: 2의 둘, 쪽 없이 읽은 문서의 '다시 수집' 단추, 조각 목록에 보이는 표와 행 범위.
4. 검색 시험의 결과 카드: 표가 든 조각과 행 범위. 지금은 조각의 글을 글자 그대로 보여 주므로 마크다운의 구분선과 HTML 태그가 그대로 보인다. 표로 그려 보일지를 여기서 정한다.
5. 시스템 화면의 '릴리스' 부분: 한컴이 요구하는 문구 한 줄.
6. 파일 올리기 창: 받는 형식의 문구.

닫힌 목록이 아니고, 화면을 그리는 세션이 두 ADR로 다시 센다. 차례는 화면 그림(`.scratch/hwp-binary/design/`), 명세, 티켓, 구현이다. 첫 티켓은 계약을 바꾸는 티켓이다. 파서 인터페이스에는 표의 칸 구조, 일부만 읽었다는 표시, 배포용이라는 까닭이 늘고, 검색 도구의 결과에는 행 범위가 는다(두 ADR의 Consequences "버전").

설계에서 돌린 측정은 `.scratch/hwp-binary/probes/`에 있고, 무엇을 재고 어떻게 다시 돌리는지는 그 README가 적는다. 문서 파일은 저장소에 없고 주소와 해시만 있다. 재지 않은 것은 ADR 0037의 Consequences에 있다.

구현 티켓이 고칠 곳(설계 세션이 커밋 `3c989da2`에서 찾았다. 닫힌 목록이 아니고, 명세와 티켓을 쓰는 세션이 다시 찾는다):

- **받는 형식.** `src/rag_engine/domain/media_types.py` 1·17행의 확장자 표, `src/rag_engine/domain/connectors.py` 17행의 약속, 문구를 적은 `src/rag_engine/app/ingest.py` 167행과 `src/rag_engine/server/ingest_api.py` 40·77행과 `src/rag_engine/adapters/ingest_command.py` 174행이다. 화면은 `web/apps/admin/` 아래의 `api/documents/index.ts` 21행, `hooks/queries/documents/upload.ts` 2·35행, `format/documents.ts` 9~10행(형식의 이름을 정하는 표), `components/organisms/UploadDialog.tsx` 189·265행과 그 stories 41행, `components/organisms/OriginalPanel.tsx` 65행, 시험 `components/pages/DocumentsPage.test.tsx` 1175·1256행이다.
- **파서와 실행기.** `src/rag_engine/domain/parsing.py`, `src/rag_engine/domain/entities.py` 397행의 `Block`과 436행의 `ChunkLocation`, `src/rag_engine/adapters/parsers/`의 파서 셋(표를 글로 바꾸는 자리와 머리말), `runner.py` 68행(결과를 넘기는 모양)과 134행(제한 시간에 자식 프로세스만 끝내는 자리)과 180·205행(파서의 버전을 라이브러리 하나에서 읽는 자리), `pyproject.toml` 30행의 python-hwpx 번호와 46~49행의 파서 등록이다. 시험 `tests/adapters/test_hwpx_parser.py` 3행은 HWPX에 쪽 번호가 없다고 적는다.
- **조각 나누기와 키워드.** `src/rag_engine/adapters/chunking.py` 259행의 `_split_table`, `src/rag_engine/adapters/index_elements.py` 24·27행의 두 규칙 버전, `src/rag_engine/adapters/kiwi.py` 42행이다. HTML 태그를 키워드에서 거르는 일은 `src/rag_engine/app/index_document.py` 621행과 `src/rag_engine/app/keyword_copy.py` 100행의 두 길에 모두 걸려야 한다. 뒤의 것은 원본을 다시 읽지 않고 저장한 조각의 글만으로 키워드를 다시 만든다.
- **'표 모양' 설정이 드나드는 곳.** `src/rag_engine/domain/entities.py` 256행의 `ChunkingConfig`, `domain/knowledge_base_rules.py` 58행, `app/knowledge_base_checks.py` 37행, `adapters/postgres/tables.py` 103행과 `adapters/postgres/catalog.py` 127·148·159행과 새 마이그레이션, `server/admin_knowledge_base_api.py` 112행과 `server/admin_knowledge_base_models.py` 30·67·150·263행, 화면의 `KnowledgeBaseCreateDialog.tsx`와 `KnowledgeBaseDetailView.tsx`다. 처음 값을 설정 파일에서도 받으면 `adapters/settings.py` 76·214행과 `adapters/diag_settings.py` 60행이, 명령줄 평가 도구에서도 고르게 하면 `adapters/eval_environment.py` 156행과 `adapters/eval_set_reader.py` 119·268행과 `app/check_eval_database.py` 118행과 `domain/eval_set.py` 127·159행이 는다.
- **문서 상태와 설명 글.** `src/rag_engine/domain/entities.py` 81행의 `SkipReason`, `adapters/postgres/tables.py` 181행의 검사 조건, `web/apps/admin/components/organisms/DocumentTable.tsx` 48행이다. 일부만 읽었다는 칸을 새 내용이 올 때 비우는 자리는 `src/rag_engine/app/ingest.py` 510행의 `_update_content`이고, 같은 파일을 다시 읽었을 때 바꾸는 자리는 새 조각을 쓰는 `src/rag_engine/app/index_document.py` 456행의 `_replace_chunks`다. 건너뛴 까닭을 비우는 같은 파일 316행의 `_parse_and_save`와 `src/rag_engine/app/reingest_document.py` 73행에서는 이 칸을 비우지 않는다. 쪽 없이 읽은 문서를 다시 읽게 하는 자리는 `src/rag_engine/app/index_document.py` 442행의 `_is_reusable`, `src/rag_engine/app/reingest_document.py` 36행의 `_RETRYABLE`, `src/rag_engine/app/sync_source.py` 601행의 `_Standing`, `web/apps/admin/components/organisms/DocumentHeader.tsx` 38행의 `isReingestable`이다. 다시 읽다가 실패한 문서를 검색에 남기는 자리는 `src/rag_engine/app/index_document.py` 405행의 `_record_permanent_failure`와 `src/rag_engine/app/job_failure.py` 64행의 `exhaust`다. 글을 다시 뽑은 문서의 옛 조각을 새 색인 버전으로 옮기지 않게 하는 자리는 `src/rag_engine/app/keyword_copy.py` 56행의 `read_copy_sources`다. 쪽 번호와 전문을 설명한 글은 `src/rag_engine/server/tool_models.py` 53·159·166행과 `src/rag_engine/server/admin_document_models.py` 19·88·96행에 있다. 생성 파일 `openapi.json`과 `web/packages/api-client/src/generated/openapi.ts`가 따라 바뀐다.
- **명세가 정할 것: 일부만 읽었다는 칸과 색인 버전.** 일부만 읽었다는 칸을 어느 색인 버전의 조각에 맞춰 바꿀지다(PR 254의 리뷰가 짚었다). 지금 코드(`src/rag_engine/app/index_document.py`의 `_replace_chunks`)는 현재 버전과 만드는 중인 버전의 조각을 한 작업 단위에서 함께 바꾸므로, 거기서 이 칸도 바꾸면 검색에 쓰이는 조각과 어긋나지 않는다. 다만 임베딩 모델을 바꾼 재색인처럼 현재 버전을 대상에서 빼는 때에는(`src/rag_engine/app/live_versions.py`의 `unservable_current_ids`) 만드는 중인 버전에만 새 조각이 들어간다. 그때 '쪽 번호 없이 읽었습니다'를 바로 지우면, 현재 버전의 조각에는 아직 쪽이 없는데 화면에서는 그 한 줄이 사라진다. 모델을 바꾸지 않은 재색인에서도 `qdrant-search`가 짓는 규칙(ADR 0008 이력 2026-12-24)이 들어오면 같은 일이 난다. '다시 수집'한 문서의 조각을 만드는 중인 버전은 받고 현재 버전은 임베딩 서버가 거절했을 때, 지금 코드는 현재 버전의 조각을 지우지만(`src/rag_engine/app/index_failure.py`의 `mark_version_failed`) 그 규칙은 지금 내용으로 만든 조각이면 남기므로 쪽 없는 조각이 남는다. 조각을 다시 만들 버전의 범위도 그 이력이 바꾸므로 그 규칙과 함께 정한다.
- **표를 보여 주는 화면.** `web/apps/admin/components/organisms/ParsedContentPanel.tsx` 75행(글을 ` | `로 갈라 표를 그린다), `components/molecules/SearchResultCard.tsx` 42행, `components/organisms/ChunkPanel.tsx` 133행이다.
- **이미지와 문서.** `deploy/images/Dockerfile` 117행의 작업자 단계다. rhwp와 함께 라이선스 고지 셋을 넣는다(ADR 0037 "제품에 넣는 것"). 서버와 작업자 이미지의 내용물이 같다고 적은 문장은 같은 파일 2행, `README.md` 60행, `.scratch/release-image/spec.md` 133행에 있고, rhwp가 작업자 이미지에만 들면 셋 모두 달라진다. `docs/constitution/tech.md` 16행(파서 칸)과 26행(컨테이너 칸)을 고치고 헌법 버전의 셋째 자리를 올린다. `deploy/standalone/README.md`에는 받는 파일, 배포용 문서를 읽는다는 것, 한컴의 문구를 적는다.
- **평가 묶음.** `evals/public-docs/evidence.jsonl`에서 칸 구분 기호(`|`)가 든 글귀 23개, 기준 보고서와 추론 기록, 해시로 고정해 더할 배포용 HWP와 HWP 3.0 문서(`evals/public-docs/documents.json`)다.
- **업그레이드 원고.** 운영자에게 알릴 것은 다섯이다. 모든 지식베이스를 재색인해야 하고, 서버 폴더에 이미 있던 `.hwp`가 첫 동기화에서 모두 문서가 되며, 등록해 둔 평가 세트의 글귀 가운데 표에서 옮긴 것은 맞지 않게 될 수 있다. 암호가 걸린 HWPX와 배포용 HWPX는 다시 읽은 뒤 '실패'가 아니라 '건너뜀'으로 보이고, 재색인하는 동안 새 버전의 파서가 '건너뜀'으로 정한 문서는 옛 색인에서도 빠진다. '실패'로 정한 문서는 파일의 내용이 그대로이고 임베딩 모델과 차원을 바꾸지 않은 재색인이면 옛 조각으로 계속 검색된다. 모델이나 차원을 바꾼 재색인이면 새 버전으로 바뀐 뒤 검색에서 빠진다(ADR 0008 이력 2026-12-24).

db-source의 티켓을 나눈 세션(2026-12-24)이 넘긴 것: 하나다. 거절하던 형식을 새로 받게 되는 변경은 "받던 결과를 바꾼 것"으로 보지 않아 API의 주소(`/api/v1`)를 올리지 않는다(ADR 0031 이력 2026-12-24. 사용자가 `.txt`를 두고 골랐고 `.hwp`에도 같은 기준을 쓴다).

다른 기능과 닿는 자리: 지을 차례가 정해져 있지 않고, 나중에 짓는 쪽이 맞춘다. `db-source`는 `.txt`를 받게 하면서 위 "받는 형식"의 자리와 파일 올리기 창을 똑같이 고친다. `transform-step`은 `SkipReason`에 변환이 뺐다는 까닭을 더하고(ADR 0042), 한글의 문서 보안이나 회사 보안 제품이 잠근 파일을 푸는 일도 그 기능이 짓는 변환 플러그인의 몫이다. `doc-freshness`는 문서 목록과 문서 화면에 '오래됨'과 '확인함'을, 검색 시험의 결과 카드에 오래됨 표시와 날짜를 더하므로, 한 줄 알림의 자리와 결과 카드의 모양은 그 기능의 그림(`.scratch/doc-freshness/design/`) 위에서 정한다. `eval-screen`이 지은 평가 세트에는 위 "업그레이드 원고"의 셋째가 걸린다. `qdrant-search`(ADR 0046과 ADR 0008 이력 2026-12-24)는 0.1.0에 들어가므로 이 기능보다 먼저 지어진다. 그 설계는 지금 내용으로 만든 조각이면 어느 길로 실패해도 남기고, 이미 지금 내용으로 만든 색인 버전은 다시 만들지 않기로 했다. 그래서 셋을 맞춘다. '건너뜀'이 된 문서를 옛 색인에서 언제 뺄지는 그 기능의 명세가 정하므로, 위 "업그레이드 원고"에서 그 문서를 적은 말은 그 명세대로 고친다. 쪽 없이 읽은 문서를 다시 읽을 때는 이미 만든 버전도 건너뛰지 않는다. 건너뛰면 쪽을 새로 구해도 검색 결과에 실리지 않는다. 문서 목록과 문서 화면에는 "옛 설정으로 검색 중"이라는 표시도 생기므로, 쪽 번호 없이 읽었다는 한 줄과 함께 뜨는 문서를 그림에 넣는다.

qdrant-search 명세(`.scratch/qdrant-search/spec.md`, 2026-12-27)가 답한 것: 둘이다. 첫째로 다시 읽었더니 '건너뜀'이 된 문서는 지금 코드처럼 살아 있는 색인 버전마다 그 자리에서 조각을 지운다. 재색인하는 동안에도 같다. 그래서 위 "업그레이드 원고"의 "재색인하는 동안 새 버전의 파서가 '건너뜀'으로 정한 문서는 옛 색인에서도 빠진다"는 고칠 것이 없다. 둘째로 이미 맞게 만든 색인 버전을 건너뛰는 것은 저장해 둔 파싱 결과를 그대로 쓴 때만이다. 파일을 다시 읽은 문서는 건너뛰지 않으므로, 쪽 번호 없이 읽은 문서를 원본에서 다시 읽으면 조각도 새로 만들어진다. 일부만 읽었다는 칸을 어느 색인 버전의 조각에 맞춰 바꿀지(위 "일부만 읽었다는 칸과 색인 버전")는 그 명세가 정하지 않았고 이 기능에 남는다.

칸 안에 다시 든 표의 글이 HWPX와 DOCX에서 빠지던 버그는 이 기능을 기다리지 않고 0.1.0 전에 따로 고쳤다(core 18, 사용자가 골랐다). 이 기능의 파서 티켓은 그 고침 위에 선다.

화면(2026-12-24)이 명세에 넘긴 것: 화면은 명세 전에 그려 확정했고 `.scratch/hwp-binary/design/`에 있다. 문서 목록의 알림은 상태 배지 아래에 문장으로 두고, 검색 결과 카드는 표가 든 조각을 표로 그리되 단추로 글자 그대로도 보이며, 표 모양은 설명이 붙은 선택지 둘에서 고른다. 문서 화면의 조각 목록에서는 고른 조각이 담은 행만 왼쪽 표에서 칠한다. 그리면서 드러났지만 그림이 답하지 않는 것은 그 폴더의 `README.md`에 있는 "명세가 정할 것"에 모았다. 명세는 그 목록을 하나씩 정하거나 사용자에게 묻는다. 먼저 볼 것은 문단과 표가 한 조각에 함께 든 때의 카드다. 지금의 조각 나누기가 작은 표를 앞뒤 문단과 한 조각에 담는데 그림은 표만 든 조각이다.

수락: ADR 0037 "수락 장면"의 일곱 장면과 ADR 0044 "수락 장면"의 여섯 장면이다.
