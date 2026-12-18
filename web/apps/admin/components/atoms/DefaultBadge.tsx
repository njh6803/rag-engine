// "기본" 표지(group-kb 명세 "화면", 그려 둔 보드 group-list, group). 기본 그룹과 기본 지식베이스의 이름 옆에 붙는 테두리만 있는
// 작은 표지다. 상태 배지(`StateBadge`)와 달리 상태를 알리지 않아 아이콘도 색도 없다.
export function DefaultBadge() {
  return (
    <span className="inline-flex h-badge items-center rounded-s border border-border px-2 text-badge whitespace-nowrap text-text-muted">
      기본
    </span>
  );
}
