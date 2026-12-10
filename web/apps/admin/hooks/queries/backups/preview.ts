"use client";

// 일정 미리 보기 훅(backup-upgrade 명세 "화면", 티켓 14). 일정을 정하는 동안 다음 실행 세 번을 서버에서 받아 온다. 창이 열릴 때
// 이미 있는 표현식은 기다리지 않고 바로 묻고, 그 뒤 고친 표현식은 입력이 멈춘 뒤 잠깐(300밀리초) 기다렸다가 한 번 묻는다. 기다리는
// 동안과 답을 기다리는 동안에는 앞 표현식의 답을 보이지 않고 "불러오는 중"으로 돌려준다. 다섯 칸이 아니면 서버에 묻지 않고 칸
// 수를 알리고, 서버가 `invalid_schedule` 로 거절하면 그 글을 돌려준다. 요청 함수는 받아서 쓰고, 이 훅이 다시 그려져 함수가
// 바뀌어도 같은 표현식을 다시 묻지 않는다.

import { useEffect, useRef, useState } from "react";
import type { BackupSchedulePreview } from "../../../api/backups";
import { RequestFailure } from "../../../api/failure";
import { fieldCountMessage } from "../../../format/backupSchedule";
import { useDebouncedValue } from "../../useDebouncedValue";

/** 입력이 멈춘 것으로 보는 시간. */
export const PREVIEW_DELAY_MS = 300;

export type SchedulePreviewState =
  /** 아직 적은 것이 없다. */
  | { readonly kind: "idle" }
  /** 묻기 전이거나 답을 기다린다. */
  | { readonly kind: "loading" }
  /** 지금보다 뒤의 실행 시각 셋(UTC)과 시간대 이름. */
  | { readonly kind: "ready"; readonly runs: readonly string[]; readonly timezone: string }
  /** 표현식이 맞지 않다. 칸 수를 알리는 글이거나 서버가 쓴 글이다. */
  | { readonly kind: "rejected"; readonly message: string }
  /** 서버에 닿지 못했거나 그 밖의 이유로 받지 못했다. */
  | { readonly kind: "failed"; readonly failure: unknown };

const IDLE: SchedulePreviewState = { kind: "idle" };
const LOADING: SchedulePreviewState = { kind: "loading" };

/** 서버가 `invalid_schedule` 로 거절했으면 그 글이고, 아니면 null 이다. */
function rejectionOf(cause: unknown): string | null {
  if (!(cause instanceof RequestFailure)) {
    return null;
  }
  const issue = cause.issues.find(
    (candidate) => candidate.type === "invalid_schedule" && candidate.loc.includes("schedule"),
  );
  return issue === undefined ? null : issue.msg;
}

export function useSchedulePreview(
  expression: string,
  preview: (expression: string) => Promise<BackupSchedulePreview>,
): SchedulePreviewState {
  const settled = useDebouncedValue(expression.trim(), PREVIEW_DELAY_MS);
  const countMessage = fieldCountMessage(settled);
  const blocked = settled === "" || countMessage !== null;
  const [answer, setAnswer] = useState<{
    readonly of: string;
    readonly state: SchedulePreviewState;
  } | null>(null);
  // 요청 함수는 다시 그릴 때마다 새로 만들어질 수 있어 따로 쥔다. 표현식이 바뀔 때만 묻는다.
  const latest = useRef(preview);
  useEffect(() => {
    latest.current = preview;
  });

  useEffect(() => {
    if (blocked) {
      return undefined;
    }
    let current = true;
    latest.current(settled).then(
      (value) => {
        if (current) {
          setAnswer({
            of: settled,
            state: { kind: "ready", runs: value.next_runs, timezone: value.timezone },
          });
        }
      },
      (cause: unknown) => {
        if (current) {
          const message = rejectionOf(cause);
          setAnswer({
            of: settled,
            state:
              message === null ? { kind: "failed", failure: cause } : { kind: "rejected", message },
          });
        }
      },
    );
    return () => {
      current = false;
    };
  }, [settled, blocked]);

  // 입력이 멈추기 전에는 멈춘 값의 답이 이미 와 있어도 지금 표현식의 답이 아니다. 멈춘 값이 비어 있어도 지금 입력이 있으면
  // 칸을 막 채우기 시작한 때이므로 비었다고 보이지 않고 불러오는 중으로 돌려준다.
  const current = expression.trim();
  if (current !== settled) {
    return current === "" ? IDLE : LOADING;
  }
  if (settled === "") {
    return IDLE;
  }
  if (countMessage !== null) {
    return { kind: "rejected", message: countMessage };
  }
  return answer !== null && answer.of === settled ? answer.state : LOADING;
}
