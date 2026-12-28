"use client";

// 질의의 추가와 수정 창(eval-screen 명세 "화면"의 "평가 세트", 그려 둔 보드 set-query). 질의, 문체, 꼬리표, 기대 근거 1~20개다.
// 문체를 고르지 않았으면 서버의 추정을 "자동" 표시와 함께 보이고, 고르면 표시가 사라진다. 기대 근거마다 원천, 문서 키, 적는
// 방식(문서와 글귀, 문서와 쪽, 문서만)을 적는다. 서버 요청은 모르고 처리기로 받는다.

import { Button, TextField } from "@rag-engine/ui";
import { useId } from "react";
import type { QueryStyle } from "../../api/evaluations";
import { describeFailure, type RequestFailure } from "../../api/failure";
import { isEvidenceKind, isQueryStyle, KIND_LABEL, STYLE_OPTIONS } from "../../format/evaluations";
import {
  emptyEvidence,
  type EvidenceForm,
  type EvidenceIssues,
  MAX_EVIDENCE,
  type QueryForm,
  type QueryIssues,
  sourceOf,
} from "../../format/evaluationForms";
import { Dialog } from "../molecules/Dialog";
import { FailureAlert } from "../molecules/FailureAlert";
import { SelectField } from "../molecules/SelectField";

const KINDS = ["passage", "page", "document"] as const;

interface EvidenceBlockProps {
  readonly number: number;
  readonly value: EvidenceForm;
  readonly sources: readonly string[];
  readonly issues: EvidenceIssues;
  readonly pending: boolean;
  /** 마지막 하나는 빼지 못한다(기대 근거는 하나 이상이다). */
  readonly removable: boolean;
  readonly onChange: (value: EvidenceForm) => void;
  readonly onRemove: () => void;
}

function EvidenceBlock({
  number,
  value,
  sources,
  issues,
  pending,
  removable,
  onChange,
  onRemove,
}: EvidenceBlockProps) {
  const headingId = useId();
  const radioName = useId();
  const chosen = sourceOf(value, sources);
  // 저장된 근거의 원천이 목록에 없어도(삭제된 원천) 고른 채로 보인다.
  const names = chosen === "" || sources.includes(chosen) ? sources : [chosen, ...sources];
  return (
    <div
      role="group"
      aria-labelledby={headingId}
      className="flex flex-col gap-4 rounded-m border border-border bg-bg p-4"
    >
      <div className="flex items-center justify-between gap-3">
        <h3 id={headingId} className="text-small font-semibold">
          {`기대 근거 ${String(number)}`}
        </h3>
        {removable ? (
          <Button
            variant="secondary"
            disabled={pending}
            aria-label={`기대 근거 ${String(number)} 빼기`}
            onClick={onRemove}
          >
            빼기
          </Button>
        ) : null}
      </div>
      <SelectField
        label="원천"
        value={chosen}
        disabled={pending}
        options={names.map((name) => ({ value: name, label: name }))}
        error={issues.source ?? null}
        onChange={(source) => {
          onChange({ ...value, source });
        }}
      />
      <TextField
        label="문서 키"
        value={value.key}
        disabled={pending}
        error={issues.key ?? null}
        onChange={(key) => {
          onChange({ ...value, key });
        }}
      />
      <fieldset className="m-0 flex flex-wrap gap-4 border-0 p-0">
        <legend className="mb-2 p-0 text-small font-medium">적는 방식</legend>
        {KINDS.map((kind) => (
          <label key={kind} className="flex items-center gap-2 text-body">
            <input
              type="radio"
              name={radioName}
              value={kind}
              checked={value.kind === kind}
              disabled={pending}
              onChange={(event) => {
                const next = event.currentTarget.value;
                if (isEvidenceKind(next)) {
                  onChange({ ...value, kind: next });
                }
              }}
            />
            {KIND_LABEL[kind]}
          </label>
        ))}
      </fieldset>
      {value.kind === "passage" ? (
        <TextField
          variant="multi"
          label="글귀"
          value={value.passage}
          disabled={pending}
          help="문서에 있는 문장을 그대로 옮겨 적습니다. 저장할 때 문서에 있는지 확인합니다."
          error={issues.passage ?? null}
          onChange={(passage) => {
            onChange({ ...value, passage });
          }}
        />
      ) : null}
      {value.kind === "page" ? (
        <TextField
          label="쪽"
          inputMode="numeric"
          value={value.page}
          disabled={pending}
          error={issues.page ?? null}
          onChange={(page) => {
            onChange({ ...value, page });
          }}
        />
      ) : null}
    </div>
  );
}

interface EvaluationQueryDialogProps {
  readonly mode: "create" | "edit";
  readonly value: QueryForm;
  readonly onChange: (value: QueryForm) => void;
  /** 원천의 이름들. 아직 읽지 못했으면 비어 있다. */
  readonly sources: readonly string[];
  /** 원천 목록을 읽지 못한 까닭. 읽었거나 읽는 중이면 null 이다. */
  readonly sourcesError?: unknown;
  /** 문체를 고르지 않았을 때 보일 서버의 추정. */
  readonly estimate: QueryStyle | null;
  readonly issues: QueryIssues;
  readonly pending: boolean;
  readonly failure: RequestFailure | null;
  readonly onSubmit: () => void;
  readonly onClose: () => void;
}

export function EvaluationQueryDialog({
  mode,
  value,
  onChange,
  sources,
  sourcesError = null,
  estimate,
  issues,
  pending,
  failure,
  onSubmit,
  onClose,
}: EvaluationQueryDialogProps) {
  const formId = useId();
  const creating = mode === "create";
  const nextId = Math.max(0, ...value.evidence.map((line) => line.id)) + 1;
  const automatic = value.style === null;
  return (
    <Dialog
      title={creating ? "질의 추가" : "질의 수정"}
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button type="submit" form={formId} variant="primary" loading={pending}>
            저장
          </Button>
        </>
      }
    >
      {failure === null || issues.rest === undefined ? null : (
        <FailureAlert
          title="질의를 저장하지 못했습니다"
          message={issues.rest}
          requestId={describeFailure(failure).requestId}
        />
      )}
      {sourcesError === null ? null : (
        <FailureAlert
          title="원천 목록을 읽지 못했습니다"
          message={describeFailure(sourcesError).message}
          requestId={describeFailure(sourcesError).requestId}
        />
      )}
      <form
        id={formId}
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit();
        }}
        className="m-0 flex flex-col gap-6"
      >
        <button type="submit" hidden />
        <TextField
          variant="multi"
          rows={2}
          label="질의"
          value={value.query}
          disabled={pending}
          error={issues.query ?? null}
          onChange={(query) => {
            onChange({ ...value, query });
          }}
        />
        <div className="flex flex-col gap-2">
          <SelectField
            label="문체"
            value={value.style ?? estimate ?? ""}
            disabled={pending}
            options={
              value.style === null && estimate === null
                ? [{ value: "", label: "저장할 때 정합니다" }, ...STYLE_OPTIONS]
                : STYLE_OPTIONS
            }
            onChange={(style) => {
              if (isQueryStyle(style)) {
                onChange({ ...value, style });
              }
            }}
          />
          {automatic && estimate !== null ? (
            <p className="flex flex-wrap items-center gap-2 text-small text-text-muted">
              <span className="rounded-s border border-border px-2">자동</span>
              <span>서버가 추정한 값입니다. 바꾸면 이 표시가 사라집니다.</span>
            </p>
          ) : null}
        </div>
        <TextField
          label="꼬리표"
          optional
          value={value.tags}
          disabled={pending}
          help="쉼표로 나눠 여럿을 적습니다."
          error={issues.tags ?? null}
          onChange={(tags) => {
            onChange({ ...value, tags });
          }}
        />
        {value.evidence.map((line, index) => (
          <EvidenceBlock
            key={line.id}
            number={index + 1}
            value={line}
            sources={sources}
            issues={issues.evidence?.get(line.id) ?? {}}
            pending={pending}
            removable={value.evidence.length > 1}
            onChange={(next) => {
              onChange({
                ...value,
                evidence: value.evidence.map((each) => (each.id === line.id ? next : each)),
              });
            }}
            onRemove={() => {
              onChange({
                ...value,
                evidence: value.evidence.filter((each) => each.id !== line.id),
              });
            }}
          />
        ))}
        <div>
          <Button
            variant="secondary"
            disabled={pending || value.evidence.length >= MAX_EVIDENCE}
            onClick={() => {
              onChange({ ...value, evidence: [...value.evidence, emptyEvidence(nextId)] });
            }}
          >
            기대 근거 추가
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
