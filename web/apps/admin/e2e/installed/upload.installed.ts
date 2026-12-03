// 큰 파일 올리기(⑤의 둘째, admin 명세 "Testing Decisions" ⑤의 넷째). 올리는 파일의 상한 `RAG_MAX_UPLOAD_MB`(기본 100)보다 조금 작은
// 파일을 화면으로 올려 문서가 되는 것을 본다. 이 시험이 Next 를 `next start` 로 올렸을 때 본문 크기 한도 설정이 듣는지를 지킨다. 한도가
// 듣지 않으면 관리자 페이지의 중계가 그 앞에서 본문을 자른다.
//
// 파일은 쪽 하나짜리 PDF 에 쓰이지 않는 큰 객체를 붙인 것이다. 화면이 받는 형식(PDF, DOCX, HWPX)이라 서버가 받아 파서가 읽고, 조각은
// 하나뿐이라 수집이 금방 끝난다. 글자가 많은 파일을 올리면 작업자가 수만 조각을 임베딩하느라 이 스택의 다른 시험이 밀린다.

import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { expect, test } from "@playwright/test";
import { expectFrame, logIn } from "../screen";
import {
  INSTALLED_ACCOUNT,
  INSTALLED_INGEST_MS,
  INSTALLED_ORIGIN,
  INSTALLED_PASSWORD,
} from "./env";

/** 상한(100MiB)보다 5MiB 작다. 화면과 서버는 상한을 MiB(1024 * 1024 바이트)로 센다. */
const SIZE = 95 * 1024 * 1024;
const FILE = "큰 파일 올리기.pdf";
const TITLE = "큰 파일 올리기";
// 올리는 시간의 상한. 95MiB 를 중계가 서버로 넘기는 데 걸리는 시간은 재지 않았다.
const UPLOAD_MS = 300_000;

/**
 * 한 쪽짜리 PDF 에 `padding` 바이트의 쓰이지 않는 스트림 객체를 붙여 `path` 에 쓴다. 어느 객체도 그 스트림을 가리키지 않으므로
 * 파서는 건너뛰고, 목록 파일(xref)의 오프셋은 아래에서 센다.
 */
function writeLargePdf(path: string, padding: number): void {
  const text = "BT /F1 18 Tf 40 90 Td (Large upload sample.) Tj ET";
  const head = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
    `<< /Length ${String(text.length)} >>\nstream\n${text}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
  ];
  let body = "%PDF-1.7\n";
  const offsets: number[] = [];
  head.forEach((object, index) => {
    offsets.push(Buffer.byteLength(body, "latin1"));
    body += `${String(index + 1)} 0 obj\n${object}\nendobj\n`;
  });
  offsets.push(Buffer.byteLength(body, "latin1"));
  const opening = Buffer.from(
    `${body}6 0 obj\n<< /Length ${String(padding)} >>\nstream\n`,
    "latin1",
  );
  const closing = `\nendstream\nendobj\n`;
  const xrefAt = opening.length + padding + Buffer.byteLength(closing, "latin1");
  let tail = closing;
  tail += `xref\n0 7\n0000000000 65535 f \n`;
  for (const offset of offsets) {
    tail += `${String(offset).padStart(10, "0")} 00000 n \n`;
  }
  tail += `trailer\n<< /Size 7 /Root 1 0 R >>\nstartxref\n${String(xrefAt)}\n%%EOF\n`;
  writeFileSync(
    path,
    Buffer.concat([opening, Buffer.alloc(padding, 0x20), Buffer.from(tail, "latin1")]),
  );
}

test("상한보다 조금 작은 파일을 화면으로 올리면 문서가 된다", async ({ page }) => {
  const work = mkdtempSync(join(tmpdir(), "rag-engine-large-upload-"));
  try {
    // Playwright 는 50MB 가 넘는 파일을 메모리로 받지 않는다. 임시 폴더에 쓰고 경로로 준다.
    const path = join(work, FILE);
    writeLargePdf(path, SIZE);

    await page.goto("/documents");
    await logIn(page, INSTALLED_ACCOUNT, INSTALLED_PASSWORD);
    await expect(page).toHaveURL(`${INSTALLED_ORIGIN}/documents`);
    await expectFrame(page);

    await page.getByRole("button", { name: "파일 올리기", exact: true }).click();
    const dialog = page.getByRole("dialog", { name: "파일 올리기" });
    await dialog.getByLabel("올릴 파일").setInputFiles(path);
    await expect(dialog.getByText("올렸습니다. 차례가 오면 수집합니다.")).toHaveCount(1, {
      timeout: UPLOAD_MS,
    });
    await dialog.getByRole("button", { name: "닫기", exact: true }).click();
    await expect(dialog).toBeHidden();

    const row = page
      .getByRole("table", { name: "문서" })
      .getByRole("row")
      .filter({ hasText: TITLE });
    await expect(row).toHaveCount(1);
    await expect(row.getByText("성공", { exact: true })).toBeVisible({
      timeout: INSTALLED_INGEST_MS,
    });
  } finally {
    rmSync(work, { recursive: true, force: true, maxRetries: 5 });
  }
});
