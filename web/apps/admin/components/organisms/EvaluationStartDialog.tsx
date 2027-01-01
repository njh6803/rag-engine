// 평가 시작 창(eval-screen 명세 "화면"의 "평가 시작과 진행", 그려 둔 보드 start, start-locked). 평가 세트와 지식베이스를 고르고
// 리랭크까지 잴지와 끝나면 LLM으로 판정할지 정한다. 고른 지식베이스가 재색인 중이거나 이 짝의 평가가 이미 돌면 알리기만 하고
// 막지 않는다. 서버 요청은 모르고 처리기로 받는다. 요청이 가는 동안 단추는 `loading` 이고 창은 닫히지 않는다.

import { Alert, Button } from "@rag-engine/ui";
import { useId } from "react";
import type { Coverage, EvaluationSetRow } from "../../api/evaluations";
import { describeFailure, type RequestFailure } from "../../api/failure";
import type { JudgeLock } from "../../format/evaluationJudgments";
import { count } from "../../format/time";
import { Dialog } from "../molecules/Dialog";
import { FailureAlert } from "../molecules/FailureAlert";
import { JudgeCheckbox } from "../molecules/JudgeCheckbox";
import { SelectField } from "../molecules/SelectField";

const REINDEXING =
  "이 지식베이스는 재색인 중입니다. 평가가 끝나기 전에 재색인이 끝나면 평가가 실패로 끝납니다.";

interface EvaluationStartDialogProps {
  /** 고를 평가 세트. 읽기 전이면 null 이다. */
  readonly sets: readonly EvaluationSetRow[] | null;
  readonly setId: string | null;
  readonly onSet: (id: string) => void;
  /** 고른 세트의 지식베이스마다의 문서 수. 읽기 전이면 null 이다. */
  readonly knowledgeBases: readonly Coverage[] | null;
  /** 고른 세트의 기대 근거가 가리키는 문서 수. */
  readonly documentCount: number;
  readonly knowledgeBaseId: string | null;
  readonly onKnowledgeBase: (id: string) => void;
  /** 설치에 리랭커 서버가 있는가. 읽기 전이면 null 이다. */
  readonly rerankerInstalled: boolean | null;
  readonly rerank: boolean;
  readonly onRerank: (checked: boolean) => void;
  /** 판정 칸이 잠긴 까닭. 걸 수 있으면 null 이다. */
  readonly judgeLock: JudgeLock;
  readonly judge: boolean;
  readonly onJudge: (checked: boolean) => void;
  /** 앞에 줄 선 평가를 알리는 말. 없으면 null 이다. */
  readonly queue: { readonly title: string; readonly body: string } | null;
  /** 이 짝의 지난 평가가 걸린 시간을 알리는 문장. 없으면 null 이다. */
  readonly lastDuration: string | null;
  /** 이 짝의 평가가 이미 대기 중이거나 돌 때의 문장. 없으면 null 이다. */
  readonly busy: string | null;
  /** 창의 값을 읽지 못한 까닭. */
  readonly readFailure: unknown;
  /** 시작 요청의 거절. */
  readonly failure: RequestFailure | null;
  readonly pending: boolean;
  readonly onSubmit: () => void;
  readonly onClose: () => void;
}

export function EvaluationStartDialog({
  sets,
  setId,
  onSet,
  knowledgeBases,
  documentCount,
  knowledgeBaseId,
  onKnowledgeBase,
  rerankerInstalled,
  rerank,
  onRerank,
  judgeLock,
  judge,
  onJudge,
  queue,
  lastDuration,
  busy,
  readFailure,
  failure,
  pending,
  onSubmit,
  onClose,
}: EvaluationStartDialogProps) {
  const ids = useId();
  const chosen = knowledgeBases?.find((line) => line.id === knowledgeBaseId) ?? null;
  const locked = rerankerInstalled === false;
  // 판정을 걸 수 있는지 읽는 동안에는 시작하지 않는다. 다시 시작이 채운 판정이 말없이 빠지지 않게 하려는 것이다.
  const ready =
    setId !== null && chosen !== null && rerankerInstalled !== null && judgeLock !== "reading";
  let help =
    "리랭크 단계까지 재면 오래 걸립니다. 끄면 합친 뒤 단계까지만 잽니다. 처음 값은 지식베이스의 설정을 따릅니다.";
  if (locked) {
    help =
      "이 설치에는 리랭커 서버가 없어 리랭크 단계를 잴 수 없습니다. 합친 뒤 단계까지만 잽니다.";
  } else if (chosen !== null && !chosen.reranker_enabled) {
    help =
      "이 지식베이스는 리랭커를 쓰지 않아 처음 값이 꺼짐입니다. 켜면 리랭커를 썼을 때의 값도 함께 잽니다.";
  }
  const rejected = failure === null ? null : describeFailure(failure);
  const unread = readFailure === null ? null : describeFailure(readFailure);

  return (
    <Dialog
      title="평가 시작"
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button variant="primary" loading={pending} disabled={!ready} onClick={onSubmit}>
            평가 시작
          </Button>
        </>
      }
    >
      {rejected === null ? null : (
        <FailureAlert
          title="평가를 시작하지 못했습니다"
          message={rejected.message}
          requestId={rejected.requestId}
        />
      )}
      {unread === null ? null : (
        <FailureAlert
          title="평가를 시작할 값을 읽지 못했습니다"
          message={unread.message}
          requestId={unread.requestId}
        />
      )}
      {sets === null ? (
        <p className="text-body text-text-muted">평가 세트를 읽는 중입니다.</p>
      ) : (
        <SelectField
          label="평가 세트"
          value={setId ?? ""}
          options={sets.map((set) => ({
            value: set.id,
            label: `${set.name} (${count(set.query_count)}건)`,
          }))}
          onChange={onSet}
        />
      )}
      <fieldset className="m-0 flex min-w-0 flex-col gap-2 border-0 p-0">
        <legend className="mb-2 p-0 text-small font-medium">지식베이스</legend>
        {knowledgeBases === null ? (
          <p className="text-body text-text-muted">지식베이스를 읽는 중입니다.</p>
        ) : knowledgeBases.length === 0 ? (
          <p className="text-body text-text-muted">
            지식베이스가 없습니다. 지식베이스를 생성한 뒤 시작하세요.
          </p>
        ) : (
          <div className="rounded-m border border-border">
            {knowledgeBases.map((line) => (
              <label
                key={line.id}
                className="flex cursor-pointer items-start gap-3 border-b border-border px-4 py-3 last:border-b-0"
              >
                <input
                  type="radio"
                  name={`${ids}-knowledge-base`}
                  checked={line.id === knowledgeBaseId}
                  onChange={() => {
                    onKnowledgeBase(line.id);
                  }}
                  className="mt-1 shrink-0 accent-accent"
                />
                <span className="flex min-w-0 flex-1 flex-col gap-1">
                  <span className="text-body font-medium wrap-anywhere">{line.name}</span>
                  <span className="text-small text-text-muted">
                    {line.current_version_number === null
                      ? "색인 버전 없음"
                      : `색인 버전 ${String(line.current_version_number)}`}
                    {line.reranker_enabled ? ", 리랭커 사용" : ", 리랭커 쓰지 않음"}
                  </span>
                </span>
                <span className="whitespace-nowrap text-small">{`세트의 문서 ${count(documentCount)}건 중 ${count(line.document_count)}건`}</span>
              </label>
            ))}
          </div>
        )}
      </fieldset>
      {chosen?.reindexing === true ? (
        <Alert tone="warning" title="재색인 중인 지식베이스">
          {REINDEXING}
        </Alert>
      ) : null}
      <div className="flex flex-col gap-1">
        <label className="flex cursor-pointer items-start gap-2 text-body">
          <input
            type="checkbox"
            checked={rerank}
            disabled={locked || rerankerInstalled === null}
            aria-describedby={`${ids}-rerank-help`}
            onChange={(event) => {
              onRerank(event.currentTarget.checked);
            }}
            className="mt-1 shrink-0 accent-accent"
          />
          <span>리랭크까지 재기</span>
        </label>
        <p id={`${ids}-rerank-help`} className="pl-6 text-small text-text-muted">
          {help}
        </p>
      </div>
      <JudgeCheckbox
        owner="start"
        lock={judgeLock}
        knowledgeBase={chosen}
        queryCount={sets?.find((set) => set.id === setId)?.query_count ?? 0}
        checked={judge}
        pending={pending}
        onChange={onJudge}
      />
      {busy === null ? null : (
        <Alert tone="info" title="이 짝의 평가">
          {busy}
        </Alert>
      )}
      {queue === null ? (
        lastDuration === null ? null : (
          <p className="text-small text-text-muted">{lastDuration}</p>
        )
      ) : (
        <Alert tone="info" title={queue.title}>
          <span>{queue.body}</span>
          {lastDuration === null ? null : <span> {lastDuration}</span>}
        </Alert>
      )}
    </Dialog>
  );
}
