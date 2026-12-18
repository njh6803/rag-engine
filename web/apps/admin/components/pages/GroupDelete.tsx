"use client";

// 그룹 삭제의 순서(group-kb 명세 "그룹"의 화면 동작, 티켓 05). 삭제를 누르면 먼저 그룹 하나를 읽어 남은 것을 센다. 남은 것이 있으면
// 거부 창(화면 27), 없으면 확인 창(화면 28)을 띄운다. 확인 창을 연 뒤에 문서가 들어와 서버가 409 `group_not_empty` 로 답하면
// 확인 창을 닫고 그 응답의 수로 거부 창을 띄운다. 창을 연 사이 그룹이 삭제됐으면(404) "이 그룹이 삭제되었습니다" 를 창 안에 보인다.
// 목록 화면과 그룹 하나 화면이 같은 순서를 쓴다.

import { useEffect, useState } from "react";
import { RequestFailure, unreachable } from "../../api/failure";
import {
  deleteGroup,
  GroupNotEmptyFailure,
  type GroupRemaining,
  hasRemaining,
  readGroup,
  remainingOf,
} from "../../api/groups";
import { issuesOf } from "../../format/groups";
import { useGroupAction } from "../../hooks/queries/groups";
import {
  GroupCheckingDialog,
  GroupConfirmDialog,
  GroupDeniedDialog,
} from "../organisms/GroupDialogs";

type Step =
  | { readonly kind: "checking"; readonly failure: RequestFailure | null }
  | { readonly kind: "denied"; readonly remaining: GroupRemaining }
  | { readonly kind: "confirm" };

interface GroupDeleteProps {
  readonly id: string;
  readonly name: string;
  /** 지웠다. 쓰는 쪽이 아래 화면을 서버에서 다시 읽거나 목록으로 옮긴다. */
  readonly onDeleted: () => void;
  readonly onClose: () => void;
}

export function GroupDelete({ id, name, onDeleted, onClose }: GroupDeleteProps) {
  const [step, setStep] = useState<Step>({ kind: "checking", failure: null });
  const action = useGroupAction();

  useEffect(() => {
    let current = true;
    readGroup(id).then(
      (group) => {
        if (current) {
          const remaining = remainingOf(group);
          setStep(hasRemaining(remaining) ? { kind: "denied", remaining } : { kind: "confirm" });
        }
      },
      (error: unknown) => {
        if (current) {
          setStep({
            kind: "checking",
            failure: error instanceof RequestFailure ? error : unreachable(error),
          });
        }
      },
    );
    return () => {
      current = false;
    };
  }, [id]);

  if (step.kind === "checking") {
    return (
      <GroupCheckingDialog
        name={name}
        failure={step.failure}
        message={step.failure === null ? undefined : issuesOf(step.failure).rest}
        onClose={onClose}
      />
    );
  }
  if (step.kind === "denied") {
    return (
      <GroupDeniedDialog
        name={name}
        remaining={step.remaining}
        documentsHref={`/documents?group=${id}`}
        onClose={onClose}
      />
    );
  }
  const confirm = (): void => {
    void action
      .run(() => deleteGroup(id))
      .then((result) => {
        if ("value" in result) {
          onDeleted();
        } else if (result instanceof GroupNotEmptyFailure) {
          setStep({ kind: "denied", remaining: result.remaining });
        }
      });
  };
  return (
    <GroupConfirmDialog
      name={name}
      pending={action.pending}
      failure={action.failure}
      message={action.failure === null ? undefined : issuesOf(action.failure).rest}
      onConfirm={confirm}
      onClose={onClose}
    />
  );
}
