"use client";

// 그룹 하나의 본문(group-kb 명세 "화면", 그려 둔 보드 group). 경로 줄, 제목과 설명과 UUID, 든 지식베이스, 문서와 원천, 설정(이름과
// 설명, 저장과 되돌리기), 삭제 절이 위에서 아래로 한 열로 선다. 좁은 폭(375)도 같은 한 열이라 따로 배치를 두지 않는다. 든
// 지식베이스의 이름은 그 지식베이스 하나 화면으로 가는 링크다(티켓 06). 문서와 원천 절 아래의 안내 글은 그려 둔 보드와 다르다. 보드는
// 원천의 그룹을 원천 설정에서 바꾼다고 적는데, 그 길은 티켓 11이 열기 전이라 지금 동작(원천을 만들 때 정하고 만든 뒤에는 바꿀 수
// 없다)을 적는다(티켓 15).
//
// 이 부품은 서버 요청을 모른다. 설정의 값은 쓰는 쪽이 들고, 저장과 삭제는 처리기로 받는다.
import { Button, TextField } from "@rag-engine/ui";
import Link from "next/link";
import { describeFailure, type RequestFailure } from "../../api/failure";
import type { GroupDetail } from "../../api/groups";
import type { GroupIssues } from "../../format/groups";
import { knowledgeBaseHref } from "../../format/knowledgeBases";
import { count } from "../../format/time";
import { DefaultBadge } from "../atoms/DefaultBadge";
import { CopyUuid } from "../molecules/CopyUuid";
import { FailureAlert } from "../molecules/FailureAlert";

/** 설정 절의 칸 값. */
export interface GroupSettingsValue {
  readonly name: string;
  readonly description: string;
}

interface GroupDetailViewProps {
  readonly group: GroupDetail;
  readonly settings: GroupSettingsValue;
  readonly onSettings: (value: GroupSettingsValue) => void;
  readonly issues: GroupIssues;
  readonly saving: boolean;
  /** 설정을 저장하지 못한 실패. 칸을 가리지 못한 것은 설정 절 위쪽의 알림으로 보인다. */
  readonly saveFailure: RequestFailure | null;
  /** 저장하지 않은 고침이 있는가. 없으면 저장과 되돌리기가 꺼진다. */
  readonly dirty: boolean;
  readonly onSave: () => void;
  readonly onReset: () => void;
  readonly onDelete: () => void;
}

const SECTION = "flex flex-col gap-3";

function Count({ children, unit }: { readonly children: number; readonly unit: string }) {
  return (
    <span>
      <span className="font-mono text-mono">{count(children)}</span>
      {unit}
    </span>
  );
}

export function GroupDetailView({
  group,
  settings,
  onSettings,
  issues,
  saving,
  saveFailure,
  dirty,
  onSave,
  onReset,
  onDelete,
}: GroupDetailViewProps) {
  // 칸을 가리지 못한 실패만 알림으로 보인다. 칸에 걸린 거절은 그 칸 아래에 선다.
  const alert = issues.rest === undefined ? null : describeFailure(saveFailure);
  return (
    <>
      <div className="flex flex-col gap-3">
        <nav aria-label="경로" className="flex items-center gap-1 text-small text-text-muted">
          <Link href="/groups" className="text-accent hover:text-text">
            그룹
          </Link>
          <span aria-hidden="true">/</span>
          <span aria-current="page" className="wrap-anywhere">
            {group.name}
          </span>
        </nav>
        <header className="flex flex-col gap-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-title wrap-anywhere">{group.name}</h1>
            {group.is_default ? <DefaultBadge /> : null}
          </div>
          {group.description === "" ? null : (
            <p className="text-body text-text-muted wrap-anywhere">{group.description}</p>
          )}
          <CopyUuid value={group.id} />
        </header>
      </div>

      <section aria-labelledby="group-kbs" className={SECTION}>
        <div className="flex flex-col gap-1">
          <div className="flex items-center gap-2">
            <h2 id="group-kbs" className="text-body font-semibold">
              든 지식베이스
            </h2>
            <span className="font-mono text-mono text-text-muted">
              {group.knowledge_bases.length}
            </span>
          </div>
          <p className="text-small text-text-muted">
            그룹을 지식베이스에 넣고 빼는 일은 지식베이스 화면에서 합니다.
          </p>
        </div>
        {group.knowledge_bases.length === 0 ? (
          <p className="text-body text-text-muted">어느 지식베이스에도 들어 있지 않습니다.</p>
        ) : (
          <ul
            aria-labelledby="group-kbs"
            className="m-0 flex list-none flex-col rounded-l border border-border bg-bg-raised p-0"
          >
            {group.knowledge_bases.map((knowledgeBase) => (
              <li
                key={knowledgeBase.id}
                className="min-h-row border-b border-border px-4 py-2 last:border-b-0"
              >
                <Link
                  href={knowledgeBaseHref(knowledgeBase.id)}
                  className="text-accent wrap-anywhere hover:text-text"
                >
                  {knowledgeBase.name}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="group-held" className={SECTION}>
        <h2 id="group-held" className="text-body font-semibold">
          문서와 원천
        </h2>
        <dl className="m-0 flex flex-col gap-2 text-body">
          <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
            <dt className="min-w-cell-min text-text-muted">문서</dt>
            <dd className="m-0 flex flex-wrap items-center gap-3">
              <Count unit="건">{group.document_count}</Count>
              <Link href={`/documents?group=${group.id}`} className="text-accent hover:text-text">
                문서 목록에서 보기
              </Link>
            </dd>
          </div>
          <div className="flex flex-wrap items-baseline gap-x-6 gap-y-1">
            <dt className="min-w-cell-min text-text-muted">원천</dt>
            <dd className="m-0 flex flex-wrap items-center gap-3">
              <Count unit="개">{group.source_count}</Count>
            </dd>
          </div>
        </dl>
        <p className="text-small text-text-muted">
          원천은 가져온 문서를 이 그룹에 넣습니다. 원천의 그룹은 원천을 만들 때 정하고, 만든 뒤에는
          바꿀 수 없습니다.
        </p>
      </section>

      <section aria-labelledby="group-settings" className={`${SECTION} max-w-panel`}>
        <div className="flex flex-col gap-1">
          <h2 id="group-settings" className="text-body font-semibold">
            설정
          </h2>
          <p className="text-small text-text-muted">
            이름을 수정해도 UUID는 그대로라 UUID로 이 그룹을 가리키는 프로그램은 그대로 동작합니다.
          </p>
        </div>
        {alert === null ? null : (
          <FailureAlert
            title="그룹을 수정하지 못했습니다"
            message={issues.rest ?? alert.message}
            requestId={alert.requestId}
          />
        )}
        <form
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            onSave();
          }}
          className="m-0 flex flex-col gap-4"
        >
          <TextField
            label="이름"
            value={settings.name}
            disabled={saving}
            help="한글도 씁니다. 나중에 수정할 수 있습니다."
            error={issues.name ?? null}
            onChange={(name) => {
              onSettings({ ...settings, name });
            }}
          />
          <TextField
            label="설명"
            optional
            value={settings.description}
            disabled={saving}
            error={issues.description ?? null}
            onChange={(description) => {
              onSettings({ ...settings, description });
            }}
          />
          <div className="flex items-center gap-2">
            <Button type="submit" variant="primary" loading={saving} disabled={!dirty}>
              저장
            </Button>
            <Button variant="secondary" disabled={saving || !dirty} onClick={onReset}>
              되돌리기
            </Button>
          </div>
        </form>
      </section>

      <section
        aria-labelledby="group-delete"
        className="flex flex-col gap-3 rounded-l border border-danger/40 p-4"
      >
        <h2 id="group-delete" className="text-body font-semibold">
          삭제
        </h2>
        <div>
          <Button variant="danger" disabled={group.is_default} onClick={onDelete}>
            그룹 삭제
          </Button>
        </div>
        <p className="text-small text-text-muted">
          {group.is_default
            ? "기본 그룹은 삭제할 수 없습니다."
            : "문서나 원천이 남은 그룹은 삭제하지 않습니다. 누르면 남은 것을 세어 보여 줍니다."}
        </p>
      </section>
    </>
  );
}
