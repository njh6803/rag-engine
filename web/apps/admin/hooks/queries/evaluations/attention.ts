// "확인 필요"(일정으로 돈 평가의 떨어짐과 실패)의 읽기(eval-screen 명세 "일정과 알림", 티켓 20). 메뉴의 경고 세모는 어느
// 화면에나 있으므로 화면의 틀(`AdminScreen`)이 읽고, 목록을 보이는 화면에는 문맥으로 내려 준다. 틀은 평소에는 화면을 열 때 한
// 번만 읽고, 목록을 보이는 화면(첫 화면, 짝 화면)만 30초마다 읽는다. 대시보드는 자기 응답에 같은 항목이 실려 와서 틀이 따로
// 읽지 않고, 대시보드가 알려 준 것으로 세모를 정한다. 읽기가 실패하면 목록을 보이는 화면은 알리고, 세모는 그 화면에서 앞서
// 읽은 값을 따른다(그 화면에서 읽은 적이 없으면 서지 않는다).

import { createContext, useContext } from "react";
import {
  type EvaluationAttention,
  readEvaluationAttention,
} from "../../../api/evaluations/schedules";
import { type PolledRead, usePolledRead } from "../../usePolledRead";

export type AttentionRead = PolledRead<readonly EvaluationAttention[]>;

export function useAttentionRead({
  enabled,
  watch,
}: {
  /** 거짓이면 읽지 않는다. 계정을 읽기 전이다. */
  readonly enabled: boolean;
  /** 참이면 30초마다 읽는다. */
  readonly watch: boolean;
}): AttentionRead {
  return usePolledRead(["evaluation-attention"], readEvaluationAttention, {
    enabled,
    manual: !watch,
  });
}

export const AttentionContext = createContext<AttentionRead | null>(null);

/**
 * 다시 읽는 함수만 내려 주는 문맥. 목록은 보이지 않지만 항목을 없앨 수 있는 화면(평가 실행, 지식베이스 목록)이 쓴다. 함수는
 * 바뀌지 않아, 틀이 다시 그려져도 이 문맥을 쓰는 화면은 다시 그려지지 않는다.
 */
export const AttentionRefreshContext = createContext<(() => void) | null>(null);

/** 틀이 읽은 "확인 필요"를 다시 읽는 함수. `AdminScreen` 안에서만 부른다. */
export function useAttentionRefresh(): () => void {
  const refresh = useContext(AttentionRefreshContext);
  if (refresh === null) {
    throw new Error("useAttentionRefresh 은 AdminScreen 안에서만 쓴다");
  }
  return refresh;
}

/** 항목이 있는지를 틀에 알리는 문맥. 자기 응답에 항목이 실려 오는 화면(대시보드)이 쓴다. 함수는 바뀌지 않는다. */
export const AttentionReportContext = createContext<((present: boolean) => void) | null>(null);

/** 틀에 "확인 필요"가 있는지를 알리는 함수. `attention="reported"` 인 `AdminScreen` 안에서만 부른다. */
export function useAttentionReport(): (present: boolean) => void {
  const report = useContext(AttentionReportContext);
  if (report === null) {
    throw new Error("useAttentionReport 은 AdminScreen 안에서만 쓴다");
  }
  return report;
}

/** 틀이 읽은 "확인 필요". `AdminScreen` 안에서만 부른다. */
export function useEvaluationAttention(): AttentionRead {
  const read = useContext(AttentionContext);
  if (read === null) {
    throw new Error("useEvaluationAttention 은 AdminScreen 안에서만 쓴다");
  }
  return read;
}
