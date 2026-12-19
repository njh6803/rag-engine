"use client";

// 지식베이스 하나의 본문(group-kb 명세 "화면", 그려 둔 보드 kb-page, kb-reindex, kb-default). 경로 줄, 제목과 "기본" 표지와 설명과
// UUID, 색인(재색인 경고나 진행 줄, 현재 색인 버전과 문서와 조각의 수), 든 그룹, 설정, 설치가 정하는 것이 위에서 아래로 한 열로
// 선다. 설정 절은 이 티켓에서는 읽기만 한다(고치는 칸은 티켓 07이 연다). 그룹을 넣고 빼는 단추(티켓 08, 09)와 삭제 절(티켓 10)도
// 그 일을 짓는 티켓이 더한다.
//
// 이 부품은 서버 요청을 모른다. 재색인 시작은 처리기로 받고, 요청이 가는 중인지와 실패는 화면(pages)이 내려 준다.
import { Button, Icon, Progress } from "@rag-engine/ui";
import Link from "next/link";
import { describeFailure, type RequestFailure } from "../../api/failure";
import type { KnowledgeBaseDetail } from "../../api/knowledgeBases";
import { rebuildingText } from "../../format/dashboard";
import {
  currentVersionText,
  minScoreText,
  reindexWarningText,
  strategyHelp,
  strategyLabel,
} from "../../format/knowledgeBases";
import { count } from "../../format/time";
import { DefaultBadge } from "../atoms/DefaultBadge";
import { CopyUuid } from "../molecules/CopyUuid";
import { FailureAlert } from "../molecules/FailureAlert";

interface KnowledgeBaseDetailViewProps {
  readonly knowledgeBase: KnowledgeBaseDetail;
  /** 재색인 시작 요청이 가는 중이다. 이 동안 단추를 누를 수 없다. */
  readonly reindexPending: boolean;
  /** 마지막 재색인 시작 요청의 실패. 없으면 null 이다. */
  readonly reindexFailure: RequestFailure | null;
  readonly onStartReindex: () => void;
}

const SECTION = "flex flex-col gap-3";

function Mono({ children }: { readonly children: string }) {
  return <span className="font-mono text-mono">{children}</span>;
}

/** 색인 절의 숫자 한 칸. */
function Fact({ term, children }: { readonly term: string; readonly children: string }) {
  return (
    <div className="flex min-w-cell-min flex-1 flex-col gap-1 border-border px-4 py-3 border-r last:border-r-0">
      <dt className="text-small text-text-muted">{term}</dt>
      <dd className="font-mono text-mono">{children}</dd>
    </div>
  );
}

/** 재색인이 필요하다는 경고와 "재색인 시작" 단추. 재색인이 돌고 있으면 서지 않는다(진행 줄이 선다). */
function ReindexWarning({
  knowledgeBase,
  pending,
  onStart,
}: {
  readonly knowledgeBase: KnowledgeBaseDetail;
  readonly pending: boolean;
  readonly onStart: () => void;
}) {
  const text = reindexWarningText(knowledgeBase);
  if (text === null) {
    return null;
  }
  return (
    <div
      role="status"
      className="flex flex-wrap items-start gap-3 rounded-l border border-warning/45 bg-bg-raised px-4 py-3"
    >
      <span className="mt-1 inline-flex text-warning">
        <Icon name="triangle-alert" size="16" label="경고" />
      </span>
      <div className="flex min-w-cell-max flex-1 flex-col gap-1">
        <span className="text-body font-semibold">다시 색인해야 합니다</span>
        <span className="text-small text-text-muted">{text}</span>
      </div>
      <div className="shrink-0 self-center">
        <Button variant="secondary" disabled={pending} onClick={onStart}>
          재색인 시작
        </Button>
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

/** 설정 절의 한 줄. 설정은 이 티켓에서 읽기만 한다. */
function SettingRow({ term, children }: { readonly term: string; readonly children: string }) {
  return (
    <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
      <dt className="min-w-cell-min text-text-muted">{term}</dt>
      <dd className="m-0 wrap-anywhere">{children}</dd>
    </div>
  );
}

export function KnowledgeBaseDetailView({
  knowledgeBase,
  reindexPending,
  reindexFailure,
  onStartReindex,
}: KnowledgeBaseDetailViewProps) {
  const { settings, installation } = knowledgeBase;
  const strategyNote = strategyHelp(settings.chunking.strategy);
  const building = knowledgeBase.building !== null;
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
        {building ? (
          <ReindexProgress knowledgeBase={knowledgeBase} />
        ) : (
          <ReindexWarning
            knowledgeBase={knowledgeBase}
            pending={reindexPending}
            onStart={onStartReindex}
          />
        )}
        <dl className="m-0 flex flex-wrap rounded-l border border-border bg-bg-raised text-body">
          <Fact term="현재 색인 버전">{currentVersionText(knowledgeBase)}</Fact>
          <Fact term="문서">{count(knowledgeBase.document_count)}</Fact>
          <Fact term="조각">{count(knowledgeBase.chunk_count)}</Fact>
        </dl>
      </section>

      <section aria-labelledby="kb-groups" className={SECTION}>
        <div className="flex items-center gap-2">
          <h2 id="kb-groups" className="text-body font-semibold">
            든 그룹
          </h2>
          <span className="font-mono text-mono text-text-muted">{knowledgeBase.groups.length}</span>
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
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="kb-settings" className={`${SECTION} max-w-panel`}>
        <div className="flex flex-col gap-1">
          <h2 id="kb-settings" className="text-body font-semibold">
            설정
          </h2>
          <p className="text-small text-text-muted">청킹을 바꾸면 재색인해야 합니다.</p>
        </div>
        <dl className="m-0 flex flex-col gap-2 text-body">
          <SettingRow term="청킹 전략">{strategyLabel(settings.chunking.strategy)}</SettingRow>
          <SettingRow term="조각 최대 크기">{`${count(settings.chunking.max_tokens)} 토큰`}</SettingRow>
          <SettingRow term="겹침">{`${count(settings.chunking.overlap_tokens)} 토큰`}</SettingRow>
          <SettingRow term="리랭커 사용">{settings.reranker_enabled ? "켜짐" : "꺼짐"}</SettingRow>
          <SettingRow term="최소 점수 기본값">{minScoreText(settings.min_score)}</SettingRow>
        </dl>
        {strategyNote === null ? null : (
          <p className="text-small text-text-muted">{strategyNote}</p>
        )}
      </section>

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
    </>
  );
}
