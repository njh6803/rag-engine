"use client";

// 백업 예약 생성·수정 창(backup-upgrade 명세 "화면", "백업 예약", 그려 둔 보드 bk-create, bk-edit, bk-create-m, 티켓 14). 생성 창의
// 칸은 이름, 일정, 보관 개수(1에서 100, 기본 7), "생성한 뒤 바로 켜기"(기본 켜짐)이다. 수정 창은 이름을 글자로만 보이고 "이름은
// 수정할 수 없습니다."를 적으며 일정과 보관 개수만 보낸다. 일정은 일정 고르기(원천과 같은 부품에서 "일정 없음"을 뺀 것) 아래에
// 풀이 한 줄과 다음 실행 세 번을 보인다.
//
// 서버가 거절한 값은 그 칸에 보인다(`backupScheduleIssuesOf`). 이름이 겹치거나(409) 꼴이 맞지 않거나 예약어이면 이름 칸에, 일정이
// 틀리면 서버가 쓴 글이 직접 쓰기 칸 아래에, 보관 개수가 범위 밖이면 그 칸에 서고, 칸을 가리지 못한 실패(없는 예약, 서버 오류,
// 응답을 받지 못함)는 창 안의 알림이다. 이름, 보관 개수, 직접 쓴 일정은 서버에 보내기 전에 같은 규칙으로 먼저 보고(서버가 다시
// 본다) 맞지 않으면 보내지 않는다. 요청이 가는 동안에는 창을 닫지 않고 제출이 겹쳐 와도 요청은 하나다.
//
// 이 부품은 서버 요청을 모른다. 요청은 `actions` 로 받는다. 응답 뒤에 예약 목록을 다시 읽는 일은 그 쪽(훅)이 한다.
import { Button, Switch, TextField } from "@rag-engine/ui";
import { useState } from "react";
import type { BackupScheduleItem } from "../../api/backups";
import {
  backupScheduleWords,
  fieldCountMessage,
  NAME_HELP,
  nameProblem,
  RETENTION_INVALID,
  retentionOf,
  SCHEDULE_EMPTY,
} from "../../format/backupSchedule";
import {
  type BackupScheduleIssues,
  backupScheduleIssuesOf,
} from "../../format/backupScheduleIssues";
import { draftOf, expressionOf, type ScheduleDraft } from "../../format/schedule";
import { type BackupActions, useSchedulePreview } from "../../hooks/queries/backups";
import { FailureAlert } from "../molecules/FailureAlert";
import { Modal } from "../molecules/Modal";
import { SchedulePicker, ScheduleTimezoneNote } from "./SchedulePicker";
import { SchedulePreviewPanel } from "./SchedulePreviewPanel";

/** 새 예약을 만들 때 일정 고르기가 처음 가리키는 일정(매일 02:00). */
const DEFAULT_SCHEDULE = "0 2 * * *";
const DEFAULT_RETENTION = 7;

interface BackupScheduleDialogProps {
  /** 고칠 예약. 없으면(null) 새 예약을 생성한다. */
  readonly schedule: BackupScheduleItem | null;
  readonly actions: Pick<BackupActions, "createSchedule" | "updateSchedule" | "previewSchedule">;
  readonly onClose: () => void;
}

/** 칸 하나의 말을 지운다. 그 칸을 고치기 시작하면 앞서 서버가 거절한 말은 낡은 것이다. 창 안의 알림은 그대로 둔다. */
function cleared(
  issues: BackupScheduleIssues,
  key: "name" | "schedule" | "retention",
): BackupScheduleIssues {
  const { name, schedule, retention, rest, requestId } = issues;
  return {
    ...(key !== "name" && name !== undefined ? { name } : {}),
    ...(key !== "schedule" && schedule !== undefined ? { schedule } : {}),
    ...(key !== "retention" && retention !== undefined ? { retention } : {}),
    ...(rest === undefined ? {} : { rest }),
    ...(requestId === undefined ? {} : { requestId }),
  };
}

export function BackupScheduleDialog({ schedule, actions, onClose }: BackupScheduleDialogProps) {
  const editing = schedule !== null;
  const [name, setName] = useState("");
  const [draft, setDraft] = useState<ScheduleDraft>(() =>
    draftOf(schedule === null ? DEFAULT_SCHEDULE : schedule.schedule),
  );
  const [retention, setRetention] = useState(
    String(schedule === null ? DEFAULT_RETENTION : schedule.retention),
  );
  const [enabled, setEnabled] = useState(true);
  const [pending, setPending] = useState(false);
  const [issues, setIssues] = useState<BackupScheduleIssues>({});

  const expression = expressionOf(draft) ?? "";
  const preview = useSchedulePreview(expression, actions.previewSchedule);

  /** 서버에 보내기 전에 보는 칸들. 맞지 않는 칸마다 그 말을 돌려준다. */
  function problems(): BackupScheduleIssues {
    const found: { name?: string; schedule?: string; retention?: string } = {};
    if (!editing) {
      const nameError = nameProblem(name.trim());
      if (nameError !== null) {
        found.name = nameError;
      }
    }
    if (expression === "") {
      found.schedule = SCHEDULE_EMPTY;
    } else {
      const countError = fieldCountMessage(expression);
      if (countError !== null) {
        found.schedule = countError;
      }
    }
    if (retentionOf(retention) === null) {
      found.retention = RETENTION_INVALID;
    }
    return found;
  }

  async function submit(): Promise<void> {
    if (pending) {
      return;
    }
    const found = problems();
    const kept = retentionOf(retention);
    if (Object.keys(found).length > 0 || kept === null) {
      setIssues(found);
      return;
    }
    setPending(true);
    setIssues({});
    try {
      if (schedule === null) {
        await actions.createSchedule({
          name: name.trim(),
          schedule: expression,
          retention: kept,
          enabled,
        });
      } else {
        await actions.updateSchedule(schedule.name, { schedule: expression, retention: kept });
      }
    } catch (cause) {
      setIssues(backupScheduleIssuesOf(cause));
      setPending(false);
      return;
    }
    onClose();
  }

  const scheduleError = issues.schedule ?? (preview.kind === "rejected" ? preview.message : null);
  const restTitle = editing ? "예약을 수정하지 못했습니다" : "예약을 생성하지 못했습니다";
  return (
    <Modal
      title={editing ? `${schedule.name} 예약 수정` : "백업 예약 생성"}
      onClose={() => {
        if (!pending) {
          onClose();
        }
      }}
    >
      <form
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
        className="flex flex-col gap-4"
      >
        {issues.rest === undefined ? null : (
          <FailureAlert
            title={restTitle}
            message={issues.rest}
            requestId={issues.requestId ?? null}
          />
        )}
        {editing ? (
          <div className="flex flex-col gap-1">
            <span className="text-small font-medium">이름</span>
            <span className="font-mono text-mono wrap-anywhere">{schedule.name}</span>
            <span className="text-small text-text-muted">이름은 수정할 수 없습니다.</span>
          </div>
        ) : (
          <TextField
            label="이름"
            value={name}
            disabled={pending}
            help={NAME_HELP}
            error={issues.name ?? null}
            onChange={(value) => {
              setName(value);
              setIssues((current) => cleared(current, "name"));
            }}
          />
        )}
        <SchedulePicker
          draft={draft}
          disabled={pending}
          allowNone={false}
          error={scheduleError}
          onChange={(next) => {
            setDraft(next);
            setIssues((current) => cleared(current, "schedule"));
          }}
          footer={
            <>
              <SchedulePreviewPanel
                sentence={backupScheduleWords(expression).sentence}
                state={preview}
              />
              <ScheduleTimezoneNote />
            </>
          }
        />
        <TextField
          label="보관 개수"
          value={retention}
          inputMode="numeric"
          disabled={pending}
          help="이 예약이 생성한 백업 가운데 최근 것부터 이만큼 남기고 오래된 것을 삭제합니다. 지금 백업과 명령으로 생성한 백업은 세지 않습니다."
          error={issues.retention ?? null}
          onChange={(value) => {
            setRetention(value);
            setIssues((current) => cleared(current, "retention"));
          }}
        />
        {editing ? (
          <p className="text-small text-text-muted">
            보관 개수를 줄이면 다음 예약 백업이 끝난 뒤 넘치는 백업이 삭제됩니다.
          </p>
        ) : (
          <Switch
            label="생성한 뒤 바로 켜기"
            checked={enabled}
            disabled={pending}
            onChange={setEnabled}
          />
        )}
        <div className="flex flex-col-reverse gap-2 border-t border-border pt-4 wide:flex-row wide:items-center wide:justify-end">
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button type="submit" loading={pending}>
            {editing ? "저장" : "생성"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}
