"use client";

// 그룹 넣기 창(group-kb 명세 "화면", 화면 22, 그려 둔 보드 kb-add-group). 지식베이스 하나 화면의 "그룹 넣기" 단추가 연다. 넣을 그룹을
// 여럿 고르면 고른 그룹마다 넣는 요청을 하나씩 차례로 보낸다. 이미 든 그룹은 "이미 들어 있음" 으로 보이고 고를 수 없다.
//
// 이 부품은 서버 요청을 모른다. 고른 그룹과 요청이 가는 중인지는 쓰는 쪽이 들고, 요청이 가는 동안 단추는 `loading` 이고 창은 닫히지
// 않는다. 일부만 성공하면 창이 열린 채 남고 실패한 그룹의 이름과 까닭이 위쪽의 위험 알림에 서며, 성공한 그룹은 이미 든 그룹으로
// 바뀐다. 알림의 까닭은 오류 코드마다 정해 둔 한국어 문장이고, 화면이 모르는 코드이면 서버가 준 제목과 문구다. 응답이 없었으면
// "서버에 닿지 못했습니다" 다.
import { Alert, Button } from "@rag-engine/ui";
import type { Group } from "../../api/groups";
import { ALREADY_IN, type AddGroupFailure } from "../../format/knowledgeBases";
import { count } from "../../format/time";
import { Dialog } from "../molecules/Dialog";
import { MultiSelectField } from "../molecules/MultiSelectField";

/** 그룹 목록을 읽는 중이거나 읽지 못했을 때의 안내. 읽었으면 빈 문자열이다. */
function groupsHelp(status: "reading" | "failed" | undefined): string {
  if (status === "reading") {
    return "그룹을 읽는 중입니다.";
  }
  if (status === "failed") {
    return "그룹을 읽지 못했습니다. 창을 닫고 다시 여세요.";
  }
  return "";
}

interface KnowledgeBaseAddGroupDialogProps {
  readonly knowledgeBaseName: string;
  /** 넣을 그룹의 후보. 아직 읽지 못했으면 null 이다. */
  readonly groups: readonly Group[] | null;
  /** 그룹 목록을 읽지 못한 동안의 상태. 읽는 중이거나 읽기가 실패했으면 그 사실을 알리고 고르기를 막는다. */
  readonly groupsStatus?: "reading" | "failed";
  /** 이미 든 그룹의 UUID 들. 고를 수 없다. */
  readonly memberIds: readonly string[];
  /** 고른 그룹의 UUID 들. */
  readonly value: readonly string[];
  readonly onChange: (value: readonly string[]) => void;
  readonly pending: boolean;
  /** 마지막 시도에서 넣지 못한 그룹들. 없으면 빈 목록이다. */
  readonly failures: readonly AddGroupFailure[];
  /** 그룹 하나로 가르지 못한 실패(지식베이스가 삭제됨 등)의 말. */
  readonly alert: string | null;
  readonly onSubmit: () => void;
  readonly onClose: () => void;
  /** 처음부터 목록을 연 채 그린다. 사진 비교의 견본이 쓴다. */
  readonly groupsInitiallyOpen?: boolean;
}

/** 지식베이스에 그룹을 넣는 창. */
export function KnowledgeBaseAddGroupDialog({
  knowledgeBaseName,
  groups,
  groupsStatus,
  memberIds,
  value,
  onChange,
  pending,
  failures,
  alert,
  onSubmit,
  onClose,
  groupsInitiallyOpen = false,
}: KnowledgeBaseAddGroupDialogProps) {
  const members = new Set(memberIds);
  return (
    <Dialog
      title={`${knowledgeBaseName}에 그룹 넣기`}
      onClose={pending ? () => undefined : onClose}
      actions={
        <>
          <Button variant="secondary" disabled={pending} onClick={onClose}>
            취소
          </Button>
          <Button
            variant="primary"
            loading={pending}
            disabled={value.length === 0 || groupsStatus !== undefined}
            onClick={onSubmit}
          >
            그룹 넣기
          </Button>
        </>
      }
    >
      {alert === null ? null : (
        <Alert tone="danger" title="그룹을 넣지 못했습니다">
          {alert}
        </Alert>
      )}
      {failures.length === 0 ? null : (
        <Alert tone="danger" title="일부 그룹을 넣지 못했습니다">
          <ul className="m-0 flex list-none flex-col gap-1 p-0">
            {failures.map((failure) => (
              <li key={failure.groupId} className="wrap-anywhere">
                <span className="font-semibold">{failure.name}</span>: {failure.message}
              </li>
            ))}
          </ul>
        </Alert>
      )}
      <MultiSelectField
        label="넣을 그룹"
        noun="그룹"
        options={(groups ?? []).map((group) => ({
          id: group.id,
          name: group.name,
          note: members.has(group.id) ? ALREADY_IN : `문서 ${count(group.document_count)}건`,
          isDefault: group.is_default,
          disabled: members.has(group.id),
        }))}
        value={value}
        disabled={pending || groupsStatus !== undefined}
        {...(groupsHelp(groupsStatus) === "" ? {} : { help: groupsHelp(groupsStatus) })}
        initiallyOpen={groupsInitiallyOpen}
        onChange={onChange}
      />
      <p className="text-small text-text-muted">
        넣은 그룹의 문서마다 조각을 만들기 시작합니다. 다른 그룹과 진행 중인 검색은 영향을 받지
        않고, 진행은 문서 상태(수집 중 → 성공)로 보입니다.
      </p>
    </Dialog>
  );
}
