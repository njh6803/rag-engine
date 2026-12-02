// 원천 목록의 표(admin 명세 "화면", 그려 둔 보드 src-list). 열은 이름, 종류, 상태, 일정, 마지막 동기화, 다음 실행, 문서다.
// 원천 하나가 한 줄이고 이름은 그 원천의 화면으로 가는 링크다. 밀어 넣는 원천은 동기화가 없어 상태, 일정, 마지막 동기화, 다음
// 실행 자리에 "동기화 없음"과 "없음"이 선다. 지운 원천은 일정부터 다음 실행까지를 하나로 합쳐 지운 날과 복구 단추를 보인다.
//
// 이 부품은 서버 요청을 모른다. 복구는 처리기로 받고, 지금 시각(돌고 있는 동기화가 몇 분째인지 셀 때 쓴다)도 props 로 받는다.
import Link from "next/link";
import { Button } from "@rag-engine/ui";
import type { Source } from "../../api/sources";
import { describeSchedule } from "../../format/schedule";
import { sourceKindLabel, sourceStateOf, type SourceState } from "../../format/sources";
import { count, elapsed, monthDayTime } from "../../format/time";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { StateBadge } from "../molecules/StateBadge";

const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted";
const CELL = "px-3";

function Head({
  children,
  right = false,
}: {
  readonly children: string;
  readonly right?: boolean;
}) {
  return (
    <th scope="col" className={`${HEAD} ${right ? "text-right" : "text-left"}`}>
      {children}
    </th>
  );
}

function Muted({ children }: { readonly children: string }) {
  return <span className="text-text-muted">{children}</span>;
}

/** 원천의 상태 칸. 지우거나 복구하는 중이면 배지 아래에 남은 문서 수를 든다. */
function StateCell({ state }: { readonly state: SourceState }) {
  switch (state.kind) {
    case "deleting":
    case "restoring":
      return (
        <div className="flex flex-col items-start gap-1">
          <StateBadge state={state.kind} />
          <span className="text-small text-text-muted">남은 문서 {count(state.remaining)}건</span>
        </div>
      );
    case "deleted":
      return <StateBadge state="deleted" />;
    case "push":
      return <Muted>동기화 없음</Muted>;
    case "syncing":
      return <StateBadge state={state.cancelling ? "cancelling" : "syncing"} />;
    case "paused":
      return <StateBadge state="paused" />;
    case "failed":
      return <StateBadge state="failed" />;
    case "cancelled":
      return <StateBadge state="cancelled" />;
    case "not_started":
      return <StateBadge state="not_started" />;
    case "done":
      return <StateBadge state="succeeded" />;
    case "never":
      return <Muted>동기화 전</Muted>;
  }
}

function ScheduleCell({ source }: { readonly source: Source }) {
  const schedule = describeSchedule(source.schedule);
  if (schedule === null) {
    return <Muted>없음</Muted>;
  }
  return schedule.raw ? (
    <span className="font-mono text-mono">{schedule.text}</span>
  ) : (
    schedule.text
  );
}

function LastSyncCell({ source, now }: { readonly source: Source; readonly now: Date }) {
  const last = source.last_sync;
  if (last === null) {
    return <Muted>없음</Muted>;
  }
  if (last.status === "queued") {
    return <span className="text-small text-text-muted">대기 중</span>;
  }
  if (last.status === "running" && last.started_at !== null) {
    const spent = elapsed(now.getTime() - new Date(last.started_at).getTime());
    return <span className="text-small text-text-muted">{spent} 동기화 중</span>;
  }
  return (
    <span className="font-mono text-mono text-text-muted">
      {monthDayTime(last.started_at ?? last.created_at)}
    </span>
  );
}

function NextRunCell({ source }: { readonly source: Source }) {
  return source.next_run_at === null ? (
    <Muted>없음</Muted>
  ) : (
    <span className="font-mono text-mono text-text-muted">{monthDayTime(source.next_run_at)}</span>
  );
}

function DocumentsCell({ source }: { readonly source: Source }) {
  return <span className="font-mono text-mono">{count(source.documents.total)}</span>;
}

interface SourceRowProps {
  readonly source: Source;
  readonly now: Date;
  /** 복구 요청이 가는 동안 참이다. */
  readonly busy: boolean;
  readonly onRestore: (name: string) => void;
}

function SourceRow({ source, now, busy, onRestore }: SourceRowProps) {
  const state = sourceStateOf(source);
  const deleted = state.kind === "deleted";
  const dim = deleted ? "text-text-muted" : "";
  return (
    <tr className="border-b border-border last:border-b-0">
      <td className={`h-row ${CELL}`}>
        <Link
          href={`/sources/${encodeURIComponent(source.name)}`}
          className={`font-mono text-mono text-accent hover:text-text ${dim}`}
        >
          {source.name}
        </Link>
      </td>
      <td className={`${CELL} whitespace-nowrap ${dim}`}>{sourceKindLabel(source)}</td>
      <td className={CELL}>
        <StateCell state={state} />
      </td>
      {deleted ? (
        <td colSpan={3} className={`${CELL} py-1`}>
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-small text-text-muted">
              {source.deleted_at === null ? "" : monthDayTime(source.deleted_at).slice(0, 5)}에
              지웠습니다. 보관 기간 안에는 복구할 수 있습니다.
            </span>
            <Button
              variant="secondary"
              aria-label={`${source.name} 복구`}
              disabled={busy}
              onClick={() => {
                onRestore(source.name);
              }}
            >
              복구
            </Button>
          </div>
        </td>
      ) : (
        <>
          <td className={`${CELL} whitespace-nowrap`}>
            <ScheduleCell source={source} />
          </td>
          <td className={CELL}>
            <LastSyncCell source={source} now={now} />
          </td>
          <td className={CELL}>
            <NextRunCell source={source} />
          </td>
        </>
      )}
      <td className={`${CELL} text-right ${dim}`}>
        <DocumentsCell source={source} />
      </td>
    </tr>
  );
}

interface SourceTableProps {
  readonly sources: readonly Source[];
  readonly now: Date;
  readonly restoring: boolean;
  readonly onRestore: (name: string) => void;
}

export function SourceTable({ sources, now, restoring, onRestore }: SourceTableProps) {
  return (
    <ScrollRegion label="원천 표">
      <table aria-label="원천" className="w-full border-collapse text-table">
        <thead>
          <tr className="border-b border-border bg-bg">
            <Head>이름</Head>
            <Head>종류</Head>
            <Head>상태</Head>
            <Head>일정</Head>
            <Head>마지막 동기화</Head>
            <Head>다음 실행</Head>
            <Head right>문서</Head>
          </tr>
        </thead>
        <tbody>
          {sources.map((source) => (
            <SourceRow
              key={source.name}
              source={source}
              now={now}
              busy={restoring}
              onRestore={onRestore}
            />
          ))}
        </tbody>
      </table>
    </ScrollRegion>
  );
}
