import {chromium} from 'playwright-core';
import {mkdir, readFile, writeFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {resolve} from 'node:path';
import {platform, release, arch} from 'node:os';

const output = resolve(process.argv[2] || 'runs', new Date().toISOString().replaceAll(':', '-'));
const android = process.env.ANDROID_CDP_PORT;
const digest = data => createHash('sha256').update(data).digest('hex');
const files = new Map();
for (const name of ['scene.mjs', 'three.module.js', 'three.core.js']) {
  const path = name === 'scene.mjs' ? name : 'node_modules/three/build/' + name;
  files.set('/' + name, await readFile(new URL(path, import.meta.url)));
}
const device = android ? {model: process.env.ANDROID_MODEL, os: 'Android'} :
  {os: [platform(), release(), arch()].join(' ')};
if (android && (!device.model || !/^\d{1,5}$/.test(android))) throw Error('Check ANDROID_MODEL and ANDROID_CDP_PORT');
const browser = android ? await chromium.connectOverCDP('http://127.0.0.1:' + android) :
  await chromium.launch({channel: 'chrome', args: ['--enable-gpu']});
let page;
try {
  page = android ? await browser.contexts()[0].newPage() : await browser.newPage();
  const errors = [];
  page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()); });
  await page.route('**/*', route => {
    const {pathname, origin} = new URL(route.request().url());
    if (origin !== 'http://localhost') return route.abort();
    if (pathname === '/') return route.fulfill({body: '<!doctype html><title>Graphics Mind</title>',
      contentType: 'text/html', headers: {
        'Cross-Origin-Opener-Policy': 'same-origin', 'Cross-Origin-Embedder-Policy': 'require-corp',
      }});
    if (!files.has(pathname)) return route.fulfill({status: 204});
    return route.fulfill({contentType: 'text/javascript', body: files.get(pathname)});
  });
  await page.goto('http://localhost/');
  const {images, ...result} = await page.evaluate(async () => (await import('/scene.mjs')).measure());
  if (errors.length) throw Error(errors.join('\n'));
  if (android && !await page.evaluate(() => navigator.userAgent.includes('Android'))) throw Error('Expected Android');
  const summary = {}, hashes = {};
  for (const [name, values] of Object.entries(result.timings)) {
    if (values.length !== result.samples || values.some(v => !(v > 0))) throw Error('Invalid timings');
    const sorted = [...values].sort((a, b) => a - b);
    const p = n => +sorted[Math.ceil(n * sorted.length / 100) - 1].toFixed(3);
    summary[name] = {p50: p(50), p90: p(90), p95: p(95), p99: p(99)};
    hashes[name] = digest(Buffer.from(images[name], 'base64'));
  }
  if (new Set(Object.values(hashes)).size !== 3) throw Error('Expected distinct comparison images');
  await mkdir(output, {recursive: true});
  for (const [name, data] of Object.entries(images)) {
    await writeFile(resolve(output, name + '.png'), Buffer.from(data, 'base64'));
  }
  const report = {recordedAt: new Date().toISOString(), device, chrome: browser.version(),
    sceneSha256: digest(files.get('/scene.mjs').toString().replaceAll('\r\n', '\n')),
    pngSha256: hashes, frameMsWithReadback: summary, ...result};
  await writeFile(resolve(output, 'results.json'), JSON.stringify(report, null, 2) + '\n');
  console.log(output, result.gpu, summary);
} finally {
  await page?.close();
  await browser.close();
}
