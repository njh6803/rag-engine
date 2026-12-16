"use client";

// 토큰 화면(`/tokens`, admin 명세 "토큰", 그려 둔 보드 fx-tokens). 프로그램(MCP 클라이언트, 문서를 보내는 시스템, 스크립트)이
// 서버를 부를 때 내는 인증 토큰의 목록, 발급, 회수를 한다. 이미 있는 관리 API를 쓴다. 목록은 회수하지 않은 토큰만 보이고(회수한
// 토큰도 서버는 `revoked_at` 과 함께 내지만 화면이 거른다), 만료된 토큰은 "만료됨" 표지와 함께 남아 운영자가 회수하거나 새로
// 발급한다. 읽기가 실패하면 마지막 값을 둔 채 알림을 보인다.
//
// 발급한 토큰의 원문은 서버가 발급 응답에만 싣는다. 이 화면은 그 값을 `issued` 상태(메모리)에만 두고 창을 닫으면 버린다. 브라우저
// 저장소에도 SWR 캐시에도 쓰지 않는다. 쓰기 요청은 창마다 부품(`IssueDialog`, `RevokeDialog`)이 들고 하나씩 보낸다.

import { Button } from "@rag-engine/ui";
import { useState } from "react";
import { type IssuedToken, issueToken, revokeToken, type Token } from "../../api/tokens";
import { expiryOf, liveTokens } from "../../format/tokens";
import { issuesOf, type TokenIssues } from "../../format/tokenIssues";
import { useKnowledgeBaseOptions, useTokenAction, useTokens } from "../../hooks/queries/tokens";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import {
  IssuedTokenDialog,
  IssueTokenDialog,
  type IssueValue,
  RevokeTokenDialog,
} from "../organisms/TokenDialogs";
import { TokensView } from "../organisms/TokensView";
import { AdminScreen } from "./AdminScreen";

const EMPTY: IssueValue = { name: "", role: "reader", knowledgeBases: [], expiryText: "" };

interface IssueDialogProps {
  readonly onIssued: (issued: IssuedToken) => void;
  readonly onClose: () => void;
}

/** 발급 창. 창이 열려 있는 동안만 지식베이스 목록을 읽고, 칸의 값과 거절의 말은 창이 든다. 지식베이스는 UUID 로 보낸다. */
function IssueDialog({ onIssued, onClose }: IssueDialogProps) {
  const knowledgeBases = useKnowledgeBaseOptions();
  const action = useTokenAction();
  const [value, setValue] = useState<IssueValue>(EMPTY);
  const [issues, setIssues] = useState<TokenIssues>({});

  const submit = (): void => {
    // 발급은 되풀이하면 값을 잃은 토큰이 하나 더 생긴다. 단추와 칸은 요청 중에 막혀 있지만 제출 이벤트가 겹쳐 와도 하나만 보낸다.
    if (action.pending) {
      return;
    }
    const name = value.name.trim();
    const expiry = expiryOf(value.expiryText, new Date());
    const missing: TokenIssues = {
      ...(name === "" ? { name: "이름을 적으세요." } : {}),
      ...(expiry.kind === "invalid" ? { expiresAt: expiry.message } : {}),
    };
    if (Object.keys(missing).length > 0) {
      setIssues(missing);
      return;
    }
    setIssues({});
    // admin 은 범위를 늘 비운다. 고른 뒤 그 사이 지워진 지식베이스는 서버가 404 로 거절하고 칸 아래에 그 말이 선다.
    const scope = value.role === "admin" ? [] : value.knowledgeBases;
    void action
      .run(() =>
        issueToken({
          name,
          role: value.role,
          knowledgeBases: scope,
          expiresAt: expiry.kind === "at" ? expiry.iso : null,
        }),
      )
      .then((result) => {
        if ("value" in result) {
          onIssued(result.value);
        } else {
          setIssues(issuesOf(result));
        }
      });
  };

  return (
    <IssueTokenDialog
      value={value}
      onChange={(next) => {
        setValue(next);
        setIssues({});
      }}
      knowledgeBases={knowledgeBases.data ?? null}
      issues={issues}
      pending={action.pending}
      failure={issues.rest === undefined ? null : action.failure}
      onSubmit={submit}
      onClose={onClose}
    />
  );
}

interface RevokeDialogProps {
  readonly token: Token;
  readonly onRevoked: () => void;
  readonly onClose: () => void;
}

/** 회수 확인 창. 회수가 거절되면 창 안에 알리고 창은 그대로 둔다. */
function RevokeDialog({ token, onRevoked, onClose }: RevokeDialogProps) {
  const action = useTokenAction();
  return (
    <RevokeTokenDialog
      name={token.name}
      pending={action.pending}
      failure={action.failure}
      onConfirm={() => {
        void action
          .run(() => revokeToken(token.id))
          .then((result) => {
            if ("value" in result) {
              onRevoked();
            }
          });
      }}
      onClose={onClose}
    />
  );
}

/** 지금 열려 있는 창. 발급한 값 창(`issued`)이 열린 동안에는 다른 창이 없다. */
type Overlay =
  | { readonly kind: "issue" }
  | { readonly kind: "revoke"; readonly token: Token }
  | { readonly kind: "issued"; readonly issued: IssuedToken };

function Content() {
  const tokens = useTokens();
  const [overlay, setOverlay] = useState<Overlay | null>(null);
  const shown = tokens.data === undefined ? null : liveTokens(tokens.data);
  const close = (): void => {
    setOverlay(null);
  };

  return (
    <>
      <ScreenHeader
        title="토큰"
        {...(shown === null ? {} : { count: String(shown.length) })}
        description="프로그램(MCP 클라이언트, 문서를 보내는 시스템, 스크립트)이 이 서버를 부를 때 내는 인증 토큰입니다. 사람은 운영자 계정으로 로그인합니다."
        action={
          <div className="flex shrink-0 items-center gap-2">
            <Button variant="secondary" onClick={tokens.refresh}>
              새로 고침
            </Button>
            <Button
              variant="primary"
              onClick={() => {
                setOverlay({ kind: "issue" });
              }}
            >
              토큰 발급
            </Button>
          </div>
        }
      />
      {tokens.failure === null ? null : (
        <ReadFailureAlert
          since={tokens.failure.since}
          readAt={tokens.readAt}
          error={tokens.failure.error}
        />
      )}
      <TokensView
        tokens={shown}
        reading={tokens.failure === null}
        now={tokens.readAt ?? new Date()}
        onRevoke={(token) => {
          setOverlay({ kind: "revoke", token });
        }}
      />
      {overlay?.kind === "issue" ? (
        <IssueDialog
          onIssued={(issued) => {
            // 서버에는 이미 만들어졌다. 목록을 바로 다시 읽어 새 토큰이 뒤에 보이게 한다.
            tokens.refresh();
            setOverlay({ kind: "issued", issued });
          }}
          onClose={close}
        />
      ) : null}
      {overlay?.kind === "issued" ? (
        <IssuedTokenDialog issued={overlay.issued} onClose={close} />
      ) : null}
      {overlay?.kind === "revoke" ? (
        <RevokeDialog
          token={overlay.token}
          onRevoked={() => {
            tokens.refresh();
            close();
          }}
          onClose={close}
        />
      ) : null}
    </>
  );
}

export function TokensPage() {
  return (
    <AdminScreen current="tokens">
      <Content />
    </AdminScreen>
  );
}
