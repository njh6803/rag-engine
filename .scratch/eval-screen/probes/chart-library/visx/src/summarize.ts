// 서버에서 그린 마크업에서 무엇이 나왔는지를 센다. 판정은 사람이 읽기 쉬운 한 줄(verdict)로도 낸다.
const TAGS = ["svg", "path", "line", "circle", "text", "canvas", "div", "title", "desc"] as const;

function countTag(markup: string, tag: string): number {
  return [...markup.matchAll(new RegExp(`<${tag}[\\s>/]`, "g"))].length;
}

function distinct(markup: string, pattern: RegExp): string[] {
  return [...new Set([...markup.matchAll(pattern)].map((match) => match[1] ?? match[0]))].sort();
}

export function summarize(markup: string) {
  const tags = Object.fromEntries(TAGS.map((tag) => [tag, countTag(markup, tag)]));
  const pathData = [...markup.matchAll(/<path[^>]*\sd="([^"]*)"/g)].map((match) => match[1] ?? "");
  const classNames = new Set<string>();
  for (const match of markup.matchAll(/class="([^"]*)"/g)) {
    for (const name of (match[1] ?? "").split(/\s+/)) {
      if (name !== "") {
        classNames.add(name);
      }
    }
  }
  const svgCount = tags["svg"] ?? 0;
  const canvasCount = tags["canvas"] ?? 0;
  // 선 그래프의 선은 점이 여럿인 path 다. 명령 글자(M, L, C)가 넷 이상인 path 를 선으로 센다.
  const linePaths = pathData.filter((data) => (data.match(/[MLC]/g) ?? []).length >= 4);
  let verdict: string;
  if (markup === "") {
    verdict = "아무것도 나오지 않았다";
  } else if (svgCount > 0 && linePaths.length >= 2) {
    verdict = `선이 든 SVG 다(점이 여럿인 path ${String(linePaths.length)}개)`;
  } else if (svgCount > 0) {
    verdict = "SVG 는 나왔지만 선(점이 여럿인 path)이 둘이 안 된다";
  } else if (canvasCount > 0) {
    verdict = "빈 canvas 요소만 나왔다(그림은 브라우저에서 그린다)";
  } else {
    verdict = "SVG 도 canvas 도 없는 빈 상자다";
  }
  return {
    verdict,
    length: markup.length,
    tags,
    linePathCount: linePaths.length,
    pathDataHeads: pathData.map((data) => data.slice(0, 60)),
    classNames: [...classNames].sort(),
    cssVariables: distinct(markup, /var\(--[a-z0-9-]+\)/g),
    inlineStyleCount: [...markup.matchAll(/\sstyle="/g)].length,
    roles: distinct(markup, /\srole="([^"]*)"/g),
    ariaAttributes: distinct(markup, /\s(aria-[a-z]+)=/g),
    tabindexCount: [...markup.matchAll(/\stabindex="/gi)].length,
    head: markup.slice(0, 400),
  };
}
