// "확인 필요" 상자의 평가 한 줄(eval-screen 명세 "일정과 알림", 그려 둔 보드 eval, eval-round-failed, dash, dash-m, 티켓 20).
// 평가 화면의 상자와 대시보드의 상자가 함께 쓴다. 좁은 폭에서는 링크가 글 아래에, 넓은 폭에서는 글 오른쪽에 선다. 문장 속의
// 시각과 지표 값은 고정폭이다.

import { Icon } from "@rag-engine/ui";
import Link from "next/link";
import type { EvaluationAttention } from "../../api/evaluations/schedules";
import {
  attentionBody,
  type AttentionPlace,
  attentionLink,
  attentionTitle,
} from "../../format/evaluationSchedules";

const LINK =
  "text-body font-medium text-primary underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring";

/** 시각(`12-23 04:00`)과 소수(`0.854`). `split` 이 나눈 홀수 자리가 이것이다. */
const NUMBERS = /(\d{2}-\d{2} \d{2}:\d{2}|\d+\.\d+)/;

export function EvaluationAttentionRow({
  item,
  place,
}: {
  readonly item: EvaluationAttention;
  readonly place: AttentionPlace;
}) {
  const link = attentionLink(item);
  // 본문은 지식베이스 이름으로 시작한다. 이름 속의 소수("v1.5")는 고정폭으로 가르지 않게 떼어 둔다.
  const name = item.knowledge_base_name;
  const rest = attentionBody(item, place).slice(name.length);
  return (
    <>
      <span className="mt-1 inline-flex text-warning">
        <Icon name="triangle-alert" size="16" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-2 wide:flex-row wide:items-center wide:gap-3">
        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="text-body font-semibold wrap-anywhere">
            <span className="sr-only">경고: </span>
            {attentionTitle(item)}
          </span>
          <span className="text-small text-text-muted">
            {name}
            {rest.split(NUMBERS).map((part, index) =>
              index % 2 === 1 ? (
                // 문장 안의 조각이라 자리가 곧 정체다.
                <span key={index} className="font-mono text-mono">
                  {part}
                </span>
              ) : (
                part
              ),
            )}
          </span>
        </div>
        <div className="shrink-0 self-start wide:self-center">
          <Link href={link.href} className={`${LINK} whitespace-nowrap`}>
            {link.text}
          </Link>
        </div>
      </div>
    </>
  );
}

/** 항목을 가리키는 키. 한 실행에 떨어짐과 실패가 함께 서는 일은 없지만 갈래를 더해 겹치지 않게 한다. */
export function attentionKey(item: EvaluationAttention): string {
  return `${item.kind}-${item.run_id}`;
}
