// 평가 시작 창과 일정 창의 "끝나면 LLM으로 판정하기"(eval-screen 티켓 24, 그려 둔 보드 start, start-locked, sched, sched-new).
// 걸 수 없으면 잠기고 까닭이 보이며(읽는 중의 잠깐은 까닭 없이 잠긴다), 지식베이스가 허용하지 않을 때는 그 설정으로 가는
// 링크가 붙는다. 켜져 있는 칸은 걸 수 없어도 끌 수 있게 둔다.

import Link from "next/link";
import { useId } from "react";
import { judgeCheckboxHelp, type JudgeLock } from "../../format/evaluationJudgments";

interface JudgeCheckboxProps {
  readonly owner: "start" | "schedule";
  readonly lock: JudgeLock;
  /** 고른 지식베이스. 아직 고르지 않았으면 null 이다. */
  readonly knowledgeBase: { readonly id: string; readonly name: string } | null;
  /** 고른 평가 세트의 질의 수. */
  readonly queryCount: number;
  readonly checked: boolean;
  /** 요청이 가는 중이다. */
  readonly pending?: boolean;
  readonly onChange: (checked: boolean) => void;
}

export function JudgeCheckbox({
  owner,
  lock,
  knowledgeBase,
  queryCount,
  checked,
  pending = false,
  onChange,
}: JudgeCheckboxProps) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1">
      <label className="flex cursor-pointer items-start gap-2 text-body">
        <input
          type="checkbox"
          checked={checked}
          disabled={pending || (lock !== null && !checked)}
          aria-describedby={`${id}-help`}
          onChange={(event) => {
            onChange(event.currentTarget.checked);
          }}
          className="mt-1 shrink-0 accent-accent"
        />
        <span>끝나면 LLM으로 판정하기</span>
      </label>
      <p id={`${id}-help`} className="pl-6 text-small text-text-muted">
        {judgeCheckboxHelp(
          owner === "schedule" && checked ? "schedule_on" : owner,
          lock,
          knowledgeBase?.name ?? "지식베이스",
          queryCount,
        )}
        {lock === "not_allowed" && knowledgeBase !== null ? (
          <>
            {" "}
            <Link
              href={`/knowledge-bases/${knowledgeBase.id}`}
              className="text-accent underline hover:text-text"
            >
              지식베이스 설정으로
            </Link>
          </>
        ) : null}
      </p>
    </div>
  );
}
