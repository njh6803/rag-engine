// 내 비밀번호 바꾸기 화면의 본문(admin 명세 "비밀번호 링크와 내 비밀번호 바꾸기", 그려 둔 보드 fx-my-password). 화면 머리와 카드
// 안의 지금 비밀번호 칸, 새 비밀번호 칸과 처음부터 보이는 규칙 목록, 새 비밀번호 다시 칸, 안내 한 줄, 단추가 위에서 아래로 선다.
// 규칙은 칸에 적는 대로 미리 대 보이고(`passwordRules`), 다 맞추지 않고 누르면 보내지 않고 규칙 목록을 위험 색으로 바꾼다. 두
// 칸이 다르면 보내지 않고 둘째 칸 아래에 알린다.
//
// 서버의 422 는 칸마다 그 칸 아래에 알리고(지금 비밀번호가 맞지 않습니다, 새 비밀번호가 규칙을 어겼습니다), 409 는 계정이
// 잠겼다는 알림이다. 성공하면 칸을 비운다. 칸들을 새로 세워 비우므로(`changes` 를 열쇠로) 새 비밀번호가 화면에 남지 않는다.
import { Alert, Button, Card, TextField } from "@rag-engine/ui";
import { useState } from "react";
import { describeFailure, type RequestFailure } from "../../api/failure";
import { FailureAlert } from "../molecules/FailureAlert";
import { PasswordRuleList } from "../molecules/PasswordRuleList";
import { PASSWORD_MAX, checkPassword } from "../molecules/passwordRules";
import { ScreenHeader } from "../molecules/ScreenHeader";

/** 바꾸는 요청 하나의 상태(훅 `useChangePassword` 가 낸다). */
export interface ChangePasswordState {
  readonly pending: boolean;
  /** 바뀌었다. 다음 시도를 보내면 걷힌다. */
  readonly changed: boolean;
  /** 계정이 잠겼다(409). */
  readonly locked: boolean;
  /** 지금 비밀번호 칸 아래에 보일 글(422). */
  readonly currentError: string | null;
  /** 서버가 새 비밀번호 칸에 단 글(422). */
  readonly newError: string | null;
  /** 지금까지 바뀐 횟수. 칸들을 새로 세우는 열쇠다. */
  readonly changes: number;
  /** 서버에 닿지 못함, 서버의 오류. 없으면 null 이다. */
  readonly failure: RequestFailure | null;
}

interface ChangePasswordFormProps {
  /** 로그인한 계정의 이름. 화면 머리의 설명에 든다. */
  readonly name: string;
  readonly state: ChangePasswordState;
  /** 로그인이 길어야 몇 분 안에 끊기는지(`token_minutes`). 보내기 전의 안내와 바꾼 뒤의 알림에 든다. */
  readonly tokenMinutes: number;
  readonly onSubmit: (currentPassword: string, newPassword: string) => Promise<void>;
}

export function ChangePasswordForm({
  name,
  state,
  tokenMinutes,
  onSubmit,
}: ChangePasswordFormProps) {
  const failureText = state.failure === null ? null : describeFailure(state.failure);
  return (
    <section className="flex max-w-panel flex-col gap-6">
      <ScreenHeader
        title="비밀번호 바꾸기"
        description={
          <>
            <span className="font-mono text-mono">{name}</span>의 비밀번호를 바꿉니다.
          </>
        }
      />
      {state.changed ? (
        <Alert tone="info" title="비밀번호를 바꿨습니다">
          다른 곳의 로그인은 길어야 {tokenMinutes}분 안에 끊깁니다.
        </Alert>
      ) : null}
      {state.locked ? (
        <Alert tone="danger" title="계정이 잠겼습니다">
          잠시 뒤에 다시 하거나 시스템 관리자에게 잠금을 풀어 달라고 하세요.
        </Alert>
      ) : null}
      {failureText === null ? null : (
        <FailureAlert
          title="비밀번호를 바꾸지 못했습니다"
          message={failureText.message}
          requestId={failureText.requestId}
        />
      )}
      <Card padding="4">
        <Fields key={state.changes} state={state} tokenMinutes={tokenMinutes} onSubmit={onSubmit} />
      </Card>
    </section>
  );
}

function Fields({
  state,
  tokenMinutes,
  onSubmit,
}: {
  readonly state: ChangePasswordState;
  readonly tokenMinutes: number;
  readonly onSubmit: (currentPassword: string, newPassword: string) => Promise<void>;
}) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [edited, setEdited] = useState(false);
  const [newEdited, setNewEdited] = useState(false);
  const check = checkPassword(next);
  const differs = submitted && next !== again;

  function submit(): void {
    setSubmitted(true);
    if (!check.ok || next !== again) {
      return;
    }
    setEdited(false);
    setNewEdited(false);
    void onSubmit(current, next);
  }

  return (
    <form
      className="flex flex-col gap-6 p-2"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <TextField
        label="지금 비밀번호"
        type="password"
        name="current_password"
        autoComplete="current-password"
        value={current}
        error={edited ? null : state.currentError}
        onChange={(value) => {
          setEdited(true);
          setCurrent(value);
        }}
      />
      <div className="flex flex-col gap-2">
        <TextField
          label="새 비밀번호"
          type="password"
          name="new_password"
          autoComplete="new-password"
          value={next}
          error={
            check.tooLong
              ? `${String(PASSWORD_MAX)}자 이하로 줄이세요.`
              : newEdited
                ? null
                : state.newError
          }
          onChange={(value) => {
            setNewEdited(true);
            setNext(value);
          }}
        />
        <PasswordRuleList check={check} submitted={submitted} />
      </div>
      <TextField
        label="새 비밀번호 다시"
        type="password"
        name="new_password_again"
        autoComplete="new-password"
        value={again}
        error={differs ? "위 칸과 같지 않습니다." : null}
        onChange={setAgain}
      />
      <p className="text-small text-text-muted">
        바꾸면 이 계정의 다른 곳 로그인은 길어야 {tokenMinutes}분 안에 끊깁니다. 이 브라우저의
        로그인은 그대로입니다.
      </p>
      <Button type="submit" loading={state.pending}>
        바꾸기
      </Button>
    </form>
  );
}
