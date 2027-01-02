// 대시보드의 본문(admin 명세 "화면", 그려 둔 보드 dash, dash-empty, dash-m). 확인 필요 상자(백업 경고, 다시 색인할 지식베이스, 실패한 문서, 떨어지거나 실패한 평가가 있을 때만),
// 숫자 카드, 원천 표, 색인 칸이 위에서 아래로 선다. 문서가 하나도 없는 첫 설치에서는 숫자와 표 대신 시작 안내 한 장만 서고, 확인
// 필요 상자는 그 위에 그대로 선다. 집계를 아직 읽지 못했으면(`dashboard` 가 null) 읽는
// 중이거나(`reading`) 읽지 못한 채다. 읽지 못한 알림은 화면(pages)이 그리므로 이 부품은 읽는 중 표시만 그린다. 원천 표와 색인
// 칸은 각자 읽은 값이 있을 때만 선다.
import { Alert, Card, Progress } from "@rag-engine/ui";
import Link from "next/link";
import type {
  Dashboard,
  FailedReingestion,
  Installation,
  KnowledgeBase,
} from "../../api/dashboard";
import type { RequestFailure } from "../../api/failure";
import type { Source } from "../../api/sources";
import { hasNoDocuments, reingestedText, shownSources } from "../../format/dashboard";
import { DashboardAttention } from "./DashboardAttention";
import { DashboardIndex } from "./DashboardIndex";
import { DashboardNumbers } from "./DashboardNumbers";
import { DashboardSources } from "./DashboardSources";

// 누르는 곳이 화면 이동이라 버튼이 아니라 링크로 두고 버튼과 같은 모양을 입힌다(`Button` 의 클래스와 같다).
const LINK_BUTTON =
  "inline-flex h-control items-center justify-center whitespace-nowrap rounded-m border px-3 text-body font-medium focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring";

interface DashboardViewProps {
  /** 읽은 집계. 아직 읽지 못했으면 null 이다. */
  readonly dashboard: Dashboard | null;
  /** 읽은 원천들(지운 원천도 든다). 아직 읽지 못했으면 null 이다. */
  readonly sources: readonly Source[] | null;
  /** 읽은 지식베이스들. 아직 읽지 못했으면 null 이다. */
  readonly knowledgeBases: readonly KnowledgeBase[] | null;
  /** 설치가 정하는 값. 지식베이스 목록과 함께 읽는다. 아직 읽지 못했으면 null 이다. */
  readonly installation: Installation | null;
  /** 첫 읽기가 가는 중이다. */
  readonly reading: boolean;
  /** 마지막으로 읽은 때. 돌고 있는 동기화가 몇 분째인지 세는 기준이다. */
  readonly now: Date;
  /** 이 사람이 백업을 다룰 수 있다(시스템 관리자). 확인 필요 상자의 백업 줄이 링크를 보일지 안내를 보일지 가른다. */
  readonly canManageBackups: boolean;
  /** 확인 필요 상자의 "재색인 시작" 단추가 쓰는 것. */
  readonly reindex: {
    /** 시작 요청이 가는 중이다. */
    readonly pending: boolean;
    /** 마지막 시작 요청의 실패와 그 요청이 겨눈 지식베이스. */
    readonly failure: { readonly id: string; readonly error: RequestFailure } | null;
    readonly onStart: (id: string) => void;
  };
  /** 확인 필요 상자의 "모두 다시 수집" 단추가 쓰는 것. */
  readonly reingest: {
    /** 요청이 가는 중이다. */
    readonly pending: boolean;
    /** 마지막 요청의 실패. */
    readonly failure: RequestFailure | null;
    /** 마지막으로 성공한 요청의 답. 다음 요청을 보내면 걷힌다. */
    readonly result: FailedReingestion | null;
    readonly onReingest: () => void;
  };
}

function FirstRun() {
  return (
    <Card padding="4">
      <div className="flex flex-col items-start gap-3 py-4">
        <p className="text-body text-text-muted">
          아직 문서가 없습니다. 파일을 올리거나 원천을 만드세요.
        </p>
        <div className="flex flex-wrap gap-2">
          <Link
            href="/documents"
            className={`${LINK_BUTTON} border-transparent bg-primary text-on-primary hover:bg-primary-hover active:bg-primary-active`}
          >
            파일 올리기
          </Link>
          <Link
            href="/sources"
            className={`${LINK_BUTTON} border-border bg-transparent text-text hover:bg-bg-hover active:bg-bg-active`}
          >
            원천 보기
          </Link>
        </div>
      </div>
    </Card>
  );
}

export function DashboardView({
  dashboard,
  sources,
  knowledgeBases,
  installation,
  reading,
  now,
  canManageBackups,
  reindex,
  reingest,
}: DashboardViewProps) {
  if (dashboard === null) {
    return reading ? <Progress value={null} label="대시보드를 읽는 중" /> : null;
  }
  // 백업 경고는 집계에 실려 와서, 지식베이스 목록을 아직 읽지 못했어도 먼저 선다.
  // "모두 다시 수집"의 결과는 상자 밖에 둔다. 다음에 새로 읽으면 실패한 문서의 줄(과 상자)이 사라질 수 있기 때문이다.
  const attention = (
    <>
      {reingest.result === null ? null : <Alert title={reingestedText(reingest.result)} />}
      <DashboardAttention
        knowledgeBases={knowledgeBases ?? []}
        installation={installation}
        backup={dashboard.backup}
        canManageBackups={canManageBackups}
        pending={reindex.pending}
        failure={reindex.failure}
        onStart={reindex.onStart}
        failedDocuments={dashboard.failed_documents}
        searchCopy={dashboard.search_copy}
        evaluationAttention={dashboard.evaluation_attention}
        reingest={{
          pending: reingest.pending,
          failure: reingest.failure,
          onReingest: reingest.onReingest,
        }}
      />
    </>
  );
  if (hasNoDocuments(dashboard)) {
    return (
      <>
        {attention}
        <FirstRun />
      </>
    );
  }
  return (
    <>
      {attention}
      <DashboardNumbers dashboard={dashboard} />
      <div className="grid items-start gap-6 wide:grid-cols-3">
        {sources === null ? null : (
          <div className="min-w-0 wide:col-span-2">
            <DashboardSources sources={shownSources(sources)} now={now} />
          </div>
        )}
        {knowledgeBases === null ? null : (
          <div className="min-w-0">
            <DashboardIndex knowledgeBases={knowledgeBases} />
          </div>
        )}
      </div>
    </>
  );
}
