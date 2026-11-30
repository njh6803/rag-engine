// admin_port_relay 프로브의 Next 설정. 브라우저가 부르는 /api/ 요청을 검색 서버 자리로 넘긴다(접두사를 떼지 않는다).
// 상류의 주소는 빌드할 때 굳는다. compress 를 끈 것은 agent-os 의 관리 화면과 같다(넘기는 응답을 다시 압축하지 않는다).
//
// RAG_PROBE_BODY_LIMIT 는 "한도 올림" 후보다. 값이 있으면 넘기는 요청 본문의 한도(Next 16.3.6 의 기본은 10485760 바이트)를
// 그 값으로 올린다. 이 설정은 서버가 뜰 때 읽으므로 같은 이미지를 환경 변수만 달리해 두 컨테이너로 띄운다.

const upstream = process.env.RAG_PROBE_UPSTREAM ?? "http://server:8000";
const bodyLimit = process.env.RAG_PROBE_BODY_LIMIT;

/** @type {import("next").NextConfig} */
const config = {
  compress: false,
  poweredByHeader: false,
  ...(bodyLimit ? { experimental: { proxyClientMaxBodySize: bodyLimit } } : {}),
  rewrites() {
    return Promise.resolve([{ source: "/api/:path*", destination: `${upstream}/api/:path*` }]);
  },
};

export default config;
