// 목록의 한 토막을 넘기는 줄(admin 명세 "화면", 보드 doc-view). 왼쪽에 지금 보는 범위와 전체 수("39–43 / 86"), 오른쪽에 이전과
// 다음 단추다. 문서 하나의 화면에서 조각 목록과 파싱 결과의 블록이 각자 이 줄을 쓴다. 쪽 번호가 아니라 범위를 보이는 점이
// `Pager` 와 다르다. 이 부품은 누른 것만 알리고, 어디부터 읽을지는 쓰는 쪽이 정한다.
import { Button } from "@rag-engine/ui";

interface RangeNavProps {
  /** 줄의 이름. 한 화면에 이 줄이 둘이라 이름으로 가른다. */
  readonly label: string;
  /** 지금 토막의 첫 항목의 번호(1부터). */
  readonly from: number;
  /** 지금 토막의 마지막 항목의 번호. */
  readonly to: number;
  readonly total: number;
  readonly canPrevious: boolean;
  readonly canNext: boolean;
  /** 새로 읽는 중이면 단추를 누를 수 없다. */
  readonly busy?: boolean;
  readonly onPrevious: () => void;
  readonly onNext: () => void;
}

const COUNT = new Intl.NumberFormat("ko-KR");

export function RangeNav({
  label,
  from,
  to,
  total,
  canPrevious,
  canNext,
  busy = false,
  onPrevious,
  onNext,
}: RangeNavProps) {
  return (
    <nav aria-label={label} className="flex items-center justify-between gap-2">
      <span className="text-small text-text-muted">
        <span className="font-mono text-mono">
          {COUNT.format(from)}–{COUNT.format(to)}
        </span>{" "}
        / {COUNT.format(total)}
      </span>
      <div className="flex items-center gap-2">
        <Button variant="secondary" disabled={busy || !canPrevious} onClick={onPrevious}>
          이전
        </Button>
        <Button variant="secondary" disabled={busy || !canNext} onClick={onNext}>
          다음
        </Button>
      </div>
    </nav>
  );
}
