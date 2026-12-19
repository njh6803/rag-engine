"use client";

// 지식베이스 생성 창(group-kb 명세 "화면", 화면 19, 그려 둔 보드 kb-create). 이름, 설명, 넣을 그룹을 고르고, "청킹과 검색 설정"을 펼쳐
// 청킹(전략, 조각 최대 크기, 겹침)과 리랭커 사용, 최소 점수 기본값을 정한다. 임베딩 서버와 모델은 고르지 않는다(설치가 정한다).
// 청킹의 처음 값과 고를 전략은 설치가 정하는 값(`installation`)에서 오고, 설치에 리랭커 서버가 없으면 "리랭커 사용" 스위치는 꺼진 채
// 눌리지 않고 그 아래에 "설치에 리랭커 서버가 없습니다."가 선다.
//
// 이 부품은 서버 요청을 모른다. 칸의 값은 쓰는 쪽이 들고, 요청이 가는 동안 단추는 `loading` 이고 창은 닫히지 않는다. 요청이 실패하면 창
// 안에 알림이 서고 창은 그대로 둔다. 칸에 걸리는 거절은 그 칸 아래에, 그 밖의 거절은 창 위쪽의 위험 알림으로 보인다. 리랭커 규칙의
// 거절(`min_score_requires_reranker`)은 스위치 아래에 서고 최소 점수 칸에 위험 테두리가 선다.
import { Button, Icon, Switch, TextField } from "@rag-engine/ui";
import { useId } from "react";
import { describeFailure, type RequestFailure } from "../../api/failure";
import type { Group } from "../../api/groups";
import type { Installation } from "../../api/knowledgeBases";
import {
  type KnowledgeBaseForm,
  type KnowledgeBaseIssues,
  strategyHelp,
  strategyLabel,
} from "../../format/knowledgeBases";
import { count } from "../../format/time";
import { Dialog } from "../molecules/Dialog";
import { FailureAlert } from "../molecules/FailureAlert";
import { MultiSelectField } from "../molecules/MultiSelectField";
import { SelectField } from "../molecules/SelectField";

interface MinScoreFieldProps {
  readonly value: string;
  readonly onChange: (value: string) => void;
  readonly disabled: boolean;
  /** 칸에 걸린 오류 문장. 리랭커 규칙의 거절이면 문장은 스위치 아래에 서고 이 칸은 위험 테두리만 가진다. */
  readonly error: string | null;
  readonly invalid: boolean;
  /** 리랭커 규칙의 거절 문장이 선 요소의 id. 칸의 설명에 함께 잇는다. */
  readonly rerankerNoteId: string | null;
}

/** 최소 점수 기본값 칸. 오류 문장이 칸 아래에 서는 경우와 스위치 아래에 서는 경우가 있어 글 입력 칸(`TextField`)을 쓰지 않고 짓는다. */
function MinScoreField({
  value,
  onChange,
  disabled,
  error,
  invalid,
  rerankerNoteId,
}: MinScoreFieldProps) {
  const id = useId();
  const helpId = `${id}-help`;
  const errorId = `${id}-error`;
  const describedBy = [error === null ? null : errorId, helpId, rerankerNoteId]
    .filter((part) => part !== null)
    .join(" ");
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <div className="flex min-w-0 flex-col gap-2">
        <label htmlFor={id} className="text-small font-medium text-text">
          최소 점수 기본값 <span className="inline-block font-regular text-text-muted">선택</span>
        </label>
        <input
          id={id}
          type="text"
          inputMode="decimal"
          value={value}
          placeholder="예: 0.30"
          disabled={disabled}
          aria-invalid={invalid ? true : undefined}
          aria-describedby={describedBy}
          onChange={(event) => {
            onChange(event.currentTarget.value);
          }}
          className={`block h-control w-cell-min rounded-m border bg-bg-raised px-3 font-mono text-mono text-text placeholder:text-text-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring disabled:cursor-not-allowed disabled:border-border disabled:bg-bg-disabled disabled:text-text-disabled ${invalid ? "border-danger" : "border-border-control hover:border-text-muted"}`}
        />
      </div>
      {error === null ? null : (
        <p id={errorId} className="flex items-center gap-1 text-small text-danger">
          <Icon name="circle-x" size="14" />
          {error}
        </p>
      )}
      <p id={helpId} className="text-small text-text-muted">
        리랭커 점수가 이보다 낮은 조각은 검색 결과에서 뺍니다. 리랭커를 쓸 때만 둘 수 있습니다.
      </p>
    </div>
  );
}

/** 넣을 그룹 칸 아래의 안내. 그룹 목록을 읽지 못한 동안에는 그 사실을, 읽었으면 넣은 그룹이 어떻게 되는지를 말한다. */
function groupsHelp(status: "reading" | "failed" | undefined): string {
  if (status === "reading") {
    return "그룹을 읽는 중입니다.";
  }
  if (status === "failed") {
    return "그룹을 읽지 못했습니다. 그룹 없이도 생성할 수 있고, 그룹은 나중에 넣을 수 있습니다.";
  }
  return "넣은 그룹의 문서는 생성한 뒤 저절로 색인되어 이 지식베이스의 검색에 나옵니다. 나중에 넣고 뺄 수 있습니다.";
}

interface KnowledgeBaseCreateDialogProps {
  readonly installation: Installation;
  /** 넣을 그룹의 후보. 아직 읽지 못했으면 null 이다. */
  readonly groups: readonly Group[] | null;
  /**
   * 그룹 목록을 읽지 못한 동안의 상태. 읽는 중이거나 읽기가 실패했으면 그 사실을 알리고 그룹 고르기를 막는다(그룹이 없다고
   * 말하지 않는다). 읽었으면 비운다. 그룹 없이도 생성할 수 있다.
   */
  readonly groupsStatus?: "reading" | "failed";
  readonly value: KnowledgeBaseForm;
  readonly onChange: (value: KnowledgeBaseForm) => void;
  readonly issues: KnowledgeBaseIssues;
  readonly pending: boolean;
  /** 칸을 가리지 못한 실패. 창 위쪽의 알림으로 보인다. */
  readonly failure: RequestFailure | null;
  readonly onSubmit: () => void;
  readonly onClose: () => void;
  /** 처음부터 목록을 연 채 그린다. 사진 비교의 견본이 쓴다. */
  readonly groupsInitiallyOpen?: boolean;
}

/** 지식베이스를 생성하는 창. */
export function KnowledgeBaseCreateDialog({
  installation,
  groups,
  groupsStatus,
  value,
  onChange,
  issues,
  pending,
  failure,
  onSubmit,
  onClose,
  groupsInitiallyOpen = false,
}: KnowledgeBaseCreateDialogProps) {
  const formId = useId();
  const rerankerNoteId = useId();
  const rerankerInstalled = installation.reranker_installed;
  // 설치에 리랭커 서버가 없으면 스위치는 꺼진 채 눌리지 않는다. 서버가 거절한 말(있으면)이 안내 글을 대신한다.
  const rerankerNote =
    issues.reranker ?? (rerankerInstalled ? null : "설치에 리랭커 서버가 없습니다.");
  const alert = issues.rest === undefined || failure === null ? null : describeFailure(failure);
  const strategies = installation.chunking_strategies.map((strategy) => ({
    value: strategy,
    label: strategyLabel(strategy),
  }));
  return (
    <Dialog
      title="지식베이스 생성"
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button type="submit" form={formId} variant="primary" loading={pending}>
            생성
          </Button>
        </>
      }
    >
      {alert === null ? null : (
        <FailureAlert
          title="지식베이스를 생성하지 못했습니다"
          message={issues.rest ?? alert.message}
          requestId={alert.requestId}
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
        {/* 칸에서 Enter 를 누르면 브라우저는 폼 안의 제출 단추를 누른 것으로 친다. 보이는 단추는 창 아래(폼 밖)에 있어, 보이지 않는 제출 단추를 하나 둔다. */}
        <button type="submit" hidden />
        <TextField
          label="이름"
          value={value.name}
          disabled={pending}
          help="한글도 씁니다. 나중에 수정할 수 있습니다."
          error={issues.name ?? null}
          onChange={(name) => {
            onChange({ ...value, name });
          }}
        />
        <TextField
          label="설명"
          optional
          value={value.description}
          disabled={pending}
          error={issues.description ?? null}
          onChange={(description) => {
            onChange({ ...value, description });
          }}
        />
        <MultiSelectField
          label="넣을 그룹"
          noun="그룹"
          options={(groups ?? []).map((group) => ({
            id: group.id,
            name: group.name,
            note: `문서 ${count(group.document_count)}건`,
            isDefault: group.is_default,
          }))}
          value={value.groups}
          disabled={pending || groupsStatus !== undefined}
          help={groupsHelp(groupsStatus)}
          error={issues.groups ?? null}
          initiallyOpen={groupsInitiallyOpen}
          onChange={(selected) => {
            onChange({ ...value, groups: selected });
          }}
        />
        <details open className="flex flex-col gap-4 border-t border-border pt-4">
          <summary className="cursor-pointer text-body font-medium">청킹과 검색 설정</summary>
          <div className="mt-4 flex flex-col gap-4">
            <p className="text-small text-text-muted">
              청킹은 생성한 뒤에 바꾸면 재색인해야 합니다.
            </p>
            <SelectField
              label="청킹 전략"
              value={value.strategy}
              options={strategies}
              disabled={pending}
              help={strategyHelp(value.strategy) ?? undefined}
              onChange={(strategy) => {
                onChange({ ...value, strategy });
              }}
            />
            <div className="flex flex-wrap items-start gap-3">
              <div className="min-w-cell-min flex-1">
                <TextField
                  label="조각 최대 크기(토큰)"
                  inputMode="numeric"
                  value={value.maxTokens}
                  disabled={pending}
                  error={issues.maxTokens ?? null}
                  onChange={(maxTokens) => {
                    onChange({ ...value, maxTokens });
                  }}
                />
              </div>
              <div className="min-w-cell-min flex-1">
                <TextField
                  label="겹침(토큰)"
                  inputMode="numeric"
                  value={value.overlapTokens}
                  disabled={pending}
                  error={issues.overlapTokens ?? null}
                  onChange={(overlapTokens) => {
                    onChange({ ...value, overlapTokens });
                  }}
                />
              </div>
            </div>
            <p className="text-small text-text-muted">
              겹침은 앞 조각의 끝을 다음 조각에 겹쳐 넣는 길이입니다. 조각 최대 크기의 10~25%를 흔히
              씁니다.
            </p>
            <div className="flex flex-col gap-2">
              <Switch
                label="리랭커 사용"
                checked={rerankerInstalled ? value.rerankerEnabled : false}
                disabled={pending || !rerankerInstalled}
                aria-describedby={rerankerNote === null ? undefined : rerankerNoteId}
                onChange={(rerankerEnabled) => {
                  onChange({ ...value, rerankerEnabled });
                }}
              />
              {rerankerNote === null ? null : issues.reranker === undefined ? (
                <p id={rerankerNoteId} className="text-small text-text-muted">
                  {rerankerNote}
                </p>
              ) : (
                <p id={rerankerNoteId} className="flex items-start gap-2 text-small text-danger">
                  <span className="inline-flex shrink-0 pt-px">
                    <Icon name="circle-x" size="14" />
                  </span>
                  <span>{rerankerNote}</span>
                </p>
              )}
            </div>
            <MinScoreField
              value={value.minScore}
              disabled={pending}
              error={issues.minScore ?? null}
              invalid={issues.minScore !== undefined || issues.reranker !== undefined}
              rerankerNoteId={issues.reranker === undefined ? null : rerankerNoteId}
              onChange={(minScore) => {
                onChange({ ...value, minScore });
              }}
            />
          </div>
        </details>
      </form>
    </Dialog>
  );
}
