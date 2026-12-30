// 화면에서 CSV 파일을 고른 뒤 디스크의 그 파일을 고치면, 고른 File 을 읽고 보낼 수 있는지 Chromium 으로 본다(eval-screen 티켓 08).
// 두 가지 순서를 본다. "읽고 보낸 뒤"는 한 번 읽고 보낸 File 이고, "크기만 읽은 뒤"는 화면처럼 고를 때 `size` 만 읽은 File 이다.
// 실행: node .scratch/eval-screen/probes/csv-file-changed/probe_file_changed.cjs (전역 playwright 의 chromium). 출력 probe_file_changed_out.txt
// 임시 파일은 이 폴더에 만들고 끝나면 지운다.
const { chromium } = require('playwright');
const fs = require('fs');
const path = require('path');
const http = require('http');
const sleep = (ms) => new Promise((res) => setTimeout(res, ms));
(async () => {
  const file = path.join(__dirname, 'a.csv');
  const server = http.createServer((q, r) => { let n = 0; q.on('data', d => n += d.length); q.on('end', () => { r.setHeader('content-type', 'text/html'); r.end(q.method === 'POST' ? 'got ' + n : '<input type=file>'); }); });
  await new Promise(res => server.listen(0, '127.0.0.1', res));
  const browser = await chromium.launch();
  const choose = async () => {
    fs.writeFileSync(file, 'one\n');
    const page = await browser.newPage();
    await page.goto('http://127.0.0.1:' + server.address().port);
    await page.setInputFiles('input', file);
    return page;
  };
  const size = (page) => page.evaluate(() => document.querySelector('input').files[0].size);
  const run = (page) => page.evaluate(async () => {
    const f = document.querySelector('input').files[0];
    const out = {};
    try { out.read = (await f.slice(0, 1).arrayBuffer()).byteLength; } catch (e) { out.readError = e.name; }
    try { const body = new FormData(); body.append('file', f); out.post = await (await fetch('/', { method: 'POST', body })).text(); } catch (e) { out.postError = e.name + ': ' + e.message; }
    return out;
  });
  const change = async () => {
    await sleep(1100);
    fs.writeFileSync(file, 'two changed lines\nsecond\n');
  };

  const sent = await choose();
  console.log('sent once, before change', await run(sent));
  await change();
  console.log('sent once, after change', await run(sent));

  const sized = await choose();
  console.log('size only, size', await size(sized));
  await change();
  console.log('size only, after change', await run(sized));

  await browser.close();
  fs.unlinkSync(file);
  console.log('chromium', browser.version(), 'node', process.version);
  server.close();
})();
