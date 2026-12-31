// 짝(평가 세트와 지식베이스) 화면이 짓는 글과 주소(eval-screen 명세 "화면", 그려 둔 보드 pair, pair-nobase, 티켓 16). 서버의
// 값을 글로 바꾸기만 하고 요청하지 않는다.

import type { RunRow } from "../api/evaluations/runs";
import { withCompanionParticle, withSubjectParticle } from "./korean";
import { count, monthDayTime } from "./time";

export function pairHref(setId: string, knowledgeBaseId: string): string {
  return `/evaluations/pairs/${setId}/${knowledgeBaseId}`;
}

/** 두 실행을 견주는 화면의 주소. `left` 와 `right` 는 실행의 UUID 다. */
export function compareHref(leftId: string, rightId: string): string {
  const params = new URLSearchParams({ left: leftId, right: rightId });
  return `/evaluations/compare?${params.toString()}`;
}

/** 실행을 가리키는 때. 작업자가 돌기 시작한 때이고, 돌지 않았으면 요청한 때다. */
export function runTime({
  started_at: started,
  requested_at: requested,
}: {
  readonly started_at: string | null;
  readonly requested_at: string;
}): string {
  return started ?? requested;
}

/** 머리 아래의 문장. 기준 실행이 있으면 언제 것인지 덧붙인다. */
export function pairSentence(
  queryCount: number,
  knowledgeBase: string,
  baselineAt: string | null,
): string {
  const found = `질의 ${count(queryCount)}건을 ${knowledgeBase} 지식베이스에서 찾습니다.`;
  return baselineAt === null ? found : `${found} 기준 실행은 ${monthDayTime(baselineAt)}입니다.`;
}

/** 보관 날수의 문장. 켜진 일정이 있으면 일정의 표시에 쓰는 실행도 남는다(명세 "결과와 보관"). */
export function retentionSentence(
  days: number,
  schedule: { readonly enabled: boolean } | null,
): string {
  const signs = schedule?.enabled === true ? ", 일정의 표시에 쓰는 실행" : "";
  return `끝난 지 ${count(days)}일이 지난 평가 실행은 삭제합니다. 기준 실행과, 끝까지 돈 가장 최근 실행${signs}은 남깁니다.`;
}

/** 실행들의 이름. 둘은 "와"로, 셋부터는 앞을 쉼표로 잇는다. */
function joined(names: readonly string[]): string {
  const last = names.at(-1) ?? "";
  const before = names.slice(0, -1);
  if (before.length === 0) {
    return last;
  }
  const tail = before.at(-1) ?? "";
  return [...before.slice(0, -1), `${withCompanionParticle(tail)} ${last}`].join(", ");
}

/**
 * 오르내림을 몇 건으로 견줬는지의 문장. 견준 수가 같은 실행끼리 묶고, 앞의 실행부터 적는다. 견줄 것이 없으면 null 이다. 같은
 * 날에 시작한 실행이 둘 이상이면 날짜에 때를 붙여 가른다.
 */
export function comparedCountSentence(rows: readonly RunRow[]): string | null {
  const compared = rows
    .filter((run) => (run.baseline_comparison?.common_query_count ?? 0) > 0)
    .toSorted((a, b) => runTime(a).localeCompare(runTime(b)));
  if (compared.length === 0) {
    return null;
  }
  const counts = new Map<number, string[]>();
  const days = compared.map((run) => monthDayTime(runTime(run)).slice(0, 5));
  const distinct = new Set(days).size === days.length;
  for (const [index, run] of compared.entries()) {
    const common = run.baseline_comparison?.common_query_count ?? 0;
    const name = distinct ? (days[index] ?? "") : monthDayTime(runTime(run));
    counts.set(common, [...(counts.get(common) ?? []), name]);
  }
  const lead = "오르내림은 기준 실행과 함께 든 질의만으로 계산합니다.";
  if (counts.size === 1) {
    const [only] = counts.keys();
    return `${lead} 견준 질의는 모두 ${count(only ?? 0)}건입니다.`;
  }
  const parts = [...counts].map(
    ([common, names]) => `${withSubjectParticle(joined(names))} ${count(common)}건`,
  );
  return `${lead} 견준 질의는 ${parts.join("이고, ")}입니다.`;
}
