// 앱의 경로 파일(`app/`)이 화면을 이어 주는지 본다. `/` 는 대시보드, `/login` 은 로그인 화면이다. 화면 안의 동작은
// `components/pages/` 의 시험이 본다. 여기서는 경로 파일이 올바른 화면을 그리고, 문서의 언어와 제목이 한국어 관리자 페이지인지만 본다.

import { screen, within } from "@testing-library/react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, test } from "vitest";
import { renderPage } from "../testing/render";
import { serveDashboard } from "../testing/dashboardServer";
import { signedIn, signedOut } from "../testing/session";
import { serveSources } from "../testing/sourceServer";
import { aSource } from "../testing/sources";
import { network, api } from "../testing/network";
import { http, HttpResponse } from "msw";
import RootLayout, { metadata } from "./layout.tsx";
import LoginRoute, { metadata as loginMetadata } from "./login/page.tsx";
import Page from "./page.tsx";
import SourceRoute from "./sources/[name]/page.tsx";
import SourcesRoute, { metadata as sourcesMetadata } from "./sources/page.tsx";

describe("경로", () => {
  test("/ 는 로그인한 운영자에게 대시보드를 보인다", async () => {
    signedIn();
    serveDashboard();

    renderPage(<Page />);

    expect(await screen.findByRole("heading", { level: 1, name: "대시보드" })).toBeDefined();
    expect(await screen.findByRole("region", { name: "숫자" })).toBeDefined();
  });

  test("/sources 는 원천 목록을 보이고 탐색의 원천 항목이 현재 쪽이다", async () => {
    signedIn();
    serveSources({ sources: [aSource()] });

    renderPage(<SourcesRoute />);

    expect(await screen.findByRole("heading", { level: 1, name: "원천" })).toBeDefined();
    const nav = screen.getByRole("navigation", { name: "관리자 페이지" });
    expect(within(nav).getByRole("link", { name: "원천" }).getAttribute("aria-current")).toBe(
      "page",
    );
    expect(sourcesMetadata.title).toBe("원천");
  });

  test("/sources/<이름> 은 그 원천의 화면을 보인다", async () => {
    signedIn();
    serveSources({ source: [aSource()], records: [[]] });

    renderPage(await SourceRoute({ params: Promise.resolve({ name: "nas-manuals" }) }));

    expect(await screen.findByRole("heading", { level: 1, name: "nas-manuals" })).toBeDefined();
  });

  test("/login 은 로그인 화면을 보인다", async () => {
    history.replaceState(null, "", "/login");
    signedOut();
    network.use(
      http.get(api("/auth/setup"), () => HttpResponse.json({ needs_first_account: false })),
    );

    renderPage(<LoginRoute />);

    expect(await screen.findByRole("heading", { level: 1, name: "로그인" })).toBeDefined();
    expect(loginMetadata.title).toBe("로그인");
  });
});

describe("문서", () => {
  test("문서의 제목과 언어는 한국어 관리자 페이지다", () => {
    expect(metadata.title).toBe("관리자 페이지");
    const html = renderToStaticMarkup(<RootLayout>본문</RootLayout>);

    expect(html).toContain('<html lang="ko">');
    expect(html).toContain("본문");
  });
});
