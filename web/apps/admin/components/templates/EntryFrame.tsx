// 로그인하기 전의 틀(로그인 화면). 옆 탐색도 위 막대도 없이 "rag-engine"(제목 요소가 아닌 글자)과 그 아래 한 칸이 최대 폭
// `form` 으로 가운데에 선다(보드 fx-login). 슬롯만 받는다.
//
// 보드는 위 여백을 96px 로 그렸지만 간격 토큰은 32px(`8`)까지라 그것으로 둔다(어림). 인라인 px 는 옮기지 않는다.
import type { ReactNode } from "react";

export function EntryFrame({ children }: { readonly children: ReactNode }) {
  return (
    <div className="flex min-h-dvh justify-center bg-bg px-4 py-8 text-text">
      <main className="flex w-full max-w-form flex-col gap-6">
        <div className="text-body font-semibold">rag-engine</div>
        {children}
      </main>
    </div>
  );
}
