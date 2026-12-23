"use client";

// UUID 복사(group-kb 명세 "화면", 그려 둔 보드 cmp-uuid). 고정폭 글자의 UUID와 그 옆의 "UUID 복사" 단추다. 누르면 UUID 36자를
// 클립보드에 넣고 단추가 확인 표지로 바뀌며 "복사했습니다"를 알린다. 클립보드를 쓸 수 없는 브라우저(`navigator.clipboard` 가
// 없다. http 주소에서 열었을 때가 그렇다)에서는 단추를 두지 않고 UUID 글자를 눌러 전부 고를 수 있게 둔다. 단추를 눌렀는데
// 클립보드가 거절하면 같은 방법을 알린다.
//
// 이 부품은 그룹 화면이 쓴다. 부품 패키지(`@rag-engine/ui`)는 디자인 파일의 부품만 들고 이 앱의 화면 사정
// (클립보드 안내)을 모르므로, 이 앱의 molecules 에 둔다(`CopyCommand` 와 같은 자리).
import { IconButton } from "@rag-engine/ui";
import { useState, useSyncExternalStore } from "react";

const subscribe = (): (() => void) => () => undefined;
/** 브라우저에 클립보드가 있는가. 없으면(http 주소) 단추 대신 글자를 고르게 한다. */
const hasClipboard = (): boolean => "clipboard" in navigator;
/** 서버가 그린 그림과 하이드레이션의 첫 그림은 있다고 본다. 서버는 브라우저를 모르고, 없는 브라우저에서는 곧 바로잡힌다. */
const assumeClipboard = (): boolean => true;

type Copying = "idle" | "copied" | "failed";

/** 복사 결과와 그때 복사하려던 UUID. UUID 가 바뀌면 앞 UUID 의 결과는 보이지 않는다. */
interface CopyResult {
  readonly value: string;
  readonly result: "copied" | "failed";
}

interface CopyUuidProps {
  /** 복사할 UUID(36자). */
  readonly value: string;
}

export function CopyUuid({ value }: CopyUuidProps) {
  const [last, setLast] = useState<CopyResult | null>(null);
  const copying: Copying = last !== null && last.value === value ? last.result : "idle";
  const canCopy = useSyncExternalStore(subscribe, hasClipboard, assumeClipboard);

  async function copy(): Promise<void> {
    try {
      await navigator.clipboard.writeText(value);
      setLast({ value, result: "copied" });
    } catch {
      setLast({ value, result: "failed" });
    }
  }

  return (
    <div className="flex min-w-0 flex-col gap-1">
      <div className="flex min-w-0 items-center gap-1 text-text-muted">
        <span title={value} className="font-mono text-mono wrap-anywhere select-all">
          {value}
        </span>
        {canCopy ? (
          <IconButton
            icon={copying === "copied" ? "check" : "copy"}
            label="UUID 복사"
            size="s"
            onClick={() => {
              void copy();
            }}
          />
        ) : null}
        {copying === "copied" ? (
          <span role="status" className="text-small whitespace-nowrap">
            복사했습니다
          </span>
        ) : null}
      </div>
      {copying === "failed" ? (
        <p role="status" className="text-small text-danger">
          복사하지 못했습니다. UUID를 눌러 전부 고른 뒤 직접 복사하세요.
        </p>
      ) : null}
      {canCopy ? null : (
        <p className="text-small">
          이 브라우저에서는 복사 단추를 쓸 수 없습니다. UUID를 눌러 전부 고른 뒤 복사하세요.
        </p>
      )}
    </div>
  );
}
