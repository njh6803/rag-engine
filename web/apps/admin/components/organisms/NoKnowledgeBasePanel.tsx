// 문서 하나의 오른쪽 칸 자리에 서는 "조각이 없습니다" 알림(group-kb 티켓 12, 화면 6, 그려 둔 보드 doc-view-nokb). 문서의 그룹이
// 어느 지식베이스에도 들어 있지 않아 조각이 없고 검색되지 않는 문서에 쓴다. 까닭을 알리고, 고칠 곳인 지식베이스 목록으로 가는
// 단추를 둔다. 서버가 준 그룹 이름은 글자로만 그린다.
import type { ReactNode } from "react";

import { DashedCircleIcon } from "../atoms/DashedCircleIcon";
import { LinkButton } from "../molecules/LinkButton";

interface NoKnowledgeBasePanelProps {
  /** 문서가 속한 그룹의 이름. */
  readonly group: string;
  /** 조각을 읽지 못했을 때의 알림. 안내 위에 선다. 없으면 아무것도 그리지 않는다. */
  readonly notice?: ReactNode;
}

export function NoKnowledgeBasePanel({ group, notice }: NoKnowledgeBasePanelProps) {
  return (
    <section
      aria-labelledby="no-chunks-title"
      className="flex min-w-0 flex-col items-start gap-3 rounded-l border border-border bg-bg-raised p-6 wide:flex-2"
    >
      {notice}
      <span className="inline-flex text-text-muted">
        <DashedCircleIcon size={20} />
      </span>
      <h2 id="no-chunks-title" className="text-body font-semibold">
        조각이 없습니다
      </h2>
      <p className="text-body text-text-muted wrap-anywhere">
        이 문서의 그룹({group})이 어느 지식베이스에도 들어 있지 않습니다. 그룹을 지식베이스에 넣으면
        조각을 만들어 검색됩니다.
      </p>
      <LinkButton href="/knowledge-bases">그룹을 지식베이스에 넣기</LinkButton>
    </section>
  );
}
