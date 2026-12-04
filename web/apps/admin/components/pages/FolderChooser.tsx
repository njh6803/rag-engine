"use client";

// 폴더 고르기에 서버의 폴더 목록을 읽어 잇는 자리(admin 명세 "폴더 목록"). 눌러 내려갈 때마다 그 폴더의 목록을 새로 읽는다.
// 원천 만들기 화면은 늘 이 부품을 세우고, 설정 화면은 "폴더 고르기"를 눌렀을 때만 세운다(그 전에는 폴더를 읽지 않는다).
// `forSource` 는 설정 화면에서 그 원천의 폴더를 "쓰는 중"으로 막지 않게 하는 원천 이름이다.
import { useFolderBrowser } from "../../hooks/queries/sources/folders";
import { FolderPicker } from "../organisms/FolderPicker";

interface FolderChooserProps {
  readonly forSource: string | null;
  /** 고른 폴더. 아직 고르지 않았으면 빈 글자다. */
  readonly selected: string;
  readonly disabled: boolean;
  readonly onSelect: (path: string) => void;
}

export function FolderChooser({ forSource, selected, disabled, onSelect }: FolderChooserProps) {
  const browser = useFolderBrowser(forSource);
  return (
    <FolderPicker
      path={browser.path}
      state={browser.state}
      selected={selected}
      disabled={disabled}
      onOpen={browser.open}
      onSelect={onSelect}
      onReload={browser.reload}
    />
  );
}
