"use client";

// 지식베이스 삭제의 순서(group-kb 명세 "화면", 화면 24). 창을 열 때 지식베이스 하나를 서버에서 다시 읽어 조각 수, reader 토큰 수, 현재
// 색인 버전을 보이고(읽는 동안과 읽지 못했을 때는 삭제를 누를 수 없다), 누르면 삭제 요청을 보낸다. 실패하면 창이 열린 채 위쪽 알림에
// 까닭이 서고, 그 사이 지식베이스가 삭제됐으면(창을 열 때 읽다가 알았든, 삭제하다가 알았든) 삭제됐다는 알림을 보이며 뒤 화면을 다시
// 읽게 한다. 목록 화면과 지식베이스 하나 화면이 같은 순서를 쓴다.

import { useEffect, useState } from "react";
import { describeFailure, RequestFailure } from "../../api/failure";
import { deleteKnowledgeBase, readKnowledgeBase } from "../../api/knowledgeBases";
import {
  currentVersionText,
  isGone,
  issuesOf,
  KNOWLEDGE_BASE_DELETED,
} from "../../format/knowledgeBases";
import {
  type DeletionFacts,
  type DeletionStatus,
  KnowledgeBaseDeleteDialog,
} from "../organisms/KnowledgeBaseDeleteDialog";

interface KnowledgeBaseDeleteProps {
  readonly id: string;
  readonly name: string;
  /** 삭제했다. 쓰는 쪽이 목록으로 옮기거나, 목록이면 창을 닫고 다시 읽는다. */
  readonly onDeleted: () => void;
  /** 그 사이 다른 곳에서 삭제됐다. 창은 두고 뒤 화면만 다시 읽게 한다. */
  readonly onUnfinished: () => void;
  readonly onClose: () => void;
}

export function KnowledgeBaseDelete({
  id,
  name,
  onDeleted,
  onUnfinished,
  onClose,
}: KnowledgeBaseDeleteProps) {
  // 수는 창을 열 때 다시 읽는다(화면이 마지막으로 읽은 값은 그사이 달라졌을 수 있다). 읽는 동안에는 값도 실패도 없다.
  const [facts, setFacts] = useState<DeletionFacts | null>(null);
  const [status, setStatus] = useState<DeletionStatus>("reading");
  const [alert, setAlert] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    let current = true;
    void readKnowledgeBase(id).then(
      (read) => {
        if (current) {
          setFacts({
            chunks: read.chunk_count,
            readerTokens: read.reader_token_count,
            version: currentVersionText(read),
            groupNames: read.groups.map((group) => group.name),
          });
        }
      },
      (error: unknown) => {
        if (!current) {
          return;
        }
        setStatus("failed");
        if (isGone(error instanceof RequestFailure ? error : null)) {
          setAlert(KNOWLEDGE_BASE_DELETED);
          onUnfinished();
        }
      },
    );
    return () => {
      current = false;
    };
  }, [id, onUnfinished]);

  const submit = async (): Promise<void> => {
    // 제출이 겹쳐 와도 요청 한 줄만 간다. 수를 읽기 전에는 무엇이 지워지는지 모르므로 보내지 않는다.
    if (pending || facts === null) {
      return;
    }
    setPending(true);
    setAlert(null);
    try {
      await deleteKnowledgeBase(id);
    } catch (error: unknown) {
      setPending(false);
      if (!(error instanceof RequestFailure)) {
        throw error;
      }
      setAlert(issuesOf(error).rest ?? describeFailure(error).message);
      if (isGone(error)) {
        onUnfinished();
      }
      return;
    }
    // 화면이 옮겨 가는 동안 다시 눌리지 않게 `pending` 을 그대로 둔다.
    onDeleted();
  };

  return (
    <KnowledgeBaseDeleteDialog
      knowledgeBaseName={name}
      facts={facts}
      status={status}
      pending={pending}
      alert={alert}
      onSubmit={() => {
        void submit();
      }}
      onClose={onClose}
    />
  );
}
