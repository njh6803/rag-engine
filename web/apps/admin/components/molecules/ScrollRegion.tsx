// 표를 감싸는 가로로 밀리는 영역. 표가 칸의 폭보다 넓으면(좁은 화면) 이 영역 안에서 가로로 밀린다. 밀리는 영역은 키보드로 닿아야
// 하므로(axe 의 scrollable-region-focusable) 포커스를 받고, 이름 있는 영역(`region`)으로 알린다. 모서리와 테두리는 카드와 같다.
// `relative` 는 표 안의 `sr-only`(절대 위치) 칸이 영역 밖의 문서 폭을 넓히지 않게 하려는 것이다. 위치를 정한 조상이 없으면 그
// 칸의 기준이 문서라, 표의 오른쪽 끝에 선 칸이 좁은 폭에서 문서를 가로로 밀었다(계정 표의 빈 열 머리, 티켓 11).
import type { ReactNode } from "react";

interface ScrollRegionProps {
  /** 영역의 이름. 화면 읽기 프로그램이 이 이름으로 읽는다. */
  readonly label: string;
  readonly children: ReactNode;
}

export function ScrollRegion({ label, children }: ScrollRegionProps) {
  return (
    <div
      role="region"
      aria-label={label}
      tabIndex={0}
      className="relative overflow-x-auto rounded-l border border-border bg-bg-raised focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring"
    >
      {children}
    </div>
  );
}
