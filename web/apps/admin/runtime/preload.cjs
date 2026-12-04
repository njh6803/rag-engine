// 관리자 페이지 이미지가 Next 보다 먼저 불러오는 글(admin 22). 이미지는 `NODE_OPTIONS=--require=<이 파일>`로 건다.
// 하는 일과 까닭은 hooks.cjs 의 머리 설명이다. 요청 한도를 푸는 일과 중계 실패 로그의 질의 문자열을 지우는 일이다.
// `next start` 도, 이미지의 건강 확인이 띄우는 `node -e` 도 이 글을 불러오지만 둘 다 해가 없다.

"use strict";

const http = require("node:http");
const { liftRequestTimeout, stripQueryFromProxyFailures } = require("./hooks.cjs");

liftRequestTimeout(http);
stripQueryFromProxyFailures(console);
