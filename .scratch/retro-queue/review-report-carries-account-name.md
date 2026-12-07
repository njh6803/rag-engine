# review-report-carries-account-name: `coderabbit-review` 서브에이전트의 보고에 `coderabbit auth status`가 찍은 계정 이름이 실려 와, 일지로 옮길 때 손으로 뺐다

**상태:** 열림
**어디로:** `.claude/agents/coderabbit-review.md` 절차 1에 한 줄(`auth status`의 출력에서 보고에 옮기는 것은 `Seat:` 줄과 요금제 줄이고, 계정 이름이나 이메일이 든 줄은 옮기지 않는다)
**승인:** 자체 승인 2026-12-07, 1회차(더하는 것이라 다섯 번째에 반영한다. 일지에 실리기 전에 뺐으므로 밖으로 나간 것이 없어 손상이 아니다), 일지 2026-12-07-1805-backup-upgrade-spec.md, ADR 불필요

backup-upgrade 명세 세션의 PR 직전 리뷰다. 그 정의의 절차 1은 `Seat:` 줄을 보고에 그대로 옮기라고 적는다. 서브에이전트는 같은 출력의 다른 줄도 함께 옮겼고 그 안에 계정 이름이 있었다. 리뷰 보고는 받은 그대로 일지에 옮기게 되어 있어(`code-review` 6단계 끝), 본 세션이 알아채지 못하면 계정 이름이 일지와 함께 원격 저장소에 올라간다. 검사로 옮길 길은 이 세션이 찾지 못했다.
