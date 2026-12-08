// 대시보드 맨 위의 "확인 필요" 상자(admin 명세 "화면", 그려 둔 보드 dash-a, dash-reindex). 다시 색인해야 하는 지식베이스는 까닭과 범위와
// 검색 문장이 든 경고 줄과 "재색인 시작" 단추로 서고, 재색인이 도는 지식베이스는 진행 줄로 선다. 보일 줄이 없으면 상자를 그리지
// 않는다. 이 부품은 서버 요청을 모른다. 단추를 누르면 `onStart` 를 부르고, 요청 중인지와 실패는 화면(pages)이 내려 준다.
import { Button, Icon, Progress } from "@rag-engine/ui";
import { useId } from "react";
import type { KnowledgeBase } from "../../api/dashboard";
import { describeFailure, type RequestFailure } from "../../api/failure";
import {
  attentionRows,
  rebuildingText,
  reindexReasonText,
  reindexScopeText,
  reindexSearchText,
  type AttentionRow,
} from "../../format/dashboard";
import { FailureAlert } from "../molecules/FailureAlert";

interface DashboardAttentionProps {
  readonly knowledgeBases: readonly KnowledgeBase[];
  /** 재색인을 시작하는 요청이 가는 중이다. 이 동안 단추를 누를 수 없다. */
  readonly pending: boolean;
  /** 마지막 재색인 시작 요청의 실패와 그 요청이 겨눈 지식베이스. 그 지식베이스의 경고 줄이 서 있을 때만 보인다. */
  readonly failure: { readonly name: string; readonly error: RequestFailure } | null;
  readonly onStart: (name: string) => void;
}

// 화면 읽기 프로그램에만 읽히는 접두. 아이콘의 뜻을 글로 알린다.
function ScreenReaderOnly({ children }: { readonly children: string }) {
  return <span className="sr-only">{children}</span>;
}

function NeededRow({
  knowledgeBase,
  pending,
  onStart,
}: {
  readonly knowledgeBase: KnowledgeBase;
  readonly pending: boolean;
  readonly onStart: (name: string) => void;
}) {
  const reasons = knowledgeBase.reindex_reasons;
  const sentences = [
    reindexReasonText(reasons),
    reindexScopeText(reasons),
    reindexSearchText(knowledgeBase),
  ].filter((sentence) => sentence !== null);
  // 지식베이스 이름에는 공백이 들 수 있어 이름으로 id 를 짓지 않는다.
  const headingId = useId();
  return (
    <>
      <span className="mt-1 inline-flex text-warning">
        <Icon name="triangle-alert" size="16" />
      </span>
      {/* 좁은 화면에서는 단추가 글 아래에 서고, 넓은 화면에서는 글 오른쪽 끝에 선다(보드 dash-m, dash-a). */}
      <div className="flex min-w-0 flex-1 flex-col gap-2 wide:flex-row wide:items-center wide:gap-3">
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <span id={headingId} className="text-body font-semibold">
            <ScreenReaderOnly>경고: </ScreenReaderOnly>
            {`${knowledgeBase.name} 지식베이스를 다시 색인해야 합니다`}
          </span>
          <span className="text-small text-text-muted">{sentences.join(" ")}</span>
        </div>
        <div className="shrink-0 self-start wide:self-center">
          <Button
            variant="secondary"
            disabled={pending}
            aria-describedby={headingId}
            onClick={() => {
              onStart(knowledgeBase.name);
            }}
          >
            재색인 시작
          </Button>
        </div>
      </div>
    </>
  );
}

function BuildingRow({ knowledgeBase }: { readonly knowledgeBase: KnowledgeBase }) {
  const progress = rebuildingText(knowledgeBase);
  if (progress === null) {
    return null;
  }
  return (
    <>
      <span className="mt-1 inline-flex text-info">
        <Icon name="info" size="16" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <span className="text-body font-semibold">
          {`${knowledgeBase.name} 지식베이스를 다시 색인하는 중입니다`}
        </span>
        <div className="flex flex-wrap items-center gap-3">
          <div className="max-w-form min-w-0 flex-1">
            <Progress value={progress.ratio} max={1} label={`${knowledgeBase.name} 재색인 진행`} />
          </div>
          <span className="font-mono text-mono text-text-muted">{progress.counts}</span>
        </div>
        <span className="text-small text-text-muted">{progress.note}</span>
      </div>
    </>
  );
}

function Row({
  row,
  pending,
  onStart,
}: {
  readonly row: AttentionRow;
  readonly pending: boolean;
  readonly onStart: (name: string) => void;
}) {
  return (
    <li className="flex items-start gap-3 border-t border-border px-4 py-3">
      {row.kind === "needed" ? (
        <NeededRow knowledgeBase={row.knowledgeBase} pending={pending} onStart={onStart} />
      ) : (
        <BuildingRow knowledgeBase={row.knowledgeBase} />
      )}
    </li>
  );
}

export function DashboardAttention({
  knowledgeBases,
  pending,
  failure,
  onStart,
}: DashboardAttentionProps) {
  const rows = attentionRows(knowledgeBases);
  if (rows.length === 0) {
    return null;
  }
  // 실패한 요청의 지식베이스가 다시 경고 줄로 서 있을 때만 보인다. 그 사이 재색인이 돌기 시작했으면(409 로 거절된 뒤 다음 읽기가
  // 진행 줄을 세운 때처럼) 옛 실패는 더 이상 맞지 않는다.
  const shownFailure =
    failure !== null &&
    rows.some((row) => row.kind === "needed" && row.knowledgeBase.name === failure.name)
      ? failure
      : null;
  const failureText = shownFailure === null ? null : describeFailure(shownFailure.error);
  return (
    <section
      aria-labelledby="dashboard-attention"
      className="rounded-l border border-border bg-bg-raised"
    >
      <div className="flex items-center gap-2 px-4 py-3">
        <h2 id="dashboard-attention" className="text-body font-semibold">
          확인 필요
        </h2>
        <span className="text-small text-text-muted">{`${String(rows.length)}건`}</span>
      </div>
      {failureText === null ? null : (
        <div className="border-t border-border px-4 py-3">
          <FailureAlert
            title="재색인을 시작하지 못했습니다"
            message={failureText.message}
            requestId={failureText.requestId}
          />
        </div>
      )}
      <ul className="m-0 list-none p-0">
        {rows.map((row) => (
          <Row key={row.knowledgeBase.name} row={row} pending={pending} onStart={onStart} />
        ))}
      </ul>
    </section>
  );
}
