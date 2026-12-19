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
            case 'rules':
            case 'rules-import': {
              const defaults = {
                projects: 'Projects',
                workspace: 'Workspace',
                cache: 'Cache',
                models: 'AI\\Models',
                downloads: 'Downloads',
                temp: 'Temp',
                apps: 'AppData',
                creative: 'Creative',
                virtual: 'Virtual',
                backup: 'Backup',
                pictures: 'Pictures',
                videos: 'Videos',
                music: 'Music',
              };
              const rules =
                q.rules ||
                window.savedRules ||
                Object.fromEntries(Object.entries(defaults).map(([k, v]) => [k, 'D:\\' + v]));
              if (q.op === 'rules-import') rules.cache = 'D:\\Imported';
              result = {
                rules,
                defaults,
                saved: window.savedRules,
                last: window.lastRule,
                drives: [{ drive: 'D:', free: 60 * g }],
                system: { drive: 'C:', free: 18 * g },
                appearance: overview.appearance,
                rows: [
                  {
                    key: 'downloads',
                    group: 'downloads',
                    app: 'Windows',
                    field: 'Downloads',
                    source: 'C:\\Downloads',
                    destination: rules.downloads,
                    mode: 'setting',
                    status: 'ready',
                  },
                  {
                    key: 'pip',
                    group: 'cache',
                    app: 'pip',
                    field: 'PIP_CACHE_DIR',
                    source: 'C:\\pip',
                    destination: rules.cache + '\\pip',
                    mode: 'copy',
                    status: 'ready',
                  },
                  {
                    key: 'chrome-Default',
                    app: 'Chrome',
                    group: 'downloads',
                    status: 'busy',
                    field: 'download.default_directory',
                    source: fakeName,
                    destination: rules.downloads,
                  },
                  { key: 'go', app: 'Go', field: 'GOCACHE', status: 'matched', source: rules.cache },
                  {
                    key: 'qq-7',
                    group: 'apps',
                    app: 'QQ',
                    mode: 'link',
                    optional: true,
                    status: 'ready',
                    source: 'C:\\FileRecv',
                    destination: 'D:\\Apps\\QQ',
                  },
                  {
                    key: 'pictures',
                    group: 'pictures',
                    app: 'Windows · Pictures',
                    mode: 'copy',
                    optional: true,
                    status: 'ready',
                    source: 'C:\\Pictures',
                    destination: 'D:\\Pictures',
                  },
                ],
              };
              if (window.studio) {
                result.rows = [
                  {
                    key: 'clone-code',
                    group: 'projects',
                    app: 'VS Code',
                    field: 'git.defaultCloneDirectory',
                    mode: 'setting',
                    status: 'ready',
                    inherited: true,
                    destination: rules.projects,
                  },
                  {
                    key: 'obs-test',
                    group: 'creative',
                    app: 'OBS · Default',
                    field: 'Recording',
                    mode: 'setting',
                    status: 'ready',
                    source: 'C:\\Videos',
                    destination: rules.creative + '\\OBS',
                  },
                  {
                    key: 'draft-capcut',
                    group: 'creative',
                    app: 'CapCut',
                    field: 'Drafts',
                    mode: 'link',
                    optional: true,
                    status: 'ready',
                    source: 'C:\\Drafts',
                    destination: rules.creative + '\\CapCut',
                  },
                  {
                    key: 'wsl-test',
                    group: 'virtual',
                    app: 'Ubuntu',
                    mode: 'wsl',
                    optional: true,
                    status: 'ready',
                    diskBytes: 16 * g,
                    source: 'C:\\WSL',
                    destination: rules.virtual + '\\WSL-Ubuntu',
                    backup: 'D:\\Backup\\WSL',
                  },
                  {
                    key: 'docker-backup',
                    group: 'virtual',
                    app: 'Docker Desktop',
                    mode: 'docker',
                    optional: true,
                    status: 'ready',
                    diskBytes: 12 * g,
                    source: 'C:\\Docker',
                    destination: rules.virtual + '\\Docker',
                    backup: 'D:\\Backup\\Docker',
                  },
                ];
                result.notes = [
                  {
                    kind: 'premiere',
                    app: 'Premiere Pro',
                    path: rules.creative + '\\Premiere',
                    found: false,
                  },
                ];
              }
              if (window.personalized) {
                result.profile = structuredClone(q.profile || { protect: [], mute: [], groups: [] });
                result.savedProfile = { protect: [], mute: [], groups: [] };
                result.apps = {
                  wechat: '微信',
                  pip: 'pip',
                  chrome: 'Chrome',
                  downloads: 'Windows 下载',
                  qq: 'QQ',
                  pictures: '图片',
                  go: 'Go',
                };
                result.presets = {
                  all: [],
                  developer: ['cache', 'projects', 'models', 'workspace'],
                  creator: ['creative', 'downloads', 'pictures', 'videos', 'music'],
                };
                result.saved = rules;
                result.revision = 'fixture';
                result.baseline = !window.needsBaseline;
                if (q.sentence === '缓存放 D 盘') result.focus = ['cache'];
                result.events = { reset: 1, new: 1 };
                if (q.sentence === '微信不要动') result.profile.protect.push('wechat');
                for (const r of result.rows) {
                  r.family = r.key.split('-')[0];
                  r.group ||= 'cache';
                  if (r.family === 'downloads') r.event = 'reset';
                  if (r.family === 'pip') r.event = 'new';
                  if (
                    result.profile.mute.includes(r.family) ||
                    result.profile.protect.includes(r.family) ||
                    (result.profile.groups.length && !result.profile.groups.includes(r.group))
                  )
                    r.skip = 'mute';
                }
              }
              if (window.mediaDemo) {
                result.saved = rules;
                result.profile = result.savedProfile = { groups: [], protect: [], mute: [] };
                result.baseline = true;
                const moved = window.mediaDemo === 'moved';
                result.originals =
                  moved && !window.didRestore
                    ? [
                        {
                          key: 'pictures',
                          batch: 'demo',
                          bytes: g,
                          state: window.didRelease ? 'released' : 'retained',
                        },
                      ]
                    : [];
                const available = window.mediaDemo !== 'initial';
                result.existing = ['projects', 'cache', 'downloads', ...(available ? ['pictures'] : [])];
                result.last = {
                  batch: 'demo',
                  status: 'applied',
                  created: 1700000000,
                  count: moved ? 1 : 0,
                  folderCount: moved ? 1 : 0,
                };
                result.rows = ['pictures', 'music', 'videos'].map((key) => {
                  const here = key === 'pictures' && available;
                  return {
                    key,
                    group: key,
                    app: 'Windows · ' + defaults[key],
                    family: key,
                    optional: true,
                    mode: 'copy',
                    source: here && moved ? rules[key] : 'C:\\Users\\Demo\\' + defaults[key],
                    status: here ? (moved ? 'matched' : 'conflict') : 'ready',
                    destination: rules[key],
                    targetState: here ? 'present' : 'missing',
                    completed: here && moved ? 'migration' : undefined,
                  };
                });
                result.rows.push({
                  key: 'downloads',
                  group: 'downloads',
                  app: 'Windows',
                  status: 'matched',
                  source: rules.downloads,
                  destination: rules.downloads,
                  mode: 'setting',
                  targetState: 'present',
                });
              }
              if (window.noDrive) result.drives = [];
              if (window.noReady) {
                result.rows = [];
                result.saved = rules;
              }
              if (window.broken)
                result.last = { status: 'switching', batch: 'test', created: 1700000000, count: 1 };
              break;
            }
            case 'storage-watch':
              result =
                q.verb === 'status' || q.verb === 'uninstall'
                  ? { status: 'not_installed' }
                  : {
                      status: q.verb === 'pause' ? 'paused' : 'enabled',
                      current: true,
                      start: '2026-01-01T10:15:00',
                    };
              break;
            case 'rules-downloads':
              result = { rows: [{ id: 'a'.repeat(64), path: fakeName, bytes: g }], skipped: 0 };
              break;
            case 'rules-export':
              result = { file: path };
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
            case 'copy-location':
              result = { copied: true };
              break;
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
            case 'goal': {
              const checked = q.goal.selected.includes('a'.repeat(64));
              const download_limits = { gap: 20 * g, available: 160 * g, budgets: { 'D:': 80 * g } };
              if (q.goal.mode === 'routine') {
                const key = checked ? 'downloads' : q.goal.protect.includes('temp') ? null : 'temp';
                result = {
                  checkup: q.checkup
                    ? {
                        counts: { files: 125, errors: 1, links: 3, excluded: 2 },
                        configuration_skipped: 0,
                        hidden: 0,
                        sections: {
                          clean: [
                            {
                              app: 'Chrome',
                              kind: 'Cache',
                              evidence: 'Profile',
                              bytes: g,
                              path: fakeName,
                              how: fakeName,
                            },
                          ],
                          move: [
                            {
                              app: 'Test App',
                              kind: 'Data',
                              target: 'D:',
                              evidence: 'App',
                              bytes: g,
                              path: fakeName,
                            },
                          ],
                          settings: [
                            {
                              app: 'Test IDE',
                              kind: 'Projects',
                              action: 'project',
                              setting: 'Projects',
                              evidence: 'Folder',
                              path: fakeName,
                            },
                          ],
                          keep: [],
                          elsewhere: [],
                        },
                        large: [{ path: fakeName, bytes: g }],
                      }
                    : null,
                  download_limits,
                  mode: 'routine',
                  current: 140 * g,
                  source: 'C:',
                  volume: 'fake',
                  baseline: 140 * g,
                  projected: (key ? 141 : 140) * g,
                  warnings: [],
                  skipped: [],
                  files: [
                    {
                      id: 'a'.repeat(64),
                      bytes: g,
                      path: fakeName,
                      kind: 'archives',
                      required: g + 8192,
                      checked,
                      included: checked,
                    },
                  ],
                  steps: key ? [{ key, bytes: g, count: 1, destination: 'D:' }] : [],
                  guidance: key
                    ? {
                        [key]: {
                          meaning: 'Sample meaning',
                          evidence: fakeName,
                          question: 'Continue a download?',
                          impact: 'Potential impact',
                          recovery: 'Keep copies',
                          skip: key,
                        },
                      }
                    : {},
                };
                break;
              }
              result = {
                download_limits,
                source: 'C:',
                baseline: 140 * g,
                volume: 'id',
                target: 160 * g,
                current: 140 * g,
                immediate: checked ? g : 0,
                projected: checked ? 141 * g : 140 * g,
                remaining: checked ? 19 * g : 20 * g,
                gap: 20 * g,
                achieved: false,
                warnings: ['downloads_elsewhere'],
                budgets: { 'D:': 80 * g },
                downloads_drive: 'D:',
                skipped: [{ key: 'temp', reason: 'same_drive', bytes: 100 }],
                steps: checked
                  ? [{ key: 'downloads', destination: 'D:', bytes: g, risk: 'high', count: 1 }]
                  : [],
                files: [
                  {
                    path: fakeName,
                    id: 'a'.repeat(64),
                    bytes: g,
                    required: g + 8192,
                    kind: 'archives',
                    checked,
                    included: checked,
                  },
                ],
              };
              break;
            }
            case 'preview':
              if (q.verb.endsWith('-rules') || q.verb.endsWith('-originals')) {
                window.rulePending = q;
                result = { action: q.verb, canApply: true };
                break;
              }
              window.goalPreview = q.verb === 'goal-step';
              window.routine = window.goalPreview && q.goal.mode === 'routine';
              if (window.routine && q.step === 'temp') {
                result = { action: 'quarantine', canApply: true, group: 'temp', count: 1, bytes: g };
                break;
              }
              if (window.goalPreview) {
                result = {
                  action: 'stage',
                  files: [{ path: fakeName, bytes: g }],
                  count: 1,
                  canApply: true,
                };
                break;
              }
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
              if (window.rulePending && window.decline) {
                window.rulePending = null;
                window.decline = false;
                setTimeout(() => window.deliver({ data: { cancelled: true } }), 10);
                return;
              }
              if (window.rulePending?.verb.endsWith('-originals')) {
                const plan = window.rulePending;
                if (plan.key !== 'pictures' || plan.batch !== 'demo')
                  throw new Error('wrong original scope');
                window.didRelease = plan.verb === 'release-originals';
                window.didRestore = !window.didRelease;
                result = {
                  backup: 'D:\\Backup\\demo',
                  count: 1,
                  bytes: g,
                  delta: window.didRelease ? g : -g,
                };
                window.rulePending = null;
                break;
              }
              if (window.rulePending && window.mediaDemo) {
                window.mediaDemo = window.rulePending.verb === 'apply-rules' ? 'moved' : 'undone';
                window.rulePending = null;
                result = {
                  count: 1,
                  bytes: g,
                  batch: 'demo',
                  rows: [
                    {
                      key: 'pictures',
                      app: 'Windows · Pictures',
                      mode: 'copy',
                      source: 'C:\\Users\\Demo\\Pictures',
                      destination: 'D:\\Pictures',
                    },
                  ],
                };
                break;
              }
              if (window.rulePending) {
                window.savedRules = window.rulePending.rules;
                window.lastRule = window.savedRules
                  ? { count: 1, bytes: g, batch: 'test', status: 'applied', created: 1700000000 }
                  : null;
                result = { count: 1, bytes: g, rows: [] };
                window.rulePending = null;
                break;
              }
              if (window.routine) {
                result = {
                  mode: 'routine',
                  source: 'C:',
                  net_change: g,
                  free_after: 141 * g,
                  free_before: 140 * g,
                  restore_action: 'restore',
                  batch: 'c'.repeat(32),
                  status: 'complete',
                  moved: 1,
                  retained: 0,
                  growth: { samples: 5, used_increase: g },
                };
                break;
              }
              result = window.goalPreview
                ? {
                    action: 'stage',
                    status: 'complete',
                    source: 'C:',
                    free_after: 141 * g,
                    net_change: g,
                    since_start: g,
                    remaining: 19 * g,
                    target: 160 * g,
                    baseline: 140 * g,
                    moved: 1,
                  }
                : { action: 'quarantine', status: 'complete', moved: 1 };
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
                holds: [{ batch: 'b'.repeat(32), status: 'complete', bytes: g, destination: path }],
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
    await page.waitForSelector('[data-storage-home]');
    const primary = page.locator('main button.primary');
    assert.equal(await primary.count(), 1);
    assert.equal(await primary.innerText(), '一键优化');
    assert.equal(await page.locator('#rail .nav, .disk, [data-action=goal]').count(), 0);
    assert.deepEqual(await page.evaluate(() => window.requests.map((q) => q.op)), ['rules', 'ready']);
    if (process.env.WSC_CAPTURE) await page.screenshot({ path: process.env.WSC_CAPTURE });
    await page.evaluate(() => {
      window.mediaDemo = 'initial';
    });
    await hit('rulesRefresh');
    assert.match(await text(), /上次仅保存了规范/);
    assert.match(await text(), /3 个目标未创建/);
    await hit('rulesFold', 'personal');
    const pictureRow = page.locator('[data-location=pictures]');
    const pictureBox = pictureRow.locator('input');
    assert.equal(await pictureBox.isChecked(), false);
    assert.match(await pictureRow.innerText(), /建议/);
    assert.equal(await pictureRow.locator('.folder-state').innerText(), '未创建');
    assert.equal(await pictureRow.locator('.operation-state').innerText(), '未选择');
    assert.equal(await page.locator('main .operation-state.complete').count(), 0);
    if (process.env.WSC_CAPTURE)
      await page.screenshot({ path: process.env.WSC_CAPTURE + '.before.png' });
    await pictureBox.check();
    assert.equal(await pictureRow.locator('.operation-state').innerText(), '计划迁移');
    assert.equal(await pictureRow.locator('.folder-state').innerText(), '未创建');
    assert.equal(await primary.count(), 1);
    assert.equal(await page.evaluate(() => window.requests.some((q) => q.op === 'apply')), false);
    await pictureBox.uncheck();
    assert.equal(await pictureRow.locator('.operation-state').innerText(), '未选择');
    await hit('rulesEdit');
    assert.equal(await page.locator('[data-folder-check=pictures]').innerText(), '未创建');
    assert.equal(await page.locator('[data-folder-check=downloads]').innerText(), '已存在');
    await page.fill('[data-rule=pictures]', 'D:\\Changed');
    assert.equal(await page.locator('[data-folder-check=pictures]').innerText(), '待核对');
    await hit('rulesCancel');
    await pictureBox.check();
    await hit('rulesApply');
    assert.deepEqual(
      await page.evaluate(() => window.requests.filter((q) => q.op === 'preview').at(-1).keys),
      ['pictures'],
    );
    assert.match(await page.locator('#modal').innerText(), /已完成迁移/);
    await hit('close');
    assert.equal(await pictureRow.locator('.operation-state').innerText(), '已迁移');
    assert.equal(await pictureRow.locator('input').count(), 0);
    assert.equal(await page.locator('#part-done [data-location=downloads] .complete').count(), 0);
    await hit('rulesFold', 'personal');
    await page.locator('[data-rule-app=music]').check();
    assert.equal(await page.locator('.operation-state.plan').count(), 1);
    assert.equal(await page.locator('main .operation-state.complete').count(), 1);
    assert.equal(await page.locator('main .folder-state.missing').count(), 2);
    if (process.env.WSC_CAPTURE)
      await page.screenshot({ path: process.env.WSC_CAPTURE + '.states.png', fullPage: true });
    await page.setViewportSize({ width: 640, height: 760 });
    assert(
      await page.evaluate(() =>
        [...document.querySelectorAll('.rule-item')].every((r) => r.scrollWidth <= r.clientWidth + 1),
      ),
    );
    await page.setViewportSize({ width: 1220, height: 810 });
    await hit('rulesOriginal', '0');
    assert.match(await page.locator('dialog[open]').innerText(), /原件已安全转存/);
    await hit('close');
    assert.equal(await page.locator('main [data-action=rulesUndo]').count(), 0);
    await hit('rulesOriginal', '0');
    assert.match(await page.locator('dialog[open]').innerText(), /已恢复原件/);
    await hit('close');
    await hit('rulesUndo');
    await hit('close');
    assert.equal(await page.locator('main .operation-state.complete').count(), 0);
    await hit('rulesFold', 'manual');
    assert.match(await pictureRow.innerText(), /已存在/);
    assert.match(await pictureRow.innerText(), /不覆盖/);
    await page.reload();
    await page.waitForSelector('[data-storage-home]');
    await page.evaluate(() => {
      window.personalized = true;
      window.noReady = true;
      window.needsBaseline = true;
    });
    await hit('rulesRefresh');
    assert.equal(await primary.innerText(), '记住当前规范');
    await page.evaluate(() => {
      window.decline = true;
    });
    await hit('rulesRemember');
    const firstSave = await page.evaluate(() =>
      window.requests.filter((q) => q.op === 'preview').at(-1),
    );
    assert.equal(firstSave.remember, true);
    assert.equal(firstSave.keys.length + firstSave.folders.length, 0);
    await page.evaluate(() => {
      window.requests = [];
    });
    await page.evaluate(() => {
      window.noReady = false;
      window.needsBaseline = false;
    });
    await hit('rulesRefresh');
    assert.equal(await primary.count(), 1);
    assert.equal(await primary.innerText(), '按规范优化');
    await hit('rulesFold', 'auto');
    assert.match(await text(), /新发现/);
    assert.match(await text(), /回到系统盘/);
    if (process.env.WSC_CAPTURE)
      await page.screenshot({ path: process.env.WSC_CAPTURE + '.profile.png' });
    await hit('rulesPrefs');
    await page.fill('#pref-text', '缓存放 D 盘');
    await hit('rulesReview');
    assert.deepEqual(await page.evaluate(() => [...storagePlan.selected]), ['pip']);
    await hit('rulesPrefs');
    await hit('rulesPreset', 'developer');
    await page.fill('#pref-text', '微信不要动');
    await page.selectOption('#pref-app', 'chrome');
    await hit('rulesAddPref', 'mute');
    await hit('rulesAddPref', 'protect');
    await hit('rulesRemovePref', 'protect|chrome');
    assert.equal(await page.locator('#pref-protect').innerText(), '');
    if (process.env.WSC_CAPTURE) await page.screenshot({ path: process.env.WSC_CAPTURE + '.prefs.png' });
    await hit('rulesReview');
    assert.match(await text(), /微信/);
    assert.deepEqual(await page.evaluate(() => [...storagePlan.selected]), ['pip']);
    assert.equal(await page.locator('[data-rule-app=downloads]').count(), 0);
    assert.equal(await page.evaluate(() => window.requests.filter((q) => q.op === 'apply').length), 0);
    await hit('rulesRefresh');
    assert.deepEqual(await page.evaluate(() => storagePlan.profile.protect), ['wechat']);
    await hit('rulesMute', 'pip');
    assert.equal(await page.evaluate(() => storagePlan.selected.size), 0);
    await page.evaluate(() => {
      window.decline = true;
    });
    await hit('rulesApply');
    const remembered = await page.evaluate(() =>
      window.requests.filter((q) => q.op === 'preview').at(-1),
    );
    assert.deepEqual(remembered.keys, []);
    assert.deepEqual(remembered.folders, []);
    assert.deepEqual(remembered.profile.mute, ['chrome', 'pip']);
    assert.equal(remembered.remember, false);
    await hit('rulesDiscard');
    assert.equal(await page.evaluate(() => storagePlan.profile.mute.length), 0);
    await go('settings');
    assert.equal(
      await page.evaluate(() =>
        window.requests.some((q) => q.op === 'storage-watch' && q.verb !== 'status'),
      ),
      false,
    );
    assert.equal(await page.evaluate(() => window.requests.at(-1).verb), 'status');
    await page.fill('#watch-time', '10:15');
    await hit('watch', 'install');
    assert.equal(await page.evaluate(() => window.requests.at(-1).at), '10:15');
    await hit('watch', 'pause');
    await hit('watch', 'resume');
    await hit('watch', 'uninstall');
    await go('rules');
    await page.evaluate(() => {
      window.personalized = false;
      window.requests = [];
      storagePlan = null;
    });
    await page.evaluate(() => {
      window.studio = true;
    });
    await hit('rulesRefresh');
    assert.equal(await primary.count(), 1);
    assert.match(await text(), /新克隆仓库/);
    await hit('rulesFold', 'work');
    const project = page.locator('[data-rule-app=draft-capcut]');
    const wsl = page.locator('[data-rule-app=wsl-test]');
    const docker = page.locator('[data-rule-app=docker-backup]');
    for (const deferred of [project, wsl, docker]) assert.equal(await deferred.isChecked(), false);
    if (process.env.WSC_CAPTURE) await page.screenshot({ path: process.env.WSC_CAPTURE + '.work.png' });
    await wsl.check();
    await project.check();
    await docker.check();
    assert.match(await text(), /移动活动磁盘/);
    assert.match(await text(), /Docker 只备份/);
    await page.evaluate(() => {
      window.decline = true;
    });
    await hit('rulesApply');
    assert.deepEqual(
      await page.evaluate(() => window.requests.filter((r) => r.op === 'preview').at(-1).keys),
      ['clone-code', 'obs-test', 'wsl-test', 'draft-capcut', 'docker-backup'],
    );
    assert.equal(await page.evaluate(() => window.requests.filter((r) => r.op === 'apply').length), 1);
    await hit('rulesFold', 'manual');
    await hit('rulesCopy');
    assert.equal(
      await page.evaluate(() => window.requests.filter((r) => r.op === 'copy-location').at(-1).path),
      'D:\\Creative\\Premiere',
    );
    await hit('rulesFold', 'auto');
    for (const key of ['clone-code', 'obs-test', 'wsl-test', 'draft-capcut'])
      await page.locator('[data-rule-app="' + key + '"]').uncheck();
    assert.equal(await primary.innerText(), '备份 Docker');
    await hit('rulesFold', 'auto');
    await page.evaluate(() => {
      window.studio = false;
      window.requests = [];
    });
    await hit('rulesRefresh');
    for (const width of [740, 960, 1220]) {
      await page.setViewportSize({ width, height: 720 });
      assert.equal(
        await page.evaluate(
          () =>
            document.querySelector('main').scrollWidth <= document.querySelector('main').clientWidth + 1,
        ),
        true,
      );
      assert((await primary.boundingBox()).y < 420);
    }
    await page.evaluate(() => {
      window.decline = true;
    });
    await hit('rulesApply');
    assert.deepEqual(
      await page.evaluate(() => window.requests.filter((q) => q.op === 'preview').at(-1).keys),
      ['downloads', 'pip'],
    );
    assert.equal(await page.locator('[data-action=rulesUndo]').count(), 0);
    assert.equal(await page.locator('#modal[open]').count(), 0);
    await page.evaluate(() => {
      window.requests = [];
    });
    await hit('rulesFold', 'personal');
    const qq = page.locator('[data-rule-app="qq-7"]');
    assert.equal(await qq.isChecked(), false);
    assert.equal(await page.locator('[data-rule-app=pictures]').isChecked(), false);
    await qq.check();
    await go('settings');
    assert.equal(await page.locator('#settings, [data-action=schedule]').count(), 0);
    await go('rules');
    assert.equal(await qq.isChecked(), true);
    await qq.uncheck();
    await hit('rulesRefresh');
    assert.equal(await qq.isChecked(), false);
    await hit('rulesFold', 'auto');
    await page.waitForSelector('[data-rule-app=pip]');
    assert.equal(await page.locator('.rule-item img').count(), 0);
    assert.equal(await page.locator('[data-rule-app]').count(), 4);
    await hit('rulesEdit');
    await page.fill('[data-rule=cache]', 'D:\\Discarded');
    await hit('rulesImport');
    assert.equal(await page.inputValue('[data-rule=cache]'), 'D:\\Imported');
    await hit('rulesCancel');
    assert.equal(await page.evaluate(() => storagePlan.rules.cache), 'D:\\Cache');
    await hit('rulesEdit');
    await page.fill('[data-rule=cache]', 'D:\\My Cache');
    await page.locator('[data-create=temp]').check();
    await hit('rulesCheck');
    assert.match(await text(), /My Cache/);
    await page.locator('[data-rule-app=pip]').uncheck();
    await hit('rulesFiles');
    assert.equal(await page.locator('[data-rule-file]').isChecked(), false);
    assert.equal(await page.locator('#modal img').count(), 0);
    await page.locator('[data-rule-file]').check();
    await hit('rulesPicked');
    assert.equal(await page.evaluate(() => window.requests.filter((x) => x.op === 'apply').length), 0);
    await hit('rulesApply');
    await page.waitForSelector('#modal[open]');
    const plan = await page.evaluate(() => window.requests.filter((r) => r.op === 'preview').at(-1));
    assert.deepEqual(plan.keys, ['downloads']);
    assert.equal(plan.rules.cache, 'D:\\My Cache');
    assert(plan.folders.includes('temp'));
    assert.deepEqual(plan.files, ['a'.repeat(64)]);
    await hit('close');
    await hit('rulesUndo');
    await page.waitForSelector('#modal[open]');
    assert.equal(await page.evaluate(() => window.requests.filter((x) => x.op === 'apply').length), 2);
    await hit('close');
    await page.evaluate(() => {
      window.broken = true;
    });
    await hit('rulesRefresh');
    assert.equal(await page.locator('[data-action=rulesApply]').count(), 0);
    assert.equal(await primary.getAttribute('data-action'), 'rulesUndo');
    await page.evaluate(() => {
      window.broken = false;
      window.noDrive = true;
    });
    await go('settings');
    await hit('tools');
    await go('rules');
    assert.match(await text(), /另一个本地磁盘/);
    await page.evaluate(() => {
      window.noDrive = false;
      window.noReady = true;
    });
    await hit('rulesRefresh');
    assert.equal(await page.locator('[data-action=rulesApply]').count(), 0);
    await page.evaluate(() => {
      window.noReady = false;
    });
    await go('settings');
    await hit('tools');
    assert.equal(await page.locator('#rail .nav').count(), 0);
    await go('settings');
    await hit('tools');
    assert.equal(await page.locator('.disk').count(), 2);
    await hit('page', 'rules');
    await go('home');
    await page.evaluate(() => {
      window.requests = [];
    });
    await hit('goalOptions');
    await page.fill('[data-goal=minimum]', '0');
    await hit('goalOptions');
    await hit('goal');
    assert.equal(await page.locator('#goal-options').isVisible(), true);
    assert.equal(await page.evaluate(() => window.requests.some((r) => r.op === 'goal')), false);
    await page.fill('[data-goal=minimum]', '100');
    await hit('goalOptions');
    const skipped = await page.evaluate(() =>
      routineResult({
        source: 'C:',
        steps: [],
        files: [],
        warnings: [],
        skipped: [{ key: 'temp', reason: 'same_drive', bytes: 4096 }],
      }),
    );
    assert.match(skipped, /隔离区与原文件在同一盘/);
    assert.doesNotMatch(skipped, /goalStep|undefined/);
    await page.evaluate(() => (window.hold = true));
    await page.locator('[data-action=inventory]').click();
    await hit('cancel');
    assert.equal(await page.locator('.inventory').count(), 0);
    assert(await page.locator('[data-action=inventory]').isEnabled());
    assert.equal(await page.locator('#goal-options').isVisible(), false);
    assert.equal(await page.locator('.dashboard button.primary:visible').count(), 1);
    assert.doesNotMatch(await text(), /→|先检查，再看影响|先预览，后确认|常用工具|保护项/);
    assert.equal(await page.locator('.disk[aria-pressed=true]').getAttribute('data-value'), 'C:');
    assert.equal(await page.locator('.dial b').innerText(), '53%');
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
      for (const k of [
        'home',
        'rules',
        'tree',
        'move',
        'dup',
        'trend',
        'recover',
        'clean',
        'settings',
      ]) {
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
    await go('home');
    const numberOfScans = () =>
      page.evaluate(() => window.requests.filter((q) => q.op === 'goal').length);
    const previewGoal = () =>
      page.evaluate(() => window.requests.filter((q) => q.op === 'preview').at(-1).goal);
    const toggleWithoutScan = async (input) => {
      const count = await numberOfScans();
      const handle = await input.elementHandle();
      await input.click();
      assert.equal(await numberOfScans(), count, 'Checking a download must not start a new scan');
      assert.equal(await page.locator('#progress').isVisible(), false);
      assert.equal(await handle.evaluate((el) => el.isConnected && el === document.activeElement), true);
    };
    const getGoal = () =>
      page.evaluate(() => window.requests.filter((r) => r.op === 'goal').at(-1).goal);
    await hit('goalSource', 'D:');
    assert.match(await page.locator('.free-label').innerText(), /D:/);
    assert.equal(await page.locator('.dial b').innerText(), '80%');
    assert.equal(await page.inputValue('[data-goal=dest]'), 'C:');
    await hit('goalSource', 'C:');
    await hit('goalOptions');
    assert.equal(await page.getAttribute('[data-action=goalOptions]', 'aria-expanded'), 'true');
    await page.selectOption('[data-goal=mode]', 'final');
    for (const width of [740, 960, 1220]) {
      await page.setViewportSize({ width, height: 720 });
      assert(
        await page.evaluate(() => {
          const ring = document.querySelector('.dial').getBoundingClientRect();
          return (
            ['.sentence', '.capacity', '.launch'].every(
              (k) => document.querySelector(k).getBoundingClientRect().right < ring.left,
            ) &&
            document.querySelector('main').scrollWidth <= document.querySelector('main').clientWidth + 1
          );
        }),
        'Goal fields at ' + width,
      );
    }
    await page.fill('[data-goal=amount]', '160');
    await page.selectOption('[data-goal=unit]', 'GiB');
    assert(await page.locator('#goal-options').isVisible());
    await page.locator('[data-protect=wechat]').click();
    await hit('goalExclude');
    await hit('goal');
    let q = await getGoal();
    assert.equal(q.mode, 'final');
    assert.match(await text(), /Downloads are on D:/);
    assert.equal(q.amount, '160GiB');
    assert.equal(q.exclude.length, 1);
    assert.deepEqual(q.protect, ['wechat']);
    assert.deepEqual(q.allowed, ['D:']);
    assert.deepEqual(q.selected, []);
    assert.equal(await page.locator('[data-download]').isChecked(), false);
    assert.equal(await page.locator('[data-action=goalStep]').count(), 0);
    await toggleWithoutScan(page.locator('[data-download]'));
    await page.waitForSelector('[data-action=goalStep]');
    await hit('goalStep', 'downloads');
    q = await previewGoal();
    await hit('close');
    assert.equal(q.baseline, 140 * 2 ** 30);
    assert.match(await page.locator('#goal-numbers').innerText(), /141 GiB/);
    assert.deepEqual(q.selected, ['a'.repeat(64)]);
    assert.equal(await page.locator('[data-action=goalStep]').count(), 1);
    await hit('goalOptions');
    await page.locator('[data-protect=video]').click();
    assert.equal(await page.locator('[data-action=goalStep]').count(), 0);
    await hit('goal');
    assert.deepEqual((await getGoal()).selected, []);
    await page.locator('[data-download]').click();
    await hit('goalStep');
    assert.match(await page.locator('#modal').innerText(), /only copies/);
    assert.equal(await page.locator('#modal img').count(), 0);
    await hit('apply');
    assert.match(await page.locator('#modal').innerText(), /Measured result.*5%/);
    await page.locator('#modal [data-action=page]').click();
    await hit('batch', 'unstage:' + 'b'.repeat(32));
    assert.match(await page.locator('#modal').innerText(), /keeps staged copies/);
    await hit('close');
    await go('home');
    await hit('goalOptions');
    await page.selectOption('[data-goal=mode]', 'routine');
    await hit('goal');
    assert.equal((await getGoal()).amount, undefined);
    assert.equal(
      await page.evaluate(() => window.requests.filter((q) => q.op === 'goal').at(-1).checkup),
      true,
    );
    const startCount = await numberOfScans();
    for (const section of ['clean', 'move', 'settings']) {
      const item = page.locator('.survey [data-section=' + section + ']');
      await item.locator('summary').first().click();
      assert.equal(await item.locator('article .path').isVisible(), true);
      assert.equal(await item.locator('img').count(), 0);
      await item.locator('summary').first().click();
    }
    assert.equal(await numberOfScans(), startCount);
    assert.equal(await page.locator('[data-goal=amount]').count(), 0);
    assert.equal(await page.locator('.reading').isVisible(), false);
    assert.equal(await page.locator('.initial-review .explanation dl').isVisible(), false);
    assert.doesNotMatch(await text(), /Sample meaning|→/);
    await page.locator('.initial-review .explanation summary').click();
    assert.match(await text(), /Sample meaning/);
    assert.equal(await page.locator('.explanation img').count(), 0);
    const beforeKeep = await page.evaluate(() => window.requests.filter((q) => q.op === 'apply').length);
    await hit('goalKeep', 'temp');
    assert((await getGoal()).protect.includes('temp'));
    assert.equal(
      await page.evaluate(() => window.requests.filter((q) => q.op === 'goal').at(-1).checkup),
      false,
    );
    assert.equal(await page.locator('.survey').isVisible(), true);
    assert.equal((await getGoal()).baseline, 140 * 2 ** 30);
    assert.equal(await page.locator('[data-action=goalStep]').count(), 0);
    await page.locator('#guide-files summary').click();
    assert.equal(await page.locator('[data-download]').isChecked(), false);
    await toggleWithoutScan(page.locator('[data-download]'));
    await page.waitForSelector('[data-action=goalStep]');
    await hit('goalStep', 'downloads');
    assert.deepEqual((await previewGoal()).selected, ['a'.repeat(64)]);
    await hit('close');
    await hit('goalClear');
    assert.equal(await page.locator('[data-download]').isChecked(), false);
    const list = page.locator('.download-list');
    const before = await numberOfScans();
    await page.evaluate(() => {
      const r = mission.report;
      const sample = r.files[0];
      r.files = Array.from({ length: 80 }, (_, i) => ({
        ...sample,
        id: i.toString(16).padStart(64, '0'),
        path: 'C:\\Sample\\File ' + i + '.zip',
      }));
      r.download_limits = { ...r.download_limits, gap: 2 * 2 ** 30 };
      render();
    });
    const inputs = list.locator('[data-download]');
    await inputs.nth(46).scrollIntoViewIfNeeded();
    const scroll = await list.evaluate((el) => [
      el.scrollTop,
      document.querySelector('#content').scrollTop,
    ]);
    assert(scroll[0] > 0);
    await toggleWithoutScan(inputs.nth(46));
    await inputs.nth(46).press('Space');
    assert.equal(await inputs.nth(46).isChecked(), false);
    await inputs.nth(46).press('Space');
    await toggleWithoutScan(inputs.nth(47));
    await toggleWithoutScan(inputs.nth(48));
    assert.equal(await inputs.evaluateAll((items) => items.filter((e) => e.checked).length), 3);
    assert.equal(await list.locator('.pill:visible').count(), 2);
    assert.deepEqual(
      await list.evaluate((el) => [el.scrollTop, document.querySelector('#content').scrollTop]),
      scroll,
    );
    assert.match(await page.locator('.selection-bar').innerText(), /2 GiB/);
    await hit('goalStep', 'downloads');
    assert.deepEqual(
      (await previewGoal()).selected,
      [46, 47].map((i) => i.toString(16).padStart(64, '0')),
    );
    await hit('close');
    assert.equal(await inputs.nth(48).isChecked(), true);
    await page.evaluate(() => (mission.report.download_limits.budgets['D:'] = 2 ** 30));
    await toggleWithoutScan(inputs.nth(47));
    assert.match(await page.locator('.selection-bar').innerText(), /Insufficient space/);
    assert.equal(await page.locator('[data-action=goalStep]').count(), 0);
    await hit('goalClear');
    assert.equal(await list.locator(':checked').count(), 0);
    assert.equal(await numberOfScans(), before);
    assert.equal(await page.locator('#guide-files').evaluate((el) => el.open), true);
    await hit('goalStop');
    assert.equal(
      await page.evaluate(() => window.requests.filter((q) => q.op === 'apply').length),
      beforeKeep,
    );
    if (!(await page.locator('#goal-options').isVisible())) await hit('goalOptions');
    await page.locator('[data-protect=temp]').click();
    await hit('goal');
    await hit('goalStep', 'temp');
    assert.match(await page.locator('#modal').innerText(), /Potential impact/);
    await hit('apply');
    assert.match(await page.locator('#modal').innerText(), /Usage grew/);
    await page.locator('#modal [data-action=goalUndo]').click();
    await page.waitForSelector('#modal[open] [data-action=apply]');
    const restore = await page.evaluate(() => window.requests.filter((q) => q.op === 'preview').at(-1));
    assert.equal(restore.verb, 'restore');
    assert.equal(restore.batch, 'c'.repeat(32));
    assert.equal(
      await page.evaluate(() => window.requests.filter((q) => q.op === 'apply').length),
      beforeKeep + 1,
    );
    await hit('close');
    await hit('tray');
    assert.equal(await page.evaluate(() => window.requests.at(-1).op), 'tray');
    assert.equal(await page.evaluate(() => Boolean(window.unexpected)), false);
    assert.deepEqual(errors, []);
    assert.deepEqual(external, []);
    console.log(
      'PASS offline Edge: folder existence, planned and verified moves, simple home, opt-in files, interruption, storage rules, batch apply/undo, 9 views, 3 viewport widths, goals, everyday review, explanations, uncertainty, undo preview, selection, measured results, staged recovery, navigation, preview, cancellation, preferences, escaping, no external requests',
    );
  } finally {
    await browser.close();
  }
}
main().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
