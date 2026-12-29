"use client";

// 평가 세트를 CSV 로 올리는 흐름(eval-screen 티켓 08). 첫 화면(새 세트, 줄의 "CSV 다시 올리기")과 세트 화면이 함께 쓴다. 올리는
// 창에서 시작해, 저장하지 않았으면 그 까닭의 창, 저장했으면 "올렸습니다" 창을 보인다. 요청은 한 번에 하나만 간다.

import { useState } from "react";
import {
  CsvInvalidFailure,
  FileUnreadableFailure,
  importEvaluationQueries,
  importEvaluationSet,
  type ImportMode,
  mayHaveSaved,
  type ImportResult,
  type SetFields,
  TooManyQueriesFailure,
} from "../../api/evaluations";
import type { RequestFailure } from "../../api/failure";
import { CSV_MAX_BYTES } from "../../format/evaluationCsv";
import { setCheck, setIssuesOf, type SetIssues } from "../../format/evaluationForms";
import { useEvaluationAction, useMaxQueries } from "../../hooks/queries/evaluations";
import {
  CsvDoneDialog,
  CsvRejectedDialog,
  CsvUploadDialog,
  type CsvRejection,
  type CsvTarget,
} from "../organisms/EvaluationCsvDialogs";

const EMPTY: SetFields = { name: "", description: "" };
const NO_FILE = "올릴 CSV 파일을 고르세요.";

/** 어디에 올리는가. 새 세트거나 있는 세트다. */
export type CsvDestination =
  | { readonly kind: "new" }
  | {
      readonly kind: "again";
      readonly id: string;
      readonly name: string;
      readonly queryCount: number;
    };

/** 저장하지 않은 까닭을 따로 보이는 창이 있는 실패면 그 까닭이다. */
function rejectionOf(failure: RequestFailure): CsvRejection | null {
  if (failure instanceof CsvInvalidFailure) {
    return {
      kind: "lines",
      lines: failure.lineErrors,
      errorCount: failure.errorCount,
      badLineCount: failure.badLineCount,
    };
  }
  if (failure instanceof TooManyQueriesFailure) {
    return { kind: "too-many", maxQueries: failure.maxQueries, excess: failure.excess };
  }
  if (failure instanceof FileUnreadableFailure) {
    return { kind: "unreadable" };
  }
  switch (failure.problem?.code) {
    case "csv_not_decodable":
      return { kind: "not-decodable" };
    case "upload_too_large":
      return { kind: "too-large" };
    default:
      return null;
  }
}

interface Props {
  readonly destination: CsvDestination;
  /** 올리지 않고 닫았다. */
  readonly onClose: () => void;
  /** 저장한 뒤 "닫기"를 눌렀다. 저장한 세트의 UUID 를 받는다. */
  readonly onDone: (setId: string) => void;
  /** 저장한 뒤 "확인 필요 보기"를 눌렀다. */
  readonly onShowNeedsCheck: (setId: string) => void;
  /** 저장됐는지 모른다(`mayHaveSaved`). 아래 화면이 다시 읽는다. */
  readonly onUncertain: () => void;
}

export function EvaluationCsvUpload({
  destination,
  onClose,
  onDone,
  onShowNeedsCheck,
  onUncertain,
}: Props) {
  const action = useEvaluationAction();
  const maxQueries = useMaxQueries();
  const [file, setFile] = useState<File | null>(null);
  const [fileIssue, setFileIssue] = useState<string | null>(null);
  const [fields, setFields] = useState<SetFields>(EMPTY);
  const [issues, setIssues] = useState<SetIssues>({});
  const [mode, setMode] = useState<ImportMode>("replace");
  const [rejection, setRejection] = useState<CsvRejection | null>(null);
  const [failure, setFailure] = useState<RequestFailure | null>(null);
  const [result, setResult] = useState<ImportResult | null>(null);

  const refused = (found: RequestFailure): void => {
    const shown = rejectionOf(found);
    setRejection(shown);
    if (shown !== null) {
      return;
    }
    if (mayHaveSaved(found)) {
      onUncertain();
    }
    // 이름과 설명이 틀린 것은 그 칸에 알리고, 그 밖의 실패는 창 위에 알린다.
    const named = destination.kind === "new" ? setIssuesOf(found) : {};
    if (named.name !== undefined || named.description !== undefined) {
      setIssues(named);
    } else {
      setFailure(found);
    }
  };

  const submit = (): void => {
    // 덧붙이기를 되풀이하면 질의가 두 번 들어간다. 제출이 겹쳐 와도 하나만 보낸다.
    if (action.pending) {
      return;
    }
    if (destination.kind === "new") {
      const blank = setCheck(fields);
      if (blank !== null) {
        setIssues(blank);
        return;
      }
    }
    if (file === null) {
      setFileIssue(NO_FILE);
      return;
    }
    setIssues({});
    setFailure(null);
    // 서버도 같은 크기에서 거절하지만, 관리 포트의 프록시는 11MiB 를 넘는 몸에 오류 코드가 없는 413 을 낸다
    // (`deploy/standalone/proxy/site.conf`). 그 답에 기대지 않도록 화면이 먼저 거절하고 보내지 않는다.
    if (file.size > CSV_MAX_BYTES) {
      setRejection({ kind: "too-large" });
      return;
    }
    void action
      .run(() =>
        destination.kind === "new"
          ? importEvaluationSet({ name: fields.name.trim(), description: fields.description }, file)
          : importEvaluationQueries(destination.id, mode, file),
      )
      .then((outcome) => {
        if ("value" in outcome) {
          setResult(outcome.value);
        } else {
          refused(outcome);
        }
      });
  };

  const pick = (picked: File): void => {
    setFile(picked);
    setFileIssue(null);
  };

  if (result !== null) {
    const setId = result.evaluation_set.id;
    return (
      <CsvDoneDialog
        result={result}
        mode={destination.kind === "new" ? "new" : mode}
        onShowNeedsCheck={() => {
          onShowNeedsCheck(setId);
        }}
        onClose={() => {
          onDone(setId);
        }}
      />
    );
  }

  const target: CsvTarget =
    destination.kind === "new"
      ? {
          kind: "new",
          value: fields,
          issues,
          onChange: (next) => {
            setFields(next);
            setIssues({});
          },
        }
      : {
          kind: "again",
          setName: destination.name,
          queryCount: destination.queryCount,
          mode,
          onMode: setMode,
        };

  return rejection === null ? (
    <CsvUploadDialog
      target={target}
      file={file}
      fileIssue={fileIssue}
      maxQueries={maxQueries}
      pending={action.pending}
      failure={failure}
      onFile={pick}
      onSubmit={submit}
      onClose={onClose}
    />
  ) : (
    <CsvRejectedDialog
      target={target}
      rejection={rejection}
      file={file}
      pending={action.pending}
      onFile={pick}
      onSubmit={submit}
      onClose={onClose}
    />
  );
}
