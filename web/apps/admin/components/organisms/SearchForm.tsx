"use client";

// 검색 시험의 질문 칸과 검색 조건(admin 명세 "검색 시험", 보드 try). 위에 질문 칸과 검색 단추, 그 아래 "질문은 저장하지 않습니다."가
// 서고, 왼쪽 열에 지식베이스, 그룹 거르기, 결과 수, 최소 점수, 갱신일 범위가 선다. 좁은 폭에서는 조건이 질문 아래 한 줄로 쌓인다. 이 부품은 서버
// 요청을 모른다. 칸의 값은 쓰는 쪽이 들고(`draft`), 바뀔 때마다 `onChange` 로 새 값을 받는다. 서버가 거절한 까닭은 그 칸 아래에
// 사람의 말로 보인다(`issues`). 결과는 `children` 으로 받아 검색 조건 열 옆의 같은 줄에 놓는다.
import { Button, Icon, TextField } from "@rag-engine/ui";
import type { ReactNode } from "react";
import type { KnowledgeBaseChoice, SearchDraft, SearchIssues } from "../../format/search";
import { count } from "../../format/time";
import { DateField } from "../molecules/DateField";
import { MultiSelectField } from "../molecules/MultiSelectField";
import { SelectField } from "../molecules/SelectField";

interface SearchFormProps {
  readonly draft: SearchDraft;
  readonly onChange: (draft: SearchDraft) => void;
  /** 고를 수 있는 지식베이스. 이름으로 보이고 UUID 를 돌려준다. 아직 읽지 못했으면 빈 목록이다. */
  readonly knowledgeBases: readonly KnowledgeBaseChoice[];
  /** 지식베이스 목록을 아직 읽는 중이거나 읽지 못했다. 거짓인데 목록이 비면 읽었더니 하나도 없는 것이다. */
  readonly unreadable: boolean;
  readonly issues: SearchIssues;
  /** 검색이 가는 동안 참이다. */
  readonly pending: boolean;
  /** 검색을 보낼 수 없는 까닭이 있으면 참이다(지식베이스를 아직 읽지 못했거나 현재 색인 버전이 없다). */
  readonly blocked: boolean;
  readonly onSubmit: () => void;
  /** 질문 칸 아래, 검색 조건과 결과를 담은 아래 영역. */
  readonly children: ReactNode;
}

export function SearchForm({
  draft,
  onChange,
  knowledgeBases,
  unreadable,
  issues,
  pending,
  blocked,
  onSubmit,
  children,
}: SearchFormProps) {
  const set = (changes: Partial<SearchDraft>): void => {
    onChange({ ...draft, ...changes });
  };
  const options = knowledgeBases.map(({ id, name }) => ({ value: id, label: name }));
  const groupOptions = (
    knowledgeBases.find((item) => item.id === draft.knowledgeBase)?.groups ?? []
  ).map(({ id, name, is_default, document_count }) => ({
    id,
    name,
    isDefault: is_default,
    note: `문서 ${count(document_count)}건`,
  }));
  const emptyLabel = unreadable ? "읽는 중" : "지식베이스가 없습니다";
  return (
    <form
      role="search"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
      className="m-0 flex flex-col gap-6"
    >
      <div className="flex flex-col gap-2">
        <div className="flex items-start gap-2">
          <div className="min-w-0 flex-1">
            <TextField
              label="질문"
              hideLabel
              value={draft.query}
              placeholder="찾을 내용을 적으세요"
              autoComplete="off"
              error={issues.query ?? null}
              onChange={(query) => {
                set({ query });
              }}
            />
          </div>
          <Button type="submit" variant="primary" loading={pending} disabled={blocked}>
            검색
          </Button>
        </div>
        <p className="flex items-center gap-1 text-small text-text-muted">
          <Icon name="lock" size="14" />
          질문은 저장하지 않습니다.
        </p>
      </div>

      <div className="flex flex-wrap items-start gap-8">
        <aside
          aria-labelledby="search-conditions"
          className="flex w-full flex-none flex-col gap-4 rounded-l border border-border bg-bg-raised p-4 wide:w-conditions"
        >
          <h2 id="search-conditions" className="text-body font-semibold">
            검색 조건
          </h2>
          <SelectField
            label="지식베이스"
            value={draft.knowledgeBase}
            options={options.length === 0 ? [{ value: "", label: emptyLabel }] : options}
            disabled={options.length === 0}
            onChange={(knowledgeBase) => {
              // 그룹 거르기의 목록은 고른 지식베이스에 든 그룹이라, 지식베이스를 바꾸면 거르기를 비운다.
              set({ knowledgeBase, groups: [] });
            }}
          />
          <MultiSelectField
            label="그룹 거르기"
            noun="그룹"
            options={groupOptions}
            value={draft.groups}
            disabled={groupOptions.length === 0}
            help="고른 그룹의 문서에서만 찾습니다. 비우면 이 지식베이스의 모든 그룹에서 찾습니다. 고를 수 있는 그룹은 이 지식베이스에 든 그룹입니다."
            onChange={(groups) => {
              set({ groups });
            }}
          />
          <TextField
            label="결과 수"
            inputMode="numeric"
            value={draft.topK}
            error={issues.topK ?? null}
            onChange={(topK) => {
              set({ topK });
            }}
          />
          <TextField
            label="최소 점수"
            optional
            inputMode="decimal"
            value={draft.minScore}
            placeholder="예: 0.5"
            help="이 점수보다 낮은 조각은 빼고 보입니다."
            error={issues.minScore ?? null}
            onChange={(minScore) => {
              set({ minScore });
            }}
          />
          <fieldset className="m-0 flex min-w-0 flex-col gap-3 border-0 border-t border-border p-0 pt-4">
            <legend className="float-left mb-1 w-full p-0 text-small">
              <span className="font-medium">갱신일</span>{" "}
              <span className="text-text-muted">선택</span>
            </legend>
            <DateField
              label="이후"
              value={draft.after}
              error={issues.after ?? null}
              onChange={(after) => {
                set({ after });
              }}
            />
            <DateField
              label="이전"
              value={draft.before}
              error={issues.before ?? null}
              onChange={(before) => {
                set({ before });
              }}
            />
            <p className="text-small text-text-muted">
              문서가 마지막으로 고쳐진 날입니다. 서버 폴더는 파일의 수정 시각입니다. MCP
              클라이언트가 최근 문서만 찾을 때 넣는 조건과 같습니다.
            </p>
          </fieldset>
        </aside>
        {children}
      </div>
    </form>
  );
}
