// 생성 API 코드 패키지의 입구(ADR 0026). 화면 코드가 파이썬 서버의 경로와 칸의 타입을 가져가는 자리다.
// 타입은 저장소 뿌리의 `openapi.json` 에서 만든다(`pnpm -C web run generate:api-client`).
// 요청을 보내는 클라이언트는 화면이 서버를 처음 부르는 티켓이 이 패키지에 더한다.

export type { components, operations, paths } from "./generated/openapi";
