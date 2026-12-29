// 대시보드 맨 위의 "확인 필요" 상자(admin 명세 "화면", 그려 둔 보드 dash-a, dash-reindex, dash-admin, dash-first, dash-m). 줄의
// 차례는 `attentionItems` 가 정한다(급한 정도가 먼저다). 다시 색인해야 하는 지식베이스는 까닭과 범위와 검색 문장이 든 경고 줄과
// "재색인 시작" 단추로 서고, 재색인이 실패해 옛 색인을 그대로 둔 지식베이스는 그 대신 실패의 줄과 같은 단추로 서고(보드 4c, 4d),
// 재색인이 도는 지식베이스는 진행 줄로 선다.
// 보일 줄이 없으면 상자를 그리지 않는다. 이 부품은 서버 요청을 모른다. 단추를 누르면 `onStart` 를 부르고, 요청 중인지와 실패는
// 화면(pages)이 내려 준다.
import { Button, Icon, Progress } from "@rag-engine/ui";
import Link from "next/link";
import { useId } from "react";
import type { BackupStatus, Installation, KnowledgeBase } from "../../api/dashboard";
import { describeFailure, type RequestFailure } from "../../api/failure";
import {
  attentionItems,
  BLOCKED_TEXT,
  blockedTitle,
  rebuildingText,
  reindexReasonText,
  reindexScopeText,
  reindexSearchText,
  type AttentionItem,
  type BackupWarningRow,
} from "../../format/dashboard";
import { isEmbeddingChanged, knowledgeBaseHref } from "../../format/knowledgeBases";
import { keptDashboardTitle, type KeptReindex } from "../../format/reindexNotice";
import { FailureAlert } from "../molecules/FailureAlert";

// 백업 화면의 주소(`components/pages/BackupsPage`).
const BACKUP_SCREEN = "/backups";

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

function Row({
  item,
  canManageBackups,
  pending,
  onStart,
}: {
  readonly item: AttentionItem;
  readonly canManageBackups: boolean;
  readonly pending: boolean;
  readonly onStart: (id: string) => void;
}) {
  switch (item.kind) {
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
}: DashboardAttentionProps) {
  const items = attentionItems(knowledgeBases, installation, backup);
  if (items.length === 0) {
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
  return (
    <section
      aria-labelledby="dashboard-attention"
      className="rounded-l border border-border bg-bg-raised"
    >
      <div className="flex items-center gap-2 px-4 py-3">
        <h2 id="dashboard-attention" className="text-body font-semibold">
          확인 필요
        </h2>
        <span className="text-small text-text-muted">{`${String(items.length)}건`}</span>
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
        {items.map((item) => (
          <li key={item.key} className="flex items-start gap-3 border-t border-border px-4 py-3">
            <Row
              item={item}
              canManageBackups={canManageBackups}
              pending={pending}
              onStart={onStart}
            />
          </li>
        ))}
      </ul>
    </section>
  );
}
