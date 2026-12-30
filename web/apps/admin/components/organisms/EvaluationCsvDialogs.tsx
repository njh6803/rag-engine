// 평가 세트를 CSV 로 올리는 창들(eval-screen 명세 "화면"의 "평가 세트", 그려 둔 보드 set-csv, set-csv-again, set-csv-done,
// set-csv-bad). 올리는 창, 저장하지 않은 까닭을 보이는 창, 올린 뒤의 창이다. 서버 요청은 모르고 처리기로 받는다. 요청이 가는
// 동안 단추는 `loading` 이고 창은 닫히지 않는다.

import { Alert, Button, TextField } from "@rag-engine/ui";
import { useId, useRef } from "react";
import {
  type CsvLine,
  type ImportMode,
  type ImportResult,
  mayHaveSaved,
  type SetFields,
} from "../../api/evaluations";
import { describeFailure, type RequestFailure } from "../../api/failure";
import type { SetIssues } from "../../format/evaluationForms";
import {
  COLUMN_GUIDE,
  csvLineText,
  hiddenErrorsNote,
  importedNeedsCheckText,
  needsCheckNote,
  TEMPLATE_FILE_NAME,
  templateHref,
  tooManyQueriesText,
  WHOLE_LINE,
} from "../../format/evaluationCsv";
import { count } from "../../format/time";
import { Dialog } from "../molecules/Dialog";
import { FailureAlert } from "../molecules/FailureAlert";
import { ScrollRegion } from "../molecules/ScrollRegion";
import { sizeText } from "./UploadDialog";

const HEAD = "h-row whitespace-nowrap border-b border-border bg-bg px-3 text-small font-medium";
const CELL = "border-b border-border px-3 py-1";
const UNKNOWN_OUTCOME =
  "서버의 답을 받지 못했습니다. 저장됐을 수 있으니 평가 세트의 질의를 확인한 뒤 다시 올리세요.";
const SERVER_FAILED =
  "서버에 문제가 생겨 저장됐는지 알 수 없습니다. 평가 세트의 질의를 확인한 뒤 다시 올리세요.";

/** 창 위에 보일 실패의 문장. 저장됐는지 모르면 서버 코드의 말("다시 하세요") 대신 확인하고 올리라고 적는다. */
function failureText(failure: RequestFailure, message: string): string {
  if (failure.problem === null) {
    return UNKNOWN_OUTCOME;
  }
  return mayHaveSaved(failure) ? SERVER_FAILED : message;
}

/** 창 안의 파일 칸. 고른 파일의 이름과 크기, 고르는 단추다. */
function FileField({
  file,
  issue,
  disabled,
  onFile,
}: {
  readonly file: File | null;
  readonly issue: string | null;
  readonly disabled: boolean;
  readonly onFile: (file: File) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const errorId = useId();
  return (
    <div className="flex flex-col gap-2">
      <span className="text-small font-medium">파일</span>
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-m border border-dashed border-border-control bg-bg px-4 py-3">
        {file === null ? (
          <span className="text-small text-text-muted">고른 파일이 없습니다.</span>
        ) : (
          <span className="flex min-w-0 flex-wrap items-center gap-2">
            <span className="font-mono text-mono wrap-anywhere">{file.name}</span>
            <span className="text-small text-text-muted">{sizeText(file.size)}</span>
          </span>
        )}
        <input
          ref={input}
          type="file"
          accept=".csv,text/csv"
          aria-label="올릴 CSV 파일"
          aria-describedby={issue === null ? undefined : errorId}
          tabIndex={-1}
          className="sr-only"
          onChange={(event) => {
            const picked = event.currentTarget.files?.[0];
            // 같은 파일을 고쳐 다시 골라도 `change` 가 나게 비운다.
            event.currentTarget.value = "";
            if (picked !== undefined) {
              onFile(picked);
            }
          }}
        />
        <Button
          variant="secondary"
          disabled={disabled}
          onClick={() => {
            input.current?.click();
          }}
        >
          {file === null ? "파일 고르기" : "다른 파일 고르기"}
        </Button>
      </div>
      {issue === null ? null : (
        <p id={errorId} role="alert" className="m-0 text-small text-danger">
          {issue}
        </p>
      )}
    </div>
  );
}

/** 올리는 창의 칸 설명 표. */
function ColumnTable({ maxQueries }: { readonly maxQueries: number | null }) {
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <div className="flex items-center justify-between gap-2">
        <span className="text-small font-medium">칸</span>
        <a
          href={templateHref()}
          download={TEMPLATE_FILE_NAME}
          className="text-small text-accent hover:text-text"
        >
          양식 내려받기
        </a>
      </div>
      <ScrollRegion label="CSV의 칸 표">
        <table aria-label="CSV의 칸" className="w-full border-collapse text-table">
          <thead>
            <tr>
              <th scope="col" className={`${HEAD} text-left text-text-muted`}>
                이름
              </th>
              <th scope="col" className={`${HEAD} text-left text-text-muted`}>
                뜻
              </th>
              <th scope="col" className={`${HEAD} text-left text-text-muted`}>
                <span className="sr-only">적어야 하는지</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {COLUMN_GUIDE.map((column) => (
              <tr key={column.name}>
                <td className={CELL}>
                  <span className="font-mono text-mono">{column.name}</span>
                </td>
                <td className={CELL}>
                  <span className="text-small">{column.meaning}</span>
                </td>
                <td className={`${CELL} whitespace-nowrap`}>
                  <span className="text-small text-text-muted">
                    {column.required ? "필요" : "비울 수 있음"}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollRegion>
      <p className="m-0 text-small text-text-muted">
        {maxQueries === null
          ? "한 줄에 질의 하나와 기대 근거 하나를 적습니다."
          : `한 줄에 질의 하나와 기대 근거 하나를 적습니다. 질의는 ${count(maxQueries)}건까지 올릴 수 있습니다.`}
      </p>
    </div>
  );
}

function ModeChoice({
  queryCount,
  mode,
  disabled,
  onMode,
}: {
  readonly queryCount: number;
  readonly mode: ImportMode;
  readonly disabled: boolean;
  readonly onMode: (mode: ImportMode) => void;
}) {
  const name = useId();
  const options: ReadonlyArray<{
    readonly value: ImportMode;
    readonly label: string;
    readonly help: string;
  }> = [
    {
      value: "replace",
      label: "모두 바꾸기",
      help: "지금 있는 질의를 삭제하고 파일의 질의만 남깁니다.",
    },
    {
      value: "append",
      label: "덧붙이기",
      help: "지금 있는 질의를 그대로 두고 파일의 질의를 뒤에 더합니다. 같은 질의가 있어도 합치지 않습니다.",
    },
  ];
  return (
    <>
      <fieldset className="m-0 flex flex-col gap-2 border-0 p-0" disabled={disabled}>
        <legend className="mb-2 p-0 text-small font-medium">
          {`지금 있는 질의 ${count(queryCount)}건을`}
        </legend>
        {options.map((option) => (
          <label
            key={option.value}
            className={`flex items-start gap-3 rounded-m border px-4 py-3 ${
              mode === option.value ? "border-accent" : "border-border"
            }`}
          >
            <input
              type="radio"
              name={name}
              value={option.value}
              checked={mode === option.value}
              aria-label={option.label}
              aria-describedby={`${name}-${option.value}`}
              onChange={() => {
                onMode(option.value);
              }}
              className="mt-1 shrink-0"
            />
            <span className="flex flex-col gap-1">
              <span className="text-body font-medium">{option.label}</span>
              <span id={`${name}-${option.value}`} className="text-small text-text-muted">
                {option.help}
              </span>
            </span>
          </label>
        ))}
      </fieldset>
      <Alert tone="info" title="앞의 평가와 그대로 견주기 어려워집니다">
        지난 평가의 결과는 그때의 질의로 남습니다. 비교는 두 평가에 함께 든 질의만으로 합니다.
      </Alert>
    </>
  );
}

/** 올리는 창이 무엇을 위한 것인지. 새 세트면 이름과 설명을 적고, 있는 세트면 넣는 방식을 고른다. */
export type CsvTarget =
  | {
      readonly kind: "new";
      readonly value: SetFields;
      readonly issues: SetIssues;
      readonly onChange: (value: SetFields) => void;
    }
  | {
      readonly kind: "again";
      readonly setName: string;
      readonly queryCount: number;
      readonly mode: ImportMode;
      readonly onMode: (mode: ImportMode) => void;
    };

function titleOf(target: CsvTarget): string {
  return target.kind === "new" ? "CSV로 평가 세트 생성" : `${target.setName}에 CSV 올리기`;
}

interface CsvUploadDialogProps {
  readonly target: CsvTarget;
  readonly file: File | null;
  /** 파일을 고르지 않고 올리기를 눌렀다. */
  readonly fileIssue: string | null;
  /** 평가 세트 하나의 질의 수 상한. 아직 읽지 못했으면 null 이다. */
  readonly maxQueries: number | null;
  readonly pending: boolean;
  /** 저장하지 않은 까닭을 따로 그리지 않는 실패. */
  readonly failure: RequestFailure | null;
  readonly onFile: (file: File) => void;
  readonly onSubmit: () => void;
  readonly onClose: () => void;
}

export function CsvUploadDialog({
  target,
  file,
  fileIssue,
  maxQueries,
  pending,
  failure,
  onFile,
  onSubmit,
  onClose,
}: CsvUploadDialogProps) {
  const described = failure === null ? null : { ...describeFailure(failure), source: failure };
  return (
    <Dialog
      title={titleOf(target)}
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button variant="primary" loading={pending} onClick={onSubmit}>
            올리기
          </Button>
        </>
      }
    >
      {described === null ? null : (
        <FailureAlert
          title="CSV를 올리지 못했습니다"
          message={failureText(described.source, described.message)}
          requestId={described.requestId}
        />
      )}
      {target.kind === "new" ? (
        <>
          <TextField
            label="평가 세트 이름"
            value={target.value.name}
            disabled={pending}
            error={target.issues.name ?? null}
            onChange={(name) => {
              target.onChange({ ...target.value, name });
            }}
          />
          <TextField
            label="설명"
            optional
            value={target.value.description}
            disabled={pending}
            error={target.issues.description ?? null}
            onChange={(description) => {
              target.onChange({ ...target.value, description });
            }}
          />
        </>
      ) : null}
      <FileField file={file} issue={fileIssue} disabled={pending} onFile={onFile} />
      {target.kind === "new" ? (
        <ColumnTable maxQueries={maxQueries} />
      ) : (
        <ModeChoice
          queryCount={target.queryCount}
          mode={target.mode}
          disabled={pending}
          onMode={target.onMode}
        />
      )}
    </Dialog>
  );
}

/** 파일을 저장하지 않은 까닭. */
export type CsvRejection =
  | {
      readonly kind: "lines";
      readonly lines: readonly CsvLine[];
      readonly errorCount: number;
      readonly badLineCount: number;
    }
  | { readonly kind: "too-many"; readonly maxQueries: number; readonly excess: number }
  | { readonly kind: "not-decodable" }
  | { readonly kind: "too-large" }
  | { readonly kind: "unreadable" };

function rejectionText(
  rejection: CsvRejection,
  target: CsvTarget["kind"],
): { readonly title: string; readonly body: string } {
  switch (rejection.kind) {
    case "lines":
      return {
        title: `저장하지 않았습니다. 틀린 줄이 ${count(rejection.badLineCount)}개 있습니다`,
        body: `파일을 수정해 다시 올리세요. ${
          target === "new"
            ? "평가 세트는 생성하지 않았습니다."
            : "평가 세트는 올리기 전 그대로입니다."
        }`,
      };
    case "too-many": {
      const text = tooManyQueriesText(rejection.maxQueries, rejection.excess);
      return { title: `저장하지 않았습니다. ${text.total}`, body: text.limit };
    }
    case "not-decodable":
      return {
        title: "저장하지 않았습니다. 파일의 글자를 읽지 못했습니다",
        body: "엑셀에서 'CSV UTF-8'로 저장해 다시 올리세요.",
      };
    case "too-large":
      return { title: "저장하지 않았습니다", body: "파일이 너무 커서 올릴 수 없습니다." };
    case "unreadable":
      return {
        title: "고른 파일을 읽지 못했습니다",
        body: "파일을 고쳤다면 '다른 파일 고르기'로 다시 고른 뒤 올리세요.",
      };
  }
}

function LineTable({ lines }: { readonly lines: readonly CsvLine[] }) {
  return (
    <ScrollRegion label="틀린 줄 표">
      <table aria-label="틀린 줄" className="w-full border-collapse text-table">
        <thead>
          <tr>
            <th scope="col" className={`${HEAD} text-right text-text-muted`}>
              줄
            </th>
            <th scope="col" className={`${HEAD} text-left text-text-muted`}>
              칸
            </th>
            <th scope="col" className={`${HEAD} text-left text-text-muted`}>
              까닭
            </th>
          </tr>
        </thead>
        <tbody>
          {lines.map((line, index) => {
            const found = csvLineText(line);
            return (
              <tr key={`${String(line.line)}-${String(index)}`}>
                <td className={`${CELL} text-right`}>
                  <span className="font-mono text-mono">{String(line.line)}</span>
                </td>
                <td className={`${CELL} whitespace-nowrap`}>
                  {line.column === null ? (
                    <span className="text-small text-text-muted">{WHOLE_LINE}</span>
                  ) : (
                    <span className="font-mono text-mono">{line.column}</span>
                  )}
                </td>
                <td className={`${CELL} wrap-anywhere`}>
                  {found.value === null ? null : (
                    <span className="font-mono text-mono">{found.value}</span>
                  )}
                  {found.text}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </ScrollRegion>
  );
}

interface CsvRejectedDialogProps {
  readonly target: CsvTarget;
  readonly rejection: CsvRejection;
  readonly file: File | null;
  readonly pending: boolean;
  readonly onFile: (file: File) => void;
  readonly onSubmit: () => void;
  readonly onClose: () => void;
}

export function CsvRejectedDialog({
  target,
  rejection,
  file,
  pending,
  onFile,
  onSubmit,
  onClose,
}: CsvRejectedDialogProps) {
  const { title, body } = rejectionText(rejection, target.kind);
  const hidden = rejection.kind === "lines" ? hiddenErrorsNote(rejection.errorCount) : null;
  return (
    <Dialog
      title={titleOf(target)}
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            닫기
          </Button>
          <Button variant="primary" loading={pending} onClick={onSubmit}>
            다시 올리기
          </Button>
        </>
      }
    >
      <Alert tone="danger" title={title}>
        {body}
      </Alert>
      <FileField file={file} issue={null} disabled={pending} onFile={onFile} />
      {rejection.kind === "lines" ? (
        <div className="flex flex-col gap-2">
          <LineTable lines={rejection.lines} />
          {hidden === null ? null : <p className="m-0 text-small text-text-muted">{hidden}</p>}
        </div>
      ) : null}
    </Dialog>
  );
}

interface CsvDoneDialogProps {
  readonly result: ImportResult;
  /** 어떻게 올렸는가. 덧붙이기에서는 거른 목록이 올린 질의보다 넓을 수 있어 보기 단추에 수를 적지 않는다. */
  readonly mode: ImportMode | "new";
  readonly onShowNeedsCheck: () => void;
  readonly onClose: () => void;
}

export function CsvDoneDialog({ result, mode, onShowNeedsCheck, onClose }: CsvDoneDialogProps) {
  const waiting = result.needs_check.query_count;
  const note = needsCheckNote(result.needs_check);
  const facts: ReadonlyArray<readonly [string, string]> = [
    ["받은 줄", `${count(result.received_line_count)}줄`],
    ["질의", `${count(result.query_count)}건`],
    [
      "기대 근거",
      `${count(result.evidence_count)}건, 그 가운데 문서만 적은 것 ${count(result.document_only_evidence_count)}건`,
    ],
    ["서버가 채운 문체", `${count(result.estimated_style_count)}건`],
    ["확인 필요", importedNeedsCheckText(result.needs_check)],
  ];
  return (
    <Dialog
      title="올렸습니다"
      onClose={onClose}
      actions={
        <>
          {waiting === 0 ? null : (
            <Button variant="secondary" onClick={onShowNeedsCheck}>
              {mode === "append" ? "확인 필요한 질의 보기" : `확인 필요 ${count(waiting)}건 보기`}
            </Button>
          )}
          <Button variant="primary" onClick={onClose}>
            닫기
          </Button>
        </>
      }
    >
      <dl className="m-0 flex flex-col gap-2 rounded-m border border-border bg-bg px-4 py-3 text-body">
        {facts.map(([term, value]) => (
          <div key={term} className="flex gap-4">
            <dt className="w-label-min shrink-0 text-text-muted">{term}</dt>
            <dd className="m-0 min-w-0 wrap-anywhere">{value}</dd>
          </div>
        ))}
      </dl>
      {note === null ? null : <p className="m-0 text-body">{note}</p>}
    </Dialog>
  );
}
