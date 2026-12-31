// 끝난 평가의 "그때의 설정" 탭(eval-screen 명세 "화면"의 "결과", 그려 둔 보드 run-settings). 평가가 돌 때의 지식베이스 설정과 평가
// 세트, 누가 언제 시작했는지, LLM 판정을 걸어 두었는지와 어떻게 됐는지다. 서버 요청은 모른다.

import Link from "next/link";
import { useId, type ReactNode } from "react";
import type { EvaluationRun } from "../../api/evaluations/runs";
import { judgeSettingText } from "../../format/evaluationJudgments";
import { finalStage, STAGE_LABEL, starterText } from "../../format/evaluationResults";
import { minScoreText, strategyLabel } from "../../format/knowledgeBases";
import { clock, count, monthDayTime } from "../../format/time";

const LINK = "text-accent hover:text-text";

function Row({ term, children }: { readonly term: string; readonly children: ReactNode }) {
  return (
    <div className="flex gap-6">
      <dt className="shrink-0 text-text-muted wide:min-w-select-min">{term}</dt>
      <dd className="m-0 min-w-0 wrap-anywhere">{children}</dd>
    </div>
  );
}

function Box({ title, children }: { readonly title: string; readonly children: ReactNode }) {
  return (
    <div className="flex min-w-0 flex-1 flex-col gap-2">
      <h3 className="text-small font-medium text-text-muted">{title}</h3>
      <dl
        aria-label={title}
        className="m-0 flex flex-col gap-2 rounded-m border border-border bg-bg px-4 py-3 text-body"
      >
        {children}
      </dl>
    </div>
  );
}

const Mono = ({ children }: { readonly children: ReactNode }) => (
  <span className="font-mono text-mono">{children}</span>
);

function Knowledge({ run }: { readonly run: EvaluationRun }) {
  const settings = run.settings;
  return (
    <Box title="지식베이스">
      <Row term="이름">
        <Link href={`/knowledge-bases/${run.knowledge_base_id}`} className={LINK}>
          {run.knowledge_base_name ?? "지식베이스"}
        </Link>
      </Row>
      {settings === null ? null : (
        <>
          <Row term="색인 버전">
            <Mono>{settings.index_version_number}</Mono>
          </Row>
          <Row term="청킹">
            {`${strategyLabel(settings.chunking.strategy)}, 최대 ${count(settings.chunking.max_tokens)}토큰, 겹침 ${count(settings.chunking.overlap_tokens)}토큰`}
          </Row>
          <Row term="임베딩 모델">
            <Mono>{settings.embedding_model}</Mono>
          </Row>
          <Row term="리랭커">
            {settings.reranker_enabled ? "사용" : "사용 안 함"}
            {settings.reranker_model === null ? null : (
              <>
                , <Mono>{settings.reranker_model}</Mono>
              </>
            )}
          </Row>
          <Row term="최소 점수">
            {settings.min_score === null ? "없음" : <Mono>{minScoreText(settings.min_score)}</Mono>}
          </Row>
          <Row term="후보 수">
            <Mono>{count(settings.candidates)}</Mono>
          </Row>
        </>
      )}
    </Box>
  );
}

/** "12-21 03:00부터 03:41까지". 날이 바뀌면 끝난 때에도 날짜를 적는다. */
function ranSentence(started: string, finished: string): string {
  const sameDay = new Date(started).toDateString() === new Date(finished).toDateString();
  return `${monthDayTime(started)}부터 ${sameDay ? clock(finished) : monthDayTime(finished)}까지`;
}

function SetAndStart({ run }: { readonly run: EvaluationRun }) {
  return (
    <Box title="평가 세트와 시작">
      <Row term="이름">
        <Link href={`/evaluations/sets/${run.evaluation_set_id}`} className={LINK}>
          {run.evaluation_set_name ?? "평가 세트"}
        </Link>
      </Row>
      <Row term="질의">{`${count(run.progress.total)}건`}</Row>
      {run.evaluation_set_changed === null ? null : (
        <Row term="세트의 상태">
          {run.evaluation_set_changed
            ? "이 평가 뒤에 질의나 기대 근거가 수정됐습니다"
            : "이 평가 뒤로 수정되지 않았습니다"}
        </Row>
      )}
      <Row term="시작한 것">{starterText(run.started_by)}</Row>
      {run.started_at === null || run.finished_at === null ? null : (
        <Row term="돈 시간">{ranSentence(run.started_at, run.finished_at)}</Row>
      )}
      <Row term="잰 곳까지">{STAGE_LABEL[finalStage(run.rerank)]}</Row>
      <Row term="LLM 판정">{judgeSettingText(run)}</Row>
    </Box>
  );
}

export function EvaluationRunSettings({ run }: { readonly run: EvaluationRun }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <h2 id={id} className="text-body font-semibold">
          그때의 설정
        </h2>
        <p className="text-small text-text-muted">
          이 평가가 돌 때의 값입니다. 그 뒤에 지식베이스나 평가 세트를 수정해도 여기 적힌 값은
          바뀌지 않습니다.
        </p>
      </div>
      <div className="flex flex-col gap-6 wide:flex-row wide:flex-wrap wide:items-start">
        <Knowledge run={run} />
        <SetAndStart run={run} />
      </div>
    </section>
  );
}
