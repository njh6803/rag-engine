"use client";

// 평가 세트의 생성, 이름과 설명의 수정, 삭제의 흐름(eval-screen 티켓 07). 목록 화면과 세트 화면이 함께 쓴다. 쓰기 요청은 창마다
// 하나씩 보내고, 실패는 창 안에 보인다.

import { useEffect, useState } from "react";
import {
  createEvaluationSet,
  deleteEvaluationSet,
  type EvaluationSet,
  readEvaluationSet,
  type SetFields,
  updateEvaluationSet,
} from "../../api/evaluations";
import { RequestFailure } from "../../api/failure";
import { goTo } from "../../api/session";
import { setCheck, setIssuesOf, type SetIssues } from "../../format/evaluationForms";
import { useEvaluationAction } from "../../hooks/queries/evaluations";
import {
  EvaluationSetDeleteDialog,
  EvaluationSetFormDialog,
} from "../organisms/EvaluationSetDialogs";
import { useDeletionBlock } from "./useDeletionBlock";

const EMPTY: SetFields = { name: "", description: "" };

/** 빈 평가 세트의 생성 창. 만들면 그 세트의 화면으로 간다. */
export function EvaluationSetCreate({ onClose }: { readonly onClose: () => void }) {
  const action = useEvaluationAction();
  const [value, setValue] = useState<SetFields>(EMPTY);
  const [issues, setIssues] = useState<SetIssues>({});

  const submit = (): void => {
    // 생성은 되풀이하면 같은 이름이 겹쳐 거절당한다. 제출 이벤트가 겹쳐 와도 하나만 보낸다.
    if (action.pending) {
      return;
    }
    const blank = setCheck(value);
    if (blank !== null) {
      setIssues(blank);
      return;
    }
    setIssues({});
    void action
      .run(() => createEvaluationSet({ name: value.name.trim(), description: value.description }))
      .then((result) => {
        if ("value" in result) {
          goTo(`/evaluations/sets/${result.value.id}`);
        } else {
          setIssues(setIssuesOf(result));
        }
      });
  };

  return (
    <EvaluationSetFormDialog
      mode="create"
      value={value}
      onChange={(next) => {
        setValue(next);
        setIssues({});
      }}
      issues={issues}
      pending={action.pending}
      failure={action.failure}
      onSubmit={submit}
      onClose={onClose}
    />
  );
}

interface RenameProps {
  readonly set: EvaluationSet;
  readonly onSaved: () => void;
  readonly onClose: () => void;
}

export function EvaluationSetRename({ set, onSaved, onClose }: RenameProps) {
  const action = useEvaluationAction();
  // 창을 연 때의 값이다. 화면은 세트를 30초마다 다시 읽어 `set` 이 창을 연 사이에도 바뀐다.
  const [opened] = useState<SetFields>(() => ({ name: set.name, description: set.description }));
  const [value, setValue] = useState<SetFields>(opened);
  const [issues, setIssues] = useState<SetIssues>({});

  const submit = (): void => {
    if (action.pending) {
      return;
    }
    const blank = setCheck(value);
    if (blank !== null) {
      setIssues(blank);
      return;
    }
    setIssues({});
    // 이 창에서 고친 칸만 보낸다. 다른 운영자가 그사이 고친 다른 칸을 덮어쓰지 않게 하려는 것이다.
    const name = value.name.trim();
    const changes = {
      ...(name === opened.name ? {} : { name }),
      ...(value.description === opened.description ? {} : { description: value.description }),
    };
    if (Object.keys(changes).length === 0) {
      onClose();
      return;
    }
    void action
      .run(() => updateEvaluationSet(set.id, changes))
      .then((result) => {
        if ("value" in result) {
          onSaved();
        } else {
          setIssues(setIssuesOf(result));
        }
      });
  };

  return (
    <EvaluationSetFormDialog
      mode="edit"
      value={value}
      onChange={(next) => {
        setValue(next);
        setIssues({});
      }}
      issues={issues}
      pending={action.pending}
      failure={action.failure}
      onSubmit={submit}
      onClose={onClose}
    />
  );
}

interface RemoveProps {
  readonly id: string;
  readonly name: string;
  readonly queryCount: number;
  readonly onDeleted: () => void;
  /** 창을 연 사이 다른 곳에서 삭제됐다. 뒤 화면이 다시 읽게 한다. 다시 그려도 바뀌지 않는 함수를 넘긴다. */
  readonly onGone?: (() => void) | undefined;
  readonly onClose: () => void;
}

export function EvaluationSetRemove({
  id,
  name,
  queryCount,
  onDeleted,
  onGone,
  onClose,
}: RemoveProps) {
  const action = useEvaluationAction();
  const { facts, blocked, confirm } = useDeletionBlock(
    "set",
    id,
    () => readEvaluationSet(id),
    action.reset,
  );
  const error = facts.failure?.error;
  const readFailure = error instanceof RequestFailure ? error : null;
  const gone = readFailure?.problem?.code === "evaluation_set_not_found";
  useEffect(() => {
    if (gone) {
      onGone?.();
    }
  }, [gone, onGone]);
  if (confirm !== null) {
    return confirm;
  }
  return (
    <EvaluationSetDeleteDialog
      id={id}
      name={name}
      queryCount={queryCount}
      runs={facts.data?.evaluation_runs_to_delete ?? null}
      schedules={facts.data?.evaluation_schedules_to_delete ?? null}
      blocked={blocked}
      readFailure={readFailure}
      pending={action.pending}
      failure={action.failure}
      onConfirm={() => {
        if (action.pending) {
          return;
        }
        void action
          .run(() => deleteEvaluationSet(id))
          .then((result) => {
            if ("value" in result) {
              onDeleted();
              return;
            }
            // 그사이 평가가 시작됐을 수 있다. 막는 평가를 다시 읽는다.
            facts.refresh();
          });
      }}
      onClose={onClose}
    />
  );
}
