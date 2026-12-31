"use client";

// 두 실행 비교 화면(`/evaluations/compare?left=&right=`, eval-screen 명세 "비교", 티켓 16). 고른 두 실행과 단계, 보는 갈래는
// 주소에 실어 새로 고치거나 주소를 건네도 같은 화면이 나온다. 고르는 칸은 견준 실행의 평가 세트의 끝난 실행을 지식베이스를
// 가리지 않고 보인다. 주소의 단계를 두 실행이 모두 재지 않았으면(422) 서버가 고르는 단계로 돌아간다.

import Link from "next/link";
import { useEffect, useState } from "react";
import { describeFailure, RequestFailure } from "../../api/failure";
import type { Comparison, ComparisonStage } from "../../api/evaluations/runs";
import {
  type CompareAddress,
  compareAddress,
  compareSearch,
  runOption,
} from "../../format/evaluationComparison";
import { isUuidShape } from "../../format/groups";
import { useComparableRuns, useComparison } from "../../hooks/queries/evaluations/pairs";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { EvaluationComparisonView } from "../organisms/EvaluationComparisonView";
import { AdminScreen } from "./AdminScreen";

function Missing({ title, body }: { readonly title: string; readonly body: string }) {
  return (
    <div className="flex flex-col items-start gap-3">
      <h1 className="text-title">{title}</h1>
      <p className="text-body text-text-muted">{body}</p>
      <Link href="/evaluations" className="text-body text-accent hover:text-text">
        검색 평가로
      </Link>
    </div>
  );
}

function codeOf(failure: { readonly error: unknown } | null): string | undefined {
  const error = failure?.error;
  return error instanceof RequestFailure ? error.problem?.code : undefined;
}

/** 고르는 칸의 선택지. 목록을 읽기 전이나 다른 세트의 실행이 주소에 있어도 고른 둘은 보인다. */
function optionsOf(
  runs: ReadonlyArray<Parameters<typeof runOption>[0] & { readonly id: string }>,
  comparison: Comparison | null,
  chosen: readonly string[],
): ReadonlyArray<{ readonly value: string; readonly label: string }> {
  const options = runs.map((run) => ({ value: run.id, label: runOption(run) }));
  const sides = comparison === null ? [] : [comparison.left, comparison.right];
  for (const id of chosen) {
    if (options.every((option) => option.value !== id)) {
      const side = sides.find((run) => run.run_id === id);
      options.push({ value: id, label: side === undefined ? "읽는 중" : runOption(side) });
    }
  }
  return options;
}

function Content() {
  const [address, setAddress] = useState<CompareAddress>(() =>
    compareAddress(new URL(location.href), isUuidShape),
  );
  const read = useComparison(address.runs, address.stage);
  // 고른 실행을 바꾸면 새 비교를 읽을 때까지 값이 비므로, 마지막으로 읽은 값의 짝과 세트를 붙들어 둔다.
  const [last, setLast] = useState<Comparison | null>(null);
  if (read.data !== undefined && read.data !== last) {
    setLast(read.data);
  }
  const comparable = useComparableRuns(last?.right.evaluation_set_id ?? null);

  const write = (next: CompareAddress): void => {
    const url = new URL(location.href);
    url.search = compareSearch(url.searchParams, next).toString();
    history.replaceState(history.state, "", url);
    setAddress(next);
  };
  const refused = codeOf(read.failure) === "validation_error" && address.stage !== null;
  useEffect(() => {
    if (refused) {
      write({ ...address, stage: null });
    }
  });

  const { runs } = address;
  if (runs === null) {
    return (
      <Missing
        title="비교할 두 평가를 고르세요"
        body="평가 짝의 화면에서 끝난 평가 둘을 고른 뒤 비교를 누릅니다."
      />
    );
  }
  if (codeOf(read.failure) === "evaluation_run_not_found") {
    return <Missing title="평가 실행을 찾을 수 없습니다" body="삭제됐거나 주소가 잘못됐습니다." />;
  }
  if (codeOf(read.failure) === "evaluation_not_completed") {
    return (
      <Missing
        title="끝까지 돈 평가만 견줄 수 있습니다"
        body="고른 평가 가운데 끝까지 돌지 않은 것이 있습니다."
      />
    );
  }
  if (read.data === undefined && last === null) {
    if (read.failure !== null && !refused) {
      const { message, requestId } = describeFailure(read.failure.error);
      return (
        <FailureAlert title="비교를 읽지 못했습니다" message={message} requestId={requestId} />
      );
    }
    return <p className="text-body text-text-muted">비교를 읽는 중입니다.</p>;
  }

  // 단계만 바꿔 읽는 동안에는 앞 단계의 값을 그대로 둔다. 구역을 걷으면 방금 조작한 단계 칸까지 사라진다.
  const sameRuns = last?.left.run_id === runs.left && last.right.run_id === runs.right;
  const comparison = read.data ?? (sameRuns ? last : null);
  const right = last?.right ?? null;
  return (
    <>
      {read.failure === null || refused ? null : (
        <ReadFailureAlert
          since={read.failure.since}
          readAt={read.readAt}
          error={read.failure.error}
        />
      )}
      {comparable.failure === null ? null : (
        <ReadFailureAlert
          since={comparable.failure.since}
          readAt={comparable.readAt}
          error={comparable.failure.error}
        />
      )}
      <EvaluationComparisonView
        comparison={comparison}
        reading={read.failure === null}
        pendingStage={read.failure === null ? address.stage : null}
        pair={
          right === null
            ? null
            : {
                setId: right.evaluation_set_id,
                knowledgeBaseId: right.knowledge_base_id,
                name: `${right.evaluation_set_name ?? "평가 세트"}, ${right.knowledge_base_name ?? "지식베이스"}`,
              }
        }
        left={runs.left}
        right={runs.right}
        options={optionsOf(comparable.data ?? [], last, [runs.left, runs.right])}
        onRuns={(left, next) => {
          write({ ...address, runs: { left, right: next } });
        }}
        onStage={(stage: ComparisonStage) => {
          write({ ...address, stage });
        }}
        change={address.change}
        onChange={(change) => {
          write({ ...address, change });
        }}
      />
    </>
  );
}

export function EvaluationComparePage() {
  return (
    <AdminScreen current="evaluations">
      <Content />
    </AdminScreen>
  );
}
