"use client";

// 토큰 화면의 창 셋(admin 명세 "토큰", 그려 둔 보드 fx-tokens-issue, fx-tokens-issued, fx-tokens-revoke). 발급 양식, 발급한 값
// 보기, 회수 확인이다. 서버 요청은 모르고 처리기로 받는다. 요청이 가는 동안 단추는 `loading` 이고 창은 닫히지 않는다. 요청이
// 실패하면 창 안에 알림이 서고 창은 그대로 둔다(쓰는 쪽이 닫을 때만 닫는다).
//
// 발급한 값 창은 값을 props 로만 받아 그린다. 값을 어디에도 적어 두지 않고(브라우저 저장소도 캐시도 아니다), 복사 단추는 클립보드에만
// 쓴다. 창을 닫으면 쓰는 쪽이 값을 버린다.
import { Alert, Button, TextField } from "@rag-engine/ui";
import { useId, useState } from "react";
import { describeFailure, type RequestFailure } from "../../api/failure";
import type { IssuedToken, KnowledgeBaseOption, TokenRole } from "../../api/tokens";
import { fullTime } from "../../format/time";
import type { TokenIssues } from "../../format/tokenIssues";
import { scopeText } from "../../format/tokens";
import { Dialog } from "../molecules/Dialog";
import { FailureAlert } from "../molecules/FailureAlert";
import { MultiSelectField } from "../molecules/MultiSelectField";

function Mono({ children }: { readonly children: string }) {
  return <span className="font-mono text-mono">{children}</span>;
}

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

/** 발급 양식의 값. 지식베이스는 고른 것의 UUID 들이고, 비면 전부다. */
export interface IssueValue {
  readonly name: string;
  readonly role: TokenRole;
  readonly knowledgeBases: readonly string[];
  /** 만료 시각 칸에 적은 글. 비면 만료가 없다. */
  readonly expiryText: string;
}

const ROLES: readonly { readonly role: TokenRole; readonly help: string }[] = [
  { role: "reader", help: "AI 클라이언트가 MCP의 검색 도구만 부릅니다." },
  {
    role: "admin",
    help: "관리 API, 수집 API, MCP를 모두 부릅니다. 문서를 보내는 시스템과 스크립트에 줍니다.",
  },
];

interface RolePickerProps {
  readonly value: TokenRole;
  readonly disabled: boolean;
  readonly onChange: (role: TokenRole) => void;
}

function RolePicker({ value, disabled, onChange }: RolePickerProps) {
  const name = useId();
  return (
    <fieldset className="m-0 flex min-w-0 flex-col gap-2 border-0 p-0">
      <legend className="mb-2 p-0 text-small font-medium text-text">역할</legend>
      {ROLES.map(({ role, help }) => {
        const selected = value === role;
        return (
          <label
            key={role}
            className={`flex items-start gap-3 rounded-m border p-3 ${selected ? "border-accent bg-bg-selected" : "border-border bg-bg"} ${disabled ? "cursor-not-allowed" : "cursor-pointer"}`}
          >
            <input
              type="radio"
              name={name}
              checked={selected}
              disabled={disabled}
              onChange={() => {
                onChange(role);
              }}
              className="mt-1 accent-accent"
            />
            <span className="flex flex-col gap-1">
              <span className="font-mono text-mono font-medium">{role}</span>
              <span className="text-small text-text-muted">{help}</span>
            </span>
          </label>
        );
      })}
    </fieldset>
  );
}

/**
 * 지식베이스 칸의 도움말. 목록을 아직 읽지 못했으면(읽는 중이거나 읽기가 실패했다) 고를 수 있는 것이 "전부"뿐이라, 지금 발급하면
 * 의도보다 넓은 토큰이 나올 수 있다고 알린다(원칙 V). 고르지 않으면 전부이고 나중에 생성한 지식베이스도 든다는 것은 그려 둔
 * 보드(tok-issue)의 말이다.
 */
function scopeHelp(
  isAdmin: boolean,
  knowledgeBases: readonly KnowledgeBaseOption[] | null,
): string {
  if (isAdmin) {
    return "admin 토큰은 지식베이스를 가리지 않습니다.";
  }
  if (knowledgeBases === null) {
    return "지식베이스 목록을 읽는 중이거나 읽지 못했습니다. 그동안 발급하면 모든 지식베이스를 검색하는 토큰이 됩니다.";
  }
  return "reader가 검색할 지식베이스입니다. 고르지 않으면 모든 지식베이스를 검색하며, 나중에 생성한 지식베이스도 포함됩니다.";
}

interface IssueTokenDialogProps {
  readonly value: IssueValue;
  readonly onChange: (value: IssueValue) => void;
  /** 읽은 지식베이스. 이름으로 보이고 UUID 를 돌려준다. 아직 읽지 못했으면 null 이다. */
  readonly knowledgeBases: readonly KnowledgeBaseOption[] | null;
  readonly issues: TokenIssues;
  readonly pending: boolean;
  /** 칸을 가리지 못한 실패. 창 위쪽의 알림으로 보인다. */
  readonly failure: RequestFailure | null;
  readonly onSubmit: () => void;
  readonly onClose: () => void;
}

export function IssueTokenDialog({
  value,
  onChange,
  knowledgeBases,
  issues,
  pending,
  failure,
  onSubmit,
  onClose,
}: IssueTokenDialogProps) {
  const formId = useId();
  const set = (changes: Partial<IssueValue>): void => {
    onChange({ ...value, ...changes });
  };
  const options = knowledgeBases ?? [];
  const isAdmin = value.role === "admin";
  const help = scopeHelp(isAdmin, knowledgeBases);
  return (
    <Dialog
      title="토큰 발급"
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button type="submit" form={formId} variant="primary" loading={pending}>
            발급
          </Button>
        </>
      }
    >
      <form
        id={formId}
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          onSubmit();
        }}
        className="m-0 flex flex-col gap-6"
      >
        {/* 칸에서 Enter 를 누르면 브라우저는 폼 안의 제출 단추를 누른 것으로 친다. 보이는 "발급" 단추는 창 아래(폼 밖)에 있어, 보이지 않는 제출 단추를 하나 둔다. */}
        <button type="submit" hidden />
        <TextField
          label="이름"
          value={value.name}
          disabled={pending}
          placeholder="claude-desktop-team"
          help="어느 프로그램에 준 토큰인지 알아볼 수 있게 짓습니다."
          error={issues.name ?? null}
          onChange={(name) => {
            set({ name });
          }}
        />
        <RolePicker
          value={value.role}
          disabled={pending}
          onChange={(role) => {
            set({ role });
          }}
        />
        <MultiSelectField
          label="지식베이스"
          noun="지식베이스"
          options={options}
          value={isAdmin ? [] : value.knowledgeBases}
          disabled={pending || isAdmin}
          help={help}
          error={issues.knowledgeBases ?? null}
          onChange={(chosen) => {
            set({ knowledgeBases: chosen });
          }}
        />
        <TextField
          label="만료 시각"
          optional
          value={value.expiryText}
          disabled={pending}
          placeholder="예: 2027-05-31 00:00"
          help="비우면 회수할 때까지 씁니다."
          error={issues.expiresAt ?? null}
          onChange={(expiryText) => {
            set({ expiryText });
          }}
        />
      </form>
      <DialogFailure title="토큰을 발급하지 못했습니다" failure={failure} message={issues.rest} />
    </Dialog>
  );
}

type CopyState = "idle" | "copied" | "failed";

interface IssuedTokenDialogProps {
  /** 방금 발급한 토큰. 원문(`token`)이 든 응답이다. */
  readonly issued: IssuedToken;
  readonly onClose: () => void;
}

export function IssuedTokenDialog({ issued, onClose }: IssuedTokenDialogProps) {
  const [copy, setCopy] = useState<CopyState>("idle");
  const copyValue = async (): Promise<void> => {
    try {
      await navigator.clipboard.writeText(issued.token);
      setCopy("copied");
    } catch {
      // 클립보드는 https 나 localhost 에서만 쓸 수 있고, 권한이 없을 수도 있다. 값은 눌러 전부 고르는 칸이라 손으로 복사할 수 있다.
      setCopy("failed");
    }
  };
  return (
    <Dialog
      title={
        <>
          <Mono>{issued.name}</Mono> 토큰을 발급했습니다
        </>
      }
      onClose={onClose}
      actions={
        <Button variant="secondary" onClick={onClose}>
          닫기
        </Button>
      }
    >
      <Alert tone="warning" title="이 값은 지금 한 번만 보입니다">
        서버는 토큰의 해시만 둡니다. 창을 닫기 전에 복사해 프로그램 설정에 넣으세요. 잃으면 회수하고
        새로 발급합니다.
      </Alert>
      <div className="flex items-start gap-2 rounded-m border border-border bg-bg p-3">
        <code className="min-w-0 flex-1 font-mono text-mono wrap-anywhere select-all">
          {issued.token}
        </code>
        <Button
          variant="secondary"
          onClick={() => {
            void copyValue();
          }}
        >
          복사
        </Button>
      </div>
      {copy === "idle" ? null : (
        <p role="status" className="text-small text-text-muted">
          {copy === "copied"
            ? "복사했습니다."
            : "복사하지 못했습니다. 값을 눌러 전부 고른 뒤 직접 복사하세요."}
        </p>
      )}
      <div className="flex flex-col gap-1">
        <p className="text-small text-text-muted">
          역할 <Mono>{issued.role}</Mono>, 지식베이스 {scopeText(issued)},{" "}
          {issued.expires_at === null ? (
            "만료 없음"
          ) : (
            <>
              만료 <Mono>{fullTime(issued.expires_at)}</Mono>
            </>
          )}
        </p>
        <p className="text-small text-text-muted">
          MCP 클라이언트에는 머리 <Mono>Authorization: Bearer &lt;토큰&gt;</Mono>으로 넣습니다.
        </p>
      </div>
    </Dialog>
  );
}

interface RevokeTokenDialogProps {
  readonly name: string;
  readonly pending: boolean;
  readonly failure: RequestFailure | null;
  readonly onConfirm: () => void;
  readonly onClose: () => void;
}

export function RevokeTokenDialog({
  name,
  pending,
  failure,
  onConfirm,
  onClose,
}: RevokeTokenDialogProps) {
  return (
    <Dialog
      title={
        <>
          <Mono>{name}</Mono> 토큰을 회수합니다
        </>
      }
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button variant="danger" loading={pending} onClick={onConfirm}>
            회수
          </Button>
        </>
      }
    >
      <ul className="m-0 flex list-disc flex-col gap-2 pl-6 text-body">
        <li>이 토큰으로 오는 요청은 곧바로 거부됩니다.</li>
        <li>되돌릴 수 없습니다. 다시 쓰려면 새로 발급해 프로그램 설정을 바꾸세요.</li>
      </ul>
      <DialogFailure title="토큰을 회수하지 못했습니다" failure={failure} />
    </Dialog>
  );
}
