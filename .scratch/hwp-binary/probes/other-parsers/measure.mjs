// 컨테이너 안에서 문서마다 파서 명령을 하나씩 돌리고, 낸 JSON을 파일로 두고 걸린 시간과 메모리를
// 찍는다(hwp-binary 설계 인터뷰, 2026-12-23). 문서의 글은 찍지 않는다. 낸 JSON에는 글이 들어 있으므로
// 저장소 밖의 폴더에 둔다.
//
//   docker run --rm --network none --cpus 2 --memory 3g \
//     -v <표본 폴더>:/samples:ro -v <JSON을 둘 폴더>:/out -v <이 폴더>:/probe:ro \
//     hwp-binary-parsers node /probe/measure.mjs <도구> /samples /out [<파일 이름> ...]
//
// 도구는 넷이다. `kordoc`은 문서 하나를 JSON 하나로 낸다. rhwp는 한 명령이 다 내지 않아 셋으로
// 나눴다. `rhwp-text`는 쪽마다의 글, `rhwp-tables`는 표의 칸과 병합 범위, `rhwp-pages`는 쪽마다 놓인
// 문단과 표의 목록이다. 파일 이름을 주지 않으면 폴더의 .hwp를 작은 것부터 모두 돈다. 줄마다 찍는 값:
//
// - exit: 종료 코드(신호로 죽었으면 신호 이름), ms: 프로세스를 띄운 때부터 끝날 때까지
// - rss_mb: 실제로 쓴 메모리의 최댓값(`VmHWM`), as_mb: 예약한 주소 공간의 최댓값(`VmPeak`). 20ms마다
//   `/proc/<pid>/status`를 읽어 마지막으로 본 값이라, 끝나기 직전 20ms에 늘어난 몫은 빠진다. 20ms
//   안에 끝난 프로세스는 0으로 남는다.
// - out_kb: 표준 출력의 크기
//
// 파서마다 주소 공간 한도(`RLIMIT_AS`)를 2048MB로 걸고 돈다. 제품이 리눅스에서 파서 프로세스에 거는
// 한도의 기본값과 같고, 그 한도는 rss_mb가 아니라 as_mb를 센다.

import { spawn } from "node:child_process"
import { createWriteStream, readdirSync, readFileSync, statSync } from "node:fs"
import { basename, join } from "node:path"

const LIMIT_MB = 2048
const RHWP = "/opt/rhwp/rhwp/rhwp"

const COMMANDS = {
  kordoc: (file) => [
    "node",
    "/opt/kordoc/node_modules/kordoc/dist/cli.js",
    file,
    "--format",
    "json",
    "--row-pages",
    "--no-images",
    "--keep-layout-tables",
    "--keep-empty-cols",
    "--silent",
  ],
  "rhwp-text": (file) => [RHWP, "export-text", file, "--json"],
  "rhwp-tables": (file) => [RHWP, "export-tables", file, "--json"],
  "rhwp-pages": (file) => [RHWP, "dump-pages", file, "--json"],
}

function peak(pid) {
  try {
    const text = readFileSync(`/proc/${pid}/status`, "utf8")
    const read = (name) => Number(new RegExp(`${name}:\\s+(\\d+)`).exec(text)?.[1] ?? 0)
    return { rss: read("VmHWM"), as: read("VmPeak") }
  } catch {
    return undefined
  }
}

function run(tool, file, out) {
  return new Promise((resolve) => {
    const started = performance.now()
    // 셸은 한도만 걸고 `exec`로 자기 자리를 파서에 내주므로 pid가 곧 파서의 것이다.
    const limited = `ulimit -v ${LIMIT_MB * 1024}; exec "$0" "$@"`
    const child = spawn("sh", ["-c", limited, ...COMMANDS[tool](file)], {
      stdio: ["ignore", "pipe", "pipe"],
      env: { ...process.env, KORDOC_OFFLINE: "1" },
    })
    let seen = { rss: 0, as: 0 }
    let bytes = 0
    let errors = 0
    const timer = setInterval(() => {
      // 끝난 프로세스의 status에는 메모리 줄이 없어 0으로 읽힌다. 그 값이 앞의 값을 덮지 않게 한다.
      const now = peak(child.pid)
      if (now) seen = { rss: Math.max(seen.rss, now.rss), as: Math.max(seen.as, now.as) }
    }, 20)
    const sink = createWriteStream(join(out, `${basename(file)}.${tool}.json`))
    child.stdout.on("data", (chunk) => (bytes += chunk.length))
    child.stdout.pipe(sink)
    child.stderr.on("data", (chunk) => (errors += chunk.length))
    child.on("close", (code, signal) => {
      clearInterval(timer)
      const ms = Math.round(performance.now() - started)
      const mb = (kb) => Math.round(kb / 1024)
      resolve(
        `exit=${signal ?? code} ms=${ms} rss_mb=${mb(seen.rss)} as_mb=${mb(seen.as)}` +
          ` out_kb=${Math.round(bytes / 1024)} stderr_bytes=${errors}`,
      )
    })
  })
}

const [tool, samples, out, ...names] = process.argv.slice(2)
const files = names.length
  ? names
  : readdirSync(samples)
      .filter((name) => name.endsWith(".hwp"))
      .sort((a, b) => statSync(join(samples, a)).size - statSync(join(samples, b)).size)
for (const name of files) {
  console.log(`${name}\t${tool}\t${await run(tool, join(samples, name), out)}`)
}
