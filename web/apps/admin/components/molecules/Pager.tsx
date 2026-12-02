// 쪽 넘기기(admin 명세 "화면", 보드 doc-list). 왼쪽에 걸러진 전체 수와 지금 보는 범위("1,284건 가운데 1–50"), 오른쪽에
// 이전과 다음 단추와 "1 / 26"이다. 서버는 쪽 번호가 아니라 "마지막으로 본 항목"으로 넘기므로 쪽 이동은 이 부품을 쓰는 쪽이
// 정한다. 이 부품은 단추를 누른 것만 알린다. 문서가 없으면 범위 대신 "0건"만 보인다.
import { Button } from "@rag-engine/ui";

interface PagerProps {
  /** 거른 전체 수. */
  readonly total: number;
  /** 지금 쪽에서 보이는 첫 문서의 차례(1부터). 문서가 없으면 0 이다. */
  readonly from: number;
  /** 지금 쪽에서 보이는 마지막 문서의 차례. 문서가 없으면 0 이다. */
  readonly to: number;
  readonly page: number;
  readonly pages: number;
  /** 새로 읽는 중이면 단추를 누를 수 없다. */
  readonly busy?: boolean;
  readonly onPrevious: () => void;
  readonly onNext: () => void;
}

const COUNT = new Intl.NumberFormat("ko-KR");

export function Pager({
  total,
  from,
  to,
  page,
  pages,
  busy = false,
  onPrevious,
  onNext,
}: PagerProps) {
  return (
    <nav aria-label="쪽 넘기기" className="flex flex-wrap items-center justify-between gap-3">
      <span className="text-small text-text-muted">
        {total === 0 ? (
          <>
            <span className="font-mono text-mono">0</span>건
          </>
        ) : (
          <>
            <span className="font-mono text-mono">{COUNT.format(total)}</span>건 가운데{" "}
            <span className="font-mono text-mono">
              {COUNT.format(from)}–{COUNT.format(to)}
            </span>
          </>
        )}
      </span>
      <div className="flex items-center gap-2">
        <Button variant="secondary" disabled={busy || page <= 1} onClick={onPrevious}>
          이전
        </Button>
        <span className="font-mono text-mono text-small">
          {page} / {Math.max(pages, 1)}
        </span>
        <Button variant="secondary" disabled={busy || page >= pages} onClick={onNext}>
          다음
        </Button>
      </div>
    </nav>
  );
}
