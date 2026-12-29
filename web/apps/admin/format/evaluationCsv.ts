// 평가 세트를 CSV 로 올리고 내려받는 화면이 짓는 글(eval-screen 명세 "CSV", "화면"의 "평가 세트", 티켓 08). 틀린 곳의
// 까닭마다의 문장, 올린 뒤의 확인 필요 문장, 상한을 넘긴 문장, "CSV 양식 내려받기"의 파일이다. 양식의 줄은
// `evaluationCsvTemplate.json` 에 두고, 그 파일을 서버의 CSV 규칙으로 읽어 틀린 줄이 없는지는
// `tests/domain/test_evaluation_csv.py` 가 본다.

import type { components } from "@rag-engine/api-client";
import type { CsvLine, NeedsCheck } from "../api/evaluations";
import template from "./evaluationCsvTemplate.json";
import { withTopicParticle } from "./korean";
import { count } from "./time";

type CsvColumn = components["schemas"]["CsvColumn"];
type CsvReason = components["schemas"]["CsvReason"];
type EvidenceProblem = components["schemas"]["EvidenceProblem"];

/** 서버가 받는 CSV 의 크기 상한(`domain/evaluation_csv.py` 의 `CSV_MAX_BYTES`). */
export const CSV_MAX_BYTES = 10 * 1024 * 1024;
/** 틀린 곳의 목록이 싣는 상한. 서버가 처음 100곳까지만 낸다. */
const ERROR_LIMIT = 100;

/** "칸" 열에 적는 이름이 없는 틀린 곳(줄 전체, 머리 줄의 모르는 이름). */
export const WHOLE_LINE = "줄 전체";

/** 올리는 창이 칸의 뜻을 보이는 표(그려 둔 보드 set-csv). */
export const COLUMN_GUIDE: ReadonlyArray<{
  readonly name: CsvColumn;
  readonly meaning: string;
  readonly required: boolean;
}> = [
  { name: "query", meaning: "질의의 글", required: true },
  {
    name: "group",
    meaning: "같은 값을 적은 줄을 질의 한 건으로 묶음. 비우면 줄마다 한 건",
    required: false,
  },
  { name: "style", meaning: "문장형 또는 키워드형. 비우면 서버가 추정", required: false },
  { name: "tags", meaning: "꼬리표. 한 칸에 쉼표로 나눠 여럿", required: false },
  { name: "source", meaning: "기대 근거 문서의 원천 이름", required: true },
  { name: "key", meaning: "기대 근거 문서의 키", required: true },
  { name: "passage", meaning: "문서에 있는 글귀", required: false },
  { name: "page", meaning: "쪽 번호. 글귀와 쪽을 모두 비우면 문서만", required: false },
];

/** 틀린 곳 하나를 말하는 글. 파일에 적힌 값(`value`)이 있으면 화면이 그 값을 고정폭 글자로 먼저 보인다. */
export interface CsvLineText {
  readonly value: string | null;
  /** 값 뒤에 잇는 글. 값이 있으면 조사부터 시작한다. */
  readonly text: string;
}

/** 서버가 화면보다 먼저 새 까닭을 낼 수 있어 `reason` 은 글자다. */
type Line = Omit<CsvLine, "reason"> & { readonly reason: string };

/** 값 뒤에 붙는 문장. 조사는 값의 받침에 맞춘다. */
function about(value: string | null, rest: string): CsvLineText {
  const shown = value ?? "이 값";
  return { value, text: `${withTopicParticle(shown).slice(shown.length)} ${rest}` };
}

function plain(text: string): CsvLineText {
  return { value: null, text };
}

function requiredText(column: CsvColumn | null): string {
  switch (column) {
    case "source":
      return "비어 있습니다. 원천 이름을 적으세요.";
    case "key":
      return "비어 있습니다. 문서 키를 적으세요.";
    case "query":
      return "비어 있습니다. 질의를 적으세요.";
    default:
      return "비어 있습니다. 값을 적으세요.";
  }
}

function tooLongText(column: CsvColumn | null): string {
  switch (column) {
    case "query":
      return "1,000자를 넘습니다. 질의를 줄여 적으세요.";
    case "passage":
      return "2,000자를 넘습니다. 글귀를 줄여 적으세요.";
    case "tags":
      return "50자를 넘는 꼬리표가 있습니다. 줄여 적으세요.";
    default:
      return "너무 깁니다. 줄여 적으세요.";
  }
}

const SENTENCES: Readonly<Record<CsvReason, (line: Line) => CsvLineText>> = {
  column_missing: () => plain("머리 줄에 이 칸 이름이 없습니다. 머리 줄에 적으세요."),
  column_unknown: (line) =>
    line.value === ""
      ? plain("머리 줄에 이름이 빈 칸이 있습니다. 이름을 적거나 그 칸을 지우세요.")
      : about(line.value, "모르는 칸 이름입니다. 이름을 고치거나 그 칸을 지우세요."),
  column_duplicated: () => plain("머리 줄에 같은 칸 이름이 두 번 있습니다. 하나만 남기세요."),
  unreadable_line: () => plain("이 줄부터 읽지 못했습니다. 따옴표가 바르게 닫혔는지 확인하세요."),
  cell_count_mismatch: (line) =>
    plain(
      `칸이 ${String(line.cells)}개입니다. ${String(COLUMN_GUIDE.length)}개여야 합니다. 글귀에 쉼표가 있으면 따옴표로 감싸세요.`,
    ),
  required: (line) => plain(requiredText(line.column)),
  too_long: (line) => plain(tooLongText(line.column)),
  invalid_character: () => plain("저장할 수 없는 글자가 들었습니다. 지우고 다시 적으세요."),
  too_many_tags: () => plain("꼬리표는 20개까지입니다."),
  style_unknown: (line) =>
    about(line.value, "쓸 수 없습니다. 문장형이나 키워드형을 적거나 비우세요."),
  page_not_a_number: (line) => about(line.value, "숫자가 아닙니다."),
  page_out_of_range: (line) =>
    about(line.value, "쪽 번호로 쓸 수 없습니다. 1 이상의 숫자를 적으세요."),
  passage_and_page: () => plain("글귀와 쪽을 함께 적었습니다. 하나만 적으세요."),
  group_mismatch: () => plain("같은 묶음의 첫 줄과 다릅니다. 첫 줄과 같게 적거나 비우세요."),
  too_many_evidence: () => plain("질의 하나의 기대 근거는 20개까지입니다."),
};

function isReason(reason: string): reason is CsvReason {
  return Object.hasOwn(SENTENCES, reason);
}

/** 틀린 곳의 "까닭" 칸. */
export function csvLineText(line: Line): CsvLineText {
  return isReason(line.reason)
    ? SENTENCES[line.reason](line)
    : plain(`이 줄을 읽지 못했습니다(까닭: ${line.reason}).`);
}

/** 틀린 곳이 화면에 다 보이지 않을 때의 글. 다 보이면 null 이다. */
export function hiddenErrorsNote(errorCount: number): string | null {
  return errorCount > ERROR_LIMIT
    ? `틀린 곳이 ${count(errorCount)}곳입니다. 처음 ${count(ERROR_LIMIT)}곳만 보입니다.`
    : null;
}

const IMPORTED_REASON: Readonly<Record<EvidenceProblem, (knowledgeBase: string) => string>> = {
  document_not_found: () => "문서를 찾지 못함",
  document_deleted: () => "문서가 삭제됨",
  passage_not_in_document: () => "글귀가 문서에 없음",
  page_not_in_document: () => "쪽이 문서에 없음",
  document_not_in_knowledge_base: (knowledgeBase) => `${knowledgeBase}에 없는 문서`,
};

/** "올렸습니다" 창의 확인 필요 줄. 올린 질의만 센다. 까닭이 여럿이면 까닭마다의 수를 적는다. */
export function importedNeedsCheckText(needsCheck: NeedsCheck): string {
  const knowledgeBase = needsCheck.knowledge_base?.name ?? "지식베이스";
  const total = `${count(needsCheck.query_count)}건`;
  const reasons = needsCheck.problems.map((line) => ({
    text: IMPORTED_REASON[line.problem](knowledgeBase),
    count: `${count(line.query_count)}건`,
  }));
  if (reasons.length === 0) {
    return total;
  }
  const only = reasons.length === 1 ? reasons[0] : undefined;
  return only === undefined
    ? [total, ...reasons.map((line) => `${line.text} ${line.count}`)].join(", ")
    : `${total}, ${only.text}`;
}

/** 확인할 것이 있을 때 "올렸습니다" 창이 덧붙이는 말. 없으면 null 이다. */
export function needsCheckNote(needsCheck: NeedsCheck): string | null {
  if (needsCheck.query_count === 0) {
    return null;
  }
  const onlyMissing = needsCheck.problems.every((line) => line.problem === "document_not_found");
  return onlyMissing
    ? "문서를 찾지 못한 질의도 저장했습니다. 그 문서가 들어오고 적은 글귀나 쪽이 문서에 있으면 표시가 사라집니다."
    : "확인이 필요한 질의도 저장했습니다. 기대 근거를 수정하거나 문서가 맞춰지면 표시가 사라집니다.";
}

/** 상한을 넘긴 CSV 의 문장(명세 "화면"의 "평가 세트"). `total` 은 제목, `limit` 은 본문이다. */
export function tooManyQueriesText(
  maxQueries: number,
  excess: number,
): { readonly total: string; readonly limit: string } {
  return {
    total: `올리면 질의가 ${count(maxQueries + excess)}건이 됩니다`,
    limit: `평가 세트 하나에 ${count(maxQueries)}건까지 넣을 수 있습니다.`,
  };
}

/** "CSV로 내려받기"가 받는 파일의 이름. */
export function exportFileName(setName: string): string {
  return `${setName}.csv`;
}

/** "CSV 양식 내려받기"의 파일. 서버가 내려받기로 내는 것과 같이 BOM 이 붙은 UTF-8 이고 줄 끝은 CRLF 다. */
export const TEMPLATE_CSV = `${String.fromCodePoint(0xfeff)}${template.lines.map((line) => `${line}\r\n`).join("")}`;
export const TEMPLATE_FILE_NAME = "평가 세트 양식.csv";

/** 양식을 담은 주소. 화면이 파일을 만들고 서버의 경로를 부르지 않는다. */
export function templateHref(): string {
  return `data:text/csv;charset=utf-8,${encodeURIComponent(TEMPLATE_CSV)}`;
}
