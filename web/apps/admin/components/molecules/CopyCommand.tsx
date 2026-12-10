"use client";

// 복사할 수 있는 명령 한 줄(backup-upgrade 명세 "화면", 그려 둔 보드 bk-restore). 고정폭 글자의 명령과 그 옆의 "명령 복사"
// 단추다. 누르면 명령을 클립보드에 넣고 "복사했습니다"를 알린다. 클립보드를 쓰지 못하면(브라우저가 막았을 때) 직접 골라 복사하라고
// 알린다. 명령은 길어서 줄바꿈이 어디서든 일어난다(좁은 폭).
import { IconButton } from "@rag-engine/ui";
import { useState } from "react";

type Copying = "idle" | "copied" | "failed";

interface CopyCommandProps {
  readonly command: string;
}

export function CopyCommand({ command }: CopyCommandProps) {
  const [copying, setCopying] = useState<Copying>("idle");

  async function copy(): Promise<void> {
    try {
      await navigator.clipboard.writeText(command);
      setCopying("copied");
    } catch {
      setCopying("failed");
    }
  }

  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-start gap-2 rounded-m border border-border bg-bg py-2 pr-2 pl-3">
        <code className="min-w-0 flex-1 pt-1 font-mono text-mono wrap-anywhere">{command}</code>
        <IconButton
          icon="copy"
          label="명령 복사"
          size="s"
          onClick={() => {
            void copy();
          }}
        />
      </div>
      {copying === "copied" ? (
        <p role="status" className="text-small text-text-muted">
          복사했습니다
        </p>
      ) : null}
      {copying === "failed" ? (
        <p role="status" className="text-small text-danger">
          복사하지 못했습니다. 명령을 직접 골라 복사하세요.
        </p>
      ) : null}
    </div>
  );
}
