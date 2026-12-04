"use client";

// 계정 만들기 창(admin 명세 "계정 관리", 그려 둔 보드 fx-accounts-create). 계정 이름 칸 하나와 읽기만 하는 "단계: 관리자" 칸이다.
// 이름은 칸을 떠날 때 규칙에 대 보고(서버가 다시 본다), 보낼 때도 한 번 더 본다. 규칙을 어기면 보내지 않는다. 같은 이름의
// 계정이 있으면(409) 칸 아래에 "이 이름의 계정이 있습니다(비활성 계정 포함)."를 보이고, 서버가 이름이 규칙을 어겼다고 하면(422)
// 규칙 문구를 보인다. 만들면 곧바로 비밀번호 링크 창으로 이어진다(`onCreated`). 요청이 가는 동안에는 창을 닫지 않는다.
import { Button, TextField } from "@rag-engine/ui";
import { useState } from "react";
import type { AccountCreation, IssuedLink } from "../../api/accounts";
import { describeFailure } from "../../api/failure";
import { FailureAlert } from "../molecules/FailureAlert";
import { Modal } from "../molecules/Modal";

/** 계정 이름의 규칙. 서버는 영문 대문자만 소문자로 바꾼 뒤 이 규칙에 댄다. */
const NAME_RULE = /^[a-z0-9][a-z0-9._-]{2,31}$/;
const NAME_HELP =
  "영문 소문자, 숫자, . _ - 로 3~32자입니다. 영문자나 숫자로 시작합니다. 한 번 쓴 이름은 다시 쓸 수 없습니다.";
const NAME_INVALID =
  "규칙에 맞지 않는 이름입니다. 영문 소문자, 숫자, . _ - 로 3~32자이고 영문자나 숫자로 시작해야 합니다.";
const NAME_TAKEN = "이 이름의 계정이 있습니다(비활성 계정 포함).";

function followsRule(name: string): boolean {
  return NAME_RULE.test(name.replace(/[A-Z]/g, (letter) => letter.toLowerCase()));
}

interface CreateAccountDialogProps {
  readonly onCreate: (name: string) => Promise<AccountCreation>;
  /** 계정을 만들었다. 이 창은 닫고 링크 창으로 이어 간다. */
  readonly onCreated: (link: IssuedLink) => void;
  readonly onClose: () => void;
}

export function CreateAccountDialog({ onCreate, onCreated, onClose }: CreateAccountDialogProps) {
  const [name, setName] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [failure, setFailure] = useState<unknown>(null);
  const [pending, setPending] = useState(false);

  /** 칸을 떠날 때 규칙에 대 본다. 비어 있으면 아직 적지 않은 것이라 탓하지 않는다. */
  function checkName(): void {
    if (name !== "" && !followsRule(name)) {
      setProblem(NAME_INVALID);
    }
  }

  async function submit(): Promise<void> {
    if (pending) {
      return;
    }
    if (!followsRule(name)) {
      setProblem(NAME_INVALID);
      return;
    }
    setPending(true);
    setFailure(null);
    let result: AccountCreation;
    try {
      result = await onCreate(name);
    } catch (cause) {
      setFailure(cause);
      setPending(false);
      return;
    }
    setPending(false);
    // 요청의 결과를 화면에 옮기는 일은 요청의 실패와 따로 둔다. `onCreated` 가 던진 오류를 "계정을 만들지 못했습니다"로
    // 잘못 보이지 않게 하려는 것이다.
    if (result.kind === "created") {
      onCreated(result.link);
    } else if (result.kind === "taken") {
      setProblem(NAME_TAKEN);
    } else {
      setProblem(NAME_INVALID);
    }
  }

  const failureText = failure === null ? null : describeFailure(failure);
  return (
    <Modal
      title="계정 만들기"
      onClose={() => {
        if (!pending) {
          onClose();
        }
      }}
    >
      <form
        className="flex flex-col gap-6"
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          void submit();
        }}
      >
        {failureText === null ? null : (
          <FailureAlert
            title="계정을 만들지 못했습니다"
            message={failureText.message}
            requestId={failureText.requestId}
          />
        )}
        <div className="flex flex-col gap-2">
          <TextField
            label="계정 이름"
            name="name"
            autoComplete="off"
            value={name}
            disabled={pending}
            error={problem}
            onChange={(value) => {
              setName(value);
              setProblem(null);
            }}
            onBlur={checkName}
          />
          <p className="text-small text-text-muted">{NAME_HELP}</p>
        </div>
        <div className="flex flex-col gap-2">
          <span className="text-small font-medium">단계</span>
          <div className="flex h-control items-center rounded-m border border-border bg-bg px-3 text-body text-text-muted">
            관리자
          </div>
        </div>
        <div className="flex flex-wrap items-center justify-end gap-2 border-t border-border pt-4">
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button type="submit" loading={pending}>
            만들기
          </Button>
        </div>
      </form>
    </Modal>
  );
}
