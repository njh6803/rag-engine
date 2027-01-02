/**
 * e2e 의 준비(Playwright `globalSetup`). 서버와 작업자와 관리자 페이지를 프로세스로 띄운다(admin 명세 "CI와 커밋 훅").
 * 프록시는 없다. 브라우저는 http://127.0.0.1:3000 으로 열고 관리자 페이지의 중계(`rewrites`)가 서버로 넘긴다.
 *
 * 순서는 이렇다.
 * 1. 테스트 PostgreSQL(`compose.test.yml`)에 닿는지 본다. 안 떠 있으면 `docker compose up -d --wait` 로 띄운다. CI 에서는
 *    서비스 컨테이너가 이미 떠 있다. 주소는 환경 변수 `RAG_TEST_DATABASE_URL` 이고 없으면 compose 의 주소다.
 * 2. 이 e2e 만 쓰는 데이터베이스(`rag_e2e`)를 지우고 새로 만든다. 시험마다 복제해 쓰는 템플릿 데이터베이스와 겹치지 않는다.
 * 3. `rag-engine migrate`, 그리고 표준 입력으로 비밀번호를 준 `rag-engine create-system-admin`.
 * 4. 임베딩 서버 스텁(`tests/support/tei_stub_main.py`, 8110)을 띄운다. 올린 문서의 수집과 MCP 검색이 벡터를 얻는 곳이다.
 *    `migrate` 가 기본 지식베이스에 이 주소를 적는다. 스텁은 임베딩 요청마다 잠깐(`EMBEDDING_DELAY_SECONDS`) 기다려, 올린
 *    문서가 "대기"나 "수집 중"으로 머무는 시간을 만든다. 리랭커 자리에도 같은 스텁을 리랭커 모델 이름으로 하나 더
 *    띄운다(8111). 지식베이스에 최소 점수를 두려면 설치에 리랭커 서버가 있어야 한다. 설정 파일 자리의 환경 변수에는
 *    청킹과 최소 점수(0, 아무 조각도 거르지 않는다)를 적는다. 장면이 화면에서 고치는 값과 다르게 둔다(`serverEnv`).
 *    LLM 관련성 판정의 끝점 자리에는 가짜(`tests/support/claude_stub_main.py`, 8112)를 띄우고 판정기 설정을 그 주소로 준다.
 *    Qdrant 자리에는 켜고 끌 수 있는 중계(`qdrant-relay.ts`, 8120)를 두고, 서버와 작업자는 중계에 붙는다. Qdrant 에 닿지
 *    못하는 장면(qdrant.e2e.ts)이 중계를 끈다.
 * 5. `rag-engine serve`(8000)와 `rag-engine worker`.
 * 6. 원본 탭의 PDF 뷰어(pdf.js)를 받아 `public/pdfjs/` 에 푼다(`web/tools/fetch-pdfjs.ts`. 이미 풀려 있으면 받지 않는다).
 *    관리자 페이지를 지은 뒤(`next build`. 이미 지어 둔 것은 소스보다 오래됐을 수 있어 매번 짓는다) `next start` 로 띄운다(3000).
 *    `rewrites` 의 대상은 지을 때 굳으므로 서버 주소(`RAG_SERVER_URL`)를 빌드에 준다.
 *
 * 서버와 작업자는 가상 환경의 파이썬을 직접 띄운다(`uv run` 이 끼면 자식이 하나 더 늘어 정리가 어렵다). 정리는 프로세스
 * 트리째 한다(윈도우는 `taskkill /T`, 그 밖에는 프로세스 그룹). 끝에 서버·작업자·관리자 페이지의 출력을 `test-results/` 에 남긴다.
 * 로그에는 데이터베이스 주소와 계정 비밀번호를 가려서 쓴다(원칙 V). 서버 로그는 질문과 비밀을 싣지 않는다.
 * 모든 준비에 시간 제한이 있고 실패하면 까닭을 한국어로 던진다.
 */

import { type ChildProcess, spawn, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { connect } from "node:net";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { install } from "../../../tools/fetch-pdfjs.ts";
import {
  ACCEPTANCE_SOURCE_FOLDER,
  ACCOUNT_NAME,
  ACCOUNT_PASSWORD,
  ADMIN_PORT,
  ADMIN_SOURCE_FOLDER,
  ADMIN_URL,
  DATABASE_NAME,
  DEFAULT_TEST_DATABASE_URL,
  databaseAddresses,
  EMBEDDING_DELAY_ENV,
  EMBEDDING_DELAY_SECONDS,
  EMBEDDING_PORT,
  EMBEDDING_URL,
  JUDGE_API_KEY,
  JUDGE_MODEL,
  JUDGE_PORT,
  JUDGE_URL,
  QDRANT_API_KEY,
  QDRANT_RELAY_CONTROL_PORT,
  QDRANT_RELAY_CONTROL_URL,
  QDRANT_RELAY_PORT,
  QDRANT_RELAY_URL,
  QDRANT_URL,
  RERANKER_MODEL,
  RERANKER_PORT,
  RERANKER_URL,
  SERVER_PORT,
  SERVER_URL,
  TEST_DATABASE_ENV,
} from "./env";

const APP = dirname(import.meta.dirname);
const REPO = join(APP, "..", "..", "..");
const LOGS = join(APP, "test-results");

const STARTUP_MS = 90_000;
const BUILD_MS = 600_000;
const DATABASE_SERVER_MS = 180_000;
const COMMAND_MS = 120_000;
const KILL_GRACE_MS = 10_000;
const IS_WINDOWS = process.platform === "win32";

// 이 e2e 만의 데이터베이스를 지우고 만드는 파이썬 글. 값은 환경 변수로 받는다(명령줄에 주소를 싣지 않는다).
const DATABASE_PREAMBLE = [
  "import os",
  "import psycopg",
  "from psycopg import sql",
  "name = sql.Identifier(os.environ['E2E_DATABASE_NAME'])",
  "with psycopg.connect(os.environ['E2E_ADMIN_URL'], autocommit=True) as connection:",
  "    connection.execute(sql.SQL('DROP DATABASE IF EXISTS {} WITH (FORCE)').format(name))",
];
const DROP_DATABASE = DATABASE_PREAMBLE.join("\n");
const RECREATE_DATABASE = [
  ...DATABASE_PREAMBLE,
  "    connection.execute(sql.SQL('CREATE DATABASE {}').format(name))",
].join("\n");
const RUN_COMMAND = "import sys; from rag_engine.main import main; main(sys.argv[1:])";
// 준비가 만든 작업 폴더를 시험 프로세스에 알리는 환경 변수. Playwright 는 `globalSetup` 이 `process.env` 에 둔 값을 시험에 넘긴다.
const WORK_DIR_ENV = "E2E_WORK_DIR";

interface Launched {
  readonly name: string;
  readonly child: ChildProcess;
  /** 지금까지의 표준 출력과 표준 에러. */
  readonly output: () => string;
}

export default async function globalSetup(): Promise<() => Promise<void>> {
  const work = mkdtempSync(join(tmpdir(), "rag-engine-e2e-"));
  const launched: Launched[] = [];
  const state = { databaseCreated: false };
  const databaseUrls = databaseAddresses();

  // 준비하다 이 프로세스가 갑자기 끝나도 자식이 남지 않게 한다.
  const killAll = (): void => {
    for (const { child } of launched) {
      killTreeNow(child);
    }
  };
  process.once("exit", killAll);

  const teardown = async (): Promise<void> => {
    process.off("exit", killAll);
    try {
      for (const { child } of launched.toReversed()) {
        await stop(child);
      }
      mkdirSync(LOGS, { recursive: true });
      for (const { name, output } of launched) {
        writeFileSync(join(LOGS, `${name}.log`), redact(output(), databaseUrls.e2e));
      }
    } finally {
      try {
        if (state.databaseCreated) {
          runPython(
            ["-c", DROP_DATABASE],
            REPO,
            adminEnv(databaseUrls.admin),
            "e2e 데이터베이스를 지우지 못했다",
          );
        }
      } finally {
        rmSync(work, { recursive: true, force: true, maxRetries: 5 });
      }
    }
  };

  try {
    await requireFreePorts();
    await ensureDatabaseServer(databaseUrls.admin);
    runPython(
      ["-c", RECREATE_DATABASE],
      REPO,
      adminEnv(databaseUrls.admin),
      "e2e 데이터베이스를 만들지 못했다",
    );
    state.databaseCreated = true;

    // 임베딩 스텁이 먼저 서야 한다. `migrate` 가 이 주소를 기본 색인 버전에 적고, 서버와 작업자가 일이 올 때 부른다.
    const embedding = launch(
      "embedding",
      interpreter(),
      ["-m", "tests.support.tei_stub_main", String(EMBEDDING_PORT)],
      REPO,
      { ...process.env, PYTHONUTF8: "1", [EMBEDDING_DELAY_ENV]: String(EMBEDDING_DELAY_SECONDS) },
    );
    launched.push(embedding);
    await until(embedding, "임베딩 서버 스텁이 서지 않았다", async () =>
      (await answers(`${EMBEDDING_URL}/info`)) ? true : null,
    );

    // 리랭커 자리. 검색이 이 주소를 부른다. 기다림은 두지 않는다.
    const reranker = launch(
      "reranker",
      interpreter(),
      ["-m", "tests.support.tei_stub_main", String(RERANKER_PORT), RERANKER_MODEL],
      REPO,
      { ...process.env, PYTHONUTF8: "1" },
    );
    launched.push(reranker);
    await until(reranker, "리랭커 서버 스텁이 서지 않았다", async () =>
      (await answers(`${RERANKER_URL}/info`)) ? true : null,
    );

    // LLM 판정의 끝점 자리. 작업자만 부른다. 진짜 LLM 에 요청이 나가지 않게 서버와 작업자의 판정기 설정이 이 가짜를 가리킨다.
    const judge = launch(
      "judge",
      interpreter(),
      ["-m", "tests.support.claude_stub_main", String(JUDGE_PORT)],
      REPO,
      { ...process.env, PYTHONUTF8: "1" },
    );
    launched.push(judge);
    await until(judge, "가짜 판정 끝점이 서지 않았다", async () =>
      (await answers(`${JUDGE_URL}/requests/count`)) ? true : null,
    );

    // Qdrant 앞의 중계. 서버와 작업자의 설정(`serverEnv`)이 이 주소를 가리키므로 `migrate` 와 진단 묶음보다 먼저 선다.
    const target = new URL(QDRANT_URL);
    const relay = launch(
      "qdrant-relay",
      process.execPath,
      [
        join(APP, "e2e", "qdrant-relay.ts"),
        String(QDRANT_RELAY_PORT),
        target.hostname,
        target.port === "" ? "80" : target.port,
        String(QDRANT_RELAY_CONTROL_PORT),
      ],
      APP,
      { ...process.env },
    );
    launched.push(relay);
    await until(relay, "Qdrant 중계가 서지 않았다", async () =>
      (await answers(`${QDRANT_RELAY_CONTROL_URL}/state`)) ? true : null,
    );

    const folders = workFolders(work);
    mkdirSync(folders.data);
    // 서버와 작업자가 뜰 때 쓸 수 있는 폴더인지 보므로 백업 폴더를 미리 만든다.
    mkdirSync(folders.backups);
    // 진단 묶음 폴더도 미리 만든다. 시스템 장면이 쓴다.
    mkdirSync(folders.diag);
    // 서버 폴더 원천의 부모 폴더. 그 아래 빈 하위 폴더 둘(`manuals` 는 원천 장면, `acceptance-manuals` 는 수락 장면이 쓴다)이 있어
    // 동기화가 읽을 폴더가 된다. 안이 비어 임베딩 서버가 필요 없다(두 이름은 env.ts).
    mkdirSync(join(folders.sources, ADMIN_SOURCE_FOLDER), { recursive: true });
    mkdirSync(join(folders.sources, ACCEPTANCE_SOURCE_FOLDER), { recursive: true });
    const env = serverEnv(work);
    process.env[WORK_DIR_ENV] = work;
    migrate(work, env);
    runPython(
      ["-c", RUN_COMMAND, "create-system-admin", ACCOUNT_NAME],
      work,
      env,
      "rag-engine create-system-admin 이 실패했다",
      databaseUrls.e2e,
      `${ACCOUNT_PASSWORD}\n`,
    );

    // 시스템 장면이 내려받고 지울 진단 묶음 하나를 명령으로 미리 만든다(`created_via` 가 "명령"인 묶음이다). 데이터베이스가
    // 이미 올라 있고 임베딩 스텁이 떠 있으므로 점검은 끝까지 돈다. 점검에 문제가 있어도 이 명령은 0으로 끝난다.
    runPython(
      ["-c", RUN_COMMAND, "diag", "create"],
      work,
      env,
      "rag-engine diag create 가 실패했다",
      databaseUrls.e2e,
    );

    const serve = launch(
      "serve",
      interpreter(),
      ["-c", RUN_COMMAND, "serve", "--host", "127.0.0.1", "--port", String(SERVER_PORT)],
      work,
      env,
    );
    launched.push(serve);
    await until(serve, "rag-engine serve 가 서지 않았다", async () =>
      (await answers(`${SERVER_URL}/health`)) ? true : null,
    );

    // 작업자가 백업을 만들려면 `pg_dump` 가 있어야 한다. 이 기계에는 PostgreSQL 의 도구가 없을 수 있어서, 도구를 테스트
    // 데이터베이스 컨테이너 안에서 띄우는 시험 도우미를 앞머리로 준다(`RAG_PG_TOOLS_PREFIX`, 값은 낱말들의 JSON 목록). 서버와
    // 관리 명령에는 주지 않는다. 백업을 만드는 쪽은 작업자뿐이다.
    const workerEnv: NodeJS.ProcessEnv = {
      ...env,
      RAG_PG_TOOLS_PREFIX: JSON.stringify([
        interpreter(),
        join(REPO, "tests", "support", "pg_container_tools.py"),
      ]),
    };
    const worker = launch("worker", interpreter(), ["-c", RUN_COMMAND, "worker"], work, workerEnv);
    launched.push(worker);
    await until(worker, "rag-engine worker 가 서지 않았다", () =>
      worker.output().includes("worker_started") ? true : null,
    );

    // 원본 탭의 PDF 뷰어(pdf.js)가 `public/pdfjs/` 에 있어야 `next start` 가 낸다. 이미 풀려 있으면 받지 않는다.
    await install({ force: false, zipPath: null });
    await build();
    const admin = launch(
      "admin",
      process.execPath,
      [nextCli(), "start", "--hostname", "127.0.0.1", "--port", String(ADMIN_PORT)],
      APP,
      nextEnv(),
    );
    launched.push(admin);
    await until(admin, "관리자 페이지가 서지 않았다", async () =>
      (await answers(`${ADMIN_URL}/login`)) ? true : null,
    );
    return teardown;
  } catch (error: unknown) {
    // 띄우다 실패한 뒤의 정리가 또 실패해도 처음 오류를 가리지 않는다. 정리의 실패는 따로 남긴다.
    try {
      await teardown();
    } catch (cleanup: unknown) {
      console.error("정리하지 못했다:", cleanup);
    }
    throw error;
  }
}

function adminEnv(adminUrl: string): NodeJS.ProcessEnv {
  return {
    ...process.env,
    PYTHONUTF8: "1",
    E2E_ADMIN_URL: adminUrl,
    E2E_DATABASE_NAME: DATABASE_NAME,
  };
}

/** 작업 폴더 아래의 폴더들. 준비와 `rerunMigrate` 가 같은 자리를 쓴다. */
function workFolders(work: string): {
  readonly data: string;
  readonly backups: string;
  readonly diag: string;
  readonly sources: string;
} {
  return {
    data: join(work, "data"),
    backups: join(work, "backups"),
    diag: join(work, "diag"),
    sources: join(work, "sources"),
  };
}

/**
 * 서버와 작업자와 관리 명령의 환경. 셸에 남은 `RAG_*` 가 이 e2e 를 바꾸지 못하게 지우고 필요한 값만 준다. 청킹과 최소 점수는
 * 설정 파일에 적는 값 자리이고, 장면(group-kb.e2e.ts)이 화면에서 고치는 값과 다르게 둔다. 같으면 `migrate` 가 화면에서 고친
 * 값을 덮어써도 장면이 알아채지 못한다. 최소 점수 0 은 어느 조각도 거르지 않는다. 다만 리랭커 주소를 주므로 다른 장면의
 * 기본 지식베이스 검색도 리랭커 스텁을 지난다.
 */
function serverEnv(work: string): NodeJS.ProcessEnv {
  const env: NodeJS.ProcessEnv = { ...process.env };
  for (const name of Object.keys(env)) {
    if (name.toUpperCase().startsWith("RAG_")) {
      Reflect.deleteProperty(env, name);
    }
  }
  const folders = workFolders(work);
  return {
    ...env,
    PYTHONUTF8: "1",
    RAG_DATABASE_URL: databaseAddresses().e2e,
    RAG_DATA_DIR: folders.data,
    RAG_BACKUP_DIR: folders.backups,
    RAG_DIAG_DIR: folders.diag,
    RAG_SOURCES_DIR: folders.sources,
    RAG_ALLOWED_HOSTS: "127.0.0.1",
    RAG_QDRANT_URL: QDRANT_RELAY_URL,
    RAG_QDRANT_API_KEY: QDRANT_API_KEY,
    RAG_DEFAULT_EMBEDDING_URL: EMBEDDING_URL,
    RAG_DEFAULT_RERANKER_URL: RERANKER_URL,
    RAG_DEFAULT_RERANKER_MODEL: RERANKER_MODEL,
    RAG_JUDGE_URL: JUDGE_URL,
    RAG_JUDGE_MODEL: JUDGE_MODEL,
    RAG_JUDGE_API_KEY: JUDGE_API_KEY,
    RAG_DEFAULT_CHUNK_TOKENS: "512",
    RAG_DEFAULT_CHUNK_OVERLAP_TOKENS: "64",
    RAG_DEFAULT_MIN_SCORE: "0",
  };
}

function migrate(work: string, env: NodeJS.ProcessEnv): void {
  runPython(
    ["-c", RUN_COMMAND, "migrate"],
    work,
    env,
    "rag-engine migrate 가 실패했다",
    databaseAddresses().e2e,
  );
}

/**
 * 준비 명령(`rag-engine migrate`)을 준비가 처음 돌린 것과 같은 설정으로 한 번 더 돌린다. 장면이 부른다. 업그레이드한 설치에서
 * 준비 명령이 다시 도는 것과 같은 자리다.
 */
export function rerunMigrate(): void {
  const work = process.env[WORK_DIR_ENV];
  if (work === undefined) {
    throw new Error(`${WORK_DIR_ENV} 가 없다. 준비(globalSetup)가 돌기 전이다`);
  }
  migrate(work, serverEnv(work));
}

/**
 * DOCX 하나의 바이트. 장면이 올릴 문서를 짓는다. `outline` 의 항목은 문단의 글이거나 `[수준, 글]` 꼴의 제목이다. 짓는 코드는
 * 파이썬 시험이 쓰는 것과 같다(`tests/support/docx_files.py`).
 */
export function docxBytes(outline: ReadonlyArray<string | readonly [number, string]>): Buffer {
  const built = runPython(
    ["-m", "tests.support.docx_bytes_main"],
    REPO,
    { ...process.env, PYTHONUTF8: "1" },
    "DOCX 를 짓지 못했다",
    undefined,
    JSON.stringify(outline),
  );
  return Buffer.from(built, "base64");
}

/** 관리자 페이지(빌드와 start)의 환경. 중계 대상은 지을 때 굳는다. */
function nextEnv(): NodeJS.ProcessEnv {
  return { ...process.env, NEXT_TELEMETRY_DISABLED: "1", RAG_SERVER_URL: SERVER_URL };
}

/** `uv run` 이 쓰는 가상 환경의 파이썬 인터프리터. 한 번만 묻는다. */
let cachedInterpreter: string | undefined;
function interpreter(): string {
  if (cachedInterpreter !== undefined) {
    return cachedInterpreter;
  }
  const found = spawnSync(
    "uv",
    ["run", "--frozen", "python", "-c", "import sys; print(sys.executable)"],
    {
      cwd: REPO,
      encoding: "utf-8",
      timeout: COMMAND_MS,
      env: { ...process.env, PYTHONUTF8: "1" },
    },
  );
  const path = found.stdout.trim();
  if (found.status !== 0 || path === "") {
    throw new Error(`파이썬 인터프리터를 찾지 못했다(uv run python):\n${found.stderr}`);
  }
  cachedInterpreter = path;
  return path;
}

/**
 * 파이썬을 한 번 돌려 끝나길 기다리고 표준 출력을 낸다. 실패하면 그 출력(데이터베이스 주소와 계정 비밀번호는 가린다)과 함께
 * 던진다.
 */
function runPython(
  args: readonly string[],
  cwd: string,
  env: NodeJS.ProcessEnv,
  failure: string,
  secretUrl?: string,
  input?: string,
): string {
  const found = spawnSync(interpreter(), args, {
    cwd,
    env,
    encoding: "utf-8",
    timeout: COMMAND_MS,
    ...(input === undefined ? {} : { input }),
  });
  if (found.status !== 0) {
    const reason = found.error?.message ?? `${found.stdout}${found.stderr}`.trim();
    throw new Error(`${failure}:\n${redact(reason, secretUrl)}`);
  }
  return found.stdout;
}

/** 로그와 오류 글에서 데이터베이스 주소와 계정 비밀번호를 지운다. */
function redact(text: string, databaseUrl?: string): string {
  let result = text.replaceAll(ACCOUNT_PASSWORD, "[비밀번호]");
  const secrets = [databaseUrl, process.env[TEST_DATABASE_ENV] ?? DEFAULT_TEST_DATABASE_URL];
  for (const secret of secrets) {
    if (secret !== undefined && secret !== "") {
      result = result.replaceAll(secret, "[데이터베이스 주소]");
      const password = new URL(secret).password;
      if (password !== "") {
        result = result.replaceAll(password, "[비밀번호]");
      }
    }
  }
  return result;
}

/** 서버와 관리자 페이지의 포트가 비어 있어야 한다. 남은 프로세스가 가로채면 다른 것을 시험하게 된다. */
async function requireFreePorts(): Promise<void> {
  for (const port of [
    SERVER_PORT,
    ADMIN_PORT,
    EMBEDDING_PORT,
    RERANKER_PORT,
    JUDGE_PORT,
    QDRANT_RELAY_PORT,
    QDRANT_RELAY_CONTROL_PORT,
  ]) {
    if (await accepts(port)) {
      throw new Error(
        `포트 ${String(port)} 를 이미 다른 프로세스가 쓰고 있다. 남은 rag-engine 이나 next 프로세스를 먼저 닫는다`,
      );
    }
  }
}

/** 테스트 PostgreSQL 이 떠 있게 한다. 안 떠 있으면 compose 로 띄우고 준비 신호를 기다린다. */
async function ensureDatabaseServer(adminUrl: string): Promise<void> {
  const url = new URL(adminUrl);
  const port = Number(url.port === "" ? "5432" : url.port);
  if (await accepts(port, url.hostname)) {
    return;
  }
  const composed = spawnSync(
    "docker",
    ["compose", "-f", "compose.test.yml", "up", "-d", "--wait"],
    {
      cwd: REPO,
      encoding: "utf-8",
      timeout: DATABASE_SERVER_MS,
    },
  );
  if (composed.status !== 0) {
    const reason = composed.error?.message ?? `${composed.stdout}${composed.stderr}`.trim();
    throw new Error(
      `테스트 PostgreSQL(${url.hostname}:${String(port)})에 닿지 않고 docker compose 로도 띄우지 못했다:\n${reason}`,
    );
  }
  if (!(await accepts(port, url.hostname))) {
    throw new Error(
      `docker compose 가 끝났지만 테스트 PostgreSQL(${url.hostname}:${String(port)})에 닿지 않는다. ${TEST_DATABASE_ENV} 가 compose.test.yml 의 주소와 같은지 본다`,
    );
  }
}

function launch(
  name: string,
  command: string,
  args: readonly string[],
  cwd: string,
  env: NodeJS.ProcessEnv,
): Launched {
  const child = spawn(command, args, {
    cwd,
    env,
    stdio: ["ignore", "pipe", "pipe"],
    windowsHide: true,
    // 리눅스에서는 프로세스 그룹의 우두머리로 띄워 그룹째 거둔다.
    detached: !IS_WINDOWS,
  });
  let output = "";
  // 비우는 쪽이 없는 파이프는 차면 서버를 쓰기에서 세운다. 받는 대로 모은다.
  child.stdout.on("data", (chunk: Buffer) => (output += chunk.toString("utf-8")));
  child.stderr.on("data", (chunk: Buffer) => (output += chunk.toString("utf-8")));
  return { name, child, output: () => output };
}

/** `check` 가 값을 줄 때까지 기다린다. 그 전에 프로세스가 끝나거나 상한을 넘기면 그 출력과 함께 실패한다. */
async function until(
  launched: Launched,
  failure: string,
  check: () => true | null | Promise<true | null>,
): Promise<void> {
  const deadline = Date.now() + STARTUP_MS;
  while (Date.now() < deadline) {
    if ((await check()) !== null) {
      return;
    }
    if (launched.child.exitCode !== null) {
      throw new Error(
        `${failure}(종료 ${String(launched.child.exitCode)}):\n${redact(launched.output())}`,
      );
    }
    await sleep(200);
  }
  throw new Error(
    `${failure}(${String(STARTUP_MS / 1000)}초 안에 서지 않았다):\n${redact(launched.output())}`,
  );
}

function nextCli(): string {
  return createRequire(join(APP, "package.json")).resolve("next/dist/bin/next");
}

/** 관리자 페이지를 짓는다(`next build`, `pnpm -C web --filter @rag-engine/admin build` 와 같다). */
async function build(): Promise<void> {
  const built = launch("build", process.execPath, [nextCli(), "build"], APP, nextEnv());
  const exited = new Promise<number | null>((resolve) => {
    built.child.once("exit", resolve);
  });
  const timer = setTimeout(() => {
    killTreeNow(built.child);
  }, BUILD_MS);
  const code = await exited;
  clearTimeout(timer);
  if (code !== 0) {
    throw new Error(
      `관리자 페이지를 짓지 못했다(종료 ${String(code)}):\n${redact(built.output())}`,
    );
  }
}

/** 그 포트가 연결을 받는지. */
function accepts(port: number, host = "127.0.0.1"): Promise<boolean> {
  return new Promise((resolve) => {
    const socket = connect({ host, port });
    // 응답 없는 호스트에서 운영체제의 연결 제한 시간까지 매달리지 않게 3초에서 끊는다.
    socket.setTimeout(3000, () => {
      socket.destroy();
      resolve(false);
    });
    socket.once("connect", () => {
      socket.destroy();
      resolve(true);
    });
    socket.once("error", () => {
      resolve(false);
    });
  });
}

/** 그 주소가 500 미만으로 답하는지. */
async function answers(address: string): Promise<boolean> {
  try {
    const response = await fetch(address, {
      signal: AbortSignal.timeout(3000),
      redirect: "manual",
    });
    return response.status < 500;
  } catch {
    return false;
  }
}

/** 프로세스 트리를 곧바로 죽인다. 기다리지 않는다. */
function killTreeNow(child: ChildProcess): void {
  const pid = child.pid;
  if (pid === undefined || child.exitCode !== null || child.signalCode !== null) {
    return;
  }
  if (IS_WINDOWS) {
    spawnSync("taskkill", ["/PID", String(pid), "/T", "/F"], { windowsHide: true });
    return;
  }
  try {
    process.kill(-pid, "SIGKILL");
  } catch {
    // 이미 끝났다.
  }
}

/** 거두고 끝날 때까지 기다린다. 리눅스는 먼저 정상 종료를 부탁하고 제때 끝나지 않으면 죽인다. */
async function stop(child: ChildProcess): Promise<void> {
  const pid = child.pid;
  if (pid === undefined || child.exitCode !== null || child.signalCode !== null) {
    return;
  }
  const exited = new Promise<void>((resolve) =>
    child.once("exit", () => {
      resolve();
    }),
  );
  if (IS_WINDOWS) {
    killTreeNow(child);
  } else {
    try {
      process.kill(-pid, "SIGTERM");
    } catch {
      // 이미 끝났다.
    }
    const timer = setTimeout(() => {
      killTreeNow(child);
    }, KILL_GRACE_MS);
    await exited;
    clearTimeout(timer);
    // 우두머리가 끝난 뒤에도 그룹에 남은 것이 있으면 마저 죽인다.
    try {
      process.kill(-pid, "SIGKILL");
    } catch {
      // 남은 것이 없다.
    }
    return;
  }
  await exited;
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
