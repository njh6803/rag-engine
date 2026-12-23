"use client";

// 여러 개 고르기 칸(그려 둔 보드 cmp-multi, 토큰 발급 창의 지식베이스 칸 tok-issue). 위에 늘 보이는 이름이 있고 그 아래 상자에
// 고른 항목이 칩으로 서며, 상자 안의 "<이름> 고르기" 단추가 아래로 목록을 연다. 목록은 이름으로 찾는 칸, 체크 상자 줄, 고른 개수와
// "모두 빼기" 로 이루어진다. 고른 항목이 목록의 맨 위에 서고, 기본 항목에는 "기본" 표지가 붙는다.
//
// 부품 패키지에 없는 부품이라 이 앱이 짓는다(`SelectField` 와 같은 까닭). 사람에게는 이름이 보이고 칸의 값은 항목의 `id`(UUID)다.
// 이름은 바뀔 수 있어 이름이 아니라 `id` 로 항목을 가른다. 목록 밖의 값(아직 읽지 못했거나 지운 항목)은 칩으로도 세지도 않는다.
// Esc 는 목록이 열려 있으면 목록만 닫고 창까지 닫지 않는다.
import { Icon } from "@rag-engine/ui";
import { type KeyboardEvent, useEffect, useId, useRef, useState } from "react";
import { withCompanionParticle, withSubjectParticle } from "../../format/korean";

export interface MultiSelectOption {
  /** 칸의 값이 되는 UUID. */
  readonly id: string;
  /** 사람에게 보이는 이름. */
  readonly name: string;
  /** 이름 옆에 흐리게 보이는 한 줄. 어느 그룹이 들었는지 같은 것이다. */
  readonly note?: string | undefined;
  /** 기본 항목이다. 이름 옆에 "기본" 표지가 붙는다. */
  readonly isDefault?: boolean | undefined;
  /** 고를 수 없다. 체크된 채 눌리지 않고 글이 흐리게 보이며 칩으로 서지 않는다(이미 든 그룹을 보이는 창이 쓴다). */
  readonly disabled?: boolean | undefined;
}

interface MultiSelectFieldProps {
  readonly label: string;
  /** 고르는 것의 이름. "지식베이스 고르기", "지식베이스가 없습니다" 같은 글에 쓴다. */
  readonly noun: string;
  readonly options: readonly MultiSelectOption[];
  /** 고른 항목의 `id` 들. */
  readonly value: readonly string[];
  readonly onChange: (value: readonly string[]) => void;
  readonly disabled?: boolean;
  readonly help?: string;
  readonly error?: string | null;
  /** 처음부터 목록을 연 채 그린다. 사진 비교의 견본이 쓴다. */
  readonly initiallyOpen?: boolean;
}

const CHIP =
  "flex h-chip items-center gap-1 rounded-s border border-border bg-bg-raised pr-1 pl-2 text-small whitespace-nowrap";
const ROW =
  "flex min-h-control cursor-pointer items-center gap-2 rounded-s px-2 text-body hover:bg-bg-hover";

const ROW_DISABLED =
  "flex min-h-control cursor-default items-center gap-2 rounded-s px-2 text-body text-text-muted";

/** 이름으로 찾은 결과가 없을 때의 글. 따옴표 뒤의 조사는 찾은 글의 끝소리로 가른다. */
function noMatchText(query: string, noun: string): string {
  const particle = withCompanionParticle(query).slice(query.length);
  return `'${query}'${particle} 맞는 ${withSubjectParticle(noun)} 없습니다.`;
}

export function MultiSelectField({
  label,
  noun,
  options,
  value,
  onChange,
  disabled = false,
  help,
  error = null,
  initiallyOpen = false,
}: MultiSelectFieldProps) {
  const id = useId();
  const noteId = `${id}-note`;
  const listId = `${id}-list`;
  const [open, setOpen] = useState(initiallyOpen);
  const [query, setQuery] = useState("");
  const rootRef = useRef<HTMLDivElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);

  // 목록 밖을 누르면 목록을 닫는다. 포커스는 따로 옮기지 않는다(누른 곳이 받는다).
  useEffect(() => {
    if (!open) {
      return undefined;
    }
    const closeOnOutside = (event: MouseEvent): void => {
      if (event.target instanceof Node && rootRef.current?.contains(event.target) !== true) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", closeOnOutside);
    return () => {
      document.removeEventListener("mousedown", closeOnOutside);
    };
  }, [open]);

  const chosenIds = new Set(value);
  const picked = options.filter((option) => option.disabled !== true && chosenIds.has(option.id));
  const others = options.filter((option) => option.disabled === true || !chosenIds.has(option.id));
  const ordered = [...picked, ...others];
  const text = query.trim();
  const shown = text === "" ? ordered : ordered.filter((option) => option.name.includes(text));
  const note = error ?? help ?? null;
  const placeholder = `${noun} 고르기`;
  let boxLook = "border-border-control bg-bg";
  if (disabled) {
    boxLook = "border-border bg-bg-disabled";
  } else if (error !== null) {
    boxLook = "border-danger bg-bg";
  } else if (open) {
    boxLook = "border-accent bg-bg";
  }

  const toggle = (optionId: string): void => {
    onChange(
      chosenIds.has(optionId)
        ? value.filter((existing) => existing !== optionId)
        : [...value, optionId],
    );
  };
  const onKeyDown = (event: KeyboardEvent): void => {
    if (open && event.key === "Escape") {
      // 창이 Esc 로 닫히지 않게 하고 목록만 닫는다.
      event.preventDefault();
      event.stopPropagation();
      setOpen(false);
      triggerRef.current?.focus();
    }
  };

  return (
    <div ref={rootRef} onKeyDown={onKeyDown} className="flex min-w-0 flex-col gap-2">
      <span id={`${id}-label`} className="text-small font-medium text-text">
        {label}
      </span>
      <div className="relative">
        <div
          className={`flex min-h-control flex-wrap items-center gap-1 rounded-m border py-1 pr-2 pl-1 ${boxLook}`}
        >
          {picked.map((option) => (
            <span key={option.id} className={CHIP}>
              {option.name}
              <button
                type="button"
                aria-label={`${option.name} 빼기`}
                disabled={disabled}
                onClick={() => {
                  toggle(option.id);
                }}
                className="inline-flex size-chip-x items-center justify-center rounded-s text-text-muted hover:bg-bg-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring disabled:cursor-not-allowed"
              >
                <Icon name="x" size="14" />
              </button>
            </span>
          ))}
          <button
            ref={triggerRef}
            type="button"
            aria-haspopup="listbox"
            aria-expanded={open}
            aria-controls={open ? listId : undefined}
            aria-labelledby={`${id}-label ${id}-trigger`}
            aria-describedby={note === null ? undefined : noteId}
            id={`${id}-trigger`}
            disabled={disabled}
            onClick={() => {
              setOpen(!open);
            }}
            className="flex h-control-s min-w-multi-trigger flex-1 items-center justify-between gap-2 rounded-s border-0 bg-transparent pr-0 pl-1 text-left text-body text-text-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring disabled:cursor-not-allowed disabled:text-text-disabled"
          >
            <span>{placeholder}</span>
            <Icon name="chevron-down" size="16" />
          </button>
        </div>
        {open && !disabled ? (
          <div
            id={listId}
            className="absolute top-full right-0 left-0 z-10 mt-1 flex flex-col rounded-m border border-border bg-bg-raised shadow-float"
          >
            <div className="border-b border-border p-2">
              <input
                type="search"
                aria-label="이름으로 찾기"
                placeholder="이름으로 찾기"
                value={query}
                autoComplete="off"
                onChange={(event) => {
                  setQuery(event.currentTarget.value);
                }}
                className="h-control w-full rounded-m border border-border-control bg-bg px-3 text-body text-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring"
              />
            </div>
            {shown.length === 0 ? (
              <p className="px-3 py-4 text-small text-text-muted">
                {options.length === 0
                  ? `${withSubjectParticle(noun)} 없습니다.`
                  : noMatchText(text, noun)}
              </p>
            ) : (
              <div
                role="group"
                aria-label={label}
                className="flex max-h-multi-list flex-col overflow-y-auto p-1"
              >
                {shown.map((option) => (
                  <label key={option.id} className={option.disabled === true ? ROW_DISABLED : ROW}>
                    <input
                      type="checkbox"
                      aria-label={option.name}
                      checked={option.disabled === true || chosenIds.has(option.id)}
                      disabled={option.disabled === true}
                      onChange={() => {
                        toggle(option.id);
                      }}
                      className="m-0 accent-accent"
                    />
                    <span className="flex min-w-0 flex-1 items-center gap-2">
                      <span className="wrap-anywhere">{option.name}</span>
                      {option.isDefault === true ? (
                        <span className="inline-flex h-badge items-center rounded-s border border-border px-2 text-badge whitespace-nowrap text-text-muted">
                          기본
                        </span>
                      ) : null}
                    </span>
                    {option.note === undefined || option.note === "" ? null : (
                      <span className="text-small whitespace-nowrap text-text-muted">
                        {option.note}
                      </span>
                    )}
                  </label>
                ))}
              </div>
            )}
            <div className="flex items-center justify-between gap-2 border-t border-border py-1 pr-2 pl-3">
              <span
                role="status"
                className="text-small text-text-muted"
              >{`${String(picked.length)}개 고름`}</span>
              <button
                type="button"
                disabled={value.length === 0}
                onClick={() => {
                  onChange([]);
                }}
                className="h-control-s rounded-s px-2 text-small text-accent hover:bg-bg-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus-ring disabled:cursor-not-allowed disabled:text-text-disabled"
              >
                모두 빼기
              </button>
            </div>
          </div>
        ) : null}
      </div>
      {note === null ? null : (
        <span
          id={noteId}
          className={`text-small ${error === null ? "text-text-muted" : "text-danger"}`}
        >
          {note}
        </span>
      )}
    </div>
  );
}
