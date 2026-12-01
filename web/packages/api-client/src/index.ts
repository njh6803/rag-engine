// 생성 API 코드 패키지의 입구(ADR 0026). 화면 코드가 파이썬 서버의 경로와 칸의 타입을 가져가고, 서버를 부르는
// 클라이언트를 만드는 자리다. 타입은 저장소 뿌리의 `openapi.json` 에서 만든다(`pnpm -C web run generate:api-client`).

export type { components, operations, paths } from "./generated/openapi";
export { createAdminClient, type AdminClient, type AdminMiddleware } from "./clients";
