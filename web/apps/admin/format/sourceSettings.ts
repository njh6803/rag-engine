// 원천의 설정 화면이 양식의 값과 서버가 가진 값을 오가는 규칙(admin 명세 "화면", 티켓 20, group-kb 티켓 11). 폴더, 제외 패턴, 일정,
// 그룹을 고치고 바뀐 칸만 보낸다. 제외 패턴은 한 줄에 하나씩 쓴 글이고 빈 줄과 앞뒤 공백은 버린다.

import type { Source, SourceSettingsChange } from "../api/sources";
import { draftOf, expressionOf, type ScheduleDraft } from "./schedule";
import { folderOf } from "./sources";

/** 설정 화면 양식의 값. */
export interface SettingsValue {
  readonly folder: string;
  /** 한 줄에 하나씩 쓴 제외 패턴. */
  readonly excludeText: string;
  readonly schedule: ScheduleDraft;
  /** 고른 그룹의 UUID. 설정 양식이 서는 가져오는 원천에는 늘 있고, 없으면 빈 글이다. */
  readonly groupId: string;
}

/** 쓴 글을 패턴 목록으로 나눈다. */
export function patternsOf(text: string): string[] {
  return text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line !== "");
}

/** 서버가 가진 원천의 설정으로 양식의 처음 값을 채운다. */
export function settingsOf(source: Source): SettingsValue {
  return {
    folder: folderOf(source) ?? "",
    excludeText: (source.exclude_patterns ?? []).join("\n"),
    schedule: draftOf(source.schedule),
    groupId: source.group_id ?? "",
  };
}

function sameList(left: readonly string[], right: readonly string[]): boolean {
  return left.length === right.length && left.every((item, index) => item === right[index]);
}

/** 서버가 가진 값과 달라진 칸만 모은다. 달라진 칸이 없으면 빈 객체다. */
export function changeOf(source: Source, value: SettingsValue): SourceSettingsChange {
  const patterns = patternsOf(value.excludeText);
  const schedule = expressionOf(value.schedule);
  return {
    ...(value.folder === (folderOf(source) ?? "") ? {} : { folder: value.folder }),
    ...(sameList(patterns, source.exclude_patterns ?? []) ? {} : { excludePatterns: patterns }),
    ...(schedule === source.schedule ? {} : { schedule }),
    ...(value.groupId === (source.group_id ?? "") ? {} : { group: value.groupId }),
  };
}
