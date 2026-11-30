// 빈 첫 화면 시험. 이 티켓이 보이는 것은 개발 서버가 뜨고 앱이 /api/ 를 중계한다는 사실뿐이고, 운영자가 쓰는
// 화면은 뒤 티켓이 더한다.

import { render, screen } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, test } from "vitest";
import RootLayout, { metadata } from "./layout.tsx";
import Page from "./page.tsx";

describe("빈 첫 화면", () => {
  test("관리자 페이지라는 제목과 아직 비어 있다는 안내를 보인다", () => {
    render(<Page />);

    expect(screen.getByRole("heading", { level: 1, name: "관리자 페이지" })).toBeDefined();
    expect(screen.getByText("이 화면은 아직 비어 있습니다.")).toBeDefined();
  });

  test("문서의 제목과 언어는 한국어 관리자 페이지다", () => {
    expect(metadata.title).toBe("관리자 페이지");
    const html = renderToStaticMarkup(<RootLayout>본문</RootLayout>);

    expect(html).toContain('<html lang="ko">');
    expect(html).toContain("본문");
  });
});
