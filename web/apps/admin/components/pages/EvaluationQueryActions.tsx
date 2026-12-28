"use client";

// 질의의 추가·수정·삭제의 흐름(eval-screen 티켓 07). 창을 열 때 원천의 목록을 읽고, 문체를 고르지 않은 동안 서버의 추정을
// 보인다. 저장이 거절되면 창 안의 그 칸에 알린다.

import { useState } from "react";
import {
  createEvaluationQuery,
  deleteEvaluationQuery,
  type EvaluationQuery,
  updateEvaluationQuery,
} from "../../api/evaluations";
import {
  bodyOf,
  formOf,
  type QueryForm,
  type QueryIssues,
  queryCheck,
  queryIssuesOf,
} from "../../format/evaluationForms";
import { useEvaluationAction, useStylePreview } from "../../hooks/queries/evaluations";
import { useSources } from "../../hooks/queries/sources";
import { EvaluationQueryDialog } from "../organisms/EvaluationQueryDialog";
import { EvaluationQueryDeleteDialog } from "../organisms/EvaluationSetDialogs";

interface EditorProps {
  readonly setId: string;
  /** 고칠 질의. 추가면 null 이다. */
  readonly query: EvaluationQuery | null;
  readonly onSaved: () => void;
  readonly onClose: () => void;
}

export function EvaluationQueryEditor({ setId, query, onSaved, onClose }: EditorProps) {
  const action = useEvaluationAction();
  const sources = useSources();
  // 삭제한 원천의 문서를 새 기대 근거로 적으면 저장이 거절되어 선택지에 내지 않는다. 기대 근거가 지금 고른 원천은 그 덩어리의
  // 선택지에 창이 남긴다.
  const names = (sources.data ?? [])
    .filter((source) => source.deleted_at === null)
    .map((source) => source.name);
  const [value, setValue] = useState<QueryForm>(() => formOf(query));
  const [issues, setIssues] = useState<QueryIssues>({});
  const estimate = useStylePreview(value.query, value.style === null);

  const submit = (): void => {
    if (action.pending) {
      return;
    }
    const blank = queryCheck(value, names);
    if (blank !== null) {
      setIssues(blank);
      return;
    }
    setIssues({});
    const body = bodyOf(value, names);
    void action
      .run(() =>
        query === null
          ? createEvaluationQuery(setId, body)
          : updateEvaluationQuery(setId, query.id, body),
      )
      .then((result) => {
        if ("value" in result) {
          onSaved();
        } else {
          setIssues(queryIssuesOf(value, result));
        }
      });
  };

  return (
    <EvaluationQueryDialog
      mode={query === null ? "create" : "edit"}
      value={value}
      onChange={(next) => {
        setValue(next);
        setIssues({});
      }}
      sources={names}
      sourcesError={sources.failure?.error ?? null}
      estimate={estimate}
      issues={issues}
      pending={action.pending}
      failure={action.failure}
      onSubmit={submit}
      onClose={onClose}
    />
  );
}

interface RemoveProps {
  readonly setId: string;
  readonly query: EvaluationQuery;
  readonly onDeleted: () => void;
  readonly onClose: () => void;
}

export function EvaluationQueryRemove({ setId, query, onDeleted, onClose }: RemoveProps) {
  const action = useEvaluationAction();
  return (
    <EvaluationQueryDeleteDialog
      query={query.query}
      pending={action.pending}
      failure={action.failure}
      onConfirm={() => {
        if (action.pending) {
          return;
        }
        void action
          .run(() => deleteEvaluationQuery(setId, query.id))
          .then((result) => {
            if ("value" in result) {
              onDeleted();
            }
          });
      }}
      onClose={onClose}
    />
  );
}
