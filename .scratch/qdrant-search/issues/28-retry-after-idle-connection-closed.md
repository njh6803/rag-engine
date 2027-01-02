# 28: 앞 요청 뒤 5초쯤 지나 온 검색이 "Qdrant에 닿지 못해"로 실패하지 않는다

**What to build:** Qdrant가 멀쩡한데도, 앞 요청 뒤 5초 안팎에 온 검색이 "검색에 쓰는 Qdrant에 닿지 못해 검색하지 못했다"로 드물게 실패한다. 서버의 Qdrant 클라이언트(`src/rag_engine/adapters/qdrant.py`의 `httpx.AsyncClient`)가 쉬는 연결을 httpx의 기본값인 5초 간직해, 닫힌 연결을 다시 쓰는 것으로 본다. search-eval 티켓 22가 기록을 만들다 밟았다. 근거는 `.scratch/qdrant-search/probes/idle-connection-reuse/`다(5초는 1,260번 중 2번 실패, 2초는 0번. 확률적이라 실행마다 수가 다르다). 새 출시 후보를 내기 전에 고치는 편이 후보를 한 번 덜 낸다.

**Blocked by:** 없음

**Status:** done

- [x] 앞 요청 뒤 Qdrant가 연결을 닫을 만큼 쉬었다가 보낸 요청이 실패하지 않는다. 이것을 잡는 시험을 먼저 쓴다.
- [x] 고치는 길(쉬는 연결을 서버보다 짧게 간직하기, 읽는 요청을 한 번 다시 보내기 등)을 고른 근거를 적는다. Qdrant가 쉬는 연결을 닫는 시간은 문서나 설정에서 확인한다(프로브는 재지 않았다).
- [x] 다른 httpx 클라이언트(임베딩·리랭커 TEI 어댑터 등)에도 같은 경합이 있는지 보고, 있으면 함께 고치거나 까닭을 적는다.
- [x] 프로브의 5초 조건을 고친 어댑터로 다시 돌려 실패가 0인지 본다.
- [x] 어댑터가 실패의 종류를 남기지 않아 search-eval 22에서 원인을 바로 알지 못했다. 예외의 종류 이름만(주소, 키, Qdrant가 보낸 글 없이) 로그에 남길지 정한다(헌법 원칙 V).
- [x] 검사 넷이 초록이다.

## Comments

- 2027-01-02: 쉬는 연결을 Qdrant보다 짧게(2초) 간직하기로 했다. Qdrant 1.20.0은 `http_keep_alive_timeout_sec`의 기본값 5초 뒤에 닫고(소스 `src/settings.rs`, 이미지의 `config.yaml` 주석, 컨테이너 시작 로그), 답을 받은 때부터 40번 잰 값은 4.50~5.00초였다(`.scratch/qdrant-search/probes/idle-connection-reuse/server_idle_close_out.txt`와 그 README 줄). 배포 파일은 이 값을 바꾸지 않는다.
- 한 번 다시 보내기를 고르지 않은 까닭: 다시 보내도 같은 경합이 다시 날 수 있고, 요청마다 되풀이해도 안전한지 판단해야 하며, 검색의 시간 제한 안에서 두 번 보내게 되고, 진짜 장애를 가린다. 간직 시간을 줄이면 Qdrant가 5초에 닫는 동안은 닫히는 중인 연결을 쓰지 않는다. 밖에 둔 Qdrant(`https`)나 그 앞의 중계가 2초 안팎보다 빨리 닫으면 같은 경합이 난다(어림, 재지 않았다). 대가는 2초 넘게 쉰 뒤의 요청이 연결을 새로 맺는 것이다(`https`면 TLS 악수가 더해진다. 시간은 재지 않았다).
- 다른 httpx 클라이언트:
  - TEI 어댑터(임베딩, 리랭커)는 고치지 않았다. text-embeddings-inference `turing-1.9.4`는 쉬는 연결을 150초 동안 닫지 않아(`server_idle_close_tei_out.txt`) httpx의 기본 5초로 클라이언트가 먼저 버린다. 배포 파일의 이미지는 `cpu-1.9.4`이고 재지 않았다. 같은 판의 같은 서버 코드라 같을 것으로 본다(어림). 설치처가 TEI 앞에 쉬는 연결을 5초 안팎에 닫는 중계를 두면 같은 경합이 난다(어림).
  - 닿아 보기(`service_reach.py`)는 요청마다 클라이언트를 새로 만들어 연결을 다시 쓰지 않는다(코드를 읽었다).
  - Claude 채점 클라이언트는 고치지 않았다. 주소는 설정값이고 상대가 언제 닫는지는 재지 않았다. SDK(anthropic 2.8.0)의 기본 간직 시간은 5초(`_constants.DEFAULT_CONNECTION_LIMITS`)다. 검색 길이 아니고, 일시 실패는 부르는 쪽이 세 번까지 다시 보낸다(`app/eval_judgments.py`, `app/judge_evaluation.py`).
- 어댑터로 프로브의 5초 조건을 다시 돌렸다. 고치기 전(커밋 `c74a648e`) 6/1260, 고친 뒤 0/1260(`adapter_before_out.txt`, `adapter_after_out.txt`).
- 로그: 답을 받지 못한 실패만 `search_copy_request_failed` 한 줄에 예외의 종류 이름(`error_type`)을 남긴다. 주소, 키, Qdrant의 글은 싣지 않는다(원칙 V). 같은 종류가 이어지면 한 번만 남기고 답을 받으면 다시 남긴다(명세 "까닭은 바뀔 때 한 번만 남기고 5초마다 되풀이하지 않는다").
