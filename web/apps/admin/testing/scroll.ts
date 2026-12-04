// jsdom 에는 요소를 보이는 자리로 옮기는 `scrollIntoView` 가 없다. 문서 화면이 고른 조각의 자리로 파싱 결과를 옮기는 데 쓰므로, 시험은
// 이 가짜가 어느 요소에 불렸는지만 본다(`this` 가 그 요소다). 화면 시험의 준비(`testing/setup.ts`)가 요소의 메서드로 건다.

import { vi } from "vitest";

export const scrollIntoView = vi.fn();
