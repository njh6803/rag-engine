"use client";

// 원천 하나의 설정 탭(`/sources/<이름>/settings`, admin 명세 "화면", 그려 둔 보드 src-settings). 폴더, 제외 패턴, 일정을 고치고
// 그룹은 읽기만 한다. 저장하면 바뀐 칸만 서버에 보내고(`format/sourceSettings.ts`), 돌려받은 원천으로 양식을 다시 채운다. 서버가
// 거절하면 까닭이 그 칸 아래에 사람의 말로 보이고 양식은 그대로 남는다. 연결 확인은 저장해 둔 설정으로 폴더를 한 번 읽어 보고 결과를
// 그 자리에 보인다. 설정을 고치는 중에 원천이 주기로 다시 읽혀도 양식에 적은 값은 그대로다.

import { useState } from "react";
import { describeFailure } from "../../api/failure";
import { messageOfCode } from "../../api/failure/messages";
import { checkSource, type Source, updateSource } from "../../api/sources";
import { issuesOf, type SourceIssues } from "../../format/sourceIssues";
import { changeOf, type SettingsValue, settingsOf } from "../../format/sourceSettings";
import { useConnectionCheck } from "../../hooks/queries/sources/folders";
import { useSourceAction } from "../../hooks/queries/sources";
import { FailureAlert } from "../molecules/FailureAlert";
import { SourceSettingsForm } from "../organisms/SourceSettingsForm";
import { FolderChooser } from "./FolderChooser";

interface SourceSettingsProps {
  readonly source: Source;
  /** 저장이 끝난 뒤 서버의 값을 다시 읽게 한다. */
  readonly onSaved: () => void;
}

export function SourceSettings({ source, onSaved }: SourceSettingsProps) {
  const action = useSourceAction();
  const check = useConnectionCheck();
  // 서버에 저장되어 있다고 아는 원천. 처음에는 받은 원천이고, 저장하면 서버가 돌려준 원천으로 바뀐다. 바뀐 칸을 가리는 기준이
  // 되므로 저장한 직후에는 고친 것이 없는 상태로 돌아가고, 또 고쳐 저장하면 앞서 저장한 값에서 바뀐 칸만 보낸다.
  const [base, setBase] = useState<Source>(source);
  const [value, setValue] = useState<SettingsValue>(() => settingsOf(source));
  const [issues, setIssues] = useState<SourceIssues>({});
  const [saved, setSaved] = useState(false);

  const change = changeOf(base, value);
  const changed = Object.keys(change).length > 0;

  const edit = (next: SettingsValue): void => {
    setValue(next);
    setIssues({});
    setSaved(false);
  };
  const save = (): void => {
    setIssues({});
    setSaved(false);
    void action
      .run(async () => {
        const updated = await updateSource(base, change);
        setBase(updated);
        setValue(settingsOf(updated));
      })
      .then((failure) => {
        if (failure === null) {
          // 연결 확인은 저장해 둔 설정으로 읽은 결과라서 설정이 바뀐 뒤에는 낡은 말이 된다.
          check.clear();
          setSaved(true);
          onSaved();
        } else {
          setIssues(issuesOf(failure));
        }
      });
  };
  const reset = (): void => {
    setValue(settingsOf(base));
    setIssues({});
    setSaved(false);
  };
  const checkConnection = (): void => {
    void check.run(async () => {
      const result = await checkSource(source.name);
      return result.ok
        ? { ok: true }
        : {
            ok: false,
            message:
              (result.code === null ? null : messageOfCode(result.code)) ??
              "서버가 이 폴더를 읽지 못했습니다.",
          };
    });
  };

  const rest = issues.rest ?? null;
  const failure = action.failure === null ? null : describeFailure(action.failure);
  return (
    <>
      {rest === null ? null : (
        <FailureAlert
          title="설정을 저장하지 못했습니다"
          message={rest}
          requestId={failure?.requestId ?? null}
        />
      )}
      <SourceSettingsForm
        source={base}
        value={value}
        onChange={edit}
        issues={issues}
        pending={action.pending}
        changed={changed}
        saved={saved}
        picker={
          <FolderChooser
            forSource={source.name}
            selected={value.folder}
            disabled={action.pending}
            onSelect={(folder) => {
              edit({ ...value, folder });
            }}
          />
        }
        check={{ pending: check.pending, outcome: check.outcome }}
        onCheck={checkConnection}
        onSubmit={save}
        onReset={reset}
      />
    </>
  );
}
