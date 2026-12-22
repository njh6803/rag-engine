// 후보 패키지의 공개 메타데이터를 받아 한 파일로 남긴다.
// - npm 레지스트리: 최신 버전, 라이선스, peerDependencies, dependencies, 풀린 크기, 릴리스 시각
// - npm 내려받기 API: 지난 7일 내려받기 수
// - GitHub API(인증 없이): 별 수, 라이선스, 마지막 푸시, 보관 여부
// 요청에는 패키지 이름과 저장소 이름만 싣는다. 사용: node fetch-meta.mjs <출력 파일>
import { writeFileSync } from "node:fs";

const PACKAGES = [
  "recharts",
  "@visx/visx",
  "@visx/shape",
  "@visx/scale",
  "@visx/axis",
  "@visx/group",
  "@visx/tooltip",
  "@visx/xychart",
  "chart.js",
  "react-chartjs-2",
  "echarts",
  "echarts-for-react",
  "zrender",
  "@nivo/line",
  "@nivo/core",
  "@mui/x-charts",
  "@mui/x-charts-pro",
  "@mui/material",
  "victory",
  "uplot",
  "@unovis/react",
];

const REPOS = [
  "recharts/recharts",
  "airbnb/visx",
  "chartjs/Chart.js",
  "reactchartjs/react-chartjs-2",
  "apache/echarts",
  "hustcc/echarts-for-react",
  "plouc/nivo",
  "mui/mui-x",
  "FormidableLabs/victory",
  "leeoniya/uPlot",
  "f5/unovis",
];

const HEADERS = { "User-Agent": "chart-library-research-script", Accept: "application/json" };

async function getJson(url) {
  try {
    const response = await fetch(url, { headers: HEADERS, signal: AbortSignal.timeout(30000) });
    if (!response.ok) {
      return { error: `HTTP ${String(response.status)}`, url };
    }
    return await response.json();
  } catch (error) {
    return { error: String(error), url };
  }
}

async function packageInfo(name) {
  const registryUrl = `https://registry.npmjs.org/${name.replace("/", "%2F")}`;
  const downloadsUrl = `https://api.npmjs.org/downloads/point/last-week/${name}`;
  const [doc, downloads] = await Promise.all([getJson(registryUrl), getJson(downloadsUrl)]);
  if (doc.error !== undefined) {
    return { name, registryUrl, error: doc.error };
  }
  const tags = doc["dist-tags"] ?? {};
  const latest = tags.latest;
  const manifest = doc.versions?.[latest] ?? {};
  const times = doc.time ?? {};
  // 가장 최근에 올라온 버전(시험판 포함) 다섯.
  const recent = Object.entries(times)
    .filter(([key]) => key !== "created" && key !== "modified")
    .sort((a, b) => (a[1] < b[1] ? 1 : -1))
    .slice(0, 5)
    .map(([version, time]) => ({ version, time }));
  return {
    name,
    registryUrl,
    downloadsUrl,
    distTags: tags,
    latest,
    latestPublishedAt: times[latest],
    firstPublishedAt: times.created,
    recentVersions: recent,
    license: manifest.license,
    peerDependencies: manifest.peerDependencies,
    peerDependenciesMeta: manifest.peerDependenciesMeta,
    dependencies: manifest.dependencies,
    unpackedSize: manifest.dist?.unpackedSize,
    fileCount: manifest.dist?.fileCount,
    types: manifest.types ?? manifest.typings,
    module: manifest.module,
    main: manifest.main,
    type: manifest.type,
    hasExports: manifest.exports !== undefined,
    sideEffects: manifest.sideEffects,
    hasInstallScripts: ["preinstall", "install", "postinstall"].filter(
      (key) => manifest.scripts?.[key] !== undefined,
    ),
    maintainers: (doc.maintainers ?? []).map((person) => person.name),
    repository: manifest.repository,
    weeklyDownloads: downloads.downloads,
    weeklyDownloadsRange: downloads.error ?? `${downloads.start} ~ ${downloads.end}`,
  };
}

async function repoInfo(repo) {
  const url = `https://api.github.com/repos/${repo}`;
  const doc = await getJson(url);
  if (doc.error !== undefined) {
    return { repo, url, error: doc.error };
  }
  return {
    repo,
    url,
    fullName: doc.full_name,
    stars: doc.stargazers_count,
    forks: doc.forks_count,
    openIssues: doc.open_issues_count,
    license: doc.license?.spdx_id,
    pushedAt: doc.pushed_at,
    archived: doc.archived,
    owner: doc.owner?.login,
    ownerType: doc.owner?.type,
  };
}

const out = process.argv[2];
if (out === undefined) {
  throw new Error("출력 파일 경로를 준다");
}
const packages = [];
for (const name of PACKAGES) {
  packages.push(await packageInfo(name));
}
const repos = [];
for (const repo of REPOS) {
  repos.push(await repoInfo(repo));
}
writeFileSync(out, JSON.stringify({ fetchedAt: new Date().toISOString(), packages, repos }, null, 2));
console.log(`fetchedAt ${new Date().toISOString()}`);
for (const item of packages) {
  console.log(
    [
      item.name,
      item.error ?? item.latest,
      item.latestPublishedAt,
      item.license,
      `dl/wk=${String(item.weeklyDownloads)}`,
      `unpacked=${String(item.unpackedSize)}`,
      `peer=${JSON.stringify(item.peerDependencies ?? {})}`,
    ].join(" | "),
  );
}
for (const item of repos) {
  console.log(
    [item.repo, item.error ?? `stars=${String(item.stars)}`, item.license, item.pushedAt, `archived=${String(item.archived)}`].join(" | "),
  );
}
