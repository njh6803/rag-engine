// 평가 결과 탭 위의 "확인 필요" 상자(eval-screen 명세 "일정과 알림", 그려 둔 보드 eval, eval-m, eval-round-failed, 티켓 20).
// 항목마다 한 줄이고, 항목이 없으면 상자를 그리지 않는다. 닫는 단추는 없다(원인이 없어지면 서버가 항목을 내지 않는다).

import { useId } from "react";
import type { EvaluationAttention } from "../../api/evaluations/schedules";
import { count } from "../../format/time";
import { attentionKey, EvaluationAttentionRow } from "../molecules/EvaluationAttentionRow";

export function EvaluationAttentionBox({
  items,
}: {
  readonly items: readonly EvaluationAttention[];
}) {
  const id = useId();
  if (items.length === 0) {
    return null;
  }
  return (
    <section aria-labelledby={id} className="rounded-l border border-border bg-bg-raised">
      <div className="flex items-center gap-2 px-4 py-3">
        <h2 id={id} className="text-body font-semibold">
          확인 필요
        </h2>
        <span className="text-small text-text-muted">{`${count(items.length)}건`}</span>
      </div>
      <ul className="m-0 list-none p-0">
        {items.map((item) => (
          <li
            key={attentionKey(item)}
            className="flex items-start gap-3 border-t border-border px-4 py-3"
          >
            <EvaluationAttentionRow item={item} place="evaluations" />
          </li>
        ))}
      </ul>
    </section>
  );
}
