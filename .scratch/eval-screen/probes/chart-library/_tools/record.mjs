// 설치된 후보의 사실을 기록한다. 사용: node record.mjs <후보 폴더> <후보 패키지 이름...>
// - 후보 패키지의 설치된 package.json 에서 읽은 버전, 라이선스, peerDependencies, 설치 스크립트 유무
// - 후보가 끌고 오는 패키지 묶음(후보에서 dependencies·optionalDependencies·peerDependencies 를 따라간 닫힘. 바탕인
//   react, react-dom, scheduler, typescript, @types/node·react·react-dom 과 그것만 쓰는 것은 뺀다)의 이름, 버전, 라이선스, 크기
// - node_modules 전체의 패키지 수와 크기(후보 폴더마다 바탕이 같아 서로 견줄 수 있다)
// - 닫힘의 패키지마다 OSV(api.osv.dev)에 알려진 권고가 있는지. 요청에는 패키지 이름과 버전만 싣는다.
// 출력: <후보 폴더>/out/installed.json, <후보 폴더>/out/installed.txt
import { existsSync, lstatSync, readdirSync, readFileSync, realpathSync, writeFileSync } from "node:fs";
import { basename, dirname, join } from "node:path";

const [candidateDir, ...candidates] = process.argv.slice(2);
if (candidateDir === undefined || candidates.length === 0) {
  throw new Error("사용: node record.mjs <후보 폴더> <후보 패키지 이름...>");
}

const BASE = new Set([
  "react",
  "react-dom",
  "scheduler",
  "typescript",
  "@types/node",
  "@types/react",
  "@types/react-dom",
  "csstype",
  "undici-types",
]);
const ALLOWED = new Set(["MIT", "ISC", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0"]);

function readJson(path) {
  return JSON.parse(readFileSync(path, "utf-8"));
}

/** 폴더의 파일 크기 합(바이트)과 파일 수. 링크(심볼릭 링크, junction)와 안쪽 node_modules 는 따라가지 않는다. */
function sizeOf(directory) {
  let bytes = 0;
  let files = 0;
  for (const entry of readdirSync(directory, { withFileTypes: true })) {
    const path = join(directory, entry.name);
    const stat = lstatSync(path);
    if (stat.isSymbolicLink()) {
      continue;
    }
    if (stat.isDirectory()) {
      if (entry.name === "node_modules") {
        continue;
      }
      const inner = sizeOf(path);
      bytes += inner.bytes;
      files += inner.files;
    } else {
      bytes += stat.size;
      files += 1;
    }
  }
  return { bytes, files };
}

/** `from`(패키지의 실제 폴더)에서 위로 올라가며 node_modules/<name> 을 찾는다. */
function resolveDependency(from, name) {
  let directory = from;
  for (;;) {
    const parent = dirname(directory);
    if (parent === directory) {
      return null;
    }
    if (basename(parent) === "node_modules" || basename(directory) === "node_modules") {
      const root = basename(directory) === "node_modules" ? directory : parent;
      const candidate = join(root, name, "package.json");
      if (existsSync(candidate)) {
        return realpathSync(dirname(candidate));
      }
    }
    directory = parent;
  }
}

function licenseTerms(license) {
  if (typeof license !== "string") {
    return [];
  }
  return license
    .replaceAll("(", " ")
    .replaceAll(")", " ")
    .split(/\s+(?:AND|OR)\s+|\s+/)
    .filter((term) => term !== "" && term !== "AND" && term !== "OR");
}

function licenseFiles(directory) {
  return readdirSync(directory).filter((name) => /^(licen[sc]e|notice|copying)/i.test(name));
}

const nodeModules = join(candidateDir, "node_modules");
const closure = new Map();
const queue = [];
for (const name of candidates) {
  queue.push({ name, from: null, path: realpathSync(join(nodeModules, name)) });
}
while (queue.length > 0) {
  const { name, path, from } = queue.shift();
  const manifest = readJson(join(path, "package.json"));
  const key = `${manifest.name}@${manifest.version}`;
  if (closure.has(key)) {
    closure.get(key).requiredBy.add(from ?? "(후보)");
    continue;
  }
  const { bytes, files } = sizeOf(path);
  const terms = licenseTerms(manifest.license);
  closure.set(key, {
    name: manifest.name,
    version: manifest.version,
    license: manifest.license ?? null,
    licenseOutsideAllowed: terms.length === 0 || terms.some((term) => !ALLOWED.has(term)),
    licenseFiles: licenseFiles(path),
    bytes,
    files,
    installScripts: ["preinstall", "install", "postinstall"].filter(
      (script) => manifest.scripts?.[script] !== undefined,
    ),
    requiredBy: new Set([from ?? "(후보)"]),
  });
  const optionalPeers = new Set(
    Object.entries(manifest.peerDependenciesMeta ?? {})
      .filter(([, meta]) => meta.optional === true)
      .map(([peer]) => peer),
  );
  const wanted = new Set([
    ...Object.keys(manifest.dependencies ?? {}),
    ...Object.keys(manifest.optionalDependencies ?? {}),
    ...Object.keys(manifest.peerDependencies ?? {}),
  ]);
  for (const dependency of wanted) {
    if (BASE.has(dependency)) {
      continue;
    }
    const resolved = resolveDependency(path, dependency);
    if (resolved === null) {
      if (!optionalPeers.has(dependency) && manifest.optionalDependencies?.[dependency] === undefined) {
        console.log(`풀지 못한 의존: ${key} -> ${dependency}`);
      }
      continue;
    }
    queue.push({ name: dependency, from: key, path: resolved });
  }
  void name;
}

// node_modules 전체. pnpm 의 가상 저장소(.pnpm) 아래 <id>/node_modules/<이름> 이 패키지 하나다.
const virtualStore = join(nodeModules, ".pnpm");
let totalBytes = 0;
let totalFiles = 0;
const all = [];
for (const id of readdirSync(virtualStore, { withFileTypes: true })) {
  if (!id.isDirectory() || id.name === "node_modules") {
    continue;
  }
  const inner = join(virtualStore, id.name, "node_modules");
  if (!existsSync(inner)) {
    continue;
  }
  for (const entry of readdirSync(inner, { withFileTypes: true })) {
    const first = join(inner, entry.name);
    const packages = entry.name.startsWith("@")
      ? readdirSync(first).map((scoped) => join(first, scoped))
      : [first];
    for (const path of packages) {
      if (lstatSync(path).isSymbolicLink() || !existsSync(join(path, "package.json"))) {
        continue;
      }
      const manifest = readJson(join(path, "package.json"));
      const { bytes, files } = sizeOf(path);
      totalBytes += bytes;
      totalFiles += files;
      all.push({ name: manifest.name, version: manifest.version, license: manifest.license ?? null, bytes });
    }
  }
}

// OSV 에 알려진 권고. 닫힘의 패키지만 묻는다.
const closureList = [...closure.values()].map((item) => ({ ...item, requiredBy: [...item.requiredBy] }));
let advisories;
try {
  const response = await fetch("https://api.osv.dev/v1/querybatch", {
    method: "POST",
    headers: { "Content-Type": "application/json", "User-Agent": "chart-library-research-script" },
    body: JSON.stringify({
      queries: closureList.map((item) => ({
        package: { name: item.name, ecosystem: "npm" },
        version: item.version,
      })),
    }),
    signal: AbortSignal.timeout(30000),
  });
  const body = await response.json();
  advisories = closureList
    .map((item, index) => ({
      package: `${item.name}@${item.version}`,
      ids: (body.results?.[index]?.vulns ?? []).map((vuln) => vuln.id),
    }))
    .filter((item) => item.ids.length > 0);
} catch (error) {
  advisories = { error: String(error) };
}

const top = candidates.map((name) => {
  const manifest = readJson(join(nodeModules, name, "package.json"));
  return {
    name: manifest.name,
    version: manifest.version,
    license: manifest.license ?? null,
    peerDependencies: manifest.peerDependencies ?? {},
    peerDependenciesMeta: manifest.peerDependenciesMeta ?? {},
    dependencies: manifest.dependencies ?? {},
    type: manifest.type ?? null,
    main: manifest.main ?? null,
    module: manifest.module ?? null,
    types: manifest.types ?? manifest.typings ?? null,
    sideEffects: manifest.sideEffects ?? null,
    installScripts: ["preinstall", "install", "postinstall"].filter(
      (script) => manifest.scripts?.[script] !== undefined,
    ),
    manifestPath: join(nodeModules, name, "package.json"),
  };
});

const closureBytes = closureList.reduce((sum, item) => sum + item.bytes, 0);
const result = {
  recordedAt: new Date().toISOString(),
  node: process.version,
  candidates: top,
  closure: {
    note: "후보에서 dependencies·optionalDependencies·peerDependencies 를 따라간 닫힘. 바탕(react, react-dom, scheduler, typescript, @types/node·react·react-dom, csstype, undici-types)은 뺐다",
    packageCount: closureList.length,
    bytes: closureBytes,
    megabytes: Number((closureBytes / 1024 / 1024).toFixed(2)),
    licenses: Object.fromEntries(
      [...new Set(closureList.map((item) => String(item.license)))].map((license) => [
        license,
        closureList.filter((item) => String(item.license) === license).length,
      ]),
    ),
    outsideAllowed: closureList
      .filter((item) => item.licenseOutsideAllowed)
      .map((item) => `${item.name}@${item.version}: ${String(item.license)}`),
    withInstallScripts: closureList
      .filter((item) => item.installScripts.length > 0)
      .map((item) => `${item.name}@${item.version}: ${item.installScripts.join(",")}`),
    packages: closureList.sort((a, b) => b.bytes - a.bytes),
  },
  nodeModules: {
    note: "node_modules/.pnpm 아래의 패키지 전부(바탕 포함). 링크는 세지 않았다",
    packageCount: all.length,
    bytes: totalBytes,
    megabytes: Number((totalBytes / 1024 / 1024).toFixed(2)),
    files: totalFiles,
    packages: all.sort((a, b) => b.bytes - a.bytes),
  },
  osvAdvisories: advisories,
};

writeFileSync(join(candidateDir, "out", "installed.json"), JSON.stringify(result, null, 2));

const lines = [];
lines.push(`기록 시각 ${result.recordedAt}, Node ${result.node}`);
for (const item of top) {
  lines.push(
    `후보 ${item.name}@${item.version} | 라이선스 ${String(item.license)} | peerDependencies ${JSON.stringify(item.peerDependencies)} | 선택 peer ${JSON.stringify(Object.keys(item.peerDependenciesMeta))} | 설치 스크립트 ${JSON.stringify(item.installScripts)} | type ${String(item.type)} | sideEffects ${JSON.stringify(item.sideEffects)}`,
  );
}
lines.push(
  `후보가 끌고 오는 패키지 ${String(result.closure.packageCount)}개, ${String(result.closure.megabytes)} MB`,
);
lines.push(`라이선스별 수 ${JSON.stringify(result.closure.licenses)}`);
lines.push(`허용 범위(MIT, ISC, BSD-2-Clause, BSD-3-Clause, Apache-2.0) 밖 ${JSON.stringify(result.closure.outsideAllowed)}`);
lines.push(`설치 스크립트가 있는 패키지 ${JSON.stringify(result.closure.withInstallScripts)}`);
lines.push(
  `node_modules 전체 ${String(result.nodeModules.packageCount)}개, ${String(result.nodeModules.megabytes)} MB, 파일 ${String(result.nodeModules.files)}개`,
);
lines.push(`OSV 권고 ${JSON.stringify(result.osvAdvisories)}`);
lines.push("닫힘의 패키지(큰 것부터):");
for (const item of result.closure.packages) {
  lines.push(
    `  ${item.name}@${item.version} | ${String(item.license)} | ${(item.bytes / 1024).toFixed(0)} KB | 라이선스 파일 ${JSON.stringify(item.licenseFiles)}`,
  );
}
writeFileSync(join(candidateDir, "out", "installed.txt"), lines.join("\n") + "\n");
console.log(lines.join("\n"));
