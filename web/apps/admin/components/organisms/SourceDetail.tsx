// 원천 하나의 화면 본문(admin 명세 "화면", 그려 둔 보드 src-detail, src-running, src-paused, src-deleted, src-settings). 위에서
// 아래로 원천 목록으로 돌아가는 링크, 머리(이름, 상태 배지, 문장 한 줄, 동작 단추들), 설정 요약, 진행 카드(지우거나 복구하거나
// 그룹을 옮기는 중)와 알림 하나(지운 원천, 일시 중지, 도는 동기화 가운데 해당하는 것), 탭 둘(동기화 기록, 설정), 탭의 본문이다. 설정을 고칠 수 있는 원천(지우지
// 않은 가져오는 원천)에만 탭이 서고, 설정 탭에서는 요약과 알림 대신 설정 양식(`settings`)이 선다.
//
// 이 부품은 서버 요청을 모른다. 동작은 처리기로 받고, 누를 수 있는지는 원천의 값에서 정한다. 지우거나 복구하거나 옮기는 작업이 도는
// 동안에는 지우기와 복구만 막힌다(서버도 동기화 요청과 일시 중지에서는 그 작업을 막지 않는다). 동기화가 대기 중이거나 돌고 있으면 지금
// 동기화가 막히고 취소가 선다.
import { Alert, Button, Card, Progress } from "@rag-engine/ui";
import Link from "next/link";
import type { ReactNode } from "react";
import type { Source, SyncRecord } from "../../api/sources";
import { describeSchedule } from "../../format/schedule";
import {
  activeOf,
  changeLineOf,
  folderOf,
  recordStateOf,
  sourceStateOf,
} from "../../format/sources";
import { clock, count, duration, monthDayTime } from "../../format/time";
import { StateBadge, type BadgeState } from "../molecules/StateBadge";
import { ScreenHeader } from "../molecules/ScreenHeader";
import { SyncProgress } from "../molecules/SyncProgress";
import { SourceFacts } from "./SourceFacts";
import { SourceMenu } from "./SourceMenu";
import { SyncRecordTable } from "./SyncRecordTable";

/** 지울 수 없는 원천. 기본으로 있는 원천이다. */
const PROTECTED = ["default", "upload"] as const;

export interface SourceDetailHandlers {
  readonly onSync: () => void;
  readonly onCancel: () => void;
  readonly onPause: () => void;
  readonly onResume: () => void;
  readonly onDelete: () => void;
  readonly onRestore: () => void;
}

interface SourceDetailProps {
  readonly source: Source;
  /** 그 원천의 동기화 기록. 아직 읽지 못했으면 null 이다. */
  readonly records: readonly SyncRecord[] | null;
  /** 마지막으로 읽은 때. 돌고 있는 동기화가 얼마나 지났는지 세는 기준이다. */
  readonly now: Date;
  /** 일시 중지·다시 시작·복구 요청이 가는 동안 참이다. */
  readonly pending: boolean;
  readonly handlers: SourceDetailHandlers;
  /** 지금 탭. 기본은 동기화 기록이다. */
  readonly tab?: SourceTab;
  /** 설정 탭의 본문. 요청을 아는 쪽이 만들어 넘긴다. */
  readonly settings?: ReactNode;
}

/** 원천 화면의 탭. 탭마다 주소가 따로 있다(`/sources/<이름>` 과 `/sources/<이름>/settings`). */
export type SourceTab = "records" | "settings";

function Mono({ children }: { readonly children: string }) {
  return <span className="font-mono text-mono">{children}</span>;
}

/** 머리의 배지가 보이는 상태. 상태가 없으면(밀어 넣는 원천 따위) null 이다. */
function badgeOf(source: Source): BadgeState | null {
  const state = sourceStateOf(source);
  switch (state.kind) {
    case "deleting":
    case "restoring":
    case "paused":
    case "failed":
    case "cancelled":
    case "not_started":
      return state.kind;
    case "deleted":
      return "deleted";
    case "syncing":
      return state.cancelling ? "cancelling" : "syncing";
    case "done":
      return "succeeded";
    case "push":
    case "never":
      return null;
  }
}

function sentenceOf(source: Source): string {
  if (source.kind === "push") {
    return "다른 시스템이나 사람이 보내 준 문서를 담는 원천입니다. 서버가 읽어 오는 일정은 없습니다.";
  }
  const schedule = describeSchedule(source.schedule);
  const folder = folderOf(source);
  const where = folder === null ? "원천에서" : `폴더 ${folder}에서`;
  return schedule === null
    ? `일정이 없어 지금 동기화를 눌러야 ${where} 문서를 읽어 옵니다.`
    : `서버가 ${schedule.phrase} ${where} 문서를 읽어 옵니다.`;
}

/** 대기 중이거나 도는 동기화의 알림 카드. */
function ActiveSync({ record, now }: { readonly record: SyncRecord; readonly now: Date }) {
  const cancelling = recordStateOf(record) === "cancelling";
  const queued = record.status === "queued";
  const how = record.trigger === "schedule" ? "일정으로" : "손으로";
  const title = cancelling
    ? "취소하는 중입니다"
    : queued
      ? "동기화를 기다리는 중입니다"
      : "동기화 중입니다";
  const spent =
    record.started_at === null
      ? null
      : duration(now.getTime() - new Date(record.started_at).getTime());
  return (
    <Card padding="4">
      <div className="flex flex-col gap-3">
        <h2 className="text-body font-semibold">{title}</h2>
        {queued || record.started_at === null ? (
          <p className="text-body">
            <Mono>{clock(record.created_at)}</Mono>에 {how} 요청했습니다. 작업자가 시작하기를
            기다립니다.
          </p>
        ) : (
          <p className="text-body">
            <Mono>{clock(record.started_at)}</Mono>에 {how} 시작했고 {spent} 지났습니다.
          </p>
        )}
        {queued ? null : <SyncProgress record={record} />}
        <p className="text-small text-text-muted">
          지금까지 더함 {count(record.added)}, 바꿈 {count(record.updated)}입니다. 지움은 목록을
          끝까지 본 뒤에 반영합니다. 동기화 중에는 지금 동기화를 다시 누를 수 없습니다.
        </p>
      </div>
    </Card>
  );
}

/** 지우거나 복구하거나 그룹을 옮기는 작업의 진행 카드. */
function ChangeCard({ line }: { readonly line: string }) {
  return (
    <Card padding="4">
      <div className="flex flex-col gap-2">
        <Progress value={null} label={line} />
        <p className="text-small text-text-muted">
          문서를 옮기는 일은 서버의 작업자가 뒤에서 합니다. 끝나면 이 알림이 사라집니다.
        </p>
      </div>
    </Card>
  );
}

/** 이 원천에서 지금 알릴 것. 도는 작업의 진행 카드가 먼저고, 그 뒤에 원천의 상태 알림 하나가 선다. */
function Notice({ source, now }: { readonly source: Source; readonly now: Date }) {
  const line = changeLineOf(source);
  return (
    <>
      {line === null ? null : <ChangeCard line={line} />}
      <StateNotice source={source} now={now} />
    </>
  );
}

/** 원천의 상태를 알리는 알림 하나. 지우거나 복구하는 동안에는 진행 카드가 대신하므로 비운다. */
function StateNotice({ source, now }: { readonly source: Source; readonly now: Date }) {
  const state = sourceStateOf(source);
  if (state.kind === "deleting" || state.kind === "restoring") {
    return null;
  }
  if (state.kind === "deleted") {
    return (
      <Alert tone="info" title="지운 원천입니다">
        {source.deleted_at === null
          ? ""
          : `${monthDayTime(source.deleted_at).slice(0, 5)}에 지웠습니다. `}
        보관 기간 안에는 복구할 수 있고, 그 뒤에는 문서와 함께 완전히 지웁니다.
      </Alert>
    );
  }
  const running = activeOf(source.last_sync);
  if (running !== null) {
    return <ActiveSync record={running} now={now} />;
  }
  if (state.kind === "paused") {
    return (
      <Alert tone="warning" title="일시 중지된 원천입니다">
        일정이 와도 동기화를 시작하지 않고, 이 원천의 문서 {count(source.documents.total)}건은
        검색에 그대로 나옵니다. 다시 시작하면 놓친 회차는 돌리지 않고 다음 일정을 기다립니다.
      </Alert>
    );
  }
  return null;
}

interface ActionsProps {
  readonly source: Source;
  readonly pending: boolean;
  readonly handlers: SourceDetailHandlers;
}

function Actions({ source, pending, handlers }: ActionsProps) {
  const changing = source.change !== null;
  const deleted = source.deleted_at !== null;
  const running = activeOf(source.last_sync);
  const active = running !== null;
  const pull = source.kind === "pull";
  if (deleted) {
    return (
      <Button variant="primary" disabled={changing} loading={pending} onClick={handlers.onRestore}>
        복구
      </Button>
    );
  }
  const removable = !PROTECTED.some((name) => name === source.name);
  return (
    <div className="flex flex-wrap items-center gap-2">
      {pull ? (
        <>
          <Button variant="primary" disabled={active} onClick={handlers.onSync}>
            지금 동기화
          </Button>
          {running === null ? null : (
            <Button
              variant="secondary"
              disabled={recordStateOf(running) === "cancelling"}
              onClick={handlers.onCancel}
            >
              동기화 취소
            </Button>
          )}
          {source.paused === true ? (
            <Button variant="secondary" loading={pending} onClick={handlers.onResume}>
              다시 시작
            </Button>
          ) : (
            <Button variant="secondary" loading={pending} onClick={handlers.onPause}>
              일시 중지
            </Button>
          )}
        </>
      ) : null}
      {removable ? (
        <SourceMenu name={source.name} disabled={changing} onDelete={handlers.onDelete} />
      ) : null}
    </div>
  );
}

/** 설정을 고칠 수 있는 원천인가. 지우지 않은 가져오는 원천이다. */
export function isEditable(source: Source): boolean {
  return source.kind === "pull" && source.deleted_at === null;
}

/** 원천 화면의 두 탭. 지금 탭은 `aria-current` 이고 밑줄이 선다. 탭마다 주소가 따로라 링크다. */
function Tabs({ name, tab }: { readonly name: string; readonly tab: SourceTab }) {
  const base = `/sources/${encodeURIComponent(name)}`;
  const item = (href: string, current: boolean, label: string) => (
    <Link
      href={href}
      aria-current={current ? "page" : undefined}
      className={`-mb-px flex h-control items-center border-b-2 px-1 text-body focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring ${current ? "border-accent font-medium text-text" : "border-transparent text-text-muted hover:text-text"}`}
    >
      {label}
    </Link>
  );
  return (
    <nav aria-label="원천 보기" className="flex gap-4 border-b border-border">
      {item(base, tab === "records", "동기화 기록")}
      {item(`${base}/settings`, tab === "settings", "설정")}
    </nav>
  );
}

export function SourceDetail({
  source,
  records,
  now,
  pending,
  handlers,
  tab = "records",
  settings = null,
}: SourceDetailProps) {
  const badge = badgeOf(source);
  const editable = isEditable(source);
  // 설정 탭은 고칠 수 있는 원천에만 선다. 고칠 수 없는 원천의 설정 주소를 열면 요약과 알림만 보이고 그 까닭을 알린다.
  const showSettings = tab === "settings" && editable;
  const locked = tab === "settings" && !editable;
  return (
    <>
      <div className="flex flex-col gap-3">
        <Link
          href="/sources"
          className="flex w-fit items-center gap-1 text-body text-accent hover:text-text"
        >
          원천 목록
        </Link>
        <ScreenHeader
          title={source.name}
          description={sentenceOf(source)}
          action={<Actions source={source} pending={pending} handlers={handlers} />}
        />
        {badge === null ? null : <StateBadge state={badge} />}
      </div>
      {showSettings ? null : (
        <>
          <SourceFacts source={source} />
          <Notice source={source} now={now} />
        </>
      )}
      {editable ? <Tabs name={source.name} tab={showSettings ? "settings" : "records"} /> : null}
      {locked ? (
        <p className="text-body text-text-muted">
          이 원천은 설정을 고칠 수 없습니다. 밀어 넣는 원천이거나 지운 원천입니다.
        </p>
      ) : null}
      {showSettings ? settings : null}
      {source.kind === "pull" && !showSettings && !locked ? (
        <section className="flex flex-col gap-3" aria-labelledby="records-title">
          <h2 id="records-title" className={editable ? "sr-only" : "text-body font-semibold"}>
            동기화 기록
          </h2>
          {records === null ? (
            <Progress value={null} label="동기화 기록을 읽는 중" />
          ) : records.length === 0 ? (
            <p className="text-body text-text-muted">아직 동기화한 적이 없습니다.</p>
          ) : (
            <SyncRecordTable records={records} now={now} />
          )}
        </section>
      ) : null}
    </>
  );
}
