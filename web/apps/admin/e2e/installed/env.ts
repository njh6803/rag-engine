// 설치본 브라우저 시험(⑤)이 받는 값. 단독 compose 시험(`tests/standalone/test_standalone_compose.py`)이 스택을 띄운 뒤 이 시험을
// 부르면서 환경 변수로 넘긴다. 손으로 부르면 값이 없어 어느 변수가 비었는지 적고 실패한다.

function required(name: string): string {
  const value = process.env[name];
  if (value === undefined || value === "") {
    throw new Error(
      `${name} 가 없다. 설치본 시험은 tests/standalone 이 단독 compose 를 띄운 뒤 부른다 (uv run pytest tests/standalone -k 브라우저)`,
    );
  }
  return value;
}

/** 브라우저가 여는 관리 포트의 출처(예: `https://rag.example.test:8443`). */
export const INSTALLED_ORIGIN = required("RAG_INSTALLED_ORIGIN");
/** 브라우저가 이 이름을 127.0.0.1 로 푼다(인증서와 `RAG_ALLOWED_HOSTS` 가 이 이름을 안다). */
export const INSTALLED_HOST = new URL(INSTALLED_ORIGIN).hostname;
/** `/mcp` 까지 포함한 443 의 주소. 인증서의 IP 항목과 맞게 127.0.0.1 로 보낸다. */
export const INSTALLED_MCP_URL = required("RAG_INSTALLED_MCP_URL");
/** 자체 서명 인증서(fullchain.pem)의 경로. MCP 호출이 이것을 믿는다. */
export const INSTALLED_CA_PATH = required("RAG_INSTALLED_CA");
/** 설치 안내의 명령으로 만든 첫 계정. 시험이 이 설치에서만 쓰려고 만든 값이다. */
export const INSTALLED_ACCOUNT = required("RAG_INSTALLED_ACCOUNT");
export const INSTALLED_PASSWORD = required("RAG_INSTALLED_PASSWORD");
/** 설치 폴더의 sources/ 아래에 시험이 만들어 둔 빈 하위 폴더. 원천을 만드는 걸음이 이 폴더를 고른다. */
export const INSTALLED_FOLDER = required("RAG_INSTALLED_FOLDER");
/** 올린 문서가 "성공"이 되기까지 기다리는 상한. 진짜 임베딩 서버로 수집하므로 ④(45초)보다 넉넉하다. */
export const INSTALLED_INGEST_MS = 600_000;
