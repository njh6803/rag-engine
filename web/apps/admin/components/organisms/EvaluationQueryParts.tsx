// 질의 하나의 화면(eval-screen 티켓 15)의 전체 화면과 "목록 옆" 판이 함께 쓰는 조각이다. 조각의 문서 이름은 그 문서가 지금
// 있을 때만 링크이고, 글은 평가할 때 저장한 것을 그대로 보인다. 문서가 완전히 지워져 글이 비었으면 그렇게 적는다.

import { Button } from "@rag-engine/ui";
import Link from "next/link";
import { TargetIcon } from "../atoms/TargetIcon";
import type { RunHit, RunQuery } from "../../api/evaluations/runs";
import { KIND_LABEL, problemSentence } from "../../format/evaluations";
import { isEvidenceHit } from "../../format/evaluationQueryResult";
import type { QueryView } from "../../hooks/useQueryView";
import { linkButtonClass } from "../molecules/LinkButton";
import { SegmentedButtons } from "../molecules/SegmentedButtons";

export const GONE_TEXT = "문서가 완전히 삭제되어 조각의 글이 없습니다";
export const NO_MATCHING_TEXT = "맞는 조각이 색인에 없습니다.";

const LINK = "text-accent wrap-anywhere hover:text-text";

/** 조각의 문서 이름. */
export function DocumentName({
  hit,
}: {
  readonly hit: Pick<RunHit, "document_id" | "document_name">;
}) {
  return hit.document_id === null ? (
    <span className="wrap-anywhere">{hit.document_name}</span>
  ) : (
    <Link href={`/documents/${hit.document_id}`} className={LINK}>
      {hit.document_name}
    </Link>
  );
}

/** 절 경로. 없거나 비웠으면 아무것도 그리지 않는다. */
export function SectionPath({ hit }: { readonly hit: Pick<RunHit, "section"> }) {
  return hit.section === null || hit.section.length === 0 ? null : (
    <span className="text-small text-text-muted wrap-anywhere">{hit.section.join(" > ")}</span>
  );
}

/** 기대 근거에 닿은 조각의 표지. */
export function EvidenceBadge({ hit }: { readonly hit: RunHit }) {
  return isEvidenceHit(hit) ? (
    <span className="inline-flex h-badge items-center gap-1 self-start whitespace-nowrap rounded-s border border-accent px-2 text-badge text-accent">
      <TargetIcon />
      기대 근거
    </span>
  ) : null;
}

/** 조각의 그때 글. */
export function HitText({
  hit,
  small = false,
}: {
  readonly hit: Pick<RunHit, "text">;
  readonly small?: boolean;
}) {
  const size = small ? "text-small" : "text-body";
  return hit.text === null ? (
    <p className={`m-0 ${size} text-text-muted`}>{GONE_TEXT}</p>
  ) : (
    <p className={`m-0 whitespace-pre-wrap ${size} wrap-anywhere`}>{hit.text}</p>
  );
}

/**
 * 기대 근거 아래에 적는 것. `both` 는 방식과 글귀나 쪽, `value` 는 글귀나 쪽(방식은 둘레의 머리글이 적는다), `kind` 는 방식만이다.
 * 문서만 방식은 적을 값이 없어 언제나 그 이름이다.
 */
export type EvidenceShape = "both" | "value" | "kind";

/** 기대 근거의 줄. 후보의 지금 기대 근거에는 평가할 수 없게 한 까닭(`problem`)이 없다. */
type EvidenceLine = Omit<RunQuery["evidence"][number], "problem"> &
  Partial<Pick<RunQuery["evidence"][number], "problem">>;

function evidenceDetail(line: EvidenceLine, shape: EvidenceShape): string {
  const value =
    line.passage !== null ? line.passage : line.page !== null ? `${String(line.page)}쪽` : null;
  if (value === null || shape === "kind") {
    return KIND_LABEL[line.kind];
  }
  if (shape === "value") {
    return value;
  }
  return line.passage !== null
    ? `${KIND_LABEL[line.kind]}: ${value}`
    : `${KIND_LABEL[line.kind]}, ${value}`;
}

/** 시작할 때 뜬 기대 근거. */
export function ExpectedEvidence({
  query,
  knowledgeBase,
  shape = "both",
}: {
  readonly query: { readonly evidence: readonly EvidenceLine[] };
  readonly knowledgeBase: string | null;
  readonly shape?: EvidenceShape;
}) {
  return (
    <ul className="m-0 flex list-none flex-col gap-2 p-0">
      {query.evidence.map((line, index) => (
        <li key={`${line.source}/${line.key}/${String(index)}`} className="flex min-w-0 flex-col">
          <span className="wrap-anywhere">
            <span className="font-mono text-mono">{line.source}</span>
            {", 키 "}
            {line.document_id === null ? (
              <span className="font-mono text-mono">{line.key}</span>
            ) : (
              <Link
                href={`/documents/${line.document_id}`}
                className={`font-mono text-mono ${LINK}`}
              >
                {line.key}
              </Link>
            )}
          </span>
          <span className="text-small text-text-muted wrap-anywhere">
            {evidenceDetail(line, shape)}
          </span>
          {line.problem === undefined || line.problem === null ? null : (
            <span className="text-small text-danger">
              {problemSentence(line.problem, knowledgeBase)}
            </span>
          )}
        </li>
      ))}
    </ul>
  );
}

export const LIST_LABEL: Record<QueryNav["tab"], string> = {
  miss: "놓친 질의",
  all: "모든 질의",
};

/** 질의 하나의 화면이 옮겨 다니는 목록. 아직 읽지 못했으면 자리와 수가 null 이다. */
export interface QueryNav {
  /** 어느 목록인지. */
  readonly tab: "miss" | "all";
  readonly listHref: string;
  /** 0부터 세는 지금 질의의 자리. 목록에 없으면 null 이다. */
  readonly position: number | null;
  readonly total: number | null;
  readonly prevHref: string | null;
  readonly nextHref: string | null;
}

// 옮겨 간 화면의 첫 그림에서 주소의 탭과 거르기를 읽게 전체를 새로 불러온다(`Link` 를 쓰지 않는 까닭은
// `.scratch/eval-screen/probes/link-address/`).
function Step({ href, label }: { readonly href: string | null; readonly label: string }) {
  return href === null ? (
    <Button variant="secondary" disabled>
      {label}
    </Button>
  ) : (
    <a href={href} className={linkButtonClass("secondary")}>
      {label}
    </a>
  );
}

export function QuerySteps({ nav }: { readonly nav: QueryNav }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Step href={nav.prevHref} label="앞 질의" />
      <Step href={nav.nextHref} label="다음 질의" />
    </div>
  );
}

const VIEW_LABEL: Record<QueryView, string> = {
  stage: "단계별",
  piece: "조각별",
  side: "목록 옆",
};

/** "보기" 단추. 좁은 화면에는 "목록 옆"이 없다. */
export function ViewButtons({
  view,
  wide,
  onView,
}: {
  readonly view: QueryView;
  readonly wide: boolean;
  readonly onView: (view: QueryView) => void;
}) {
  const views: readonly QueryView[] = wide ? ["stage", "piece", "side"] : ["stage", "piece"];
  return (
    <div className="flex items-center gap-2">
      <span className="text-small text-text-muted" aria-hidden="true">
        보기
      </span>
      <SegmentedButtons
        label="보기"
        value={view}
        options={views.map((value) => ({ value, label: VIEW_LABEL[value] }))}
        onChange={onView}
      />
    </div>
  );
}
