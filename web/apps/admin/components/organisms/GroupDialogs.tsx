"use client";

// 그룹 화면의 창 넷(group-kb 명세 "화면", 그려 둔 보드 group-create, group-edit, group-delete-denied, group-delete). 생성 창(화면 25),
// 수정 창(26), 삭제 거부 창(27), 삭제 확인 창(28)이다. 서버 요청은 모르고 처리기로 받는다. 요청이 가는 동안 단추는 `loading` 이고
// 창은 닫히지 않는다. 요청이 실패하면 창 안에 알림이 서고 창은 그대로 둔다(쓰는 쪽이 닫을 때만 닫는다). 칸에 걸리는 거절(이름
// 규칙, 이름 겹침)은 그 칸 아래에, 그 밖의 거절은 창 위쪽의 위험 알림으로 보인다. 삭제 거부 창의 본문은 그려 둔 보드와 다르다. 보드는
// 문서를 다른 그룹으로 옮기는 길을 안내하는데, 화면에 문서를 골라 옮기는 단추는 없어 원천의 그룹 바꾸기와 삭제를 안내한다(티켓 11).
import { Button, TextField } from "@rag-engine/ui";
import { type ReactNode, useId } from "react";
import { describeFailure, type RequestFailure } from "../../api/failure";
import type { GroupRemaining } from "../../api/groups";
import { endDate, type GroupIssues } from "../../format/groups";
import { CopyUuid } from "../molecules/CopyUuid";
import { Dialog } from "../molecules/Dialog";
import { FailureAlert } from "../molecules/FailureAlert";

/** 실패의 알림. `message` 를 주면 서버 문구 대신 그 말을 보인다(요청 식별자는 실패에서 읽는다). */
function DialogFailure({
  title,
  failure,
  message: chosen,
}: {
  readonly title: string;
  readonly failure: RequestFailure | null;
  readonly message?: string | undefined;
}) {
  if (failure === null) {
    return null;
  }
  const { message, requestId } = describeFailure(failure);
  return <FailureAlert title={title} message={chosen ?? message} requestId={requestId} />;
}

function Mono({ children }: { readonly children: string }) {
  return <span className="font-mono text-mono">{children}</span>;
}

/** 생성 창과 수정 창이 다루는 칸의 값. */
export interface GroupFormValue {
  readonly name: string;
  readonly description: string;
}

interface GroupFormDialogProps {
  /** 창의 갈래. 수정 창은 그룹의 UUID 를 함께 보인다. */
  readonly mode: { readonly kind: "create" } | { readonly kind: "edit"; readonly uuid: string };
  readonly value: GroupFormValue;
  readonly onChange: (value: GroupFormValue) => void;
  readonly issues: GroupIssues;
  readonly pending: boolean;
  /** 칸을 가리지 못한 실패. 창 위쪽의 알림으로 보인다. */
  readonly failure: RequestFailure | null;
  readonly onSubmit: () => void;
  readonly onClose: () => void;
}

/** 그룹의 이름과 설명을 적는 창. 생성 창이고 수정 창이다. */
export function GroupFormDialog({
  mode,
  value,
  onChange,
  issues,
  pending,
  failure,
  onSubmit,
  onClose,
}: GroupFormDialogProps) {
  const formId = useId();
  const creating = mode.kind === "create";
  return (
    <Dialog
      title={creating ? "그룹 생성" : "그룹 수정"}
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button type="submit" form={formId} variant="primary" loading={pending}>
            {creating ? "생성" : "저장"}
          </Button>
        </>
      }
    >
      <DialogFailure
        title={creating ? "그룹을 생성하지 못했습니다" : "그룹을 수정하지 못했습니다"}
        failure={issues.rest === undefined ? null : failure}
        message={issues.rest}
      />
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
          help={creating ? "한글도 씁니다. 나중에 수정할 수 있습니다." : undefined}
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
        {mode.kind === "edit" ? (
          <div className="flex flex-col gap-2">
            <span className="text-small text-text-muted">UUID</span>
            <CopyUuid value={mode.uuid} />
            <p className="text-small text-text-muted">
              이름을 수정해도 UUID는 그대로라 UUID로 이 그룹을 가리키는 프로그램은 그대로
              동작합니다.
            </p>
          </div>
        ) : (
          <p className="text-small text-text-muted">
            생성한 그룹은 지식베이스에 넣어야 그 문서가 검색됩니다. 지식베이스 화면에서 넣습니다.
          </p>
        )}
      </form>
    </Dialog>
  );
}

const ROW =
  "flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 border-b border-border px-3 py-2 last:border-b-0";

function Count({ children, unit }: { readonly children: number; readonly unit: string }) {
  return (
    <span>
      <span className="font-mono text-mono">{children}</span>
      {unit}
    </span>
  );
}

function RemainingRow({
  label,
  count,
  unit,
  note,
}: {
  readonly label: string;
  readonly count: number;
  readonly unit: string;
  readonly note?: ReactNode;
}) {
  return (
    <li className={ROW}>
      <span className="text-text-muted">{label}</span>
      <Count unit={unit}>{count}</Count>
      {note === undefined ? null : (
        <span className="w-full text-small text-text-muted">{note}</span>
      )}
    </li>
  );
}

interface GroupDeniedDialogProps {
  readonly name: string;
  readonly remaining: GroupRemaining;
  /** 남은 문서를 그룹으로 거른 문서 목록의 주소. */
  readonly documentsHref: string;
  readonly onClose: () => void;
}

/** 삭제 거부 창. 무엇이 몇 건 남았는지와 보관 기간이 끝나는 날을 보인다. 삭제 단추는 눌리지 않는다. */
export function GroupDeniedDialog({
  name,
  remaining,
  documentsHref,
  onClose,
}: GroupDeniedDialogProps) {
  const ends = remaining.retentionEndsAt;
  const holdNote =
    ends === null ? undefined : (
      <>
        보관 기간이 끝나는 <Mono>{endDate(ends)}</Mono> 뒤에 사라집니다
      </>
    );
  return (
    <Dialog
      title={`${name} 그룹을 삭제할 수 없습니다`}
      onClose={onClose}
      actions={
        <>
          <Button variant="secondary" onClick={onClose}>
            닫기
          </Button>
          <Button variant="danger" disabled>
            그룹 삭제
          </Button>
        </>
      }
    >
      <p className="text-body">
        문서와 원천이 남은 그룹은 삭제하지 않습니다. 원천 설정에서 원천의 그룹을 바꾸면 그 원천의
        문서도 함께 옮겨집니다. 남은 문서와 원천은 삭제해 그룹을 비운 뒤 삭제하세요.
      </p>
      <ul
        aria-label="남은 것"
        className="m-0 flex list-none flex-col rounded-m border border-border bg-bg p-0 text-body"
      >
        <RemainingRow
          label="문서"
          count={remaining.documentCount}
          unit="건"
          note={
            remaining.documentCount === 0 ? undefined : (
              // 문서 화면이 첫 그림에서 주소의 `group` 을 읽게 전체를 새로 불러온다(`Link` 를 쓰지 않는 까닭은
              // `.scratch/eval-screen/probes/link-address/`).
              <a href={documentsHref} className="text-body text-accent hover:text-text">
                문서 목록에서 보기
              </a>
            )
          }
        />
        <RemainingRow
          label="임시 삭제한 문서"
          count={remaining.deletedDocumentCount}
          unit="건"
          note={remaining.deletedDocumentCount === 0 ? undefined : holdNote}
        />
        <RemainingRow label="원천" count={remaining.sourceCount} unit="개" />
        <RemainingRow
          label="보관 중인 원천"
          count={remaining.deletedSourceCount}
          unit="개"
          note={remaining.deletedSourceCount === 0 ? undefined : holdNote}
        />
      </ul>
    </Dialog>
  );
}

interface GroupConfirmDialogProps {
  readonly name: string;
  readonly pending: boolean;
  readonly failure: RequestFailure | null;
  /** 실패를 이 말로 보인다(없는 그룹이 된 때의 문장). */
  readonly message?: string | undefined;
  readonly onConfirm: () => void;
  readonly onClose: () => void;
}

/** 삭제 확인 창. 비어 있는 그룹만 여기에 온다. */
export function GroupConfirmDialog({
  name,
  pending,
  failure,
  message,
  onConfirm,
  onClose,
}: GroupConfirmDialogProps) {
  return (
    <Dialog
      title={`${name} 그룹을 삭제합니다`}
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button variant="danger" loading={pending} onClick={onConfirm}>
            그룹 삭제
          </Button>
        </>
      }
    >
      <DialogFailure title="그룹을 삭제하지 못했습니다" failure={failure} message={message} />
      <p className="text-body">이 그룹에는 문서와 원천이 없습니다. 삭제하면 되돌릴 수 없습니다.</p>
    </Dialog>
  );
}

/** 삭제 누른 뒤 그룹을 읽는 동안 보이는 창. 읽기가 끝나면 거부 창이나 확인 창으로 바뀐다. */
export function GroupCheckingDialog({
  name,
  failure,
  message,
  onClose,
}: {
  readonly name: string;
  readonly failure: RequestFailure | null;
  readonly message?: string | undefined;
  readonly onClose: () => void;
}) {
  return (
    <Dialog
      title={`${name} 그룹을 삭제합니다`}
      onClose={onClose}
      actions={
        <Button variant="secondary" onClick={onClose}>
          닫기
        </Button>
      }
    >
      {failure === null ? (
        <p role="status" className="text-body text-text-muted">
          남은 문서와 원천을 세는 중입니다.
        </p>
      ) : (
        <DialogFailure title="그룹을 읽지 못했습니다" failure={failure} message={message} />
      )}
    </Dialog>
  );
}
