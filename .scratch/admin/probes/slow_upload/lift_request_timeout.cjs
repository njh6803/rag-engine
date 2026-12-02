// `next start` 가 띄우는 Node http 서버의 요청 한도(`requestTimeout`, 기본 300초)를 푸는 미리 불러오는 글(admin 15의
// 프로브 `relay.mjs` 의 P300 회차가 쓴다). `node --require <이 파일> next start` 나 `NODE_OPTIONS=--require=<이 파일>` 로
// Next 보다 먼저 불러, Next 가 `http.createServer` 로 서버를 만들 때 그 서버의 `requestTimeout` 을 0(한도 없음)으로 둔다.
// Next 16.3.6 의 `start-server.js` 는 서버에 `keepAliveTimeout` 만 정하므로 이 값을 건드리는 길이 없다.
//
// 이 파일은 프로브용이다. 관리자 페이지 이미지가 같은 일을 어떻게 할지는 단독 compose의 관리 포트를 짓는 티켓(admin 22)이 정한다.
const http = require("node:http");

const createServer = http.createServer;
http.createServer = function patchedCreateServer(...args) {
  const server = createServer.apply(this, args);
  server.requestTimeout = 0;
  return server;
};
