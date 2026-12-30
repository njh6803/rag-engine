// 시험과 견본이 쓰는 UUID 견본. 그룹과 지식베이스는 이름이 아니라 UUID 로 가리키므로(group-kb 02), 이름이 같으면 UUID 도 같고
// 이름이 다르면 UUID 도 다르게 이름에서 정한다. 같은 이름을 서버 응답과 요청에 쓰면 화면이 고른 UUID 를 시험이 이름으로 되짚을 수
// 있다. 견본(Storybook)은 브라우저에서 도므로 이 파일은 `node:` 를 가져오지 않는다.

const UUID_SHAPE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** 이름에서 정한 16진수 열두 자리. 글자마다 위치를 섞어 더해, 이름이 다르면 거의 늘 다른 값이 된다. */
function twelveHex(seed: string): string {
  let state = 0x1f3d5b79;
  for (const [position, char] of Array.from(seed).entries()) {
    state = (Math.imul(state ^ (char.codePointAt(0) ?? 0), 0x01000193) + position) >>> 0;
  }
  const high = state.toString(16).padStart(8, "0");
  const low = ((Math.imul(state, 0x9e3779b1) >>> 0) & 0xffff).toString(16).padStart(4, "0");
  return `${high}${low}`;
}

/** 이름에서 정한 UUID. 지식베이스는 `0190f2c1-0000-7000-8000-` 뒤에 열두 자리가 붙는다. */
export function aKnowledgeBaseId(name: string): string {
  return `0190f2c1-0000-7000-8000-${twelveHex(`kb:${name}`)}`;
}

/** 이름에서 정한 UUID. 그룹은 `0190f2c1-0000-7000-8001-` 뒤에 열두 자리가 붙는다. */
export function aGroupId(name: string): string {
  return `0190f2c1-0000-7000-8001-${twelveHex(`group:${name}`)}`;
}

/** 이름에서 정한 UUID. 평가 세트와 그 안의 질의, 기대 근거의 문서에 쓴다(`kind` 로 가른다). */
export function anEvaluationId(
  kind: "set" | "query" | "document" | "run" | "index",
  name: string,
): string {
  const block = { set: "8002", query: "8003", document: "8004", run: "8005", index: "8006" }[kind];
  return `0190f2c1-0000-7000-${block}-${twelveHex(`${kind}:${name}`)}`;
}

/** 값이 UUID 모양인지 본다. 화면이 서버에 보낸 값이 이름이 아니라 UUID 인지 시험이 확인할 때 쓴다. */
export function isUuid(value: string): boolean {
  return UUID_SHAPE.test(value);
}
