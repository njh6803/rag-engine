# hwp-binary 프로브

한글 문서(HWP, HWPX)를 읽는 방법과 표를 조각의 글로 적는 방법을 정하려고 돌린 측정 스크립트(프로브)와 그 출력이다. 설계 인터뷰(2026-12-23~24)가 이 결과를 보고 정했고, 정한 것은 ADR 0037(읽는 방법)과 ADR 0044(표)에 있다. 이 기능의 코드는 아직 없다.

견준 도구는 셋이다. python-hwpx는 제품이 지금 HWPX를 읽는 파이썬 라이브러리이고, rhwp는 Rust로 만든 실행 파일이고, kordoc은 Node에서 도는 도구다. 아래에서 "기준"은 대개 같은 문서의 PDF다. 기관이 HWP와 함께 올린 것이라 한글이 찍어 낸 쪽으로 본다.

내려받은 문서는 저장소에 올리지 않았다. 아래 "표본" 절에 주소와 크기와 해시를 적는다. 스크립트는 문서의 글을 찍지 않는다. 도구가 낸 JSON에는 글이 들어 있으므로 저장소 밖의 폴더에 둔다.

## 다시 돌 때

아래 표의 "필요한 것" 칸은 이 셋을 이름으로 가리킨다. 명령은 스크립트마다 머리의 독스트링에 있다.

- **저장소 환경.** 이 저장소의 `uv` 환경에서 `--with "python-hwpx==7.4.0"`과 환경 변수 `HWPX_NO_UPDATE_CHECK=1`로 돈다. 7.4.0은 가져올 때 PyPI에 새 버전이 있는지 묻는데, 이 변수가 그것을 끈다.
- **후보 이미지.** `other-parsers/Dockerfile`로 만든 `hwp-binary-parsers`다. 제품과 같은 바탕(python:3.12-slim) 위에 kordoc과 rhwp를 넣었다.
- **짝 이미지.** `other-parsers/pair.Dockerfile`로 만든 `hwp-binary-pair`다. 제품의 작업자 이미지에 rhwp를 더했다. 이미지에 든 python-hwpx는 6.11.0이라, 7.4.0을 푼 폴더를 읽기 전용으로 붙인다.

**한컴 문서 넷과 국회 문서 열 쌍은 네트워크를 끊은 컨테이너(후보 이미지나 짝 이미지) 안에서만 연다.** 사용자가 내려받기를 승인한 조건이다. `rhwp convert`로 바꾼 사본도 같다.

`measure_out.txt`, `pair_run_out.txt`, `compare_out.txt`, `measure_hwp3_out.txt`는 문서나 도구를 나눠 돌린 출력을 이어 붙인 것이다. 문서마다 줄이 따로라 나눠 돌려도 값이 달라지지 않는다. 걸린 시간은 같은 PC에서 다른 작업이 돌던 때의 값이라 크기를 가늠하는 데만 쓴다. 묶음의 첫 문서는 이미지를 처음 읽는 시간이 섞여 크게 나온다(`measure_out.txt` 11행의 1,224ms, `pair_run_hwp3_out.txt` 1행의 1.85초).

### 다른 문서나 다른 PC에서 다시 쓰기 전에

아래 다섯은 PR 리뷰가 찾은 한계다. 이 문서들을 재서 정한 것은 달라지지 않아(하나씩 확인했다) 스크립트를 고치지 않고 출력과의 짝을 지켰다. 다른 문서나 다른 PC에서 쓰려면 먼저 고친다.

- **리눅스에서는 `measure.mjs`가 출력 폴더에 쓰지 못한다.** 후보 이미지는 `nobody`로 돈다. 리눅스에서 내 폴더를 `/out`에 붙이면 파일을 만들지 못하고 `EACCES`로 멈춘다. `docker run`에 `--user "$(id -u):$(id -g)"`를 더한다. 주인이 다른 폴더(권한 0755)를 흉내 내 돌리면 멈추고, 폴더 주인의 번호로 돌리면 도구 넷이 모두 끝난다(손으로 봤다). 같은 이미지에서 `rhwp convert`가 낸 파일을 붙인 폴더에 둘 때도 마찬가지다. 잰 PC는 Windows의 Docker Desktop이라 걸리지 않았다.
- **`compare.py`의 `kordoc text`는 쪽이 없는 표의 글을 빼고 센다.** kordoc이 쪽을 주지 않는 HWP 3.0에서 값이 실제보다 낮다. `compare_hwp3_out.txt`의 63.3% 같은 값은 kordoc이 글을 놓쳤다는 뜻이 아니다. 표의 글을 모두 넣어 다시 세면 국회 문서 열 건이 모두 100.0%이고, 나머지 14건은 값이 같다(손으로 봤다). 이 값을 근거로 든 문장은 없다.
- **`hwpx_cross.py`는 문단의 번호만 보고 두 도구의 문단을 잇는다.** 잰 보고서 넷은 번호가 어긋나지 않는다(`address_check_out.txt` 12~15행의 `text_other=0`). 저작권법 시행령처럼 번호가 밀리는 문서에 쓰려면 `address_check.py`처럼 문단의 앞 글자를 먼저 대조한다.
- **`pdf_tables.py`는 표의 글을 ` | `로 다시 나눠 열을 센다.** 칸의 글에 ` | `가 들어 있으면 열이 많게 세어진다. 잰 PDF 13건의 칸 13,552개에는 그런 글이 없다(손으로 봤다).
- **`pair_run.py`와 `linux_cost.py`는 문서 하나가 300초를 넘으면 거기서 멈춘다.** 남은 문서를 재지 않고 끝난다. 두 출력에서 가장 오래 걸린 것은 30.23초다(`pair_run_out.txt` 1행).

## 프로브

### 어느 도구로 읽는가 (`other-parsers/`)

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `measure.mjs`(출력 `measure_out.txt`, `measure_dist_out.txt`, `measure_hwp3_out.txt`) | 문서마다 kordoc과 rhwp의 명령 셋을 돌려 종료 코드, 걸린 시간, 쓴 메모리를 찍고 JSON을 남긴다. 아래 스크립트들이 그 JSON을 읽는다. 예약 주소 공간을 제품처럼 2048MB로 막는다 | ADR 0037 "두 도구의 일"과 Considered Options | 후보 이미지, 표본 폴더, JSON을 둘 폴더 | kordoc 4.26.6, rhwp 0.9.3, Node 24 |
| `compare.py`(출력 `compare_out.txt`, `compare_dist_out.txt`, `compare_hwp3_out.txt`) | 두 도구의 쪽 번호를 짝 PDF와 목차와 서로에게 견주고, 표의 칸과 병합 범위와 글을 python-hwpx의 것과 견준다 | ADR 0037 "쪽 번호", "배포용, 암호, 옛 형식", Considered Options | 저장소 환경(공공 문서) 또는 짝 이미지(한컴, 국회 문서), 표본과 JSON 폴더 | python-hwpx 7.4.0, pdfplumber 0.11.10(출력 1행), pypdfium2 5.15.2(글꼴을 풀지 못한 PDF에만 썼다. 손으로 봤다) |
| `address_check.py`(출력 `address_check_out.txt`, `address_check_dist_out.txt`, `address_check_laws_out.txt`) | rhwp가 쪽마다 놓았다고 한 문단의 번호가 python-hwpx의 같은 번호 문단인지 센다 | ADR 0037 "쪽 번호" | 저장소 환경(공공 문서, HWPX) 또는 짝 이미지(한컴 문서), 표본과 JSON 폴더. HWPX는 `evals/public-docs/documents`의 보고서와 법령 | python-hwpx 7.4.0(출력 1행), rhwp 0.9.3 |
| `align_pages.py`(출력 `align_pages_out.txt`) | 쪽을 붙일 때 문단 번호만 믿는 것과 문단의 앞 글자까지 대조하는 것을 견준다 | ADR 0037 "쪽 번호" | 위와 같다 | python-hwpx 7.4.0, pdfplumber 0.11.10(출력 1행), rhwp 0.9.3 |
| `cell_pages.py`(출력 `cell_pages_out.txt`) | 여러 쪽에 걸친 표의 행에서 칸 안의 문단마다 쪽을 구할 수 있는지 잰다 | ADR 0037 "쪽 번호" | 저장소 환경, HWP 10건과 JSON 폴더 | 위와 같다 |
| `hwpx_cross.py`(출력 `hwpx_cross_out.txt`) | HWPX에서 rhwp가 센 쪽을, 한글이 파일에 저장해 둔 줄 위치로 센 쪽과 견준다 | ADR 0037 "쪽 번호" | 저장소 환경, 보고서 HWPX 넷과 JSON 폴더 | python-hwpx 7.4.0(출력 1행), rhwp 0.9.3, kordoc 4.26.6 |
| `missing_text.py`(출력 `missing_text_out.txt`, `missing_text_dist_out.txt`) | python-hwpx가 빠뜨린 글이 있는지를 다른 두 도구의 글로 센다 | ADR 0037 "두 도구의 일" | 저장소 환경 또는 짝 이미지, 표본과 JSON 폴더 | python-hwpx 7.4.0(출력 1행), kordoc 4.26.6, rhwp 0.9.3 |
| `convert_check.py`(출력 `convert_check_out.txt`. 바꾸는 명령의 결과는 `convert_out.txt`, `convert_dist_out.txt`, `convert_hwp3_out.txt`) | rhwp가 다시 저장한 HWP를 python-hwpx로 읽으면 원본과 같은 글과 표가 나오는지 센다 | ADR 0037 "배포용, 암호, 옛 형식" | 후보 이미지에서 바꾸고 저장소 환경에서 견준다 | python-hwpx 7.4.0(출력 1행), rhwp 0.9.3 |
| `hwp3_text.py`(출력 `hwp3_text_out.txt`) | HWP 3.0을 rhwp로 바꿔 python-hwpx로 읽은 글을 짝 PDF와 kordoc의 글에 견준다 | ADR 0037 "배포용, 암호, 옛 형식" | 짝 이미지, 국회 문서, 바꾼 사본, JSON 폴더 | python-hwpx 7.4.0, pypdfium2 5.15.2(출력 1행), rhwp 0.9.3, kordoc 4.26.6 |
| `make_fixture.py`(출력 `make_fixture_out.txt`) | 시험용 HWP 5.0 파일을 우리가 만들 수 있는지, 암호가 걸린 HWP와 HWPX를 두 도구가 무엇으로 알리는지 본다. 글은 스크립트가 지은 것이다 | ADR 0037 "배포용, 암호, 옛 형식", Consequences | 짝 이미지 | python-hwpx 7.4.0(출력 1행), rhwp 0.9.3 |
| `hwp3_password_flag.py`(출력 `hwp3_password_flag_out.txt`) | HWP 3.0 파일에서 암호 칸이 어느 바이트에 있는지, 그 칸만 바꾼 사본을 rhwp가 어떤 종료 코드로 거절하는지 본다. 암호를 실제로 건 문서가 아니라 표시만 바꾼 사본이다 | 명세 "암호와 배포용", ADR 0037 이력 2026-12-24 | 짝 이미지, 국회 문서 | rhwp 0.9.3 |
| `pages_json_memory.py`(출력 `pages_json_memory_out.txt`, `pages_json_memory_cap_out.txt`) | `measure.mjs`가 남긴 rhwp의 출력 다섯을 파이썬으로 통째로 읽을 때 잡는 메모리가 파일 크기의 몇 배인지 잰다. 둘째 출력은 가장 큰 출력을 열다섯 번 이어 붙여 상한(64MB)만 하게 만든 JSON을, 예약 주소 공간을 2048MB로 막은 채 통째로 읽은 것이다. 실제 문서의 출력이 아니라 같은 출력을 되풀이한 것이다. 문서의 글과 JSON의 키는 찍지 않는다 | 명세 "한글 문서를 읽는 차례"의 출력 크기 상한 | 짝 이미지, `measure.mjs`가 JSON을 남긴 폴더 | Python 3.12.16(출력 1행) |
| `rhwp_file_limit.py`(출력 `rhwp_file_limit_out.txt`) | 파일 크기 한도(`RLIMIT_FSIZE`)를 건 프로세스가 띄운 rhwp가 한도에서 어떻게 끝나는지 본다. 문서마다 한도 없이 한 번, 한도를 걸고 한 번 쪽 구하기 명령을 돌려 종료 코드와 출력의 크기를 찍는다. 바꾸기 명령은 돌리지 않는다. 문서의 글과 이름은 찍지 않는다 | 명세 "한글 문서를 읽는 차례"의 rhwp가 쓰는 동안의 크기 | 짝 이미지, 공개 평가 묶음의 보고서 폴더(`evals/public-docs/documents/reports`)의 HWPX 넷 | rhwp 0.9.3 |
| `pair_run.py`(출력 `pair_run_out.txt`, `pair_run_hwp3_out.txt`) | 글은 python-hwpx로, 쪽은 rhwp로 읽는 길을 작업자 이미지 안에서 끝까지 돌리는 시제품이다. 시간과 메모리, 쪽이 붙은 블록의 수를 찍는다 | ADR 0037 "두 도구의 일", "제품에 넣는 것" | 짝 이미지, 문서 폴더 | python-hwpx 7.4.0, rhwp 0.9.3 |
| `rhwp_licenses.py`(출력 `rhwp_licenses_out.txt`) | rhwp에 묶인 부품의 라이선스를 센다. 글자 폭 숫자를 뽑은 글꼴 파일이 OFL로도 나눠 주는 파일과 같은지 해시로 견준다 | ADR 0037 "제품에 넣는 것" | 저장소의 파이썬과 인터넷 접속. 받는 것은 부품 목록과 해시 목록이고 보내는 것은 공개 부품의 이름과 번호다 | rhwp 0.9.3(출력 1행), 2026-12-24의 공개 색인 deps.dev |

### python-hwpx가 읽는 것 (`python-hwpx/`)

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `read_hwp5.py`(출력 `read_hwp5_6110_out.txt`, `read_hwp5_740_out.txt`, `read_hwpx_6110_out.txt`, `read_hwpx_740_out.txt`) | python-hwpx가 HWP 5.0을 어디까지 읽는지를 표본 10건으로 본다. 열리는지와 걸린 시간, 옮기지 못했다고 알린 것, 표와 병합된 칸의 수, 지금의 HWPX 파서에 그대로 넣었을 때의 블록 수와 글의 해시, 이 라이브러리의 쪽 추정과 짝 PDF의 쪽 수다. `read_hwpx_*`는 공개 보고서 HWPX 넷이다. 두 버전이 같은 글을 내는지는 `text_hash`로 견준다 | ADR 0037 "두 도구의 일", "쪽 번호" | 저장소 환경(6.11.0은 `--with` 없이). 10분쯤 걸린다. 가장 큰 문서의 쪽 추정이 300초 제한에 닿는다 | python-hwpx 6.11.0과 7.4.0, pdfplumber 0.11.10(출력마다 1행), 저장소 커밋 `7e7b9924` |
| `raw_lineseg.py`(출력 `raw_lineseg_out.txt`) | 한글이 파일에 저장한 줄 정보만으로 쪽을 셀 수 있는지 본다 | ADR 0037 "쪽 번호" | 저장소의 `uv` 환경, HWP 10건 | python-hwpx 6.11.0, pdfplumber 0.11.10(출력 1행) |
| `estimate_check.py`(출력 `estimate_check_740_out.txt`) | python-hwpx의 쪽 추정이 틀릴 때 스스로 알리는지 본다. 추정에 몇 분이 걸리는 `report-01`과 `report-02`는 뺐다 | ADR 0037 "쪽 번호" | 저장소 환경, 표본의 경로들 | python-hwpx 7.4.0, pdfplumber 0.11.10(출력 1행) |
| `linux_cost.py`(출력 `linux_cost_740_out.txt`) | python-hwpx가 HWP 5.0을 읽는 데 드는 시간과 메모리를 작업자 이미지에서 잰다 | ADR 0037 "두 도구의 일" | 제품의 작업자 이미지, 7.4.0을 푼 폴더, HWP 10건 | python-hwpx 7.4.0(줄마다 찍힌다) |
| `holders.py`(출력 `holders_out.txt`) | 본문과 표 밖에 있는 글(글상자, 각주, 미주, 머리말, 꼬리말)이 얼마나 되는지 센다 | ADR 0037 "읽는 글" | 저장소 환경, HWP 10건과 보고서 HWPX 넷 | python-hwpx 7.4.0(출력 1행) |
| `auto_numbers.py`(출력 `auto_numbers_out.txt`) | 한글이 자동으로 매기는 번호가 붙은 문단이 얼마나 되는지 센다 | ADR 0037 "읽는 글" | 저장소 환경 또는 짝 이미지. 배포용 문서는 `rhwp convert`로 푼 것을 준다 | python-hwpx 7.4.0(출력 1행) |
| `number_count.py`(출력 `number_count_out.txt`, `number_count_report_out.txt`) | 자동 번호를 파일의 번호 정의만으로 셈해, 번호가 적힌 목차의 줄과 맞는지 센다. 글자와 숫자만 남겨 견주므로 번호의 점과 괄호 같은 기호가 맞는지는 보지 않는다. 첫 출력은 한컴 문서 넷(`rhwp convert`로 푼 사본), 둘째 출력은 공개 보고서 HWPX 하나다. 둘째는 목차로 고른 줄이 표의 목록이고 번호가 붙은 문단이 참고문헌이라 맞춰 볼 것이 없었다(손으로 봤다) | 명세 "읽는 글" | 저장소 환경(공개 보고서) 또는 짝 이미지와 7.4.0을 푼 폴더(한컴 문서) | python-hwpx 7.4.0(출력 1행) |
| `inline_marks.py`(출력 `inline_marks_out.txt`, `inline_marks_6110_out.txt`) | 덧말과 글자 겹침의 글이 문단의 글에 들어 있는지 센다 | ADR 0037 "읽는 글" | 저장소 환경(6.11.0은 `--with` 없이) | python-hwpx 7.4.0, 6.11.0(출력마다 1행) |
| `same_hanja.py`(출력 `same_hanja_out.txt`, `same_hanja_hwp3_out.txt`) | 같은 한자의 다른 코드가 문서에 얼마나 있는지, 키워드 검색과 임베딩이 둘을 같은 낱말로 보는지 본다 | ADR 0037 "읽는 글" | 저장소 환경과 `--with "tokenizers==1.0.0"`, bge-m3의 `tokenizer.json`. 국회 문서는 짝 이미지 | python-hwpx 7.4.0, kiwipiepy 0.24.1(출력마다 1행), tokenizers 1.0.0 |
| `caption_numbers.py`(출력 `caption_numbers_out.txt`) | 표와 그림의 제목(캡션)에 든 자동 번호를 라이브러리가 글로 내는지, 파일에 번호가 적혀 있는지 센다 | ADR 0037 "읽는 글" | 저장소 환경, HWP 10건과 보고서 HWPX 넷 | python-hwpx 7.4.0(출력 1행) |

### 표 (`table-format/`)

| 프로브 | 무엇을 재는지 | 어디가 근거로 드는지 | 필요한 것 | 잰 버전 |
|---|---|---|---|---|
| `table_tokens.py`(출력 `table_tokens_out.txt`, `table_tokens_forms_out.txt`) | 표를 조각의 글로 적는 모양 아홉의 bge-m3 토큰 수, 기본 조각 크기 512토큰을 넘는 표의 수, 키워드 색인에 들어가는 낱말의 수를 견준다. 첫 출력은 공개 보고서 HWPX 넷(표 358개), 둘째 출력은 법령 서식 HWP 셋(표 30개)이다 | ADR 0044 "표의 글 모양", "합쳐진 칸과 머리 행" | 저장소의 `uv` 환경과 `tokenizers==1.0.0`, bge-m3의 `tokenizer.json`(모델 저장소 `BAAI/bge-m3`, sha256 `21106b6d7dab2952c1d496fb21d5dc9db75c28ed361a05f5020bbba27810dd08`). 첫 출력의 폴더는 `evals/public-docs/documents/reports`(받는 법은 `evals/public-docs/documents.json`), 둘째는 `law-01`·`law-02`·`law-03`만 둔 폴더다 | tokenizers 1.0.0(출력 1행), python-hwpx 6.11.0과 kiwipiepy 0.24.1(손으로 봤다), 저장소 커밋 `7e7b9924` |
| `table_shapes.py`(출력 `table_shapes_out.txt`) | 표를 생김새로 갈라 센다. 한 칸짜리, 한 열짜리, 한 줄짜리, 그 밖의 격자 표와, 한 행을 통째로 차지하며 본문을 담은 칸, 캡션이다 | ADR 0044 "표로 읽지 않는 표", "조각보다 긴 표" | 저장소 환경과 `--with "tokenizers==1.0.0"`, `tokenizer.json`, HWP 10건과 보고서 HWPX 넷 | python-hwpx 7.4.0, tokenizers 1.0.0(출력 1행) |
| `table_marks_keywords.py`(출력 `table_marks_keywords_out.txt`) | 명세가 정한 꼴의 마크다운 표와 HTML 표를 제품의 키워드 함수에 넣어, 기호와 태그가 키워드 토큰에 드는지 센다. 문서가 아니라 스크립트가 지은 표 하나를 쓴다 | 명세 "키워드" | 저장소 환경 | kiwipiepy 0.24.1(출력 1행) |
| `header_rows.py`(출력 `header_rows_out.txt`) | 머리 행을 모양으로 어림한 것이 파일의 표시와 맞는지, 어림한 행의 수가 얼마인지 센다 | ADR 0044 "합쳐진 칸과 머리 행" | 저장소 환경, HWP 10건과 보고서 HWPX 넷 | python-hwpx 7.4.0(출력 1행) |
| `side_by_side.py`(출력 `side_by_side_out.txt`, `side_by_side_hwp3_out.txt`) | 긴 글을 나란히 놓은 한 줄짜리 표를 가르는 기준 둘과, 조각보다 길 때 나누는 방법 둘을 견준다. 조각의 상한은 글자 수로 어림했고(네트워크를 끊은 이미지에 토큰을 세는 라이브러리가 없다), 두 방법 모두 그 상한을 넘는 조각을 만들지 않는다 | ADR 0044 "표로 읽지 않는 표", "조각보다 긴 표" | 저장소 환경(공공 문서) 또는 짝 이미지(국회 문서) | python-hwpx 7.4.0(출력 1행) |
| `split_rows.py`(출력 `split_rows_out.txt`) | 넓은 본문 칸에서 표를 나누면 뒤쪽 표가 열 이름을 잃는 일이 얼마나 되는지 센다 | ADR 0044 "표로 읽지 않는 표" | 저장소 환경, HWP 10건과 보고서 HWPX 넷 | python-hwpx 7.4.0(출력 1행) |
| `pdf_tables.py`(출력 `pdf_tables_out.txt`) | PDF의 한 줄짜리와 한 열짜리 표 가운데 이웃한 쪽의 표에서 이어진 것으로 보이는 것이 얼마나 되는지 센다. 제품의 PDF 파서가 낸 블록을 그대로 쓴다 | ADR 0044 "표로 읽지 않는 표" | 이 저장소의 `uv` 환경, 보고서 PDF 일곱(`evals/public-docs/documents/reports`)과 공공 문서의 짝 PDF 여섯 | pdfplumber 0.11.10(출력 1행), 저장소 커밋 `3c989da2` |

## 결과에서 알아 둘 것

### 쪽 번호

- **HWP 5.0 보통 문서에서 두 도구의 쪽은 짝 PDF와 거의 같다.** 표뿐인 법령 서식 셋에서 rhwp는 228곳 가운데 221곳(56/57, 60/64, 105/107), kordoc은 220곳(56/57, 60/64, 104/107)이 같다(`compare_out.txt` 12·14·25·27·38·40행). `press-02`는 1곳 가운데 1곳이 같다(73·75행).
- **`press-01`과 `press-03`은 쪽이 틀린 예가 아니다.** `press-01`은 앞의 58곳이 PDF와 같고 뒤의 55곳은 모두 26쪽 차이다(`compare_out.txt` 62행). 문서는 35쪽이고 PDF는 61쪽이라(53·59행), PDF의 중간에 문서에 없는 26쪽이 끼어 있다고 읽었다(해석이다). `press-03`의 PDF는 네 쪽 모두 두 쪽씩 모아 찍은 것이다. 그렇게 보면 26곳 가운데 26곳, 칸 7곳 가운데 7곳이 같다(88·89행의 `two_up`).
- **큰 보고서에서는 두 도구가 한두 쪽씩 어긋나는 구간이 있다.** `report-01`에서 문단 3,059곳 가운데 742곳, `report-02`에서 2,096곳 가운데 554곳만 두 도구의 쪽이 같다(`compare_out.txt` 97·107행). 두 문서에는 짝 PDF가 없어 어느 쪽이 맞는지 가리지 못했다.
- **배포용 문서에서는 rhwp의 쪽만 맞는다.** 한컴의 규격 문서 둘에서 rhwp는 335곳이 모두 PDF와 같고(147, 153, 32, 3), kordoc은 331곳 가운데 83곳(29, 17, 34, 3)만 같다(`compare_dist_out.txt` 13~16행, 38~41행). kordoc은 배포용 문서에서 저장된 줄 위치를 쓰지 못하고 스스로 다시 배치한다(3·18·28·43행의 `mode=reflow`).
- **HWP 3.0에서도 rhwp의 쪽이 PDF와 같다.** 국회 문서 10건에서 쪽 수가 모두 같고, 본문 문단 804곳과 표의 칸 317곳이 모두 PDF와 같은 쪽이다(`compare_hwp3_out.txt`의 `rhwp match_blocks` 열 줄과 `rhwp match_cells` 열 줄을 더한 값). kordoc은 HWP 3.0의 쪽을 주지 않는다(`mode=none`). 그래서 그 출력의 kordoc 쪽 줄은 뜻이 없고, 글의 비율(`kordoc text`)도 실제보다 낮다(위 "다른 문서나 다른 PC에서 다시 쓰기 전에").
- **HWPX는 한글이 저장해 둔 줄 위치와 견주었다.** 보고서 넷 가운데 셋은 824곳 가운데 823곳이 같고(133/133, 111/112, 579/579), 전남광주 교재는 8쪽 뒤로 한 쪽씩 다르다(`hwpx_cross_out.txt` 3·5·7·9행). 짝 PDF가 없어 어느 쪽이 맞는지는 가리지 못했다.
- **문단 번호만 믿으면 쪽을 놓치는 문서가 있다.** 법령 HWPX 16건 가운데 저작권법 시행령과 주택임대차보호법 시행령은 중간부터 번호가 밀린다(`address_check_laws_out.txt` 10·14행의 `text_other`). 번호가 어긋나기 시작하는 자리마다 안이 빈 문단 태그가 있었다(손으로 봤다). python-hwpx는 그 태그를 문단으로 세므로 rhwp는 세지 않는다고 읽었다(해석이다). 문단의 앞 글자를 함께 대조하면 쪽이 붙지 않는 문단이 3개와 1개에서 모두 0개가 된다(`align_pages_out.txt` 10·14행).
- **여러 쪽에 걸친 행은 칸 안의 문단마다 쪽을 구해야 한다.** `law-01`과 `law-02`에서 행이 시작한 쪽을 그대로 쓰면 116곳 가운데 37곳(17/56, 20/60)만 PDF와 같고, 문단마다 구하면 115곳(56/56, 59/60)이 같다(`cell_pages_out.txt` 3·5행).
- **python-hwpx 스스로의 쪽 추정은 쓰지 못한다.** `law-02`를 1쪽으로 추정하는데 PDF는 40쪽이고, 그러면서 사유도 경고도 내지 않는다(`estimate_check_740_out.txt` 3행). `report-01`은 6.11.0에서 300초 안에 끝나지 않았고 7.4.0에서는 202.84초 뒤에 추정하지 못한다고 알렸다(`read_hwp5_6110_out.txt`와 `read_hwp5_740_out.txt`의 100행).
- **저장된 줄 정보에 "쪽의 첫 줄" 표시는 없다.** 표본 10건 모두 그 표시가 0이다(`raw_lineseg_out.txt` 2~11행의 `page_first=0`). 세로 위치가 되돌아간 횟수로 센 쪽 수는 `law-01` 1 대 13, `law-02` 1 대 40, `law-03` 10 대 28로 맞지 않는다(2~4행). `press-01`은 30인데(6행) 견줄 값은 PDF의 61이 아니라 문서의 35쪽이다.

### 글과 표

- **python-hwpx와 rhwp가 저마다 읽은 표가 같다.** HWP 14건(공공 문서 10건과 한컴 문서 넷)의 표 1,232개에서 칸의 자리와 병합 범위와 글이 모두 같다(`compare_out.txt`와 `compare_dist_out.txt`에서 `rhwp grids` 줄의 `identical`을 더한 값). `report-01`에서 rhwp에만 있는 표가 하나 있다(`compare_out.txt` 95행의 `left_in_theirs=1`).
- **python-hwpx가 빠뜨린 글은 거의 없다.** 다른 두 도구의 글이 python-hwpx의 글에 있는 몫은 큰 문서에서 98.70% 이상이다(`missing_text_out.txt` 16~19행). 가장 낮은 94.74%는 조각이 19개뿐인 `press-02`에서 하나가 없는 것이다(12행).
- **python-hwpx의 두 버전이 같은 글을 낸다.** 표본 HWP 10건과 보고서 HWPX 넷에서 블록의 글 해시가 6.11.0과 7.4.0에서 같다(`read_hwp5_6110_out.txt`와 `read_hwp5_740_out.txt`의 9·18·29·39·50·60·70·79·90·99행, `read_hwpx_6110_out.txt`와 `read_hwpx_740_out.txt`의 3·5·7·9행).
- **옮기지 못했다고 알린 것이 없다.** 공공 문서 10건은 두 버전 모두 `report: unconverted={} dropped={}`다. 한컴 문서 넷은 버린 것이 `scripts` 하나씩이다(손으로 봤다. 푼 사본을 7.4.0으로 열어 `conversion_report`를 찍었다).
- **본문과 표 밖의 글.** 글상자의 몫이 가장 큰 것은 전남광주 교재로 16개에 1,685자, 2.3%다(`holders_out.txt` 14행). 각주의 몫이 가장 큰 것은 예술위 보고서로 6개에 595자, 0.4%다(15행).
- **자동 번호를 쓴 문서는 34건 가운데 5건이다.** 한컴 문서 넷과 예술위 보고서다(`auto_numbers_out.txt` 12~15행, 19행). 번호를 글에 넣는 kordoc에서는 목차의 제목이 본문의 제목과 94개 가운데 94개, 122개 가운데 122개, 10개 가운데 9개, 34개 가운데 34개가 맞고, 번호가 없는 글에서는 3, 3, 4, 2개만 맞는다(`compare_dist_out.txt` 10·11·25·26·35·36·50·51행).
- **표와 그림 제목의 자동 번호는 파일에 적혀 있지만 라이브러리가 글로 내지 않는다.** 문서 14건의 제목 165개 가운데 5개가 자동 번호를 썼고, 5개 모두 파일에 번호가 있고 `caption.text`에는 없다(`caption_numbers_out.txt` 16행).
- **덧말이 달린 본말과 겹쳐 쓴 글자는 문단의 글에 없다.** 전남광주 교재의 덧말 22개의 본말 149자가 그렇고(`inline_marks_out.txt` 5행), 제품이 지금 쓰는 6.11.0도 같다(`inline_marks_6110_out.txt` 2행). `law-03`에는 글자 겹침이 476개, 겹친 글자가 98자 있다(`inline_marks_out.txt` 2행). 겹친 글자는 글을 적는 태그(`hp:t`)가 아니라 따로 둔 요소의 속성에 적혀 있어 문단의 글에 들지 않는다. 같은 줄의 `in_text=4`는 같은 글자가 그 문단의 다른 자리에도 있는 것이다(손으로 봤다).
- **키워드 검색은 같은 한자의 두 코드를 다른 낱말로 본다.** 정규화(NFC)를 하면 같아진다(`same_hanja_out.txt` 2행의 `raw=False nfc=True`). 임베딩 모델의 토큰은 두 코드에서 이미 같다(3행). 국회 문서 10건에는 바뀌는 글자가 762자 있고(`same_hanja_hwp3_out.txt` 3~12행의 `changed`를 더한 값), 요즘 문서 14건에는 8자뿐이다(`same_hanja_out.txt` 11·12행의 7과 1).

### 배포용, 암호, HWP 3.0

- **한컴의 규격 문서 넷은 모두 배포용으로 저장된 것이다.** python-hwpx는 오류 코드 `hwp5-distribution`으로 거부한다(손으로 봤다). `rhwp convert`가 넷을 모두 보통 문서로 풀었고 검사 옵션을 켠 종료 코드가 0이다(`convert_dist_out.txt`).
- **다시 저장해도 글과 표가 바뀌지 않는다.** 공공 문서 10건에서 문단과 표가 모두 같다(`convert_check_out.txt`). 가장 큰 `report-01`은 문단 6,585개와 표 603개다(9행).
- **HWP 3.0은 rhwp가 5.0으로 바꾼 파일을 읽으면 된다.** python-hwpx는 `open-hwp3-unsupported`로 거부하고(`hwp3_text_out.txt`의 `refused`), 바꾸는 명령은 10건 모두 종료 코드 0이다(`convert_hwp3_out.txt`). 읽은 글은 153,797자이고 PDF는 154,596자, kordoc은 153,885자다(`letters`를 더한 값). 글의 차례를 보지 않고 글자의 수만 견주면 숫자를 뺀 차이는 PDF에만 있는 12자와 읽은 글에만 있는 8자다(`only_in_pdf`와 `only_in_mine`을 더한 값). kordoc과는 9건이 양쪽 100.0% 같다.
- **암호가 걸린 파일의 오류 코드.** HWP는 `hwp5-password`, HWPX는 `open-encrypted`이고 rhwp는 둘 다 종료 코드 2다(`make_fixture_out.txt` 6·7행). 다만 HWPX는 코드 하나로 가르지 못한다. 암호화된 바이트에서 처음 나오는 `<` 뒤가 우연히 `!`이면 `open-input-unsafe`가 나온다(8행). 라이브러리가 암호인지 보기 전에 금지된 선언이 있는지부터 보기 때문이다(python-hwpx 7.4.0의 `hwpx/opc/security.py` 653~691행을 읽었다). 무작위 바이트라면 256번에 한 번꼴이다(셈이다). 암호를 다시 걸며 600번 열어 보니 3번 나왔다(손으로 봤다).
- **지금 제품은 암호가 걸린 HWPX를 "실패"로 둔다.** 이 저장소의 커밋 `3c989da2`에서 `runner.py`의 `_parse_to_message`에 rhwp로 암호를 건 HWPX를 넣으니 `parse_failed`가 나왔다(손으로 봤다). `zip_guard.py`는 ZIP의 암호 표시만 보고, 한글이 HWPX에 거는 암호(`META-INF/manifest.xml`에 적는다)는 보지 않는다.
- **시험용 HWP 5.0은 우리가 만들 수 있다.** 제목, 병합된 칸, 칸 안의 표, 표 제목, 글상자, 각주, 덧말, 겹쳐 쓴 글자가 모두 그대로 돌아왔다(`make_fixture_out.txt` 3행). 암호가 걸린 HWP와 HWPX도 만들 수 있다. 배포용과 HWP 3.0은 rhwp가 그 형식으로 저장하지 못해 만들 수 없다(rhwp 0.9.3의 명령 설명서를 읽었다).

### 표

- **모양마다의 토큰 수.** 공개 보고서의 표 358개에서 지금 모양을 1로 볼 때 세로로 걸친 칸의 글을 40자까지만 되풀이하는 마크다운은 1.25배, HTML은 1.85배다(`table_tokens_out.txt` 44행). 병합된 칸이 있는 표 120개만 보면 1.42배와 2.06배다(45행). 법령 서식의 표 30개에서는 1.88배와 2.01배다(`table_tokens_forms_out.txt` 34행).
- **글을 담으려고 쓴 표가 많다.** 문서 14건에서 한 칸짜리가 177개, 한 열짜리가 41개, 한 줄짜리가 118개다. 여러 칸 표에서 한 행을 통째로 차지하며 본문을 담은 칸은 377개이고 여러 칸 표에 든 글자의 30.8%다(`table_shapes_out.txt` 16행). 조각 하나에 들지 않는 긴 행 52개 가운데 39개가 여기에 든다.
- **문서 전체가 표 하나인 문서가 있다.** `law-01`(13쪽), `law-02`(40쪽), `old-01`(11쪽)은 본문 문단이 하나이고 글이 모두 표 안에 있다(`address_check_out.txt` 2·3·5행의 `paragraphs=1`, `holders_out.txt` 2·3·5행의 `body=0`).
- **머리 행 표시가 있는 표는 드물지만 어림과 맞는다.** 격자 표 958개 가운데 표시가 있는 것은 18개이고, 18개 모두 "첫 행과, 첫 행의 칸이 세로로 걸친 행까지"라는 어림과 같다. 어림한 행의 수는 1이 570개, 2가 380개이고 5, 6, 36도 있다(`header_rows_out.txt` 16행).
- **긴 글을 나란히 놓은 한 줄짜리 표.** 국회 문서 10건의 한 줄짜리 표 185개 가운데, 문단이 둘 이상인 칸이 둘 이상인 것이 169개이고 40자보다 긴 칸이 둘 이상인 것도 169개다(겹치는 것 162개). 요즘 문서 14건에서는 118개 가운데 3개와 2개다(`side_by_side_hwp3_out.txt` 12행, `side_by_side_out.txt` 16행).
- **두 칸을 같은 수로 나누면 짝이 훨씬 덜 흩어진다.** 국회 문서에서 400자로 나눌 때, 칸의 차례대로 채우면 조각 415개 가운데 119개에만 두 칸의 글이 함께 있고, 같은 수로 나누면 424개 가운데 413개에 함께 있다. "제59조"처럼 두 칸에 한 번씩 나오는 머리말이 같은 조각에 드는 것은 385개 가운데 49개에서 315개로 는다(`side_by_side_hwp3_out.txt` 12행). 한쪽 칸의 글만 든 11개 가운데 8개는 빠진 칸의 토막이 조각의 수보다 적고, 3개는 토막의 길이가 고르지 않아 한쪽으로 몰렸다(손으로 봤다).
- **넓은 본문 칸에서 표를 나눠도 열 이름을 잃는 일은 거의 없다.** 나뉘는 표 304개에서 넓은 칸의 뒤에 남는 부분이 79개이고, 그 가운데 칸 나눔이 원래 머리 행과 같은 것은 한 줄짜리 1개다(`split_rows_out.txt` 16행).
- **PDF의 한 줄짜리 표는 대부분 이어진 줄이 아니다.** 공개 PDF 13건의 표 234개 가운데 한 줄짜리가 52개, 한 열짜리가 14개이고, 이웃한 쪽의 표에서 이어진 것으로 보이는 것은 4개와 2개다(`pdf_tables_out.txt` 15행).
- **마크다운 표의 기호는 키워드에 들지 않고 HTML 표의 태그는 든다.** 스크립트가 지은 네 행짜리 표 하나를 제품의 키워드 함수에 넣었다. 마크다운으로 적은 글에서는 토큰이 25개로 칸의 글만 넣었을 때와 수가 같고, 다른 것은 낱말 하나가 다르게 갈린 것뿐이다(`table_marks_keywords_out.txt` 2·3행). HTML로 적은 글에서는 `td` 14번, `tr` 8번, `th` 6번과 속성의 이름, 엔티티의 이름이 토큰으로 나오고, 태그를 빈칸으로 바꾸고 엔티티를 되돌리면 칸의 글만 넣었을 때와 같다(5·6행).

### 시간, 메모리, 크기

- **두 도구를 이어 돌린 시제품.** 제품의 파서처럼 예약 주소 공간을 2,048MB로 막고 돌렸고, rhwp도 그 한도를 물려받는다. 660쪽이 넘는 `report-01`은 30.23초(쪽 4.49초, 읽기 25.74초)이고 메모리는 저마다 가장 많이 쓴 값으로 파이썬 856MB, rhwp 221MB다(`pair_run_out.txt` 1행). 다음으로 큰 `report-02`는 6.11초다(9행). 배포용은 0.59~4.86초(11~14행), HWPX는 0.61~3.46초(15~18행), HWP 3.0은 0.20~1.85초다(`pair_run_hwp3_out.txt`). 읽은 블록에는 모두 쪽이 붙었다. python-hwpx만의 시간과 메모리는 `report-01`에서 18.36초와 826MB다(`linux_cost_740_out.txt` 10행). 단독 설치의 작업자처럼 루트를 읽기 전용으로 붙이고 `/tmp`만 쓰게 한 컨테이너에서도 쪽과 블록의 수가 같다(손으로 봤다. 공공 문서 셋과 한컴 문서 둘을 `docker run`에 `--read-only --tmpfs /tmp`를 더해 돌렸다).
- **kordoc은 훨씬 빠르다.** `report-01`을 2.9초에 읽고 메모리는 530MB다(`measure_out.txt` 10행).
- **rhwp의 출력은 가장 큰 것이 4.5MB쯤이다.** `report-01`에서 문단마다 놓인 쪽을 낸 출력이 4,488KB다(`measure_out.txt` 40행). 그런 출력 다섯을 파이썬으로 통째로 읽을 때 잡은 메모리는 파일 크기의 6.2~8.1배다(`pages_json_memory_out.txt` 2~6행). 가장 큰 출력을 열다섯 번 이어 붙인 67,319KB짜리 JSON은 예약 주소 공간을 2048MB로 막은 채로도 끝까지 읽혔고, 그때 예약한 주소 공간은 573MB였다(`pages_json_memory_cap_out.txt` 2행). 실제 문서의 출력이 아니라 같은 출력을 되풀이한 것이다.
- **파일 크기 한도를 걸면 rhwp는 한도에서 신호로 끝난다.** 공개 평가 묶음의 HWPX 넷에서 한도 없이 돌린 쪽 구하기의 출력은 250~1,096KB였다. 한도를 64KB로 걸자 넷 모두 종료 코드가 -25(`SIGXFSZ`)이고 출력은 64KB에서 멈췄다(`rhwp_file_limit_out.txt` 1~4행). 바꾸기 명령으로는 재지 않았다.
- **이미지에 더해지는 크기.** 작업자 이미지는 525,707,495바이트에서 610,088,411바이트로 84,380,916바이트 커진다(손으로 봤다. `docker image inspect`의 `Size`). kordoc을 넣으려면 Node 122MB와 패키지 77MB가 든다(손으로 봤다. `docker run --rm hwp-binary-parsers du -sm /usr/local/bin/node /opt/kordoc /opt/rhwp`).
- **글꼴은 없어도 된다.** 글꼴 폴더를 비운 컨테이너와 그대로 둔 컨테이너에서 `rhwp dump-pages --json`의 출력이 `report-01`을 뺀 아홉 문서에서 바이트까지 같다(손으로 봤다. `docker run`에 `--tmpfs /usr/share/fonts`를 더해 해시를 견주었다). 글꼴을 다루는 라이브러리 둘(libfontconfig, libfreetype)은 있어야 켜진다.
- **환경 변수는 하나면 된다.** 환경을 모두 비우고 웹 글꼴을 끄는 변수만 남겨도, 공공 문서 셋의 `rhwp dump-pages --json`과 한컴 문서 둘의 `rhwp convert`가 낸 것이 바이트까지 같다(손으로 봤다. `env -i RHWP_WEBFONT_OFFLINE=1`로 돌려 `cmp`로 견주었다).

### 라이선스

- **rhwp가 쓰는 외부 부품에 GPL 계열로만 쓸 수 있는 것은 없다.** 부품 목록의 408개 가운데 GPL 계열의 이름이 나오는 것은 `r-efi` 하나이고, 그것도 MIT나 Apache-2.0을 고를 수 있다(`rhwp_licenses_out.txt` 31·32행). 목록에는 시험용 부품과 다른 운영체제용 부품도 있어 실행 파일에 든 것보다 넓다.
- **rhwp 저장소 안에 든 것은 릴리스의 `notices/`를 읽었다(손으로 봤다).** GPL 계열과 MPL이 나오는 파일을 찾아, 프로그램에 든 것에 걸리는지를 가렸다. 걸리는 것은 둘이다. Nimbus Roman 글꼴에서 옮긴 글자 폭 숫자표(`data/font-metrics/nimbus-roman/URW-FONT-NOTICE.txt`, AGPL-3)와 PDF를 그리는 부품의 함수 셋과 다른 함수 하나의 일부(`vendor/svg2pdf/NOTICE`, MPL 2.0)다. 기호 글꼴의 고지에 나오는 GPL은 데비안의 포장 파일에 걸린 것이다.
- **그 글꼴 파일 넷은 OFL로도 나눠 주는 파일이다.** rhwp가 적어 둔 해시와, 세 라이선스 가운데 하나를 고르라는 저장소의 해시가 넷 다 같다(34~37행).
- **글자 폭 숫자표는 문서의 글꼴 이름이 'Nimbus Roman'일 때만 쓰인다(소스를 읽었다).** rhwp 0.9.3의 `src/renderer/font_metrics_data.rs` 877행이 이름으로 찾는다. 그 표만 빼고 짓는 기능은 `Cargo.toml`에 없다.

## 재지 않은 것

- 한글 프로그램이 보여 주는 쪽과의 대조. 기준으로 삼은 것은 기관이 함께 올린 PDF와, 파일에 저장된 줄 위치와, 목차에 적힌 번호다.
- DRM이 걸린 HWP와 배포용으로 저장한 HWPX. 표본이 없다. 라이브러리의 오류 코드는 소스를 읽은 것이다(python-hwpx 7.4.0의 `hwpx/errors.py`, `hwpx/opc/security.py`).
- 실제로 암호를 건 HWP 3.0. 표본이 없다. 명세 세션이 암호 칸만 바꾼 사본으로 rhwp의 종료 코드를 봤다(`other-parsers/hwp3_password_flag_out.txt`).
- 3.0보다 옛 형식, HWPML. rhwp는 머리가 정확히 `HWP Document File V3.00`일 때만 옛 형식을 연다(rhwp 0.9.3의 `src/parser/hwp3/mod.rs` 4430행을 읽었다).
- 국회가 아닌 기관의 HWP 3.0. 열 건 모두 1999~2001년의 국회 의안 문서다.
- 손상된 파일. python-hwpx는 손상된 곳을 건너뛰고 알리는 칸(`conversion_report.damaged`)이 있지만 그런 표본이 없다.
- rhwp의 Windows용 실행 파일. 같은 릴리스에 `rhwp-v0.9.3-windows-x86_64.zip`이 있는 것만 봤다. 이 프로브는 모두 리눅스용을 컨테이너에서 돌린 것이다.

## 표본

### 공공 문서

HWP 10건과 짝 PDF 6건이다. 2026-12-23에 받았다. 법령과 행정규칙의 별표·서식은 국가법령정보센터(law.go.kr), 보도자료와 계획 문서는 대한민국 정책브리핑(korea.kr)에서 받았다. 법령·행정규칙은 저작권법 제7조가 보호하지 않는 저작물로 정한 것이고, 정책브리핑의 자료는 공공누리 제1유형(출처 표시. 글에 한함)이다. 파일 이름은 받은 뒤에 붙인 것이다.

| 이름 | 문서 | 받은 주소 | 바이트 | sha256 |
|---|---|---|---|---|
| `law-01.hwp` | 도로교통법 시행규칙 [별표 28] | `https://www.law.go.kr/LSW/flDownload.do?flSeq=172313897` | 128,512 | `60e37ae4e81649860258746538f147e326309c004b25f66b796c3b74dd62ad0c` |
| `law-01.pdf` | 위 문서의 PDF | `https://www.law.go.kr/LSW/flDownload.do?flSeq=172313899` | 144,088 | `188222cd85916535a48278178cefdcb335fd766f5cbe91095cfaba3aa509381e` |
| `law-02.hwp` | 식품위생법 시행규칙 [별표 23] | `https://www.law.go.kr/LSW/flDownload.do?flSeq=168925077` | 164,352 | `3ae5761998110674fab28a157becda4175088dfe427afc165501a5fa7662cb00` |
| `law-02.pdf` | 위 문서의 PDF | `https://www.law.go.kr/LSW/flDownload.do?flSeq=168925079` | 221,694 | `dea716683b33791460dd7ab08a962543bc7cc3be94831b7d4cbde3227c9ae663` |
| `law-03.hwp` | 소득세법 시행규칙 [별지 제24호서식] | `https://www.law.go.kr/LSW/flDownload.do?flSeq=164443845` | 266,240 | `c6e9b4b84690c12748d64d320636a854a8032231fbbfe9a4f8b56667fabcb983` |
| `law-03.pdf` | 위 문서의 PDF | `https://www.law.go.kr/LSW/flDownload.do?flSeq=164443847` | 536,551 | `844a53ae235b7039807ad8380306f08225eb757015a27c7c69c23928434ae685` |
| `report-01.hwp` | 공무원보수 등의 업무지침(2019) | `https://www.law.go.kr/LSW/flDownload.do?flSeq=40350425` | 8,650,752 | `e114466cb085fde4d1936f550ca33691fe41d22115501d8dd964bab3d45e066c` |
| `report-02.hwp` | 지방자치단체 입찰 및 계약집행기준(2019) | `https://www.law.go.kr/LSW/flDownload.do?flSeq=46872567` | 556,032 | `5d3ea854d5c265e3a8502fd2b3477f6f8b10980b14c0e3a6d4d86f36adc22b15` |
| `report-03.hwp` | 제5차 장애인고용촉진 기본계획(2018) | `https://www.korea.kr/common/download.do?fileId=194197185&tblKey=GMN` | 6,542,336 | `f173dee8e6c5aa0b4ae86a6c893546fd99d7873fc5fd25f21582016398ac1667` |
| `press-01.hwp` | 2017년 7월 고용동향 | `https://www.korea.kr/common/download.do?fileId=185644778&tblKey=GMN` | 1,328,128 | `03a4e0e273cffc42ea753f209deebb6e106bef9f22b77ee6758c4ac6600e9587` |
| `press-01.pdf` | 위 문서의 PDF | `https://www.korea.kr/common/download.do?fileId=185644776&tblKey=GMN` | 1,109,864 | `1872e17e260e45a50350be828d96a612500a7fcdc31e3c5126103006132707f9` |
| `press-02.hwp` | 가계부채 종합대책(2017) | `https://www.korea.kr/common/download.do?fileId=185726108&tblKey=GMN` | 138,240 | `319501f3350fc2a796c4cac8d77e79d69d2641f2faa2f7a51235f2d42b0c4e34` |
| `press-02.pdf` | 위 문서의 PDF | `https://www.korea.kr/common/download.do?fileId=185726109&tblKey=GMN` | 154,980 | `c5984b1a0b66345d44acac0a960716e434d7997404bd466a228463b60cdd7b5d` |
| `press-03.hwp` | 통신자료 제공 현황(2018) | `https://www.korea.kr/common/download.do?fileId=185960237&tblKey=GMN` | 74,752 | `a32e5a670f7d28646f8df1ea2edebc2b99266c2009f309a7adfe5c30cfd1f772` |
| `press-03.pdf` | 위 문서의 PDF | `https://www.korea.kr/common/download.do?fileId=185960238&tblKey=GMN` | 426,918 | `d257ea794541b1966759851799f303a9ad2f41e597d5aecf563f8bc9bfe8255a` |
| `old-01.hwp` | 산업재해보상보험법 시행령 [별표 6](2008년 판) | `https://www.law.go.kr/LSW/flDownload.do?flSeq=7601601` | 19,968 | `3305fd41a89ede7501f32dfb210614bf3a9634c0ce47c37078f06d2275d8d28b` |

HWP 10건의 바이트와 해시는 `python-hwpx/read_hwp5_6110_out.txt`의 파일마다 첫 줄에도 찍혀 있다. PDF의 해시는 받은 뒤 손으로 계산한 값이다(`sha256sum`).

### 한컴의 규격 문서

한컴이 누구나 볼 수 있게 공개한 "한글문서파일형식" 문서의 HWP 넷과, 그 가운데 둘의 PDF다. 2026-12-23에 받았다. 주소는 `https://cdn.hancom.com/link/docs/` 뒤에 아래 파일 이름을 퍼센트 인코딩해 붙인 것이다. PDF 둘은 따로 내려받은 것이 아니다. 조사할 때 웹 문서를 읽는 도구가 그 PDF를 읽으면서 세션의 기록 폴더에 저장한 파일을 짝으로 썼다. 주소의 끝만 `.pdf`다.

| 이름 | 파일 이름 | 바이트 | sha256 |
|---|---|---|---|
| `spec-50.hwp` | `한글문서파일형식_5.0_revision1.3.hwp` | 342,528 | `f21edf2138e134702366f2fb6a2ab082b05c6dcb42216ec4fa2575ed292efd1d` |
| `spec-dist.hwp` | `한글문서파일형식_배포용문서_revision1.2.hwp` | 282,624 | `0d32f102ec60f24dd0479d229ab5bede21975ec81f8505c7ebfcc0da2f225e61` |
| `spec-equation.hwp` | `한글문서파일형식_수식_revision1.3.hwp` | 369,152 | `f3234963d1e2e4311842e2b2965753e3255429f5edfbe0b542e16d957d5a4824` |
| `spec-chart.hwp` | `한글문서파일형식_차트_revision1.2.hwp` | 440,832 | `e30abc7d58d778c3de38e77c76448ad8ce922991bd57e5d1e39e2ea6cfcd4890` |
| `spec-50.pdf` | `spec-50.hwp`의 PDF(71쪽) | 830,986 | `1d1da9e6fe22563ae2c5285bbbfc6762974fb7f002278084cbc11e5266bdc782` |
| `spec-dist.pdf` | `spec-dist.hwp`의 PDF(11쪽) | 187,952 | `79cc8fb42c914f59e942e96c71926f11634799f37afe8ff924e16c5d1609a4bd` |

### 국회 의안 문서(HWP 3.0)

국회 의안정보시스템(likms.assembly.go.kr)에 공개된 1999~2001년 의안 문서 열 쌍이다. 2026-12-24에 받았다. 주소는 `https://likms.assembly.go.kr/filegate/servlet/FileGate?bookId=<번호>&type=0`(HWP)과 `&type=1`(PDF)이다. 의안 화면 `https://likms.assembly.go.kr/bill/bi/billDetailPage.do?billId=<의안>&currMenuNo=2600044`를 `Referer`로 주고 다른 주소로 넘기는 응답(302)을 따라가야 받아진다. 이름은 받은 뒤에 붙인 것이다.

| 이름 | 문서 | 의안 / 번호 | 쪽 | HWP 바이트와 sha256 | PDF 바이트와 sha256 |
|---|---|---|---|---|---|
| `income-bill` | 소득세법중개정법률안(정부) 의안원문 | 017100 / 412509 | 59 | 93,301 `3b2857c0d081481bc78ce6215d8f8bec37b9c53397a503e0d7514dc69e728bb6` | 528,448 `7e05b1d4f51a65ff9c67c403a74cb40c7474f16a4a1b43c5bd83c887eb752f9c` |
| `income-review` | 같은 의안의 검토보고서 | 017100 / 414156 | 35 | 60,238 `c9c3f5929b27ddb8bcf355e2e644cda8fe8707c37c7bc3c99162a3112f6461de` | 353,291 `abda1078ca07a22a3780e5918e58e5d1d918537fdcb23afa221750db057d2d8f` |
| `income-report` | 같은 의안의 심사보고서 | 017100 / 416138 | 93 | 127,712 `35fb91df9ffc2117545ee0faea525f2ec540c857857dd5ce2d583a561abac9d6` | 740,887 `120e1f59eeda215120a824118844520ba25bbf11d6714289380f0a9058f61be8` |
| `water-bill` | 수도법중개정법률안(정부) 의안원문 | 016450 / 413142 | 46 | 317,157 `be1a253194ca06b63f42c14dffa51d4ca9e166ef99a4069f86bbaa834cb2bd23` | 461,074 `7034d780b3848d30197d7fb9bcc7971ef3902f4a109270f7de5185d9e5e8dfdf` |
| `water-review` | 같은 의안의 검토보고서 | 016450 / 414487 | 16 | 54,274 `a014115b0f01eff19e64d08d975dba6eee8e0caf28b64c7ac1d730fe12d425f6` | 361,068 `c816ecf0da76c591879e21833425ce42e7c70807399b75eb576283179b6eff52` |
| `water-report` | 같은 의안의 심사보고서 | 016450 / 416448 | 63 | 101,424 `a8875df03b23543f00fec49cd0ec6ba56f3d95015f5fd7f77eb406f53036aa1d` | 552,618 `cbbf7126e2cf5c0d2807092903e2ec47c70cfea23576636c884924bc6b9cf6c6` |
| `safety-bill` | 시설물의안전관리에관한특별법중개정법률안(정부) 의안원문 | 017300 / 412312 | 29 | 57,220 `5cc81a7a1a9e10ae3f712b378fbd0cc2cc68c3ee55ba7b26f9e4a78cf77c7554` | 320,560 `744c7ad0077ba10d95d9a8557b9db3d519a73c0d39d956e148e85395b7998b9f` |
| `safety-review` | 같은 의안의 검토보고서 | 017300 / 414048 | 27 | 53,035 `b8a7dea5ba218c1ddba6f2e67dd246feb68543a6a26c7960d4d8e15f83588017` | 301,716 `45dfec1e30f4e0d7509b471f1701d7a60c54175ebd5dc3593c6406e948cc6c46` |
| `safety-report` | 같은 의안의 심사보고서 | 017300 / 416040 | 23 | 47,555 `e3c9d4c34b3c65dc7bf962d49774b02d683a61b6f9bde089792bc0011bc9b518` | 290,992 `b4c52732bf59811b030b91259bd5f66a1ab33e36fcfd6c8e108c661007f37875` |
| `mental-bill` | 정신보건법중개정법률안(대안)(보건복지위원장) 의안원문 | 016000 / 401577 | 25 | 197,992 `f120468756b148eb2c3be6e8fa62becda4c4969ede3567a270c733b7cd8560bd` | 353,173 `26591acb63c22ea6fcfcd4fd04f25cbf67dc165b2d21041e8dfa38df93110570` |
