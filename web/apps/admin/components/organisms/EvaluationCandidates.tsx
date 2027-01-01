// 결과 화면의 "빠진 정답 후보" 탭(eval-screen 명세 "화면"의 "LLM 판정과 빠진 정답 후보", 그려 둔 보드 cands). 순위가 위인 것부터
// 질의와 조각의 글을 보이고 문체와 꼬리표로 거른다. 추가하지 않은 줄에는 "기대 근거에 추가"가, 추가한 줄에는 "추가함"과 누가 언제
// 했는지가 선다. 문서가 완전히 지워져 글이 빈 조각은 추가할 수 없다. 서버 요청은 모르고 처리기로 받는다.

import { Button, Progress } from "@rag-engine/ui";
import Link from "next/link";
import { useId } from "react";
import type {
  EvaluationCandidate,
  EvaluationRun,
  RunQueryFilter,
} from "../../api/evaluations/runs";
import { CANDIDATE_PAGE_SIZE } from "../../api/evaluations/runs";
import { additionText } from "../../format/evaluationCandidates";
import { STYLE_LABEL } from "../../format/evaluations";
import { rankText, STAGE_LABEL } from "../../format/evaluationResults";
import { count } from "../../format/time";
import { MoreRows } from "../molecules/MoreRows";
import { DocumentName, HitText, SectionPath } from "./EvaluationQueryParts";
import { Filters } from "./EvaluationRunQueries";

export interface CandidateRows {
  /** 보일 후보. 아직 읽지 못했으면 null 이다. */
  readonly candidates: readonly EvaluationCandidate[] | null;
  /** 첫 읽기가 가는 중이다. */
  readonly reading: boolean;
  readonly hasMore: boolean;
  readonly loadingMore: boolean;
  /** 다음 쪽을 읽지 못한 까닭. 실패가 없으면 null 이다. */
  readonly moreFailure: unknown;
  readonly onMore: () => void;
  /** 추가하는 창을 연다. 여기서 요청을 보내지 않는다. */
  readonly onAdd: (candidate: EvaluationCandidate) => void;
}

interface EvaluationCandidatesProps extends CandidateRows {
  readonly run: EvaluationRun;
  readonly filter: RunQueryFilter;
  readonly onFilter: (filter: RunQueryFilter) => void;
}

function Added({
  candidate,
  setId,
}: {
  readonly candidate: EvaluationCandidate;
  readonly setId: string;
}) {
  if (candidate.added === null) {
    return null;
  }
  return (
    <div className="flex shrink-0 flex-col items-start gap-1 text-small wide:items-end">
      <span className="font-medium text-success">추가함</span>
      <span className="text-text-muted">{additionText(candidate.added)}</span>
      <Link href={`/evaluations/sets/${setId}`} className="text-accent hover:text-text">
        평가 세트에서 보기
      </Link>
    </div>
  );
}

function Row({
  run,
  candidate,
  onAdd,
}: {
  readonly run: EvaluationRun;
  readonly candidate: EvaluationCandidate;
  readonly onAdd: (candidate: EvaluationCandidate) => void;
}) {
  return (
    <li className="flex flex-col items-start gap-4 border-t border-border p-4 first:border-t-0 wide:flex-row">
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2">
          {/* 질의 화면은 그 질의의 결과에 따라 "놓친 질의"나 "모든 질의"의 목록을 따른다. */}
          <Link
            href={`/evaluations/runs/${run.id}/queries/${candidate.run_query_id}`}
            className="font-medium break-keep text-accent wrap-anywhere hover:text-text"
          >
            {candidate.query}
          </Link>
          <span className="text-small text-text-muted">{STYLE_LABEL[candidate.style]}</span>
        </div>
        <div className="flex min-w-0 flex-col gap-1 border-l-2 border-border pl-3">
          <div className="flex flex-wrap items-baseline gap-2 text-small text-text-muted">
            <span>{`${STAGE_LABEL[candidate.stage]} ${rankText(candidate.rank)}`}</span>
            <DocumentName hit={candidate} />
            <SectionPath hit={candidate} />
          </div>
          <HitText hit={candidate} />
        </div>
      </div>
      {candidate.added === null ? (
        candidate.text === null ? null : (
          <div className="shrink-0">
            <Button
              variant="secondary"
              onClick={() => {
                onAdd(candidate);
              }}
            >
              기대 근거에 추가
            </Button>
          </div>
        )
      ) : (
        <Added candidate={candidate} setId={run.evaluation_set_id} />
      )}
    </li>
  );
}

export function EvaluationCandidates({
  run,
  filter,
  candidates,
  reading,
  hasMore,
  loadingMore,
  moreFailure,
  onFilter,
  onMore,
  onAdd,
}: EvaluationCandidatesProps) {
  const id = useId();
  const total = run.judgment.candidate_count ?? 0;
  const filtered = filter.style !== null || filter.tag !== null || filter.untagged;
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <div className="flex items-baseline gap-2">
          <h2 id={id} className="text-body font-semibold">
            빠진 정답 후보
          </h2>
          <span className="text-body text-text-muted">{`${count(total)}건`}</span>
        </div>
        <p className="text-small text-text-muted">
          기대 근거에는 없는데 LLM이 질의와 관련 있다고 본 조각입니다. 읽어 보고 맞는 것만
          추가하세요. 추가하면 평가 세트가 바뀌어, 다음 평가의 숫자를 이 평가와 그대로 견주기
          어렵습니다.
        </p>
      </div>
      <Filters run={run} filter={filter} onFilter={onFilter} />
      {candidates === null ? (
        reading ? (
          <Progress value={null} label="후보를 읽는 중" />
        ) : null
      ) : candidates.length === 0 ? (
        <p className="text-body text-text-muted">
          {filtered ? "거른 조건에 맞는 후보가 없습니다." : "빠진 정답 후보가 없습니다."}
        </p>
      ) : (
        <ul className="m-0 list-none rounded-l border border-border bg-bg-raised p-0">
          {candidates.map((candidate) => (
            <Row key={candidate.id} run={run} candidate={candidate} onAdd={onAdd} />
          ))}
        </ul>
      )}
      {hasMore ? (
        <MoreRows
          failure={moreFailure}
          failureTitle="후보를 더 읽지 못했습니다"
          loading={loadingMore}
          onMore={onMore}
          size={CANDIDATE_PAGE_SIZE}
        />
      ) : null}
    </section>
  );
}
