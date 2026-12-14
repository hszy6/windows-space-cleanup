// Offline view tests. The native bridge is replaced with synthetic responses only.
const assert = require('node:assert/strict');
const { pathToFileURL } = require('node:url');
const { chromium } = require('playwright-core');
async function main() {
  const browser = await chromium.launch({ channel: process.env.WSC_BROWSER || 'msedge' });
  try {
    const url = pathToFileURL(process.argv[2]).href;
    const page = await browser.newPage({ offline: true, viewport: { width: 1220, height: 810 } });
    const errors = [],
      external = [];
    page.setDefaultTimeout(4500);
    page.on('pageerror', (e) => errors.push(e.message));
    page.on('console', (m) => {
      if (m.type() === 'error') errors.push(m.text());
    });
    page.on('request', (req) => {
      if (req.url() !== url) external.push(req.resourceType());
    });
    await page.addInitScript(() => {
      const g = 2 ** 30,
        path = 'D:\\测试 文件\\A & B',
        folder = { path, app: 'Test', kind: 'Test', advice: 'Review', bytes: g };
      const fakeName = '<img src=x onerror="window.unexpected=true">';
      const overview = {
        drives: {
          'C:\\': { used: 160 * g, total: 300 * g, free: 140 * g },
          'D:\\': { used: 400 * g, total: 500 * g, free: 100 * g },
        },
        health: { 'C:': { level: 'good' }, 'D:': { level: 'watch' } },
        history: {
          days: 30,
          volumes: {
            'C:': {
              points: [
                { time: 1234567890, free: 150 * g },
                { time: 1234967890, free: 140 * g },
              ],
              reserve: 30 * g,
              delta: 10 * g,
              rate: null,
              alerts: ['sudden_growth'],
              changes: [],
            },
          },
        },
        options: {
          min_mib: 1,
          days: 30,
          warn_free: 10,
          quarantine_dir: 'D:\\Vault',
          quarantine_review_days: 30,
        },
        appearance: { theme: 'light', language: 'zh' },
      };
      window.requests = [];
      window.chrome.webview = {
        addEventListener: (name, f) => (window.deliver = f),
        postMessage: (q) => {
          window.requests.push(q);
          let result;
          switch (q.op) {
            case 'overview':
              result = overview;
              break;
            case 'inventory':
              window.deliver({ data: { progress: { entries: 100, seconds: 2 } } });
              if (window.hold) return;
              result = { folders: [{ ...folder, en: folder }] };
              break;
            case 'cancel':
              window.hold = false;
              window.deliver({ data: { cancelled: true } });
              return;
            case 'pick':
              result = { path };
              break;
            case 'export':
              result = { file: path + '.html' };
              break;
            case 'tree':
              result = {
                tree: [
                  { parent: -1, name: 'Root', size: g, own: 0, other: 0 },
                  { parent: 0, name: fakeName, size: g * 0.7, own: g * 0.7, other: 0 },
                  { parent: 0, name: 'Files', size: g * 0.3, own: g * 0.3, other: 0 },
                ],
                files: 5,
                bytes: g,
                path,
                skipped: 0,
                largest_files: [folder],
              };
              break;
            case 'groups':
              result = { rows: [{ group: 'temp', count: 1, bytes: 17, path }] };
              break;
            case 'preview':
              result = {
                action: q.verb,
                canApply: true,
                files: [{ path: 'test.tmp' }],
                bytes: 17,
                count: 1,
                same_volume: true,
              };
              break;
            case 'apply':
              result = { action: 'quarantine', status: 'complete', moved: 1 };
              break;
            case 'duplicates':
              result = {
                extra_bytes: g,
                group_count: 1,
                groups: [{ size: g, count: 2, paths: [path, fakeName], extra_bytes: g }],
                errors: 0,
                skipped: 0,
                hardlinks: 0,
              };
              break;
            case 'schedule':
              result = { status: q.verb === 'preview' ? 'preview' : 'not_installed' };
              break;
            case 'recovery':
              result = {
                summary: { bytes: g, review: 0, interrupted: 0, unknown: 0 },
                batches: [
                  { batch: 'a'.repeat(32), remaining: 1, status: 'available', group: 'temp', bytes: g },
                ],
                operations: [],
              };
              break;
            case 'verify':
              result = { valid: 1, status: 'ok' };
              break;
            case 'settings':
              overview.options = q.values;
              result = q.values;
              break;
            case 'appearance':
              overview.appearance = q.value;
              result = {};
              break;
            case 'tray':
            case 'ready':
            case 'dismiss':
              return;
            default:
              throw Error('Unknown op ' + q.op);
          }
          setTimeout(() => window.deliver({ data: { result } }), 10);
        },
      };
    });
    await page.goto(url);
    const hit = async (op, val) => {
      const part = val === undefined ? '' : `[data-value="${val}"]`;
      await page.locator(`[data-action="${op}"]${part}`).first().click();
      await page.waitForFunction(() => !document.querySelector('#progress').open && !current);
    };
    const go = (key) => hit('page', key);
    const text = () => page.locator('main').innerText();
    await page.waitForSelector('.disk');
    assert.equal(await page.locator('.disk').count(), 2);
    await page.evaluate(() => (window.hold = true));
    await page.locator('[data-action=inventory]').click();
    await hit('cancel');
    assert.match(await text(), /还没有/);
    await hit('inventory');
    assert.match(await text(), /Test/);
    await hit('inventoryList');
    await hit('export');
    await hit('close');
    await hit('tab', 'folders');
    await hit('pick', 'root');
    await hit('tree');
    assert.equal(await page.locator('#tiles img').count(), 0);
    assert.match(await text(), /onerror/);
    await hit('level', '1');
    await hit('level', '0');
    await go('dup');
    await hit('pick', 'dupPath');
    await hit('duplicates');
    assert.match(await text(), /重复占用/);
    await go('clean');
    await hit('groups');
    await hit('clean', 'temp');
    assert.match(await page.locator('#modal').innerText(), /同盘/);
    await hit('close');
    assert(!(await page.evaluate(() => window.requests.some((r) => r.op === 'apply'))));
    await hit('clean', 'temp');
    await hit('apply');
    await hit('result');
    await go('move');
    await hit('pick', 'source');
    await hit('pick', 'dest');
    await hit('move');
    await hit('close');
    await hit('moveMode', 'release');
    await hit('move');
    await hit('apply');
    assert.equal(await page.evaluate(() => window.requests.filter((r) => r.op === 'apply').length), 1);
    await hit('close');
    await go('recover');
    await hit('batch', 'verify:' + 'a'.repeat(32));
    await hit('close');
    await hit('batch', 'purge:' + 'a'.repeat(32));
    await hit('apply');
    assert.equal(await page.evaluate(() => window.requests.filter((r) => r.op === 'apply').length), 1);
    await hit('close');
    await hit('rollbackPage');
    assert.match(await page.locator('.tabs .active').innerText(), /回滚/);
    await go('trend');
    assert.match(await text(), /突增/);
    await hit('schedule', 'preview');
    await go('settings');
    await hit('theme', 'dark');
    await hit('language', 'en');
    assert.equal(await page.getAttribute('html', 'lang'), 'en');
    assert.equal(await page.getAttribute('html', 'class'), 'dark');
    await page.fill('[name="warn_free"]', '15');
    await hit('save');
    assert.equal(await page.inputValue('[name="warn_free"]'), '15');
    for (const width of [740, 960, 1220]) {
      await page.setViewportSize({ width, height: 720 });
      for (const k of ['home', 'tree', 'move', 'dup', 'trend', 'recover', 'clean', 'settings']) {
        await go(k);
        assert.equal(
          await page.evaluate(
            () =>
              document.querySelector('main').scrollWidth <=
              document.querySelector('main').clientWidth + 1,
          ),
          true,
          k + ' overflow at ' + width,
        );
      }
    }
    await hit('tray');
    assert.equal(await page.evaluate(() => window.requests.at(-1).op), 'tray');
    assert.equal(await page.evaluate(() => Boolean(window.unexpected)), false);
    assert.deepEqual(errors, []);
    assert.deepEqual(external, []);
    console.log(
      'PASS offline Edge: 8 views, 3 viewport widths, navigation, preview, cancellation, preferences, escaping, no external requests',
    );
  } finally {
    await browser.close();
  }
}
main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
