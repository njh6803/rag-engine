// 링크로 비밀번호를 정하는 화면의 본문(admin 명세 "비밀번호 링크와 내 비밀번호 바꾸기", 그려 둔 보드 fx-set-password). 로그인 없이
// 열리는 화면이라 `EntryFrame` 안에 선다. 화면 머리, 카드 안의 새 비밀번호 칸 둘과 처음부터 보이는 규칙 목록, 단추가 위에서
// 아래로 선다. 규칙을 다 맞추지 않고 누르면 보내지 않고 규칙 목록을 위험 색으로 바꾸고, 두 칸이 다르면 보내지 않고 둘째 칸 아래에
// 알린다. 128자를 넘으면 첫째 칸 아래에 알린다.
//
// 링크를 더 쓸 수 없는 것(404)이면 입력 칸을 모두 걷고 안내와 로그인 화면으로 가는 링크만 보인다. 이 화면은 토큰으로 무엇을
// 읽어 오지 않아 계정 이름을 모른다(보이지 않는다).
import { Alert, Button, Card, TextField } from "@rag-engine/ui";
import Link from "next/link";
import { useId, useState } from "react";
import { describeFailure, type RequestFailure } from "../../api/failure";
import { FailureAlert } from "../molecules/FailureAlert";
import { PasswordRuleList } from "../molecules/PasswordRuleList";
import { PASSWORD_MAX, checkPassword } from "../molecules/passwordRules";

/** 정하는 요청 하나의 상태(훅 `useSetPassword` 가 낸다). */
export interface SetPasswordState {
  readonly pending: boolean;
  /** 링크를 더 쓸 수 없다(404). */
  readonly unusable: boolean;
  /** 서버가 비밀번호 칸에 단 글(422). */
  readonly passwordError: string | null;
  /** 서버에 닿지 못함, 서버의 오류. 없으면 null 이다. */
  readonly failure: RequestFailure | null;
}

interface SetPasswordFormProps {
  /**
   * https 가 아닌 주소로 열었다. 새 비밀번호를 본문에 담아 보내므로 평문 http 로 오가지 않게 정하기 단추만 막고 알린다.
   * 입력 칸은 열어 두어 알림을 읽을 수 있다.
   */
  readonly insecure: boolean;
  readonly state: SetPasswordState;
  readonly onSubmit: (password: string) => Promise<void>;
}

export function SetPasswordForm({ insecure, state, onSubmit }: SetPasswordFormProps) {
  const headingId = useId();
  const failureText = state.failure === null ? null : describeFailure(state.failure);
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-6">
      <header className="flex flex-col gap-1">
        <h1 id={headingId} className="text-title">
          비밀번호 정하기
        </h1>
        <p className="text-body text-text-muted">
          시스템 관리자가 준 링크로 열었습니다. 정한 비밀번호로 로그인합니다.
        </p>
      </header>
      {failureText === null ? null : (
        <FailureAlert
          title="비밀번호를 정하지 못했습니다"
          message={failureText.message}
          requestId={failureText.requestId}
        />
      )}
      {state.unusable ? (
        <>
          <Alert tone="danger" title="이 링크는 더 쓸 수 없습니다">
            링크는 한 번만 쓰이고, 만든 뒤 24시간이 지나면 끝납니다. 다시 만든 링크가 있으면 앞
            링크는 쓸 수 없습니다. 시스템 관리자에게 새 링크를 받으세요.
          </Alert>
          <Link href="/login" className="w-fit text-body text-accent hover:text-text">
            로그인 화면으로
          </Link>
        </>
      ) : (
        <>
          {insecure ? (
            <Alert tone="warning" title="이 주소에서는 비밀번호를 정할 수 없습니다">
              비밀번호는 https 주소나 이 서버 자신(localhost)에서만 정할 수 있습니다.
            </Alert>
          ) : null}
          <Card padding="4">
            <Fields insecure={insecure} state={state} onSubmit={onSubmit} />
          </Card>
        </>
      )}
    </section>
  );
}

function Fields({
  insecure,
  state,
  onSubmit,
}: {
  readonly insecure: boolean;
  readonly state: SetPasswordState;
  readonly onSubmit: (password: string) => Promise<void>;
}) {
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [submitted, setSubmitted] = useState(false);
  const [edited, setEdited] = useState(false);
  const check = checkPassword(password);
  const differs = submitted && password !== again;

  function submit(): void {
    setSubmitted(true);
    if (!check.ok || password !== again) {
      return;
    }
    setEdited(false);
    void onSubmit(password);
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
      <div className="flex flex-col gap-2">
        <TextField
          label="새 비밀번호"
          type="password"
          name="new_password"
          autoComplete="new-password"
          value={password}
          error={
            check.tooLong
              ? `${String(PASSWORD_MAX)}자 이하로 줄이세요.`
              : edited
                ? null
                : state.passwordError
          }
          onChange={(value) => {
            setEdited(true);
            setPassword(value);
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
      <Button type="submit" loading={state.pending} disabled={insecure}>
        비밀번호 정하기
      </Button>
    </form>
  );
}
