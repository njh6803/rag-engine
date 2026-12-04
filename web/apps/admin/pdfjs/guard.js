// pdf.js 뷰어의 가드(admin 18). `web/tools/fetch-pdfjs.ts` 가 뷰어 페이지(`viewer.html`)에 이 스크립트를 뷰어 스크립트보다 먼저
// 싣는다. 뷰어가 읽기 전에 두 가지를 정한다. 일반 스크립트(모듈이 아님)라 문서를 읽는 중에 바로 돌고, 모듈인 뷰어는 그 뒤에 돈다.
//
// 1. 뷰어가 여는 파일은 문서 원본 경로 하나뿐이다. `file=` 가 하나가 아니거나(키의 대소문자는 가리지 않고 센다. pdf.js 가
//    그렇게 읽는다) `/api/v1/admin/documents/<식별자>/original` 이 아니면 뷰어를 열지 않는다. pdf.js 자신은 다른 출처의 주소만 막고(`validateFileURL`) 같은 출처의 다른 경로는 연다.
// 2. PDF 안의 스크립트를 돌리지 않는다. 뷰어의 환경 설정 `enableScripting` 을 끈다(pdf.js 의 설정은 이 출처의 `localStorage` 에
//    `pdfjs.preferences` 로 있다). 설정의 다른 칸은 그대로 둔다.
//
// 이 가드는 막는 장치의 한 겹이다. 다른 겹은 뷰어 파일을 내는 응답의 `Content-Security-Policy`(`next.config.ts`)이고, 둘은 서로 기대지
// 않는다.
(function guard() {
  "use strict";

  var ORIGINAL_PATH =
    /^\/api\/v1\/admin\/documents\/[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}\/original$/;
  var PREFERENCES = "pdfjs.preferences";

  function refuse() {
    window.stop();
    document.documentElement.replaceChildren();
    throw new Error("pdf.js 뷰어는 문서의 원본 경로만 연다");
  }

  // pdf.js 는 질의의 키를 소문자로 접고 같은 키가 겹치면 마지막 값을 쓴다(`parseQueryString`). 가드도 키를 접어 세어야
  // `?file=<원본 경로>&FILE=<다른 경로>` 가 가드를 지나 pdf.js 에서 다른 경로를 열지 못한다.
  var files = [];
  new URLSearchParams(location.search).forEach(function (value, key) {
    if (key.toLowerCase() === "file") {
      files.push(value);
    }
  });
  if (files.length !== 1 || !ORIGINAL_PATH.test(files[0])) {
    refuse();
  }

  var preferences = {};
  try {
    var saved = localStorage.getItem(PREFERENCES);
    var parsed = saved === null ? {} : JSON.parse(saved);
    if (typeof parsed === "object" && parsed !== null && !Array.isArray(parsed)) {
      preferences = parsed;
    }
  } catch (error) {
    preferences = {};
  }
  preferences.enableScripting = false;
  try {
    localStorage.setItem(PREFERENCES, JSON.stringify(preferences));
  } catch (error) {
    // 저장할 수 없으면 뷰어가 이 설정을 읽지도 못한다. 이때는 PDF 안의 스크립트를 돌릴 수 없도록 뷰어를 열지 않는다.
    refuse();
  }
})();
