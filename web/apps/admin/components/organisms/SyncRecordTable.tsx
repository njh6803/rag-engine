// 한 원천의 동기화 기록 표(admin 명세 "화면", 그려 둔 보드 src-detail, src-running). 최근 것부터 한 줄씩이고 열은 시작 시각,
// 계기(일정, 손으로), 상태, 더함, 바꿈, 지움, 건너뜀, 실패, 걸린 시간이다. 건너뜀과 실패는 사유별 개수의 합이다.
//
// 아직 끝나지 않은 줄은 지움 자리에 "아직"을 보인다(지움은 목록을 끝까지 본 뒤에 반영한다). 걸린 시간 자리에는 지금까지 지난
// 시간("12분째")이 선다. 실패한 줄 아래에는 실패의 까닭을 사람의 말로 한 줄 더 보인다. 취소한 기록의 까닭은 "취소됨" 배지가
// 말하므로 따로 적지 않는다.
import { Icon } from "@rag-engine/ui";
import type { SyncRecord } from "../../api/sources";
import { messageOfCode } from "../../api/failure/messages";
import { recordStateOf, sumOf, type RecordState } from "../../format/sources";
import { count, duration, elapsed, monthDayTime } from "../../format/time";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { StateBadge, type BadgeState } from "../molecules/StateBadge";

const HEAD = "h-row whitespace-nowrap px-3 text-small font-medium text-text-muted";
const NUMBER = "px-3 text-right";

const BADGE_OF = {
  queued: "queued",
  running: "syncing",
  cancelling: "cancelling",
  succeeded: "succeeded",
  failed: "failed",
  cancelled: "cancelled",
  not_started: "not_started",
} as const satisfies Record<RecordState, BadgeState>;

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

/** 걸린 시간. 끝난 기록은 시작부터 끝까지, 도는 기록은 지금까지, 시작하지 못했으면 빈칸이다. */
function spentOf(record: SyncRecord, now: Date): string {
  if (record.started_at === null) {
    return "";
  }
  const started = new Date(record.started_at).getTime();
  if (record.finished_at !== null) {
    return duration(new Date(record.finished_at).getTime() - started);
  }
  return elapsed(now.getTime() - started);
}

/** 실패한 기록의 까닭. 취소한 기록이거나 코드가 없으면 null 이다. */
function reasonOf(record: SyncRecord): string | null {
  if (record.status !== "failed" || record.failure_code === "sync_cancelled") {
    return null;
  }
  const known = record.failure_code === null ? null : messageOfCode(record.failure_code);
  return known ?? "동기화하지 못했습니다.";
}

function RecordRow({ record, now }: { readonly record: SyncRecord; readonly now: Date }) {
  const active = record.status === "queued" || record.status === "running";
  const reason = reasonOf(record);
  const skipped = sumOf(record.skipped) + sumOf(record.not_accepted);
  return (
    <>
      <tr className={reason === null ? "border-b border-border last:border-b-0" : ""}>
        <td className="h-row px-3">{monthDayTime(record.started_at ?? record.created_at)}</td>
        <td className="px-3 font-sans text-table">
          {record.trigger === "schedule" ? "일정" : "손으로"}
        </td>
        <td className="px-3">
          <StateBadge state={BADGE_OF[recordStateOf(record)]} />
        </td>
        <td className={NUMBER}>{count(record.added)}</td>
        <td className={NUMBER}>{count(record.updated)}</td>
        <td className={NUMBER}>{active ? "아직" : count(record.deleted)}</td>
        <td className={NUMBER}>{count(skipped)}</td>
        <td className={NUMBER}>{count(sumOf(record.failed))}</td>
        <td className={`${NUMBER} whitespace-nowrap`}>{spentOf(record, now)}</td>
      </tr>
      {reason === null ? null : (
        <tr className="border-b border-border last:border-b-0">
          <td colSpan={9} className="px-3 pb-3 font-sans text-table">
            <span className="flex items-center gap-2 text-danger">
              <Icon name="circle-x" size="16" />
              {reason}
            </span>
          </td>
        </tr>
      )}
    </>
  );
}

interface SyncRecordTableProps {
  readonly records: readonly SyncRecord[];
  readonly now: Date;
}

export function SyncRecordTable({ records, now }: SyncRecordTableProps) {
  return (
    <ScrollRegion label="동기화 기록 표">
      <table aria-label="동기화 기록" className="w-full border-collapse text-table">
        <thead>
          <tr className="border-b border-border bg-bg">
            <Head>시작 시각</Head>
            <Head>계기</Head>
            <Head>상태</Head>
            <Head right>더함</Head>
            <Head right>바꿈</Head>
            <Head right>지움</Head>
            <Head right>건너뜀</Head>
            <Head right>실패</Head>
            <Head right>걸린 시간</Head>
          </tr>
        </thead>
        <tbody className="font-mono text-mono">
          {records.map((record) => (
            <RecordRow key={record.id} record={record} now={now} />
          ))}
        </tbody>
      </table>
    </ScrollRegion>
  );
}
