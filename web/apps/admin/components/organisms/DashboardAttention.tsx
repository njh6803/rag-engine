// 대시보드 맨 위의 "확인 필요" 상자(admin 명세 "화면", 그려 둔 보드 dash-a, dash-reindex, dash-admin, dash-first, dash-m). 줄의
// 차례는 `attentionItems` 가 정한다(급한 정도가 먼저다). 다시 색인해야 하는 지식베이스는 까닭과 범위와 검색 문장이 든 경고 줄과
// "재색인 시작" 단추로 서고, 재색인이 실패해 옛 색인을 그대로 둔 지식베이스는 그 대신 실패의 줄과 같은 단추로 서고(보드 4c, 4d),
// 재색인이 도는 지식베이스는 진행 줄로 선다. 실패한 문서가 있으면 건수와 까닭과 "모두 다시 수집" 단추가 든 줄이 선다(보드 8a,
// 8b, 10a). Qdrant가 멈췄거나 거절하면 맨 위에 위험 줄이 서고(보드 dash, dash-refused), 검색 사본을 채우는 동안에는 지식베이스마다의
// 진행이 든 줄이 선다(보드 dash-filling, dash-m-filling). 일정으로 돈 평가가 떨어지거나 실패했으면 항목마다 한 줄이 맨 뒤에 선다
// (eval-screen 티켓 20, 보드 dash, dash-m).
// 보일 줄이 없으면 상자를 그리지 않는다. 이 부품은 서버 요청을 모른다. 단추를 누르면 `onStart` 나 `onReingest` 를 부르고, 요청
// 중인지와 실패는 화면(pages)이 내려 준다.
import { Button, Icon, Progress } from "@rag-engine/ui";
import Link from "next/link";
import { useId } from "react";
import type {
  BackupStatus,
  FailedDocuments,
  Installation,
  KnowledgeBase,
  PreparingKnowledgeBase,
  SearchCopy,
} from "../../api/dashboard";
import type { EvaluationAttention } from "../../api/evaluations/schedules";
import { describeFailure, type RequestFailure } from "../../api/failure";
import {
  attentionItems,
  BLOCKED_TEXT,
  blockedTitle,
  failedCount,
  failureReasonText,
  rebuildingText,
  reindexReasonText,
  reindexScopeText,
  reindexSearchText,
  type AttentionItem,
  type BackupWarningRow,
} from "../../format/dashboard";
import { isEmbeddingChanged, knowledgeBaseHref } from "../../format/knowledgeBases";
import { keptDashboardTitle, type KeptReindex } from "../../format/reindexNotice";
import { chunkProgressText, COPY_STATE_TEXT, PREPARING_TITLE } from "../../format/searchCopy";
import { count } from "../../format/time";
import { attentionKey, EvaluationAttentionRow } from "../molecules/EvaluationAttentionRow";
import { FailureAlert } from "../molecules/FailureAlert";

// 백업 화면의 주소(`components/pages/BackupsPage`).
const BACKUP_SCREEN = "/backups";
// 실패한 문서를 하나씩 보는 화면(`components/pages/DocumentsPage`).
const DOCUMENTS_SCREEN = "/documents";

const LINK =
  "text-body font-medium text-primary underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring";

interface DashboardAttentionProps {
  readonly knowledgeBases: readonly KnowledgeBase[];
  /** 설치가 정하는 값. 아직 읽지 못했으면 null 이다. */
  readonly installation: Installation | null;
  /** 서버가 준 백업 경고. 줄이 없으면 백업 줄은 서지 않는다. */
  readonly backup: BackupStatus;
  /** 이 사람이 백업을 다룰 수 있다(시스템 관리자). 다룰 수 있으면 백업 화면 링크가, 아니면 시스템 관리자에게 알리라는 안내가 선다. */
  readonly canManageBackups: boolean;
  /** 재색인을 시작하는 요청이 가는 중이다. 이 동안 단추를 누를 수 없다. */
  readonly pending: boolean;
  /** 마지막 재색인 시작 요청의 실패와 그 요청이 겨눈 지식베이스(UUID). 그 지식베이스의 재색인 줄(다시 색인 필요나 옛 색인 유지)이 서 있을 때만 보인다. */
  readonly failure: { readonly id: string; readonly error: RequestFailure } | null;
  /** 단추를 누른 지식베이스의 UUID 로 부른다. 서버는 이름이 아니라 UUID 로 지식베이스를 가린다. */
  readonly onStart: (id: string) => void;
  /** 실패한 문서의 수와 까닭. 수가 0 이면 그 줄은 서지 않는다. */
  readonly failedDocuments: FailedDocuments;
  /** 서버가 준 Qdrant의 상태와 검색 사본을 채우는 지식베이스. */
  readonly searchCopy: SearchCopy;
  /** 일정으로 돈 평가의 떨어짐과 실패. */
  readonly evaluationAttention: readonly EvaluationAttention[];
  /** "모두 다시 수집"의 상태. */
  readonly reingest: {
    /** 요청이 가는 중이다. 이 동안 단추를 누를 수 없다. */
    readonly pending: boolean;
    /** 마지막 요청의 실패. 실패한 문서의 줄이 서 있을 때만 보인다. */
    readonly failure: RequestFailure | null;
    readonly onReingest: () => void;
  };
}

// 화면 읽기 프로그램에만 읽히는 접두. 아이콘의 뜻을 글로 알린다.
function ScreenReaderOnly({ children }: { readonly children: string }) {
  return <span className="sr-only">{children}</span>;
}

function BackupRow({
  row,
  canManageBackups,
}: {
  readonly row: BackupWarningRow;
  readonly canManageBackups: boolean;
}) {
  const danger = row.severity === "danger";
  return (
    <>
      <span className={`mt-1 inline-flex ${danger ? "text-danger" : "text-warning"}`}>
        <Icon name={danger ? "circle-x" : "triangle-alert"} size="16" />
      </span>
      {/* 좁은 화면에서는 링크가 글 아래에 서고, 넓은 화면에서는 글 오른쪽 끝에 선다(보드 dash-m, dash-a). */}
      <div className="flex min-w-0 flex-1 flex-col gap-2 wide:flex-row wide:items-center wide:gap-3">
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="text-body font-semibold">
            <ScreenReaderOnly>{danger ? "위험: " : "경고: "}</ScreenReaderOnly>
            {row.title}
          </span>
          <span className="text-small text-text-muted">{row.body}</span>
          {canManageBackups ? null : (
            <span className="text-small text-text-muted">
              백업은 시스템 관리자가 다룹니다. 시스템 관리자에게 알리세요.
            </span>
          )}
        </div>
        {canManageBackups ? (
          <div className="shrink-0 self-start wide:self-center">
            <Link
              href={BACKUP_SCREEN}
              className="text-body font-medium text-primary underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring"
            >
              백업 화면으로
            </Link>
          </div>
        ) : null}
      </div>
    </>
  );
}

/** 재색인이 실패해 옛 색인을 그대로 둔 지식베이스의 줄(보드 4c, 4d). "재색인 시작" 단추를 이 줄이 가진다. */
function KeptRow({
  knowledgeBase,
  kept,
  pending,
  onStart,
}: {
  readonly knowledgeBase: KnowledgeBase;
  readonly kept: KeptReindex;
  readonly pending: boolean;
  readonly onStart: (id: string) => void;
}) {
  const danger = kept.severity === "danger";
  const headingId = useId();
  return (
    <>
      <span className={`mt-1 inline-flex ${danger ? "text-danger" : "text-warning"}`}>
        <Icon name={danger ? "circle-x" : "triangle-alert"} size="16" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-2 wide:flex-row wide:items-center wide:gap-3">
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <span id={headingId} className="text-body font-semibold">
            <ScreenReaderOnly>{danger ? "위험: " : "경고: "}</ScreenReaderOnly>
            {keptDashboardTitle(knowledgeBase.name, kept)}
          </span>
          <span className="text-small text-text-muted">{kept.body}</span>
        </div>
        <div className="shrink-0 self-start wide:self-center">
          <Button
            variant="secondary"
            disabled={pending}
            aria-describedby={headingId}
            onClick={() => {
              onStart(knowledgeBase.id);
            }}
          >
            재색인 시작
          </Button>
        </div>
      </div>
    </>
  );
}

function NeededRow({
  knowledgeBase,
  pending,
  onStart,
}: {
  readonly knowledgeBase: KnowledgeBase;
  readonly pending: boolean;
  readonly onStart: (id: string) => void;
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
        <div className="flex shrink-0 flex-wrap items-center gap-3 self-start wide:self-center">
          <Button
            variant="secondary"
            disabled={pending}
            aria-describedby={headingId}
            onClick={() => {
              onStart(knowledgeBase.id);
            }}
          >
            재색인 시작
          </Button>
          {isEmbeddingChanged(knowledgeBase) ? (
            <Link href={knowledgeBaseHref(knowledgeBase.id)} className={LINK}>
              지식베이스 화면으로
            </Link>
          ) : null}
        </div>
      </div>
    </>
  );
}

/** 최소 점수 기본값이 남았는데 설치에 리랭커가 없어 검색이 멈춘 지식베이스의 줄. 그 지식베이스의 화면으로 잇는다. */
function BlockedRow({ knowledgeBase }: { readonly knowledgeBase: KnowledgeBase }) {
  return (
    <>
      <span className="mt-1 inline-flex text-warning">
        <Icon name="triangle-alert" size="16" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-2 wide:flex-row wide:items-center wide:gap-3">
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="text-body font-semibold">
            <ScreenReaderOnly>경고: </ScreenReaderOnly>
            {blockedTitle(knowledgeBase)}
          </span>
          <span className="text-small text-text-muted">{BLOCKED_TEXT}</span>
        </div>
        <div className="shrink-0 self-start wide:self-center">
          <Link href={knowledgeBaseHref(knowledgeBase.id)} className={LINK}>
            지식베이스 설정으로
          </Link>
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
            <Progress value={progress.ratio} max={1} label="재색인 진행" />
          </div>
          <span className="font-mono text-mono text-text-muted">{progress.counts}</span>
        </div>
        <span className="text-small text-text-muted">{progress.note}</span>
      </div>
    </>
  );
}

/** Qdrant가 멈췄거나 거절하는 위험 줄(보드 dash, dash-refused). */
function QdrantRow({ title, body }: { readonly title: string; readonly body: string }) {
  return (
    <>
      <span className="mt-1 inline-flex text-danger">
        <Icon name="circle-x" size="16" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <span className="text-body font-semibold">
          <ScreenReaderOnly>위험: </ScreenReaderOnly>
          {title}
        </span>
        <span className="text-small text-text-muted">{body}</span>
      </div>
    </>
  );
}

/**
 * 검색 사본을 다시 채우는 줄(보드 dash-filling, 폭 375는 dash-m-filling). 지식베이스마다 막대와 조각 수와 모습이 선다. 넓은
 * 화면에서는 셋이 한 줄의 세 칸이고, 좁은 화면에서는 막대 아래에 조각 수와 모습이 선다.
 */
function PreparingRow({
  knowledgeBases,
}: {
  readonly knowledgeBases: readonly PreparingKnowledgeBase[];
}) {
  return (
    <>
      <span className="mt-1 inline-flex text-info">
        <Icon name="info" size="16" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <span className="text-body font-semibold">
          <ScreenReaderOnly>알림: </ScreenReaderOnly>
          {PREPARING_TITLE}
        </span>
        <span className="text-small text-text-muted">
          검색 사본을 조각에서 다시 채우고 있습니다. 다 채운 지식베이스부터 검색됩니다. 저절로
          끝나고, 문서와 조각은 그대로 있습니다.
        </span>
        <ul
          aria-label="지식베이스마다의 준비"
          className="m-0 mt-2 flex list-none flex-col gap-3 p-0 wide:table wide:self-start wide:border-separate wide:border-spacing-x-4 wide:border-spacing-y-2"
        >
          {knowledgeBases.map((knowledgeBase) => (
            <li key={knowledgeBase.id} className="flex flex-col gap-1 wide:table-row">
              <div className="min-w-0 wide:table-cell wide:w-wide wide:align-bottom">
                <Progress
                  value={knowledgeBase.filled_chunks}
                  max={knowledgeBase.total_chunks}
                  label={knowledgeBase.name}
                />
              </div>
              <div className="flex items-center justify-between gap-2 wide:contents">
                <span className="font-mono text-mono whitespace-nowrap text-text-muted wide:table-cell wide:align-bottom">
                  {chunkProgressText(knowledgeBase)}
                </span>
                <span className="flex items-center gap-1 text-small whitespace-nowrap wide:table-cell wide:align-bottom">
                  {knowledgeBase.state === "ready" ? (
                    <span className="inline-flex text-success">
                      <Icon name="circle-check" size="14" />
                    </span>
                  ) : null}
                  <span className={knowledgeBase.state === "waiting" ? "text-text-muted" : ""}>
                    {COPY_STATE_TEXT[knowledgeBase.state]}
                  </span>
                </span>
              </div>
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}

function MonoCount({ value }: { readonly value: number }) {
  return <span className="font-mono text-mono">{count(value)}</span>;
}

/** 실패한 문서가 어떻게 검색되는지의 문장(qdrant-search 명세 "화면: 대시보드"). */
function Searchability({ failed }: { readonly failed: FailedDocuments }) {
  const { searchable, not_searchable: missing, not_searchable_all_by_model: byModel } = failed;
  const why =
    missing > 0 && byModel ? " 임베딩 모델을 바꾼 재색인이라 옛 조각을 쓸 수 없습니다." : null;
  if (missing === 0) {
    return (
      <>
        <MonoCount value={searchable} />건 모두 앞서 만든 조각으로 계속 검색됩니다.
      </>
    );
  }
  if (searchable === 0) {
    return (
      <>
        <MonoCount value={missing} />건 모두 검색되지 않습니다.{why}
      </>
    );
  }
  return (
    <>
      <MonoCount value={searchable} />
      건은 앞서 만든 조각으로 계속 검색되고, <MonoCount value={missing} />
      건은 검색되지 않습니다.{why}
    </>
  );
}

function FailedRow({
  failed,
  reingest,
}: {
  readonly failed: FailedDocuments;
  readonly reingest: DashboardAttentionProps["reingest"];
}) {
  const headingId = useId();
  return (
    <>
      <span className="mt-1 inline-flex text-warning">
        <Icon name="triangle-alert" size="16" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-2 wide:flex-row wide:items-center wide:gap-3">
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <span id={headingId} className="text-body font-semibold">
            <ScreenReaderOnly>경고: </ScreenReaderOnly>
            {`실패한 문서가 ${count(failedCount(failed))}건 있습니다`}
          </span>
          <span className="text-small text-text-muted">
            <Searchability failed={failed} />
          </span>
          <ul aria-label="실패한 까닭" className="m-0 mt-1 flex list-none flex-col gap-1 p-0">
            {failed.reasons.map((reason) => (
              <li key={reason.error_code} className="flex items-start gap-3 text-small">
                <span className="min-w-8 shrink-0 font-mono text-mono whitespace-nowrap">
                  {`${count(reason.documents)}건`}
                </span>
                <span className="min-w-0">{failureReasonText(reason.error_code)}</span>
              </li>
            ))}
            {failed.other_reason_count === 0 ? null : (
              <li className="text-small">
                {`그 밖의 까닭 ${count(failed.other_reason_count)}가지로 ${count(failed.other_document_count)}건`}
              </li>
            )}
          </ul>
        </div>
        <div className="flex shrink-0 flex-wrap items-center gap-3 self-start wide:self-center">
          <Link href={DOCUMENTS_SCREEN} className={`${LINK} whitespace-nowrap`}>
            문서 보기
          </Link>
          <Button
            variant="secondary"
            disabled={reingest.pending}
            aria-describedby={headingId}
            onClick={reingest.onReingest}
          >
            모두 다시 수집
          </Button>
        </div>
      </div>
    </>
  );
}

function Row({
  item,
  canManageBackups,
  pending,
  onStart,
  reingest,
}: {
  readonly item: AttentionItem;
  readonly canManageBackups: boolean;
  readonly pending: boolean;
  readonly onStart: (id: string) => void;
  readonly reingest: DashboardAttentionProps["reingest"];
}) {
  switch (item.kind) {
    case "qdrant":
      return <QdrantRow title={item.title} body={item.body} />;
    case "preparing":
      return <PreparingRow knowledgeBases={item.knowledgeBases} />;
    case "failed":
      return <FailedRow failed={item.failed} reingest={reingest} />;
    case "backup":
      return <BackupRow row={item.row} canManageBackups={canManageBackups} />;
    case "kept":
      return (
        <KeptRow
          knowledgeBase={item.knowledgeBase}
          kept={item.kept}
          pending={pending}
          onStart={onStart}
        />
      );
    case "needed":
      return <NeededRow knowledgeBase={item.knowledgeBase} pending={pending} onStart={onStart} />;
    case "blocked":
      return <BlockedRow knowledgeBase={item.knowledgeBase} />;
    case "building":
      return <BuildingRow knowledgeBase={item.knowledgeBase} />;
  }
}

export function DashboardAttention({
  knowledgeBases,
  installation,
  backup,
  canManageBackups,
  pending,
  failure,
  onStart,
  failedDocuments,
  searchCopy,
  evaluationAttention,
  reingest,
}: DashboardAttentionProps) {
  const items = attentionItems(knowledgeBases, installation, backup, failedDocuments, searchCopy);
  const total = items.length + evaluationAttention.length;
  if (total === 0) {
    return null;
  }
  // 실패한 요청의 지식베이스가 시작 단추가 있는 줄로 다시 서 있을 때만 보인다. 그 사이 재색인이 돌기 시작했으면(409 로 거절된 뒤 다음
  // 읽기가 진행 줄을 세운 때처럼) 옛 실패는 더 이상 맞지 않는다.
  const shownFailure =
    failure !== null &&
    items.some(
      (item) =>
        (item.kind === "needed" || item.kind === "kept") && item.knowledgeBase.id === failure.id,
    )
      ? failure
      : null;
  const failureText = shownFailure === null ? null : describeFailure(shownFailure.error);
  const reingestFailure =
    reingest.failure !== null && items.some((item) => item.kind === "failed")
      ? describeFailure(reingest.failure)
      : null;
  return (
    <section
      aria-labelledby="dashboard-attention"
      className="rounded-l border border-border bg-bg-raised"
    >
      <div className="flex items-center gap-2 px-4 py-3">
        <h2 id="dashboard-attention" className="text-body font-semibold">
          확인 필요
        </h2>
        <span className="text-small text-text-muted">{`${String(total)}건`}</span>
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
      {reingestFailure === null ? null : (
        <div className="border-t border-border px-4 py-3">
          <FailureAlert
            title="다시 수집하지 못했습니다"
            message={reingestFailure.message}
            requestId={reingestFailure.requestId}
          />
        </div>
      )}
      <ul className="m-0 list-none p-0">
        {items.map((item) => (
          <li key={item.key} className="flex items-start gap-3 border-t border-border px-4 py-3">
            <Row
              item={item}
              canManageBackups={canManageBackups}
              pending={pending}
              onStart={onStart}
              reingest={reingest}
            />
          </li>
        ))}
        {evaluationAttention.map((item) => (
          <li
            key={attentionKey(item)}
            className="flex items-start gap-3 border-t border-border px-4 py-3"
          >
            <EvaluationAttentionRow item={item} place="dashboard" />
          </li>
        ))}
      </ul>
    </section>
  );
}
