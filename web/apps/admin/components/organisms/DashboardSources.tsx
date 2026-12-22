// 대시보드의 원천 표(admin 명세 "화면", 그려 둔 보드 dash). 열은 이름, 종류, 마지막 동기화, 다음 실행이다. 원천 목록 화면의 표를
// 줄인 것이다. 이름은 그 원천의 화면으로 가는 링크이고, 밀어 넣는 원천은 동기화가 없어 "일정 없음"이 선다. 이 부품은 서버 요청을
// 모르고 지금 시각(몇 분째인지 셀 때 쓴다)을 props 로 받는다.
import Link from "next/link";
import type { Source } from "../../api/sources";
import { recordStateOf, sourceKindLabel } from "../../format/sources";
import { elapsed, monthDayTime } from "../../format/time";
import { type BadgeState, StateBadge } from "../molecules/StateBadge";
import { ScrollRegion } from "../molecules/ScrollRegion";

const HEAD = "h-row whitespace-nowrap px-3 text-left text-small font-medium text-text-muted";
const CELL = "px-3";

function Muted({ children }: { readonly children: string }) {
  return <span className="text-text-muted">{children}</span>;
}

function LastSyncCell({ source, now }: { readonly source: Source; readonly now: Date }) {
  if (source.kind === "push") {
    return <Muted>일정 없음</Muted>;
  }
  // 그룹을 옮기는 작업은 원천의 상태를 바꾸지 않아 아래의 동기화 상태가 그대로 보인다.
  if (source.change !== null && source.change.kind !== "move_group") {
    return <StateBadge state={source.change.kind === "delete" ? "deleting" : "restoring"} />;
  }
  const last = source.last_sync;
  if (last === null) {
    return <Muted>동기화 전</Muted>;
  }
  const state = recordStateOf(last);
  if (state === "queued") {
    return <StateBadge state="queued" />;
  }
  if (state === "running" || state === "cancelling") {
    const spent =
      last.started_at === null
        ? null
        : elapsed(now.getTime() - new Date(last.started_at).getTime());
    return (
      <div className="flex items-center gap-2">
        <StateBadge state={state === "running" ? "syncing" : "cancelling"} />
        {spent === null ? null : <span className="text-small text-text-muted">{spent}</span>}
      </div>
    );
  }
  const badge: BadgeState = state;
  return (
    <div className="flex items-center gap-2">
      <StateBadge state={badge} />
      <span className="font-mono text-mono text-text-muted">
        {monthDayTime(last.started_at ?? last.created_at)}
      </span>
    </div>
  );
}

function NextRunCell({ source }: { readonly source: Source }) {
  if (source.paused === true) {
    return <StateBadge state="paused" />;
  }
  if (source.next_run_at === null) {
    return <Muted>일정 없음</Muted>;
  }
  return (
    <span className="font-mono text-mono text-text-muted">{monthDayTime(source.next_run_at)}</span>
  );
}

interface DashboardSourcesProps {
  readonly sources: readonly Source[];
  readonly now: Date;
}

export function DashboardSources({ sources, now }: DashboardSourcesProps) {
  return (
    <section aria-labelledby="dashboard-sources" className="flex min-w-0 flex-col gap-2">
      <h2 id="dashboard-sources" className="text-body font-semibold">
        원천
      </h2>
      {sources.length === 0 ? (
        <p className="text-body text-text-muted">아직 원천이 없습니다.</p>
      ) : (
        <ScrollRegion label="원천 표">
          <table aria-label="원천" className="w-full border-collapse text-table">
            <thead>
              <tr className="border-b border-border bg-bg">
                <th scope="col" className={HEAD}>
                  이름
                </th>
                <th scope="col" className={HEAD}>
                  종류
                </th>
                <th scope="col" className={HEAD}>
                  마지막 동기화
                </th>
                <th scope="col" className={HEAD}>
                  다음 실행
                </th>
              </tr>
            </thead>
            <tbody>
              {sources.map((source) => (
                <tr key={source.name} className="border-b border-border last:border-b-0">
                  <td className={`h-row ${CELL}`}>
                    <Link
                      href={`/sources/${encodeURIComponent(source.name)}`}
                      className="font-mono text-mono text-accent hover:text-text"
                    >
                      {source.name}
                    </Link>
                  </td>
                  <td className={`${CELL} whitespace-nowrap`}>{sourceKindLabel(source)}</td>
                  <td className={CELL}>
                    <LastSyncCell source={source} now={now} />
                  </td>
                  <td className={CELL}>
                    <NextRunCell source={source} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollRegion>
      )}
    </section>
  );
}
