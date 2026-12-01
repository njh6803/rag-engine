// 계정이 하나도 없는 서버의 로그인 화면(admin 명세 "화면", 보드 fx-login-first). 입력 칸 대신 첫 계정을 만드는 명령을 보이고,
// 만든 뒤 화면을 새로 고치게 한다. 남이 먼저 계정을 만들 길이 없다는 것을 믿게 하려고, 계정은 서버에서 명령으로만 만든다고
// 말한다.
//
// 명령은 글자 그대로 고정폭이고 복사 단추가 있다. 복사는 브라우저가 허락한 자리(https 나 localhost)에서만 된다. 막히면 아무 일도
// 일어나지 않고, 명령은 그대로 보여 손으로 고를 수 있다.
import { Button, Card, IconButton } from "@rag-engine/ui";
import { useId, useState } from "react";

const COMMAND = "docker compose exec server rag-engine create-system-admin <계정 이름>";

export function FirstAccountGuide() {
  const headingId = useId();
  const [copied, setCopied] = useState(false);
  async function copy(): Promise<void> {
    try {
      await navigator.clipboard.writeText(COMMAND);
      setCopied(true);
    } catch {
      // 복사가 막힌 자리다. 명령이 화면에 그대로 있어 손으로 고르면 된다.
    }
  }
  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-6">
      <header className="flex flex-col gap-1">
        <h1 id={headingId} className="text-title">
          첫 계정을 만듭니다
        </h1>
        <p className="text-body text-text-muted">
          아직 운영자 계정이 없습니다. 서버에서 아래 명령으로 시스템 관리자를 만드세요. 비밀번호는
          명령이 묻습니다.
        </p>
      </header>
      <Card padding="4">
        <div className="flex flex-col gap-3">
          <div className="flex items-start gap-2 rounded-m border border-border bg-bg-raised p-3">
            <code className="min-w-0 flex-1 font-mono text-mono wrap-anywhere">{COMMAND}</code>
            <IconButton
              icon={copied ? "check" : "copy"}
              label={copied ? "복사했습니다" : "명령 복사"}
              size="s"
              onClick={() => {
                void copy();
              }}
            />
          </div>
          <p className="text-small text-text-muted">
            배포 파일 묶음을 푼 폴더(compose.yaml이 있는 곳)에서 칩니다.
          </p>
          <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
            <span className="text-body">만든 뒤 이 화면을 새로 고치세요.</span>
            <Button
              variant="secondary"
              onClick={() => {
                location.reload();
              }}
            >
              새로 고침
            </Button>
          </div>
        </div>
      </Card>
    </section>
  );
}
