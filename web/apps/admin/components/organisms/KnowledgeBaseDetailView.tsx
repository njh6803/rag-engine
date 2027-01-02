"use client";

// 지식베이스 하나의 본문(group-kb 명세 "화면", 그려 둔 보드 kb-page, kb-reindex, kb-default). 경로 줄, 제목과 "기본" 표지와 설명과
// UUID, 색인(진행 줄이나 알림 하나(검색 사본을 채우는 동안에는 "검색을 준비하는 중입니다"가 먼저다), 현재 색인 버전과 문서와 조각의 수와 마지막 재색인, 재색인 기록), 든 그룹, 설정, 설치가 정하는 것,
// 삭제가 위에서 아래로 한 열로 선다. 설정 절은 이름, 설명, 청킹(전략, 조각 최대 크기, 겹침), 리랭커 사용, 최소 점수 기본값, LLM 으로
// 내보내기 허용(eval-screen 보드 kb-export)을 고치는 칸과 "저장", "되돌리기"를 둔다(화면 20, 21, 31). 든 그룹 절의 "그룹 넣기"
// 단추(티켓 08)와 그룹마다의 "빼기" 단추(티켓 09), 삭제 절의 "지식베이스 삭제"
// 단추(티켓 10)는 창을 여는 처리기로 받는다. 기본 지식베이스의 삭제 단추는 눌리지 않고 까닭이 선다(화면 15).
//
// 이 부품은 서버 요청을 모른다. 재색인 시작과 설정 저장은 처리기로 받고, 요청이 가는 중인지와 실패, 고친 칸의 값은 화면(pages)이
// 내려 준다. 설정 칸의 값은 `settings.form` 이고 칸을 고칠 때마다 `settings.onChange` 로 새 값을 올린다.
import { Button, Icon, Progress, Switch, TextField } from "@rag-engine/ui";
import Link from "next/link";
import { type ReactNode, useId } from "react";
import { describeFailure, type RequestFailure } from "../../api/failure";
import type { KnowledgeBaseDetail, KnowledgeBaseGroup } from "../../api/knowledgeBases";
import { rebuildingText } from "../../format/dashboard";
import { withInstrumentParticle } from "../../format/korean";
import {
  currentVersionText,
  fixFieldsText,
  type KnowledgeBaseIssues,
  isDeletionOf,
  minScoreEntryOf,
  reindexWarningText,
  rerankerSwitchOf,
  type SettingsForm,
  settingsFormOf,
  strategyHelp,
  strategyLabel,
} from "../../format/knowledgeBases";
import { lastReindexFact, reindexHistoryOf } from "../../format/reindexHistory";
import { keptReindexOf, keptTitle, remainingMissesOf } from "../../format/reindexNotice";
import { chunkProgressText, preparingCopyOf, PREPARING_TITLE } from "../../format/searchCopy";
import { count, monthDayTime } from "../../format/time";
import { DefaultBadge } from "../atoms/DefaultBadge";
import { CopyUuid } from "../molecules/CopyUuid";
import { FailureAlert } from "../molecules/FailureAlert";
import { MinScoreField } from "../molecules/MinScoreField";
import { SelectField } from "../molecules/SelectField";
import { ReindexHistory, ResultText } from "./ReindexHistory";

/** 설정 절의 칸과 저장 요청의 상태. 쓰는 쪽(pages)이 들고 내려 준다. */
export interface SettingsEditing {
  /** 칸에 보일 값. 고친 칸은 고친 값이고 나머지는 서버에서 마지막으로 읽은 값이다. */
  readonly form: SettingsForm;
  /** 읽은 값과 다르게 고친 칸이 있다. */
  readonly edited: boolean;
  /** 저장이 거절된 칸마다의 말. 없으면 빈 객체다. */
  readonly issues: KnowledgeBaseIssues;
  /** 저장 요청이 가는 중이다. 이 동안 칸과 단추를 막는다. */
  readonly pending: boolean;
  /** 마지막 저장 요청의 실패. 요청 식별자를 알림에 싣는 데 쓴다. 없으면 null 이다. */
  readonly failure: RequestFailure | null;
  readonly onChange: (form: SettingsForm) => void;
  readonly onSave: () => void;
  readonly onRevert: () => void;
}

interface KnowledgeBaseDetailViewProps {
  readonly knowledgeBase: KnowledgeBaseDetail;
  readonly settings: SettingsEditing;
  /** 재색인 시작 요청이 가는 중이다. 이 동안 단추를 누를 수 없다. */
  readonly reindexPending: boolean;
  /** 마지막 재색인 시작 요청의 실패. 없으면 null 이다. */
  readonly reindexFailure: RequestFailure | null;
  readonly onStartReindex: () => void;
  /** "그룹 넣기" 단추를 눌렀다. 창은 쓰는 쪽(pages)이 연다. */
  readonly onAddGroups: () => void;
  /** 든 그룹 줄의 "빼기" 단추를 눌렀다. 확인 창은 쓰는 쪽(pages)이 연다. */
  readonly onRemoveGroup: (group: KnowledgeBaseGroup) => void;
  /** 삭제 절의 "지식베이스 삭제" 단추를 눌렀다. 확인 창은 쓰는 쪽(pages)이 연다. */
  readonly onDelete: () => void;
  /** 재색인 기록을 펼친 채 그린다. 펼친 모양을 사진에 남기려는 견본이 args 로 준다. 화면(pages)은 쓰지 않는다. */
  readonly historyInitiallyOpen?: boolean;
}

const SECTION = "flex flex-col gap-3";

function Mono({ children }: { readonly children: string }) {
  return <span className="font-mono text-mono">{children}</span>;
}

/** 색인 절의 숫자 한 칸. 폭이 좁으면 칸이 아니라 이름이 왼쪽, 값이 오른쪽인 줄이다(보드 10d). */
function Fact({ term, children }: { readonly term: string; readonly children: ReactNode }) {
  return (
    <div className="flex min-w-cell-min flex-1 flex-col gap-1 border-border px-4 py-3 border-r last:border-r-0 max-wide:flex-none max-wide:flex-row max-wide:justify-between max-wide:gap-3 max-wide:border-r-0 max-wide:py-2">
      <dt className="text-small text-text-muted max-wide:whitespace-nowrap">{term}</dt>
      <dd>{children}</dd>
    </div>
  );
}

/** '마지막 재색인' 칸의 값. 끝난 때와 결과이고, 재색인한 적이 없거나 기록이 없으면 글 하나다. */
function LastReindex({ knowledgeBase }: { readonly knowledgeBase: KnowledgeBaseDetail }) {
  const fact = lastReindexFact(knowledgeBase.last_reindex);
  return (
    <span className="flex flex-wrap items-center gap-2">
      {fact.when === null ? null : <Mono>{fact.when}</Mono>}
      <span className="whitespace-nowrap text-small">
        <ResultText text={fact.text} tone={fact.tone} />
      </span>
    </span>
  );
}

/** 색인 절의 알림 상자 하나. 왼쪽 아이콘, 제목과 글, 오른쪽의 단추나 링크다(보드 9a, 9c, 9d, 9f). */
function Notice({
  severity,
  title,
  action,
  children,
}: {
  readonly severity: "danger" | "warning";
  readonly title: string;
  readonly action: ReactNode;
  readonly children: ReactNode;
}) {
  const danger = severity === "danger";
  return (
    <div
      role="status"
      className={`flex flex-wrap items-start gap-3 rounded-l border bg-bg-raised px-4 py-3 ${danger ? "border-danger/45" : "border-warning/45"}`}
    >
      <span className={`mt-1 inline-flex ${danger ? "text-danger" : "text-warning"}`}>
        <Icon
          name={danger ? "circle-x" : "triangle-alert"}
          size="16"
          label={danger ? "위험" : "경고"}
        />
      </span>
      <div className="flex min-w-cell-max flex-1 flex-col gap-1">
        <span className="text-body font-semibold">{title}</span>
        <span className="text-small text-text-muted">{children}</span>
      </div>
      <div className="shrink-0 self-center">{action}</div>
    </div>
  );
}

/**
 * 진행 줄이 없을 때 색인 절에 서는 알림 하나(qdrant-search 명세 "화면: 지식베이스"). 옛 색인을 그대로 씀, 다시 색인해야 함, 남은 실패의
 * 차례로 처음 맞는 것만 선다. 앞의 둘은 "재색인 시작" 단추를 가진다.
 */
function IndexNotice({
  knowledgeBase,
  pending,
  onStart,
}: {
  readonly knowledgeBase: KnowledgeBaseDetail;
  readonly pending: boolean;
  readonly onStart: () => void;
}) {
  const start = (
    <Button variant="secondary" disabled={pending} onClick={onStart}>
      재색인 시작
    </Button>
  );
  const kept = keptReindexOf(knowledgeBase, knowledgeBase.installation);
  if (kept !== null) {
    return (
      <Notice severity={kept.severity} title={keptTitle(kept)} action={start}>
        <Mono>{monthDayTime(kept.finishedAt)}</Mono>
        {`에 끝났습니다. ${kept.body}`}
      </Notice>
    );
  }
  const needed = reindexWarningText(knowledgeBase);
  if (needed !== null) {
    return (
      <Notice severity="warning" title="다시 색인해야 합니다" action={start}>
        {needed}
      </Notice>
    );
  }
  const misses = remainingMissesOf(knowledgeBase);
  if (misses === null) {
    return null;
  }
  return (
    <Notice
      severity="warning"
      title={misses.title}
      action={
        <Link href="/documents" className="whitespace-nowrap text-body text-accent hover:text-text">
          문서 보기
        </Link>
      }
    >
      <Mono>{monthDayTime(misses.finishedAt)}</Mono>
      {`에 끝났습니다. ${misses.body}`}
    </Notice>
  );
}

/** 검색 사본을 채우는 동안의 알림(보드 kb-preparing). 색인 절의 다른 알림보다 먼저 선다. */
function PreparingNotice({
  copy,
}: {
  readonly copy: NonNullable<KnowledgeBaseDetail["search_copy"]>;
}) {
  return (
    <div
      role="status"
      className="flex items-start gap-3 rounded-l border border-info/45 bg-bg-raised px-4 py-3"
    >
      <span className="mt-1 inline-flex text-info">
        <Icon name="info" size="16" label="알림" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <span className="text-body font-semibold">{PREPARING_TITLE}</span>
        <span className="text-small text-text-muted">
          검색 사본을 조각에서 다시 채우고 있습니다. 다 채우면 저절로 검색되고, 문서와 조각은 그대로
          있습니다.
        </span>
        <div className="mt-1 flex flex-wrap items-center gap-3">
          <div className="max-w-wide min-w-0 grow basis-cell-max">
            <Progress value={copy.filled_chunks} max={copy.total_chunks} label="검색 준비" />
          </div>
          <span className="font-mono text-mono whitespace-nowrap text-text-muted">
            {chunkProgressText(copy)}
          </span>
        </div>
      </div>
    </div>
  );
}

/** 재색인이 도는 동안의 진행 줄. 대시보드의 진행 줄과 같은 글과 막대를 쓴다. */
function ReindexProgress({ knowledgeBase }: { readonly knowledgeBase: KnowledgeBaseDetail }) {
  const progress = rebuildingText(knowledgeBase);
  if (progress === null) {
    return null;
  }
  return (
    <div
      role="status"
      className="flex items-start gap-3 rounded-l border border-info/45 bg-bg-raised px-4 py-3"
    >
      <span className="mt-1 inline-flex text-info">
        <Icon name="info" size="16" label="알림" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <span className="text-body font-semibold">다시 색인하는 중입니다</span>
        <div className="flex flex-wrap items-center gap-3">
          <div className="max-w-form min-w-0 flex-1">
            <Progress value={progress.ratio} max={1} label="재색인 진행" />
          </div>
          <span className="font-mono text-mono text-text-muted">{progress.counts}</span>
        </div>
        <span className="text-small text-text-muted">{progress.note}</span>
      </div>
    </div>
  );
}

/** 청킹을 고쳤을 때 저장하면 어떻게 되는지의 알림(화면 20). 현재 색인 버전이 있고 검색이 멈추지 않았으면 그 버전으로 답한다고 덧붙인다. */
function ChunkingNotice({ knowledgeBase }: { readonly knowledgeBase: KnowledgeBaseDetail }) {
  const version = knowledgeBase.current_index_version;
  const answering =
    version === null || knowledgeBase.search_blocked
      ? ""
      : ` 재색인을 시작할 때까지, 그리고 재색인이 끝날 때까지 검색은 지금의 ${withInstrumentParticle(`색인 버전 ${String(version.number)}`)} 답합니다.`;
  return (
    <div
      role="status"
      className="flex items-start gap-3 rounded-l border border-info/45 bg-bg-raised px-4 py-3"
    >
      <span className="mt-1 inline-flex text-info">
        <Icon name="info" size="16" label="알림" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <span className="text-body font-semibold">저장하면 재색인 필요가 뜹니다</span>
        <span className="text-small text-text-muted">
          청킹을 바꾸면 조각을 다시 만들어야 합니다.{answering}
        </span>
      </div>
    </div>
  );
}

/**
 * 설정 절. 칸을 고치고 "저장"으로 보낸다. 설치에 리랭커 서버가 없으면 리랭커 스위치와 최소 점수 칸이 명세 "리랭커와 최소 점수"대로
 * 막힌다(스위치는 켜진 채 기억된 때만 끌 수 있고, 최소 점수는 남은 값을 비울 수만 있다). 거절은 그 칸 아래에 서고, 리랭커 규칙의
 * 거절은 스위치 아래에 서며 최소 점수 칸에 위험 테두리가 선다.
 */
function SettingsSection({
  knowledgeBase,
  editing,
}: {
  readonly knowledgeBase: KnowledgeBaseDetail;
  readonly editing: SettingsEditing;
}) {
  const rerankerNoteId = useId();
  const llmExportHelpId = useId();
  const { form, issues, pending } = editing;
  const { installation } = knowledgeBase;
  const baseline = settingsFormOf(knowledgeBase);
  const change = (next: Partial<SettingsForm>): void => {
    editing.onChange({ ...form, ...next });
  };
  // 서버가 모르는 전략이 지금 값이면(옛 설치에서 온 값) 그 전략도 고르는 목록에 둔다.
  const strategyValues = installation.chunking_strategies.includes(form.strategy)
    ? installation.chunking_strategies
    : [...installation.chunking_strategies, form.strategy];
  const strategies = strategyValues.map((strategy) => ({
    value: strategy,
    label: strategyLabel(strategy),
  }));
  const reranker = rerankerSwitchOf(installation, form.rerankerEnabled);
  const rerankerNote = issues.reranker ?? reranker.note;
  const entry = minScoreEntryOf(installation, form.minScore);
  const minScoreError = issues.minScore ?? entry.note;
  const chunkingEdited =
    form.strategy !== baseline.strategy ||
    form.maxTokens !== baseline.maxTokens ||
    form.overlapTokens !== baseline.overlapTokens;
  const fieldCount = [
    issues.name,
    issues.description,
    issues.maxTokens,
    issues.overlapTokens,
    issues.minScore,
    issues.reranker,
  ].filter((issue) => issue !== undefined).length;
  const alertMessage = issues.rest ?? (fieldCount > 0 ? fixFieldsText(fieldCount) : null);
  const alertRequestId =
    editing.failure === null ? null : describeFailure(editing.failure).requestId;
  return (
    <section aria-labelledby="kb-settings" className={`${SECTION} max-w-panel`}>
      <div className="flex flex-col gap-1">
        <h2 id="kb-settings" className="text-body font-semibold">
          설정
        </h2>
        <p className="text-small text-text-muted">
          이름, 설명, 리랭커, 최소 점수, LLM으로 내보내기 허용은 저장하면 바로 반영됩니다. 청킹을
          바꾸면 재색인해야 합니다.
        </p>
      </div>
      {alertMessage === null ? null : (
        <FailureAlert
          title="저장하지 못했습니다"
          message={alertMessage}
          requestId={alertRequestId}
        />
      )}
      <form
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          editing.onSave();
        }}
        className="m-0 flex flex-col gap-4"
      >
        <TextField
          label="이름"
          value={form.name}
          disabled={pending}
          error={issues.name ?? null}
          onChange={(name) => {
            change({ name });
          }}
        />
        <TextField
          label="설명"
          optional
          value={form.description}
          disabled={pending}
          error={issues.description ?? null}
          onChange={(description) => {
            change({ description });
          }}
        />
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap items-start gap-3">
            <SelectField
              label="청킹 전략"
              value={form.strategy}
              options={strategies}
              disabled={pending}
              onChange={(strategy) => {
                change({ strategy });
              }}
            />
            <div className="min-w-cell-min flex-1">
              <TextField
                label="조각 최대 크기(토큰)"
                inputMode="numeric"
                value={form.maxTokens}
                disabled={pending}
                error={issues.maxTokens ?? null}
                onChange={(maxTokens) => {
                  change({ maxTokens });
                }}
              />
            </div>
            <div className="min-w-cell-min flex-1">
              <TextField
                label="겹침(토큰)"
                inputMode="numeric"
                value={form.overlapTokens}
                disabled={pending}
                error={issues.overlapTokens ?? null}
                onChange={(overlapTokens) => {
                  change({ overlapTokens });
                }}
              />
            </div>
          </div>
          {strategyHelp(form.strategy) === null ? null : (
            <p className="text-small text-text-muted">{strategyHelp(form.strategy)}</p>
          )}
        </div>
        <div className="flex flex-col gap-2">
          <Switch
            label="리랭커 사용"
            checked={form.rerankerEnabled}
            disabled={pending || reranker.disabled}
            aria-describedby={rerankerNote === null ? undefined : rerankerNoteId}
            onChange={(rerankerEnabled) => {
              change({ rerankerEnabled });
            }}
          />
          {rerankerNote === null ? null : issues.reranker === undefined ? (
            <p id={rerankerNoteId} className="text-small text-text-muted">
              {rerankerNote}
            </p>
          ) : (
            <p id={rerankerNoteId} className="flex items-start gap-2 text-small text-danger">
              <span className="inline-flex shrink-0 pt-px">
                <Icon name="circle-x" size="14" />
              </span>
              <span>{rerankerNote}</span>
            </p>
          )}
        </div>
        <MinScoreField
          value={form.minScore}
          disabled={pending || entry.disabled}
          error={minScoreError}
          invalid={minScoreError !== null || issues.reranker !== undefined}
          rerankerNoteId={issues.reranker === undefined ? null : rerankerNoteId}
          onChange={(minScore) => {
            // 값이 남은 채 리랭커 서버가 없는 설치에서는 지우기만 받는다.
            if (entry.clearOnly && !isDeletionOf(minScore, form.minScore)) {
              return;
            }
            change({ minScore });
          }}
        />
        <div className="flex flex-col gap-2">
          <Switch
            label="LLM으로 내보내기 허용"
            checked={form.llmExportAllowed}
            disabled={pending}
            aria-describedby={llmExportHelpId}
            onChange={(llmExportAllowed) => {
              change({ llmExportAllowed });
            }}
          />
          <p id={llmExportHelpId} className="text-small text-text-muted">
            켜면 검색 평가의 LLM 판정이 이 지식베이스의 조각과 질의의 글을 설치 밖의 LLM으로 보낼 수
            있습니다. 끄면 새 판정을 시작할 수 없고 돌던 판정도 멈춥니다. 검색과 색인은
            그대로입니다.
          </p>
        </div>
        {chunkingEdited ? <ChunkingNotice knowledgeBase={knowledgeBase} /> : null}
        <div className="flex items-center gap-2">
          <Button type="submit" variant="primary" loading={pending} disabled={!editing.edited}>
            저장
          </Button>
          <Button
            variant="secondary"
            disabled={pending || !editing.edited}
            onClick={editing.onRevert}
          >
            되돌리기
          </Button>
        </div>
      </form>
    </section>
  );
}

export function KnowledgeBaseDetailView({
  knowledgeBase,
  settings,
  reindexPending,
  reindexFailure,
  onStartReindex,
  onAddGroups,
  onRemoveGroup,
  onDelete,
  historyInitiallyOpen,
}: KnowledgeBaseDetailViewProps) {
  const { installation } = knowledgeBase;
  const building = knowledgeBase.building !== null;
  const preparing = preparingCopyOf(knowledgeBase);
  // 재색인이 돌기 시작했으면(다른 곳에서 먼저 눌러 409 로 거절된 뒤 다음 읽기가 진행 줄을 세운 때처럼) 옛 실패는 맞지 않는다.
  const failure = building || reindexFailure === null ? null : describeFailure(reindexFailure);
  return (
    <>
      <div className="flex flex-col gap-3">
        <nav aria-label="경로" className="flex items-center gap-1 text-small text-text-muted">
          <Link href="/knowledge-bases" className="text-accent hover:text-text">
            지식베이스
          </Link>
          <span aria-hidden="true">/</span>
          <span aria-current="page" className="wrap-anywhere">
            {knowledgeBase.name}
          </span>
        </nav>
        <header className="flex flex-col gap-1">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-title wrap-anywhere">{knowledgeBase.name}</h1>
            {knowledgeBase.is_default ? <DefaultBadge /> : null}
          </div>
          {knowledgeBase.description === "" ? null : (
            <p className="text-body text-text-muted wrap-anywhere">{knowledgeBase.description}</p>
          )}
          <CopyUuid value={knowledgeBase.id} />
        </header>
      </div>

      <section aria-labelledby="kb-index" className={SECTION}>
        <h2 id="kb-index" className="text-body font-semibold">
          색인
        </h2>
        {failure === null ? null : (
          <FailureAlert
            title="재색인을 시작하지 못했습니다"
            message={failure.message}
            requestId={failure.requestId}
          />
        )}
        {preparing !== null ? (
          <PreparingNotice copy={preparing} />
        ) : building ? (
          <ReindexProgress knowledgeBase={knowledgeBase} />
        ) : (
          <IndexNotice
            knowledgeBase={knowledgeBase}
            pending={reindexPending}
            onStart={onStartReindex}
          />
        )}
        <dl className="m-0 flex flex-wrap rounded-l border border-border bg-bg-raised text-body max-wide:flex-col max-wide:py-1">
          <Fact term="현재 색인 버전">
            <Mono>{currentVersionText(knowledgeBase)}</Mono>
          </Fact>
          <Fact term="문서">
            <Mono>{count(knowledgeBase.document_count)}</Mono>
          </Fact>
          <Fact term="조각">
            <Mono>{count(knowledgeBase.chunk_count)}</Mono>
          </Fact>
          <Fact term="마지막 재색인">
            <LastReindex knowledgeBase={knowledgeBase} />
          </Fact>
        </dl>
        <ReindexHistory
          rows={reindexHistoryOf(knowledgeBase.index_versions)}
          initiallyOpen={historyInitiallyOpen}
        />
      </section>

      <section aria-labelledby="kb-groups" className={SECTION}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <h2 id="kb-groups" className="text-body font-semibold">
              든 그룹
            </h2>
            <span className="font-mono text-mono text-text-muted">
              {knowledgeBase.groups.length}
            </span>
          </div>
          <Button variant="secondary" onClick={onAddGroups}>
            그룹 넣기
          </Button>
        </div>
        {knowledgeBase.groups.length === 0 ? (
          <p className="text-body text-text-muted">든 그룹이 없습니다.</p>
        ) : (
          <ul
            aria-labelledby="kb-groups"
            className="m-0 flex list-none flex-col rounded-l border border-border bg-bg-raised p-0"
          >
            {knowledgeBase.groups.map((group) => (
              <li
                key={group.id}
                className="flex min-h-row items-center gap-4 border-b border-border px-4 py-1 last:border-b-0"
              >
                <span className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
                  <Link
                    href={`/groups/${group.id}`}
                    className="text-accent wrap-anywhere hover:text-text"
                  >
                    {group.name}
                  </Link>
                  {group.is_default ? <DefaultBadge /> : null}
                </span>
                <span className="text-small whitespace-nowrap text-text-muted">
                  문서 <Mono>{count(group.document_count)}</Mono>
                </span>
                <button
                  type="button"
                  aria-label={`${group.name} 그룹 빼기`}
                  onClick={() => {
                    onRemoveGroup(group);
                  }}
                  className="rounded-s border-0 bg-transparent px-2 py-1 text-body text-accent hover:bg-bg-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring"
                >
                  빼기
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <SettingsSection knowledgeBase={knowledgeBase} editing={settings} />

      <section aria-labelledby="kb-install" className={SECTION}>
        <h2 id="kb-install" className="text-body font-semibold">
          설치가 정하는 것
        </h2>
        <dl className="m-0 flex flex-col gap-2 text-body text-text-muted">
          <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
            <dt className="min-w-cell-min text-text-muted">임베딩 모델</dt>
            <dd className="m-0 wrap-anywhere">
              <Mono>{installation.embedding_model}</Mono> (
              <Mono>{String(installation.embedding_dimensions)}</Mono>차원)
            </dd>
          </div>
          <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
            <dt className="min-w-cell-min text-text-muted">리랭커 모델</dt>
            <dd className="m-0 wrap-anywhere">
              {installation.reranker_model === null ? (
                "설치에 리랭커 서버가 없습니다."
              ) : (
                <Mono>{installation.reranker_model}</Mono>
              )}
            </dd>
          </div>
        </dl>
        <p className="text-small text-text-muted">
          설치의 설정 파일이 정합니다. 바꾸려면 설정 파일을 고치고 서버를 다시 띄운 뒤 재색인합니다.
        </p>
      </section>

      <section
        aria-labelledby="kb-delete"
        className={`${SECTION} rounded-l border border-danger/40 p-4`}
      >
        <h2 id="kb-delete" className="text-body font-semibold">
          삭제
        </h2>
        <div>
          <Button variant="danger" disabled={knowledgeBase.is_default} onClick={onDelete}>
            지식베이스 삭제
          </Button>
        </div>
        <p className="text-small text-text-muted">
          {knowledgeBase.is_default
            ? "기본 지식베이스는 삭제할 수 없습니다. 지식베이스를 적지 않은 검색이 이 지식베이스를 씁니다."
            : "지식베이스와 그 조각을 지웁니다. 문서, 원본 파일, 그룹은 남습니다."}
        </p>
      </section>
    </>
  );
}
