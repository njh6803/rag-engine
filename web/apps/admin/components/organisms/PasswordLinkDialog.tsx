"use client";

// 비밀번호 링크 창(admin 명세 "비밀번호 링크와 내 비밀번호 바꾸기", 그려 둔 보드 fx-accounts-link). 링크와 "복사" 단추, 쓰임새 두
// 줄, 닫으면 다시 볼 수 없다는 알림이다. 링크는 서버가 준 토큰으로 화면이 짓는다(`addressOf`). 서버는 토큰의 해시만 두어
// 링크를 다시 보여 주지 못하므로, 이 창을 닫으면 링크는 화면에서도 사라진다. 그래서 어두운 막을 눌러서는 닫히지 않고 "닫기"
// 단추와 Esc 로만 닫는다(막을 눌러도 닫지 않는 것은 `Modal` 의 동작이다). 토큰은 이 창의 props 에만 있고 저장하지 않는다.
import { Alert, Button } from "@rag-engine/ui";
import { useState } from "react";
import type { IssuedLink } from "../../api/accounts";
import { fullTime } from "../../format/time";
import { Modal } from "../molecules/Modal";

type Copying = "idle" | "copied" | "failed";

interface PasswordLinkDialogProps {
  readonly link: IssuedLink;
  /** 토큰으로 링크의 주소를 짓는다. 이 관리 화면의 출처가 들어간다. */
  readonly addressOf: (token: string) => string;
  readonly onClose: () => void;
}

export function PasswordLinkDialog({ link, addressOf, onClose }: PasswordLinkDialogProps) {
  const [copying, setCopying] = useState<Copying>("idle");
  const address = addressOf(link.token);

  async function copy(): Promise<void> {
    try {
      await navigator.clipboard.writeText(address);
      setCopying("copied");
    } catch {
      setCopying("failed");
    }
  }

  return (
    <Modal title={`${link.name}의 비밀번호 링크`} onClose={onClose}>
      <p className="text-body">
        이 링크를 <span className="font-mono text-mono">{link.name}</span>에게 직접 전하세요. 메일은
        보내지 않습니다.
      </p>
      <div className="flex items-start gap-2 rounded-m border border-border bg-bg p-3">
        <code className="min-w-0 flex-1 font-mono text-mono wrap-anywhere">{address}</code>
        <Button
          variant="secondary"
          onClick={() => {
            void copy();
          }}
        >
          {copying === "copied" ? "복사했습니다" : "복사"}
        </Button>
      </div>
      {copying === "failed" ? (
        <p role="status" className="text-small text-danger">
          복사하지 못했습니다. 링크를 직접 골라 복사하세요.
        </p>
      ) : null}
      <div className="flex flex-col gap-1">
        <p className="text-small text-text-muted">
          한 번만 쓰입니다. <span className="font-mono text-mono">{fullTime(link.expiresAt)}</span>
          에 끝납니다(만든 뒤 24시간).
        </p>
        <p className="text-small text-text-muted">다시 만들면 이 링크는 쓸 수 없습니다.</p>
      </div>
      <Alert tone="info" title="이 창을 닫으면 링크를 다시 볼 수 없습니다">
        서버는 링크를 기억하지 않습니다. 잃으면 새로 만드세요.
      </Alert>
      <div className="flex flex-wrap items-center justify-end gap-2 border-t border-border pt-4">
        <Button variant="secondary" onClick={onClose}>
          닫기
        </Button>
      </div>
    </Modal>
  );
}
