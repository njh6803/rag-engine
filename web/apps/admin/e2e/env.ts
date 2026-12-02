// e2e 가 정해 둔 값. 준비(stack.ts)와 시험이 같은 값을 읽는다. 주소와 포트는 고정이다. 브라우저는 관리자 페이지를
// http://127.0.0.1:3000 으로 열고, 그 페이지의 중계(`rewrites`)가 서버 http://127.0.0.1:8000 으로 넘긴다
// (admin 명세 "CI와 커밋 훅", "요청이 닿는 길").

export const ADMIN_PORT = 3000;
export const SERVER_PORT = 8000;
export const ADMIN_URL = `http://127.0.0.1:${String(ADMIN_PORT)}`;
export const SERVER_URL = `http://127.0.0.1:${String(SERVER_PORT)}`;

/**
 * 이 e2e 만 쓰는 데이터베이스의 이름. 시험이 템플릿 데이터베이스에서 복제해 쓰는 것들과 겹치지 않는다. 준비가 매
 * 실행의 처음에 지우고 새로 만들고, 끝에 지운다.
 */
export const DATABASE_NAME = "rag_e2e";

/** 테스트 PostgreSQL 주소를 주는 환경 변수. 값은 `compose.test.yml` 머리 주석과 CI 의 `e2e` 잡이 정한다. */
export const TEST_DATABASE_ENV = "RAG_TEST_DATABASE_URL";
export const DEFAULT_TEST_DATABASE_URL = "postgresql://rag_test:rag_test@127.0.0.1:55432/rag_test";

/**
 * 준비가 `rag-engine create-system-admin` 으로 만드는 시스템 관리자 계정. 이 e2e 의 임시 데이터베이스에만 있고 비밀이
 * 아니라 시험 전용 값이다. 비밀번호는 규칙(8자 이상, 대문자, 숫자, 특수문자 하나씩)을 채운다.
 */
export const ACCOUNT_NAME = "e2e-operator";
export const ACCOUNT_PASSWORD = "E2e-Operator-1!";

/** 준비가 서버 폴더의 부모 폴더 아래에 만들어 두는 빈 하위 폴더. 원천을 만드는 장면이 이 폴더를 읽게 한다. */
export const ADMIN_SOURCE_FOLDER = "manuals";
