"use client";

// 원천 만들기 화면(`/new-source`, admin 명세 "화면", 그려 둔 보드 src-create). 가져오는 원천(서버 폴더)을 이름, 폴더, 그룹, 일정,
// 제외 패턴을 정해 만든다. 만들면 그 원천의 화면으로 옮겨 간다. 서버가 거절하면 까닭이 그 칸 아래에 사람의 말로 보이고 양식은
// 그대로 남는다. 칸을 가리지 못하는 실패는 양식 위의 알림이다. 이름을 비웠거나 폴더를 고르지 않았으면 요청을 보내지 않고 그 칸에
// 알린다. 연결 확인은 원천을 만들기 전이라 저장된 원천이 없어, 고른 폴더의 목록을 한 번 읽어 서버가 그 폴더를 읽을 수 있는지
// 본다. 화면의 주소는 `/sources/<이름>` 의 이름과 겹치지 않게 `/sources` 밖에 둔다(원천 이름이 `new` 일 수 있다).
//
// 읽은 그룹은 30초마다 다시 읽는다. 읽지 못하면 알리고, 그룹 칸은 목록이 올 때까지 "기본 그룹" 하나로 둔다.

import Link from "next/link";
import { useState } from "react";
import { goTo } from "../../api/session";
import { describeFailure } from "../../api/failure";
import { readFolders } from "../../api/folders";
import { createFolderSource } from "../../api/sources";
import { draftOf, expressionOf } from "../../format/schedule";
import { issuesOf, type SourceIssues } from "../../format/sourceIssues";
import { patternsOf } from "../../format/sourceSettings";
import { useGroups } from "../../hooks/queries/groups";
import { useSourceAction } from "../../hooks/queries/sources";
import { useConnectionCheck } from "../../hooks/queries/sources/folders";
import { FailureAlert } from "../molecules/FailureAlert";
import { ReadFailureAlert } from "../molecules/ReadFailureAlert";
import { ScreenHeader } from "../molecules/ScreenHeader";
import {
  effectiveGroup,
  SourceCreateForm,
  type SourceCreateValue,
} from "../organisms/SourceCreateForm";
import { AdminScreen } from "./AdminScreen";
import { FolderChooser } from "./FolderChooser";

const EMPTY: SourceCreateValue = {
  name: "",
  folder: "",
  group: "",
  excludeText: "",
  // 그려 둔 보드가 처음 보이는 틀은 "매일"이다.
  schedule: { ...draftOf(null), kind: "daily" },
};

function Content() {
  const groups = useGroups();
  const action = useSourceAction();
  const check = useConnectionCheck();
  const [value, setValue] = useState<SourceCreateValue>(EMPTY);
  const [issues, setIssues] = useState<SourceIssues>({});
  // 만들기가 끝나 원천 화면으로 옮겨 가는 동안. 이 사이에 다시 누르면 같은 이름이 이미 있다는 409 가 뜨므로 양식을 잠근다.
  const [leaving, setLeaving] = useState(false);

  const submit = (): void => {
    const name = value.name.trim();
    const missing: SourceIssues = {
      ...(name === "" ? { name: "이름을 적으세요." } : {}),
      ...(value.folder === "" ? { folder: "폴더를 고르세요." } : {}),
    };
    if (Object.keys(missing).length > 0) {
      setIssues(missing);
      return;
    }
    setIssues({});
    const group = effectiveGroup(value, groups.data ?? []);
    void action
      .run(async () => {
        await createFolderSource({
          name,
          folder: value.folder,
          group: group === "" ? null : group,
          excludePatterns: patternsOf(value.excludeText),
          schedule: expressionOf(value.schedule),
        });
      })
      .then((failure) => {
        if (failure === null) {
          setLeaving(true);
          goTo(`/sources/${encodeURIComponent(name)}`);
        } else {
          setIssues(issuesOf(failure));
        }
      });
  };

  const checkFolder = (): void => {
    void check.run(async () => {
      if (value.folder === "") {
        return { ok: false, message: "먼저 폴더를 고르세요." };
      }
      await readFolders(value.folder, null);
      return { ok: true };
    });
  };

  const rest = issues.rest ?? null;
  const failure = action.failure === null ? null : describeFailure(action.failure);
  return (
    <>
      <div className="flex flex-col gap-3">
        <Link
          href="/sources"
          className="flex w-fit items-center gap-1 text-body text-accent hover:text-text"
        >
          원천 목록
        </Link>
        <ScreenHeader title="원천 만들기" description="문서를 가져올 곳을 하나 더합니다." />
      </div>
      {groups.failure === null ? null : (
        <ReadFailureAlert
          since={groups.failure.since}
          readAt={groups.readAt}
          error={groups.failure.error}
        />
      )}
      {rest === null ? null : (
        <FailureAlert
          title="원천을 만들지 못했습니다"
          message={rest}
          requestId={failure?.requestId ?? null}
        />
      )}
      <SourceCreateForm
        value={value}
        onChange={(next) => {
          setValue(next);
          setIssues({});
        }}
        groups={groups.data ?? null}
        issues={issues}
        pending={action.pending || leaving}
        picker={
          <FolderChooser
            forSource={null}
            selected={value.folder}
            disabled={action.pending || leaving}
            onSelect={(folder) => {
              // 앞 폴더로 읽은 결과가 새 폴더의 결과처럼 남지 않게 걷는다.
              check.clear();
              setIssues({});
              setValue((current) => ({ ...current, folder }));
            }}
          />
        }
        check={{ pending: check.pending, outcome: check.outcome }}
        onCheck={checkFolder}
        onSubmit={submit}
      />
    </>
  );
}

export function SourceCreatePage() {
  return (
    <AdminScreen current="sources">
      <Content />
    </AdminScreen>
  );
}
