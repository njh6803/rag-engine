// 설명 목록(`<dl>`)의 한 줄. 왼쪽에 이름이 같은 폭으로 서고 오른쪽에 값이 선다(평가 일정 창과 짝 화면의 일정 구역).
import type { ReactNode } from "react";

export function TermRow({
  term,
  children,
}: {
  readonly term: string;
  readonly children: ReactNode;
}) {
  return (
    <div className="flex gap-6">
      <dt className="min-w-label-min shrink-0 text-text-muted">{term}</dt>
      <dd className="m-0 flex min-w-0 flex-wrap items-baseline gap-2 wrap-anywhere">{children}</dd>
    </div>
  );
}
