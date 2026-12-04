// 대시보드의 숫자 카드들(admin 명세 "화면", 그려 둔 보드 dash, dash-m). 문서, 조각, 수집 대기, 실패, 최근 검색 지연이다. 수집 대기와
// 실패는 문서 화면으로 가는 링크이고, 0 이면 링크 없이 숫자만 선다. 검색이 한 건도 없으면 지연 자리에 "최근 24시간 검색 없음"을 쓴다.
// 이 부품은 서버 요청을 모른다.
import { Card, Icon } from "@rag-engine/ui";
import Link from "next/link";
import type { Dashboard } from "../../api/dashboard";
import { milliseconds, waitingCount } from "../../format/dashboard";
import { count } from "../../format/time";

const BIG = "text-title font-semibold";

function Label({ children }: { readonly children: string }) {
  return <span className="text-small text-text-muted">{children}</span>;
}

interface LinkedCountProps {
  readonly value: number;
  readonly label: string;
  readonly danger?: boolean;
}

/** 문서 화면으로 가는 숫자. 0 이면 링크 없이 숫자만 둔다. */
function LinkedCount({ value, label, danger = false }: LinkedCountProps) {
  if (value === 0) {
    return <span className={`${BIG} font-mono`}>0</span>;
  }
  return (
    <Link
      href="/documents"
      aria-label={label}
      className={`${BIG} flex items-center gap-1 ${danger ? "text-danger" : "text-accent hover:text-text"}`}
    >
      {danger ? <Icon name="circle-x" size="20" /> : null}
      {count(value)}
    </Link>
  );
}

function Latency({ latency }: { readonly latency: Dashboard["search_latency"] }) {
  if (latency.count === 0 || latency.p50_ms === null || latency.p95_ms === null) {
    return (
      <span className="text-body text-text-muted">최근 {latency.window_hours}시간 검색 없음</span>
    );
  }
  return (
    <>
      <div className="flex flex-wrap items-center gap-4">
        <span>
          <span className={`${BIG} font-mono`}>{milliseconds(latency.p50_ms)}</span>{" "}
          <span className="text-small text-text-muted">가운데값</span>
        </span>
        <span>
          <span className={`${BIG} font-mono`}>{milliseconds(latency.p95_ms)}</span>{" "}
          <span className="text-small text-text-muted">느린 쪽</span>
        </span>
      </div>
      <span className="text-small text-text-muted">
        최근 {latency.window_hours}시간, 검색 {count(latency.count)}건
      </span>
    </>
  );
}

export function DashboardNumbers({ dashboard }: { readonly dashboard: Dashboard }) {
  const waiting = waitingCount(dashboard.documents);
  const failed = dashboard.documents.failed;
  return (
    <section aria-label="숫자" className="grid grid-cols-2 gap-3 wide:grid-cols-6">
      <Card padding="4">
        <Label>문서</Label>
        <span className={`${BIG} font-mono`}>{count(dashboard.documents.total)}</span>
      </Card>
      <Card padding="4">
        <Label>조각</Label>
        <span className={`${BIG} font-mono`}>{count(dashboard.chunks)}</span>
      </Card>
      <Card padding="4">
        <Label>수집 대기</Label>
        <LinkedCount value={waiting} label={`수집 대기 문서 ${count(waiting)} 건 보기`} />
      </Card>
      <Card padding="4">
        <Label>실패</Label>
        <LinkedCount value={failed} label={`실패한 문서 ${count(failed)} 건 보기`} danger />
      </Card>
      <div className="col-span-2 flex flex-col">
        <Card padding="4">
          <Label>최근 검색 지연</Label>
          <Latency latency={dashboard.search_latency} />
        </Card>
      </div>
    </section>
  );
}
