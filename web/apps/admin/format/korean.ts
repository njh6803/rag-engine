// 한국어 글을 다듬는 작은 규칙(admin 명세 "화면"). 원천의 이름 뒤에 조사를 붙일 때 쓴다.

/** 영문 글자 가운데 낱말의 끝에서 받침으로 나는 것. 북(k), 셋(t), 맵(p), 클럽(b), 백(g), 엘(l), 엠(m), 엔(n)처럼 읽는다. */
const ENGLISH_FINALS = new Set(["k", "t", "p", "b", "g", "l", "m", "n"]);
/** 숫자 가운데 읽는 소리가 받침으로 끝나는 것. 영(0), 일(1), 삼(3), 육(6), 칠(7), 팔(8)이다. */
const DIGIT_FINALS = new Set(["0", "1", "3", "6", "7", "8"]);

/** 이름의 끝소리가 받침인가. 끝의 `-` 와 `_` 는 건너뛰고 그 앞의 글자로 가른다. 영문은 낱말 끝의 소리로 어림한다. */
function endsWithFinalConsonant(name: string): boolean {
  let end = name.length;
  while (end > 0 && (name.charAt(end - 1) === "-" || name.charAt(end - 1) === "_")) {
    end -= 1;
  }
  if (end === 0) {
    return false;
  }
  // 한글 음절과 이 이름에 쓰는 글자(영문, 숫자)는 모두 UTF-16 한 칸이다.
  const last = name.charAt(end - 1);
  const code = last.charCodeAt(0);
  if (code >= 0xac00 && code <= 0xd7a3) {
    return (code - 0xac00) % 28 !== 0;
  }
  return ENGLISH_FINALS.has(last.toLowerCase()) || DIGIT_FINALS.has(last);
}

/** 이름 뒤에 주격 조사(이 또는 가)를 붙인다. 영문 이름은 읽는 소리를 어림하므로 낱말에 따라 어긋날 수 있다. */
export function withSubjectParticle(name: string): string {
  return `${name}${endsWithFinalConsonant(name) ? "이" : "가"}`;
}

/** 이름 뒤에 목적격 조사(을 또는 를)를 붙인다. 받침을 가르는 방법은 주격 조사와 같다. */
export function withObjectParticle(name: string): string {
  return `${name}${endsWithFinalConsonant(name) ? "을" : "를"}`;
}
