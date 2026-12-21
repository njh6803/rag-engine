"use client";

// 그룹 빼기 확인 창(group-kb 명세 "화면", 화면 23, 그려 둔 보드 kb-remove-group). 지식베이스 하나 화면의 든 그룹 절에서 그룹 옆
// "빼기" 단추가 연다. 빼면 그 그룹의 문서 몇 건의 조각 몇 개가 이 지식베이스에서 바로 지워지는지(검색에서 바로 빠지고, 자리는
// 서버가 뒤에서 비운다) 보여 주고 "그룹 빼기" 를 누르면 뺀다.
//
// 이 부품은 서버 요청을 모른다. 문서 수와 조각 수는 쓰는 쪽이 창을 열 때 지식베이스 하나의 응답을 다시 읽어 넘기고(`counts`), 읽는
// 동안과 읽지 못했을 때는 `counts` 가 null 이고 `status` 가 그 사실을 알린다. 그동안 "그룹 빼기" 는 눌리지 않는다. 요청이 가는
// 동안 단추는 `loading` 이고 창은 닫히지 않는다. 실패하면 창이 열린 채 위쪽의 위험 알림에 까닭이 선다.
import { Alert, Button } from "@rag-engine/ui";
import { count } from "../../format/time";
import { Dialog } from "../molecules/Dialog";

/** 빼려는 그룹의 문서 수와 조각 수. 지식베이스 하나의 응답에서 읽은 값이다. */
export interface RemovalCounts {
  readonly documents: number;
  readonly chunks: number;
}

/** 수를 읽지 못한 동안의 상태. 읽는 중, 읽기 실패, 그 사이 다른 곳에서 이미 뺀 그룹이다. */
export type RemovalStatus = "reading" | "failed" | "removed";

const STATUS_TEXT: Readonly<Record<RemovalStatus, string>> = {
  reading: "문서와 조각 수를 읽는 중입니다.",
  failed: "문서와 조각 수를 읽지 못했습니다. 창을 닫고 다시 여세요.",
  removed: "이 그룹은 이미 이 지식베이스에서 빠져 있습니다.",
};

interface KnowledgeBaseRemoveGroupDialogProps {
  readonly knowledgeBaseName: string;
  readonly groupName: string;
  /** 문서 수와 조각 수. 아직 읽지 못했으면 null 이다. */
  readonly counts: RemovalCounts | null;
  /** `counts` 가 null 인 까닭. 수를 읽었으면 없다. */
  readonly status?: RemovalStatus;
  readonly pending: boolean;
  /** 마지막 시도가 실패한 까닭의 말. 없으면 null 이다. */
  readonly alert: string | null;
  readonly onSubmit: () => void;
  readonly onClose: () => void;
}

function Mono({ children }: { readonly children: string }) {
  return <span className="font-mono text-mono">{children}</span>;
}

/** 지식베이스에서 그룹을 빼기 전에 묻는 창. */
export function KnowledgeBaseRemoveGroupDialog({
  knowledgeBaseName,
  groupName,
  counts,
  status,
  pending,
  alert,
  onSubmit,
  onClose,
}: KnowledgeBaseRemoveGroupDialogProps) {
  return (
    <Dialog
      title={`${knowledgeBaseName}에서 ${groupName} 그룹을 뺍니다`}
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button variant="danger" loading={pending} disabled={counts === null} onClick={onSubmit}>
            그룹 빼기
          </Button>
        </>
      }
    >
      {alert === null ? null : (
        <Alert tone="danger" title="그룹을 빼지 못했습니다">
          {alert}
        </Alert>
      )}
      {counts === null ? (
        <p className="text-body text-text-muted">{STATUS_TEXT[status ?? "reading"]}</p>
      ) : (
        <ul className="m-0 flex list-disc flex-col gap-2 pl-6 text-body">
          <li className="wrap-anywhere">
            {groupName} 그룹의 문서 <Mono>{count(counts.documents)}</Mono>건의 조각{" "}
            <Mono>{count(counts.chunks)}</Mono>개를 이 지식베이스에서 바로 지웁니다.
          </li>
          <li>문서와 원본, 다른 지식베이스의 조각은 그대로입니다.</li>
          <li>다시 넣으면 조각을 새로 만듭니다.</li>
        </ul>
      )}
    </Dialog>
  );
}
