// 평가를 시작하고 지켜보는 화면이 짓는 글(eval-screen 명세 "화면"의 "평가 시작과 진행", 티켓 13). 누가 시작했는지, 걸린 시간,
// 실패의 까닭, 줄 서기 안내, 삭제 창의 문장이다. 서버의 값을 글로 바꾸기만 하고 요청하지 않는다.

import type {
  EvaluationBlocker,
  EvaluationRun,
  RunQueue,
  RunsToDelete,
  RunStarter,
  RunStatus,
} from "../api/evaluations/runs";
import { withInstrumentParticle, withSubjectParticle } from "./korean";
import { describeSchedule } from "./schedule";
import { count, monthDayTime } from "./time";

/** 아직 끝나지 않은 평가의 상태인가. */
export function isActiveRun(status: string): boolean {
  return status === "queued" || status === "running";
}

/** 단계의 이름. */
export function stageName(stage: string): string {
  return stage === "rerank" ? "리랭크 뒤 단계" : "합친 뒤 단계";
}

/** 누가 했는지의 주어. 계정은 이름, 관리 토큰은 "토큰 {이름}"이다. */
function subjectOf({ kind, name }: RunStarter): string {
  const subject = withSubjectParticle(name);
  return kind === "token" ? `토큰 ${subject}` : subject;
}

/** 실행 화면의 머리에 적는 "언제 누가 시작했는지" 한 문장. */
export function startedSentence(starter: RunStarter, iso: string, status: RunStatus): string {
  const when = `${monthDayTime(iso)}에`;
  const queued = status === "queued";
  if (starter.kind === "schedule") {
    const schedule = describeSchedule(starter.name)?.text ?? starter.name;
    if (status === "not_started") {
      return `${when} 일정(${schedule})의 평가를 시작하지 않았습니다.`;
    }
    return `${when} 일정(${schedule})에 따라 ${queued ? "대기열에 넣었습니다" : "시작했습니다"}.`;
  }
  const pressed = queued && starter.kind === "account";
  return `${when} ${subjectOf(starter)} ${pressed ? "시작을 눌렀습니다" : "시작했습니다"}.`;
}

/** 일정의 회차가 시작하지 않은 까닭. */
export function notStartedTitle(reason: EvaluationRun["not_started_reason"]): string {
  if (reason === null) {
    return "시작하지 않았습니다";
  }
  return reason === "running" ? "앞 평가가 돌고 있었습니다" : "앞 평가가 대기 중이었습니다";
}

/** 취소한 사람과 때. 누가 취소했는지 모르면 때만 적는다. */
export function cancelledSentence(by: RunStarter | null, iso: string): string {
  const who = by === null ? "" : `${subjectOf(by)} `;
  return `${who}${monthDayTime(iso)}에 취소했습니다`;
}

/** 걸린 시간의 어림. 1분 미만은 `38초`, 1시간 미만은 `41분`, 그 뒤는 `1시간 05분` 이다. */
export function roughDuration(seconds: number): string {
  if (seconds < 60) {
    return `${String(seconds)}초`;
  }
  const minutes = Math.floor(seconds / 60);
  return minutes < 60
    ? `${String(minutes)}분`
    : `${String(Math.floor(minutes / 60))}시간 ${String(minutes % 60).padStart(2, "0")}분`;
}

interface FailedRun {
  /** 뒤에 늘 수 있는 코드라 글자열로 받는다. */
  readonly failure_code: string | null;
  readonly changed_index_version_number: number | null;
  readonly settings: { readonly index_version_number: number } | null;
  readonly progress: EvaluationRun["progress"];
}

interface FailureText {
  readonly title: string;
  readonly body: string;
}

/** 실패한 실행의 화면이 보이는 제목과 본문. 모르는 코드는 코드와 함께 서버 로그를 보라고 적는다. */
export function failureSentences(run: FailedRun): FailureText {
  const stopped = `질의 ${count(run.progress.total)}건 중 ${count(run.progress.measured)}건에서 멈췄습니다.`;
  switch (run.failure_code) {
    case "index_version_changed": {
      const before = run.settings?.index_version_number;
      const after = run.changed_index_version_number;
      const changed =
        before === undefined || after === null
          ? "재색인이 끝나 색인 버전이 바뀌었습니다."
          : `재색인이 끝나 색인 버전이 ${String(before)}에서 ${withInstrumentParticle(String(after))} 바뀌었습니다.`;
      return {
        title: "평가하는 동안 색인이 바뀌어 멈췄습니다",
        body: `${changed} 질의마다 다른 색인으로 잰 값은 한데 모을 수 없어 지표를 내지 않습니다. 다시 시작하면 지금의 색인으로 처음부터 잽니다.`,
      };
    }
    case "embedding_unavailable":
      return {
        title: "임베딩 서버가 답하지 않아 멈췄습니다",
        body: `${stopped} 임베딩 서버가 돌고 있는지 확인한 뒤 다시 시작하세요.`,
      };
    case "worker_lost":
      return {
        title: "작업자가 멈춰 평가를 마치지 못했습니다",
        body: `${stopped} 작업자가 켜져 있는지 확인한 뒤 다시 시작하세요.`,
      };
    case "reranker_unavailable":
      return {
        title: "리랭커 서버가 답하지 않아 멈췄습니다",
        body: `${stopped} 리랭커 서버가 돌고 있는지 확인한 뒤 다시 시작하세요.`,
      };
    case "search_copy_unavailable":
      return {
        title: "검색에 쓰는 Qdrant를 쓸 수 없어 멈췄습니다",
        body: `${stopped} Qdrant가 돌고 있는지, 검색 사본을 다 채웠는지 확인한 뒤 다시 시작하세요.`,
      };
    case "reranker_rejected":
      return {
        title: "리랭커 서버가 요청을 거절해 멈췄습니다",
        body: `${stopped} 리랭커 설정을 확인한 뒤 다시 시작하세요.`,
      };
    case "evaluation_settings_changed":
      return {
        title: "도는 사이에 검색 설정이 바뀌어 멈췄습니다",
        body: "리랭커 모델이나 검색 후보 수가 바뀌었습니다. 질의마다 다른 설정으로 잰 값은 한데 모을 수 없어 지표를 내지 않습니다.",
      };
    case "evaluation_set_empty":
      return {
        title: "평가 세트에 질의가 없어 시작하지 못했습니다",
        body: "일정의 회차가 시작할 때 평가 세트에 질의가 없었습니다. 질의를 넣은 뒤 다시 시작하세요.",
      };
    case "knowledge_base_not_indexed":
      return {
        title: "색인된 버전이 없어 시작하지 못했습니다",
        body: "일정의 회차가 시작할 때 지식베이스에 색인된 버전이 없었습니다. 색인이 끝난 뒤 다시 시작하세요.",
      };
    case "reranker_not_installed":
      return {
        title: "리랭커 서버가 없어 시작하지 못했습니다",
        body: "리랭크까지 재려 했지만 작업자에 리랭커 서버가 없었습니다. 작업자의 리랭커 설정을 확인하거나 리랭크를 빼고 다시 시작하세요.",
      };
    case "restore_cancelled":
      return {
        title: "백업 파일로 복원하면서 닫혔습니다",
        body: "복원 명령이 대기 중이거나 도는 평가를 닫았습니다. 필요하면 다시 시작하세요.",
      };
    default:
      return {
        title: "오류로 멈췄습니다",
        body: `오류 코드 ${run.failure_code ?? "없음"}입니다. 서버 로그를 확인하세요.`,
      };
  }
}

/**
 * 시작 창이 알리는 앞에 선 평가. 지금 도는 수(`running`)와 기다리는 수(`waiting`)를 합쳐 0이면 null 이다.
 */
export function startQueueText(running: number, waiting: number): FailureText | null {
  const total = running + waiting;
  if (total === 0) {
    return null;
  }
  const ahead = [
    ...(running === 0 ? [] : [`지금 도는 ${count(running)}건`]),
    ...(waiting === 0 ? [] : [`기다리는 ${count(waiting)}건`]),
  ].join("과 ");
  return {
    title: `앞에 평가가 ${count(total)}건 있습니다`,
    body: `작업자마다 평가를 한 번에 하나씩 돌립니다. ${ahead} 다음에 시작합니다.`,
  };
}

/** 이 짝의 평가가 이미 대기 중이거나 도는 때의 문장. */
export function pairBusyText(progress: EvaluationRun["progress"]): string {
  return `이 짝의 평가가 이미 돌고 있습니다(${count(progress.total)}건 중 ${count(progress.measured)}건). 시작하면 그 뒤에 줄을 섭니다.`;
}

/** 대기 중의 화면이 도는 것마다 적는 한 줄. `name` 은 그 실행의 화면으로 가는 링크의 글이다. */
interface RunningLine {
  readonly runId: string;
  readonly name: string;
  readonly rest: string;
}

/** 대기 중의 화면의 제목. 앞에서 판정만 돌고 있으면 평가가 아니라 판정을 기다린다고 적는다. */
export function queueHeading(queue: RunQueue): string {
  if (queue.running.length === 0) {
    return "시작을 기다립니다";
  }
  return queue.running.every((line) => line.kind === "judgment")
    ? "앞의 판정이 끝나기를 기다립니다"
    : "앞의 평가가 끝나기를 기다립니다";
}

/** 대기 중의 화면의 문장. 도는 것이 하나, 여럿, 없을 때의 마지막 문장이 다르다. */
export function queueSentences(queue: RunQueue): {
  readonly running: readonly RunningLine[];
  readonly after: string;
} {
  const running = queue.running.map((line) => ({
    runId: line.run_id,
    name: `${line.evaluation_set_name ?? "평가 세트"}, ${line.knowledge_base_name ?? "지식베이스"}`,
    rest: `의 ${line.kind === "judgment" ? "판정이" : "평가가"} ${count(line.progress.total)}건 중 ${count(line.progress.measured)}건까지 돌았습니다.`,
  }));
  if (running.length === 0) {
    return {
      running,
      after:
        "지금 도는 평가가 없습니다. 이 화면이 몇 분째 그대로이면 작업자가 켜져 있는지 확인하세요.",
    };
  }
  const alone = queue.running[0]?.kind === "judgment" ? "그 판정이" : "그 평가가";
  return {
    running,
    after:
      running.length === 1
        ? `${alone} 끝나면 이어서 시작합니다.`
        : "먼저 끝나는 것이 있으면 이어서 시작합니다.",
  };
}

/** 앞에서 기다리는 평가가 있으면 그 수의 문장. */
export function queueAheadText(waitingAhead: number): string | null {
  return waitingAhead === 0 ? null : `앞에 기다리는 평가가 ${count(waitingAhead)}건 더 있습니다.`;
}

/** 삭제 창의 "함께 삭제되는 평가 실행" 칸. 기준 실행이 하나면 시각을, 여럿이면 수만 적는다. */
export function runsToDeleteText(runs: RunsToDelete): string {
  const total = `${count(runs.count)}건`;
  if (runs.baseline_count === 0) {
    return total;
  }
  const baseline =
    runs.baseline_count === 1 && runs.baseline_started_at !== null
      ? monthDayTime(runs.baseline_started_at)
      : `${count(runs.baseline_count)}건`;
  return `${total}, 기준 실행 ${baseline} 포함`;
}

/** 삭제를 막는 평가나 판정을 알리는 말과, 취소 단추가 취소할 것. */
interface Blocked extends FailureText {
  readonly target: EvaluationBlocker;
}

/**
 * 삭제를 막는 평가나 판정이 있으면 창이 보일 말. 도는 평가를 먼저 고르고, 그다음이 대기 중인 평가, 그다음이 판정이다.
 * 도는 것을 알릴 때 지식베이스의 창은 어느 평가 세트의 것인지 함께 적는다. 실행의 삭제 창은 그 실행의 것이라 진행만
 * 적는다. 대기 중인 평가만 있으면 수만 적는다. 끝난 실행의 판정은 실행의 상태가 끝남이라 갈래(`kind`)로 가른다.
 */
export function blockedSentences(
  blockers: readonly EvaluationBlocker[],
  owner: "set" | "knowledge-base" | "run",
): Blocked | null {
  const evaluations = blockers.filter((line) => line.kind === "evaluation");
  const judgments = blockers.filter((line) => line.kind === "judgment");
  const target =
    evaluations.find((line) => line.status === "running") ?? evaluations[0] ?? judgments[0];
  if (target === undefined) {
    return null;
  }
  const progress = `${count(target.progress.total)}건 중 ${count(target.progress.measured)}건까지 돌았습니다.`;
  const name = target.evaluation_set_name ?? "평가 세트";
  const started =
    owner === "set" && target.started_at !== null
      ? `${monthDayTime(target.started_at)}에 시작한 평가`
      : null;
  if (target.kind === "judgment") {
    const subject = started === null ? `${name}의 판정이 ` : `${started}의 판정이 `;
    const others = judgments.length - 1;
    const more = others === 0 ? "" : ` 도는 판정이 ${count(others)}건 더 있습니다.`;
    return {
      title: `도는 판정이 ${count(judgments.length)}건 있습니다`,
      body: `${owner === "run" ? "" : subject}${progress} 먼저 취소한 뒤 삭제하세요.${more}`,
      target,
    };
  }
  const judging =
    judgments.length === 0 ? "" : ` 도는 판정이 ${count(judgments.length)}건 더 있습니다.`;
  if (target.status !== "running") {
    return {
      title: `대기 중인 평가가 ${count(evaluations.length)}건 있습니다`,
      body: `먼저 취소한 뒤 삭제하세요.${judging}`,
      target,
    };
  }
  const subject = started === null ? `${name}의 평가가` : `${started}가`;
  const others = evaluations.length - 1;
  const more = others === 0 ? "" : ` 대기 중이거나 도는 평가가 ${count(others)}건 더 있습니다.`;
  return {
    title: "도는 평가가 있어 삭제할 수 없습니다",
    body: `${subject} ${progress} 먼저 취소한 뒤 삭제하세요.${more}${judging}`,
    target,
  };
}

/** 기준과 견준 오르내림. 셋째 자리에서 0이면 같음이고, 음수의 부호는 `−` 다. */
export function deltaText(delta: number): {
  readonly direction: "up" | "down" | "same";
  readonly text: string;
} {
  const rounded = delta.toFixed(3);
  if (Number(rounded) === 0) {
    return { direction: "same", text: "0.000" };
  }
  return delta > 0
    ? { direction: "up", text: `+${rounded}` }
    : { direction: "down", text: `−${rounded.slice(1)}` };
}
