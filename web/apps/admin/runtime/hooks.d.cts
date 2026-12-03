// hooks.cjs 의 타입. 시험(hooks.test.ts)이 가져다 쓴다.

export function stripQuery(text: string): string;

export function liftRequestTimeout(target: {
  createServer: (...args: never[]) => { requestTimeout: number };
}): void;

export function stripQueryFromProxyFailures(target: { error: (...args: never[]) => void }): void;
