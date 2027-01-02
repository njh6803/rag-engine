// e2e 가 정해 둔 값. 준비(stack.ts)와 시험이 같은 값을 읽는다. 주소와 포트는 고정이다. 브라우저는 관리자 페이지를
// http://127.0.0.1:3000 으로 열고, 그 페이지의 중계(`rewrites`)가 서버 http://127.0.0.1:8000 으로 넘긴다
// (admin 명세 "CI와 커밋 훅", "요청이 닿는 길").

export const ADMIN_PORT = 3000;
export const SERVER_PORT = 8000;
export const ADMIN_URL = `http://127.0.0.1:${String(ADMIN_PORT)}`;
export const SERVER_URL = `http://127.0.0.1:${String(SERVER_PORT)}`;

/**
 * 임베딩 서버 자리에 세우는 스텁(`tests/support/tei_stub_main.py`)의 포트. 수집이 끝나려면 조각마다 벡터가 필요하고,
 * 검색은 질문의 벡터가 필요하다. 진짜 모델은 쓰지 않는다(admin 명세 "CI와 커밋 훅").
 */
export const EMBEDDING_PORT = 8110;
export const EMBEDDING_URL = `http://127.0.0.1:${String(EMBEDDING_PORT)}`;

/**
 * 리랭커 서버 자리에 세우는 같은 스텁의 포트와 그 스텁이 알리는 모델 이름. 지식베이스에 최소 점수를 두려면 설치에 리랭커 서버가
 * 있어야 한다(group-kb 명세 "브라우저 장면"). 모델 이름은 서버의 `RAG_DEFAULT_RERANKER_MODEL`과 같아야 어댑터가 받는다.
 */
export const RERANKER_PORT = 8111;
export const RERANKER_URL = `http://127.0.0.1:${String(RERANKER_PORT)}`;
export const RERANKER_MODEL = "BAAI/bge-reranker-v2-m3";

/**
 * LLM 관련성 판정의 끝점 자리에 세우는 가짜(`tests/support/claude_stub_main.py`)의 포트. 판정 요청은 이 가짜만 받고 진짜
 * LLM 에는 나가지 않는다. 받은 요청의 수는 `JUDGE_URL` 아래 `/requests/count` 가 낸다. 모델과 키는 가짜 값이다.
 */
export const JUDGE_PORT = 8112;
export const JUDGE_URL = `http://127.0.0.1:${String(JUDGE_PORT)}`;
export const JUDGE_MODEL = "claude-e2e";
export const JUDGE_API_KEY = "e2e-judge-key";

/**
 * 스텁이 임베딩 요청마다 기다리는 시간(초). 올린 문서가 "대기"나 "수집 중"으로 보이는 시간을 만들어, 시험이 상태가 성공으로
 * 바뀌는 것을 놓치지 않고 보게 한다. 환경 변수로 스텁에 넘긴다.
 */
export const EMBEDDING_DELAY_SECONDS = 2;
export const EMBEDDING_DELAY_ENV = "TEI_STUB_EMBED_DELAY_SECONDS";

/**
 * 이 e2e 만 쓰는 데이터베이스의 이름. 시험이 템플릿 데이터베이스에서 복제해 쓰는 것들과 겹치지 않는다. 준비가 매
 * 실행의 처음에 지우고 새로 만들고, 끝에 지운다.
 */
export const DATABASE_NAME = "rag_e2e";

/** 테스트 PostgreSQL 주소를 주는 환경 변수. 값은 `compose.test.yml` 머리 주석과 CI 의 `e2e` 잡이 정한다. */
export const TEST_DATABASE_ENV = "RAG_TEST_DATABASE_URL";
export const DEFAULT_TEST_DATABASE_URL = "postgresql://rag_test:rag_test@127.0.0.1:55432/rag_test";
// 시험용 Qdrant(compose.test.yml). 서버의 필수 설정이라 넘긴다. CI 는 서비스 컨테이너의 주소를 환경 변수로 준다.
export const QDRANT_URL = process.env["RAG_TEST_QDRANT_URL"] ?? "http://127.0.0.1:56333";
export const QDRANT_API_KEY = process.env["RAG_TEST_QDRANT_API_KEY"] ?? "rag-test-qdrant-key";

/**
 * Qdrant 앞의 켜고 끌 수 있는 중계(`qdrant-relay.ts`). 서버와 작업자는 Qdrant 가 아니라 이 중계에 붙는다. 함께 쓰는 Qdrant
 * 컨테이너를 멈추면 나란히 도는 다른 시험이 깨지므로, 닿지 못하게 하는 일은 중계를 끄는 것으로 한다. 조종 포트의
 * `PUT /state?up=false` 가 끄고 `up=true` 가 켠다.
 */
export const QDRANT_RELAY_PORT = 8120;
export const QDRANT_RELAY_CONTROL_PORT = 8121;
export const QDRANT_RELAY_URL = `http://127.0.0.1:${String(QDRANT_RELAY_PORT)}`;
export const QDRANT_RELAY_CONTROL_URL = `http://127.0.0.1:${String(QDRANT_RELAY_CONTROL_PORT)}`;

/** 관리자(데이터베이스를 만들고 지우는) 접속 주소와 이 e2e 만의 데이터베이스 주소. 준비(stack.ts)와 장면(database.ts)이 같이 쓴다. */
export function databaseAddresses(): { readonly admin: string; readonly e2e: string } {
  const admin = process.env[TEST_DATABASE_ENV] ?? DEFAULT_TEST_DATABASE_URL;
  let url: URL;
  try {
    url = new URL(admin);
  } catch {
    // 주소에 비밀번호가 들 수 있어 값을 싣지 않는다.
    throw new Error(`${TEST_DATABASE_ENV} 가 데이터베이스 주소가 아니다`);
  }
  url.pathname = `/${DATABASE_NAME}`;
  return { admin, e2e: url.toString() };
}

/**
 * 준비가 `rag-engine create-system-admin` 으로 만드는 시스템 관리자 계정. 이 e2e 의 임시 데이터베이스에만 있고 비밀이
 * 아니라 시험 전용 값이다. 비밀번호는 규칙(8자 이상, 대문자, 숫자, 특수문자 하나씩)을 채운다.
 */
export const ACCOUNT_NAME = "e2e-operator";
export const ACCOUNT_PASSWORD = "E2e-Operator-1!";

/** 준비가 서버 폴더의 부모 폴더 아래에 만들어 두는 빈 하위 폴더. 원천을 만드는 장면이 이 폴더를 읽게 한다. */
export const ADMIN_SOURCE_FOLDER = "manuals";
/**
 * 수락 장면(acceptance.e2e.ts)이 원천으로 만드는 빈 하위 폴더. 이미 원천이 쓰는 폴더는 고를 폴더 목록에서 빠지므로, 원천 장면과
 * 같은 폴더를 쓰지 않게 따로 둔다.
 */
export const ACCEPTANCE_SOURCE_FOLDER = "acceptance-manuals";
