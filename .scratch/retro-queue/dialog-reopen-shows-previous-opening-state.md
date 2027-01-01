# dialog-reopen-shows-previous-opening-state: 거절 알림이 상태가 달라진 뒤에도 남았고, 다시 연 창이 앞번에 읽어 둔 목록을 보였다

**상태:** 열림
**어디로:** `CODING_STANDARDS.md`(다섯 번째 반복에서 retro가 더할 때. 창을 다시 열거나 상태가 달라지면 앞번의 거절 알림과 읽어 둔 값을 걷는지 본다. 창마다 상태를 두는 길이 달라 검사로 가를 규칙은 찾지 못했다. `write-failure-alert-outlives-action`의 처방과 한 줄로 합친다)
**승인:** 자체 승인 2026-12-30, `write-failure-alert-outlives-action`의 4회차(더하는 것이라 다섯 번째에 반영한다), 일지 2026-12-30-0742-eval-13-start-and-progress-screens.md, ADR 불필요, 2026-12-31-1702-eval-24-judgment-screens.md(5회차, 2026-12-31: 숨기기만 한 판정 확인 창이 상태가 돌아오자 다시 섰고(셀프 리뷰 명세 축 Major), 거절된 판정 취소의 알림이 다음 판정에 다시 떴다. 다섯 번째라 `CODING_STANDARDS.md` 의 줄을 더할 차례다)

eval-screen 13에서 네 자리에 났다. 삭제 창의 취소 확인 창과 실행 화면의 취소 확인 창에는 앞 취소의 실패 알림이 남았다. 409로 거절된 삭제의 알림은 평가를 취소한 뒤에도 남았다. 평가 시작 창은 앞번에 읽어 둔 목록을 먼저 보여 삭제된 평가 세트가 골라질 수 있었다. 넷 다 병합 전에 리뷰가 잡아 고쳤다.
