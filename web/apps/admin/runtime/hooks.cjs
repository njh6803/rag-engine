// 관리자 페이지 이미지가 Next 를 띄우기 전에 프로세스에 거는 두 가지(admin 22). 거는 쪽은 preload.cjs 이고, 이 파일은
// 거는 일을 하는 함수만 둔다. 시험(hooks.test.ts)이 진짜 http 모듈과 console 을 건드리지 않고 부르려는 것이다.
//
// 1. liftRequestTimeout: Node http 서버의 요청 한도(requestTimeout)를 푼다(0 은 한도 없음). Node 24 의 기본값은 300초이고
//    `next start` 는 그 값을 바꾸지 않는다. 5MiB 올리기를 4KiB 씩 0.3초마다 보내자 309.9초에 408 로 끊겼고, 한도를 푼 서버는
//    같은 올리기를 397.6초에 끝까지 받았다(티켓 15 의 Comments P300, .scratch/admin/probes/slow_upload/run_out.txt).
//    사용자가 "관리자 페이지 이미지에서 Node 한도를 푼다"를 골랐다. 헤더를 기다리는 한도(headersTimeout)와 연결을 쥐는 한도는
//    건드리지 않는다. 느린 본문을 쥔 연결은 관리 포트 앞의 프록시가 막는다(deploy/standalone/proxy/site.conf).
// 2. stripQueryFromProxyFailures: Next 16.3.6 의 중계는 서버에 닿지 못하면 `Failed to proxy <넘기려던 주소>` 한 줄을 console.error 로
//    찍는다. 그 주소에는 질의 문자열이 그대로 들어(폴더 목록의 path, 문서 목록의 q) 서버가 멈춘 동안 그 값이 컨테이너의
//    로그에 남는다(admin 명세 "로그", 원칙 V). 그 줄의 질의 문자열을 지운 뒤 내보낸다. 이 길이 Next 가 같은 줄을 찍는
//    방식(console.error 에 글과 오류 객체를 넘긴다)에 기대므로, Next 를 올릴 때 단독 compose 시험의 로그 시험이 지킨다.

"use strict";

const PROXY_FAILURE = "Failed to proxy ";

/** 글 안의 질의 문자열(`?`부터 다음 공백 앞까지)을 지운다. */
function stripQuery(text) {
  return text.replace(/\?\S*/g, "");
}

/** `createServer` 가 만든 서버의 요청 한도를 0 으로 둔다. `target` 은 http 모듈이다. */
function liftRequestTimeout(target) {
  const original = target.createServer;
  target.createServer = function createServer(...args) {
    const server = original.apply(this, args);
    server.requestTimeout = 0;
    return server;
  };
}

/** 오류 객체를 질의 문자열 없이 한 줄 글로 줄인다. 스택은 싣지 않는다. */
function describeFailure(failure) {
  if (failure instanceof Error) {
    const code = typeof failure.code === "string" ? ` ${failure.code}` : "";
    return `${failure.name}${code}: ${stripQuery(failure.message)}`;
  }
  return typeof failure === "string" ? stripQuery(failure) : "";
}

/** `target.error`(console)가 중계 실패 줄을 받으면 질의 문자열을 지우고 내보낸다. 다른 줄은 그대로 낸다. */
function stripQueryFromProxyFailures(target) {
  const original = target.error;
  target.error = function error(...args) {
    const [first, ...rest] = args;
    if (typeof first === "string" && first.startsWith(PROXY_FAILURE)) {
      const described = rest.map(describeFailure).filter((text) => text !== "");
      return original.call(this, stripQuery(first), ...described);
    }
    return original.apply(this, args);
  };
}

module.exports = { stripQuery, liftRequestTimeout, stripQueryFromProxyFailures };
