// 화면 머리(admin 명세 "화면"). 그 화면의 제목 `h1`, 그 아래 흐린 설명 한 줄, 읽는 화면이면 오른쪽에 동작(보조 버튼
// "새로 고침")이다. 좁은 폭(`wide` 미만)에서는 동작이 제목 아래로 내려간다.
import type { ReactNode } from "react";

interface ScreenHeaderProps {
  readonly title: string;
  readonly description?: ReactNode;
  readonly action?: ReactNode;
}

export function ScreenHeader({ title, description, action }: ScreenHeaderProps) {
  return (
    <header className="flex flex-col items-start gap-3 wide:flex-row wide:justify-between wide:gap-4">
      <div className="flex min-w-0 flex-col gap-2">
        <h1 className="text-title wrap-anywhere">{title}</h1>
        {description === undefined ? null : (
          <p className="text-body text-text-muted">{description}</p>
        )}
      </div>
      {action}
    </header>
  );
}
