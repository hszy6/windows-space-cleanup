'use strict';
const $ = (s) => document.querySelector(s);
const host = window.chrome.webview;
const state = {
  page: 'rules',
  tools: false,
  lang: 'zh',
  theme: 'light',
  options: {},
  drives: {},
  health: {},
  history: { volumes: {} },
  folders: null,
  groups: null,
  tree: null,
  level: 0,
  dupes: null,
  drive: 'C:',
  recovery: null,
  schedule: null,
  move: 'move',
  source: '',
  dest: '',
  root: '',
  dupPath: '',
  minimum: null,
  at: '09:00',
  tab: 'folders',
};
const t = (zh, en) => (state.lang === 'en' ? en : zh);
const esc = (val) =>
  String(val ?? '').replace(
    /[&<>"']/g,
    (x) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[x],
  );
const num = (n) => Number(n).toLocaleString('en-US');
const size = (n) => {
  if (n == null) return '—';
  const i = Math.min(4, Math.floor(Math.log(Math.max(Math.abs(n), 1)) / Math.log(1024)));
  return (
    (n / 1024 ** i).toLocaleString('en-US', { maximumFractionDigits: i ? 2 : 0 }) +
    ' ' +
    ['B', 'KiB', 'MiB', 'GiB', 'TiB'][i]
  );
};
const date = (ts) => new Date(ts * 1000).toLocaleDateString('sv-SE');
const paths = {
  down: 'M6 9l6 6 6-6',
  up: 'M6 15l6-6 6 6',
  rules: 'M4 6h16M4 12h16M4 18h16M8 4v4M16 10v4M11 16v4',
  home: 'M3 4h7v8H3z M14 4h7v4h-7z M3 16h7v4H3z M14 12h7v8h-7z',
  tree: 'M4 3h16a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1M11 3v18M11 13h10M16 13v8',
  clean: 'M5 11l6-5 8 8-5 6a3 3 0 0 1-4 0l-6-5a3 3 0 0 1 1-4ZM14 9l6-6M5 16l3-3M8 19l3-3M16 20h5',
  move: 'M3 7V5a1 1 0 0 1 1-1h6l2 3h8a1 1 0 0 1 1 1v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7h9M3 10h18',
  dup: 'M9 8h11v13H9z M5 16H3V3h11v2',
  trend: 'M4 19v-7m5 7V5m6 14V9m5 10V3',
  recover: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 7v5l3 2',
  settings: 'M4 6h5M13 6h7M4 12h10M18 12h2M4 18h2M10 18h10M9 4h4v4H9zM14 10h4v4h-4zM6 16h4v4H6z',
  scan: 'M8 3H3v5M16 3h5v5M3 16v5h5M21 16v5h-5M4 12h16',
  refresh: 'M4 11a8 8 0 0 1 14-5l2 3M20 4v5h-5M20 13a8 8 0 0 1-14 5l-2-3M4 20v-5h5',
  tray: 'M3 14l3-9h12l3 9v5H3zM3 14h5l2 2h4l2-2h5',
  export: 'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
  folder: 'M3 6a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM3 10h18',
  info: 'M21 12A9 9 0 1 1 3 12a9 9 0 1 1 18 0M12 11v5M12 7v.5',
  check: 'M4 12l5 5L20 6',
  disk: 'M3 14l3-9h12l3 9v5H3zM3 14h18M7 16.5h1M11 16.5h.1',
  shield: 'M12 2l8 3v7c0 5-5 8-8 10-3-2-8-5-8-10V5zM8 12l3 3 5-6',
  close: 'M6 6l12 12M6 18L18 6',
  moon: 'M20 15A9 9 0 0 1 9 3a9 9 0 1 0 11 12Z',
};
function icon(name, n = 18) {
  return name
    ? `<svg width="${n}" height="${n}" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linejoin="round" stroke-linecap="round"><path d="${paths[name]}"/></svg>`
    : '';
}
const logo = `<svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true" fill="none" stroke-width="5.4"><circle cx="16" cy="16" r="12.5" stroke="var(--ink)" stroke-dasharray="59 20" transform="rotate(-90 16 16)"/><circle cx="16" cy="16" r="6" stroke="var(--teal)" stroke-dasharray="24 14" transform="rotate(90 16 16)"/></svg>`;
function titles() {
  return {
    home: t('磁盘概览', 'Overview'),
    rules: t('存储规范', 'Storage rules'),
    tree: t('空间分析', 'Disk analysis'),
    clean: t('智能清理', 'Cleanup'),
    move: t('软件搬家', 'Migration'),
    dup: t('重复文件', 'Duplicates'),
    trend: t('空间监控', 'Monitoring'),
    recover: t('恢复中心', 'Recovery'),
    settings: t('设置', 'Settings'),
    tray: t('收起到托盘', 'Hide to tray'),
  };
}
function labels() {
  return {
    'goal-step': t('执行此步', 'Apply step'),
    stage: t('暂存下载', 'Stage downloads'),
    unstage: t('恢复下载', 'Restore downloads'),
    move: t('迁移目录', 'Move folder'),
    resume: t('续传', 'Resume'),
    recover: t('中断恢复', 'Recover switch'),
    rollback: t('回滚迁移', 'Roll back'),
    release: t('释放原件', 'Release originals'),
    clean: t('隔离文件', 'Quarantine'),
    repair: t('修复中断', 'Repair'),
    restore: t('恢复文件', 'Restore'),
    purge: t('永久清除', 'Purge permanently'),
    verify: t('校验', 'Verify'),
    available: t('可用', 'Available'),
    interrupted: t('已中断', 'Interrupted'),
    file_busy: t('文件正在使用，请退出相关应用再复核', 'File in use. Close the app and review.'),
    check_failed: t(
      '文件、路径或副本未通过核实，请保留所有副本',
      'File, path or backup check failed. Keep all copies.',
    ),
    inspect_manually: t('需人工核对', 'Review'),
    partial: t('部分完成', 'Partial'),
    empty: t('已清空', 'Empty'),
    enabled: t('已启用', 'Enabled'),
    paused: t('已暂停', 'Paused'),
    not_installed: t('未启用', 'Off'),
    review: t('需复核', 'Review'),
    ok: t('正常', 'OK'),
    complete: t('已完成', 'Complete'),
    completed: t('已完成', 'Completed'),
    failed: t('失败', 'Failed'),
    started: t('已开始', 'Started'),
    good: t('充足', 'Good'),
    watch: t('留意', 'Watch'),
    critical: t('紧张', 'Low'),
    low: t('低风险', 'Low'),
    medium: t('中风险', 'Moderate'),
    high: t('高风险', 'High'),
    protected: t('受保护', 'Protected'),
    quarantine: t('隔离', 'Quarantine'),
    low_free: t('可用空间不足', 'Low free space'),
    sudden_growth: t('用量突增', 'Usage spike'),
    reserve_soon: t('预计 30 天内达到预警线', 'May reach reserve within 30 days'),
    above_baseline: t('增长超出基线', 'Above baseline'),
  };
}
const tag = (k) => `<span class="pill ${esc(k)}">${esc(labels()[k] || k)}</span>`;
const btn = (action, title, ic = '', cls = '', val = '') =>
  `<button class="${cls}" data-action="${action}" data-value="${esc(val)}">${icon(ic)}${esc(title)}</button>`;
const row = (a, b = '') => `<div class="row">${a}<div class="actions">${b}</div></div>`;
const panel = (body, cls = '') => `<section class="panel ${cls}">${body}</section>`;
const note = (txt, warn = false) =>
  `<div class="note ${warn ? 'warn' : ''}">${icon('info')}<span>${esc(txt)}</span></div>`;
const empty = (title, msg) =>
  `<div class="empty">${icon('folder', 32)}<h3>${esc(title)}</h3><p>${esc(msg)}</p></div>`;
const metric = (name, val) => panel(`<p>${esc(name)}</p><b>${esc(val)}</b>`, 'metric');
const pathText = (path) => `<span class="path block">${esc(path)}</span>`;
const field = (label, control) => `<label class="field">${esc(label)}${control}</label>`;
const table = (cols, rows) =>
  `<div class="table"><table><thead><tr>${cols.map((c) => `<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${rows.map((cells) => '<tr>' + cells.map((c) => `<td>${c}</td>`).join('') + '</tr>').join('')}</tbody></table></div>`;
const heading = (desc, actions = '') =>
  `<header><div><h1>${titles()[state.page]}</h1><p>${esc(desc)}</p></div><div class="actions">${actions}</div></header>`;
function rail() {
  const names = titles();
  document.body.classList.toggle('simple', !state.tools);
  if (!state.tools) {
    const settings = state.page === 'settings';
    const utility = (action, name, glyph, value = '') =>
      '<button class="ghost" data-action="' +
      action +
      '" data-value="' +
      value +
      '" title="' +
      name +
      '" aria-label="' +
      name +
      '">' +
      icon(glyph, 19) +
      '</button>';
    $('#rail').innerHTML =
      '<div class="compact-bar"><div class="brand">' +
      logo +
      t('空间助手', 'Space') +
      '</div><div class="actions">' +
      (settings
        ? btn('page', t('返回首页', 'Back'), 'home', 'ghost', 'rules')
        : utility('page', names.settings, 'settings', 'settings')) +
      utility('tray', names.tray, 'tray') +
      '</div></div>';
    return;
  }
  const nav = (keys) =>
    '<nav>' +
    keys
      .map(
        (k) =>
          `<button title="${names[k]}" aria-label="${names[k]}" data-action="${k === 'tray' ? 'tray' : 'page'}" data-value="${k}" class="nav ${state.page === k ? 'active' : ''}" ${state.page === k ? 'aria-current="page"' : ''}>${icon(k, 19)}<span>${names[k]}</span></button>`,
      )
      .join('') +
    '</nav>';
  $('#rail').innerHTML = `<div class="brand">${logo}<div>${t('空间助手', 'Space')}</div></div>
    ${nav(['home', 'rules', 'tree', 'trend'])}${nav(['clean', 'move', 'dup', 'recover'])}
    <div class="foot">${nav(['settings', 'tray'])}</div>`;
}

let current = null,
  toastTimer;
function toast(msg) {
  clearTimeout(toastTimer);
  $('#status').textContent = msg;
  $('#status').hidden = false;
  toastTimer = setTimeout(() => ($('#status').hidden = true), 3600);
}
function modal(title, content, buttons = '') {
  const box = $('#modal');
  box.innerHTML = `<div class="stack">${row(`<h2 id="modal-title">${esc(title)}</h2>`, btn('close', t('关闭', 'Close'), 'close', 'ghost'))}${content}<div class="actions">${buttons}</div></div>`;
  box.showModal();
  box.scrollTop = 0;
}
function error(msg) {
  modal(
    t('操作未完成', 'Operation stopped'),
    note(msg, true) +
      (!state.tools
        ? '<p>' +
          t(
            '请保留所有副本，退出相关软件后重新检查。若操作中断，可在首页撤销。',
            'Keep all copies, close affected apps and recheck. Undo interrupted changes on the start page.',
          ) +
          '</p>'
        : `<p>${t('请检查路径、可用空间和应用占用情况。如果操作中断，请保留现有副本并在恢复中心检查。', 'Check the paths, space and running apps. Preserve any copies and check Recovery if interrupted.')}</p>`),
  );
}
const progress = $('#progress');
progress.addEventListener('cancel', (e) => e.preventDefault());
function request(op, args, done, title = '') {
  if (current) return;
  current = { op, done };
  const cancel = $('#progress button');
  cancel.hidden = ![
    'inventory',
    'tree',
    'duplicates',
    'groups',
    'goal',
    'rules',
    'rules-downloads',
  ].includes(op);
  cancel.textContent = t('取消扫描', 'Cancel scan');
  $('#running').textContent = title || t('正在读取本机数据', 'Reading local data');
  $('#counts').textContent = t('请稍候…', 'Please wait…');
  if (op !== 'pick') progress.showModal();
  host.postMessage({ ...args, op, lang: state.lang });
}
host.addEventListener('message', ({ data }) => {
  if (!current) return;
  if (data.progress) {
    if (data.progress.stage) {
      const { stage, position, total, app } = data.progress;
      const label = {
        checking: t('检查', 'Checking'),
        copying: t('准备目录与副本', 'Preparing copies'),
        switching: t('验证并切换', 'Verifying and switching'),
        restoring: t('恢复设置', 'Restoring settings'),
      }[stage];
      $('#counts').textContent = label + ' · ' + app + ' · ' + position + ' / ' + total;
      return;
    }
    $('#counts').textContent =
      `${num(data.progress.entries)} ${t('项', 'entries')} · ${Math.floor(data.progress.seconds)} s`;
    return;
  }
  const { done } = current;
  current = null;
  progress.close();
  if (data.cancelled) {
    toast(t('已取消', 'Cancelled'));
    return;
  }
  if (data.error !== undefined) {
    error(data.error);
    return;
  }
  try {
    done(data.result);
  } catch (e) {
    error(e.message);
    console.error(e);
  }
});
const refresh = () => btn('refresh', t('刷新', 'Refresh'), 'refresh');
const scanButton = () => btn('inventory', t('扫描常用目录', 'Scan app folders'), 'scan', 'primary');
function volumeName(drive) {
  return t(drive[0] + ' 盘', drive);
}
function usedPercent(disk) {
  return Math.min(100, Math.max(0, Math.round((100 * disk.used) / disk.total)));
}
function dial(disk) {
  const pct = usedPercent(disk);
  // One mark per percentage point. The ring starts at twelve o'clock.
  const marks = Array.from(
    { length: 100 },
    (_, i) =>
      `<path d="M0 -116v20" transform="rotate(${3.6 * i})" stroke="${i < pct ? `hsl(${169 + i * 0.24} 62% ${35 + i * 0.14}%)` : 'var(--track)'}"/>`,
  );
  return `<div class="dial">
  <svg viewBox="-122 -122 244 244" aria-hidden="true" fill="none" stroke-width="4.2" stroke-linecap="round">
  ${marks.join('')}</svg>
  <div><b>${pct}<span>%</span></b>${t('已使用', 'Used')}</div></div>`;
}
function diskCard([key, d]) {
  const drive = key.slice(0, 2),
    active = mission.source === drive;
  const low = state.health[drive]?.level === 'critical';
  const name = esc(volumeName(drive));
  return `<button class="disk ${low ? 'low-space' : ''}" data-action="goalSource" data-value="${esc(drive)}" aria-pressed="${active}">
    <span class="disk-name">${icon('disk', 20)}${name}</span>
    <span class="meter" title="${t('已使用 ', 'Used ')}${size(d.used)}"><i style="width:${usedPercent(d)}%"></i></span>
    <span class="disk-free">${low ? `<span class="low-label">${t('空间不足', 'Low')}</span>` : ''}<b>${goalSize(d.free)}</b> ${t('可用', 'free')}</span>
    <span class="disk-total">${t('共 ', 'of ')}${goalSize(d.total)}</span>
    <span class="choice" aria-hidden="true"></span>
  </button>`;
}
function home() {
  const drives = Object.entries(state.drives).filter(([, d]) => d.total);
  const form = goalForm();
  const top = `<header class="overview"><h1>${titles().home}</h1><div class="actions">
    ${btn('refresh', t('刷新', 'Refresh'), '', 'ghost')}
    ${btn('inventory', t('扫描目录', 'Scan folders'), 'folder', 'ghost')}${btn('page', storageLaunchLabel(), 'rules', 'storage-entry', 'rules')}</div></header>`;
  if (!drives.length) return top + note(t('未发现可用的本地磁盘', 'No available local drives'));
  const volumes = `<section class="volumes"><h2>${t('本地磁盘', 'Local drives')}</h2>${drives.map(diskCard).join('')}</section>`;
  const inventory = state.folders
    ? `<section class="inventory">${row(`<h2>${t('目录占用排行', 'Largest app folders')}</h2>`, btn('inventoryList', t('查看全部', 'View all'), '', 'text'))}${folderList(true)}</section>`
    : '';
  return `<div class="dashboard">${top}${form}${volumes}${inventory}</div>`;
}
function folderList(short = false) {
  if (!state.folders)
    return empty(
      t('按需扫描', 'Scan on demand'),
      t('点击上方扫描按钮，按占用空间排序。', 'Run a scan to rank app folders.'),
    );
  let rows = state.folders.filter((r) => !short || (!r.also_under && r.bytes));
  if (!rows.length) return note(t('未发现可统计的常用目录。', 'No app folders found.'));
  const max = Math.max(1, ...rows.map((r) => r.bytes || 0));
  return table(
    [
      t('应用与位置', 'App and location'),
      t('类型', 'Type'),
      t('相对占用', 'Relative size'),
      t('占用空间', 'Size'),
    ],
    rows.slice(0, short ? 5 : rows.length).map((r) => {
      const a = state.lang === 'en' ? r.en : r;
      return [
        `<strong>${esc(a.app)}</strong>${pathText(r.path)}${r.target ? pathText(t('目标目录 ', 'Target folder ') + r.target) : ''}${short ? '' : `<small>${esc(a.advice)} ${r.also_under ? t('包含于上级目录', 'Included in parent') : ''}${r.skipped ? t(' · 已跳过 ', ' · Skipped ') + num(r.skipped) : ''}</small>`}`,
        esc(a.kind) + (short || !r.risk ? '' : '<br>' + tag(r.risk)),
        `<span class="bar"><i style="width:${((r.bytes || 0) / max) * 100}%"></i></span>`,
        `<b class="nums">${size(r.bytes)}</b>`,
      ];
    }),
  );
}
function picker(key, value, ph) {
  return `<div class="pathpick"><input aria-label="${esc(ph)}" data-bind="${key}" value="${esc(value)}" placeholder="${esc(ph)}" spellcheck="false">${btn('pick', t('浏览', 'Browse'), 'folder', '', key)}</div>`;
}
function tabs(action, entries, selected) {
  return `<div class="tabs">${entries.map(([v, l]) => btn(action, l, '', v === selected ? 'active' : '', v)).join('')}</div>`;
}
function mapTiles(data, node) {
  const items = [];
  data.forEach((r, i) => {
    if (r.parent === node && r.size) items.push({ name: r.name, size: r.size, i });
  });
  if (data[node].own) items.push({ name: t('本层文件', 'Direct files'), size: data[node].own });
  items.sort((a, b) => b.size - a.size);
  const other = items.splice(23).reduce((n, r) => n + r.size, data[node].other);
  if (other) items.push({ name: t('其他目录', 'Other folders'), size: other });
  const colors = ['#2867d7', '#128b80', '#6753bb', '#377b9d', '#ac6c30', '#3760aa'];
  let count = 0;
  function divide(list, x, y, w, h) {
    if (!list.length) return '';
    if (list.length === 1) {
      const r = list[0],
        label = r.name + ' · ' + size(r.size);
      return `<button title="${esc(label)}" aria-label="${esc(label)}" ${r.i ? 'data-action="level" data-value="' + r.i + '"' : 'disabled'}
      style="left:${x}%;top:${y}%;width:${w}%;height:${h}%;padding:${w > 6 && h > 9 ? 9 : 0}px;background:${colors[count++ % colors.length]}">${w > 6 && h > 9 ? '<b>' + esc(r.name) + '</b>' : ''}${w > 10 && h > 20 ? size(r.size) : ''}</button>`;
    }
    const sum = list.reduce((v, r) => v + r.size, 0);
    let i = 1,
      split = list[0].size;
    while (i < list.length - 1 && split + list[i].size / 2 < sum / 2) split += list[i++].size;
    const f = split / sum,
      left = list.slice(0, i),
      right = list.slice(i);
    return w * 2.3 > h
      ? divide(left, x, y, w * f, h) + divide(right, x + w * f, y, w * (1 - f), h)
      : divide(left, x, y, w, h * f) + divide(right, x, y + h * f, w, h * (1 - f));
  }
  return items.length
    ? `<div id="tiles">${divide(items, 0, 0, 100, 100)}</div>`
    : note(t('此目录为空', 'Empty folder'));
}
function analysis() {
  const d = state.tree,
    node = state.level;
  const bar = tabs(
    'tab',
    [
      ['folders', t('指定目录', 'Folder map')],
      ['apps', t('常用目录', 'App folders')],
    ],
    state.tab,
  );
  const header = heading(
    t(
      '按逻辑大小统计，跳过联接、离线占位文件和排除目录。',
      'Logical sizes exclude junctions, offline placeholders and exclusions.',
    ),
    state.tab === 'apps'
      ? btn('export', t('导出脱敏报告', 'Export redacted report'), 'export') + scanButton()
      : '',
  );
  if (state.tab === 'apps') return header + bar + panel(folderList());
  const choose = panel(
    picker('root', state.root, t('输入或选择一个本地数据目录', 'Enter or select a local folder')) +
      row(
        `<p>${t('点击色块可进入子目录。列表显示扫描范围内的大文件。', 'Select a tile to drill down. Large files cover the full scan.')}</p>`,
        btn('tree', t('分析目录', 'Analyze'), 'scan', 'primary'),
      ),
    'stack',
  );
  if (!d)
    return (
      header +
      bar +
      choose +
      panel(
        empty(
          t('查看空间分布', 'Explore disk usage'),
          t(
            '选择文件夹后生成矩形树图和大文件排行。',
            'Choose a folder for a treemap and large file ranking.',
          ),
        ),
      )
    );
  return (
    header +
    bar +
    choose +
    panel(
      row(
        `<div><h2>${esc(d.tree[node].name)} · ${size(d.tree[node].size)}</h2>${pathText(d.path)}</div>`,
        node
          ? btn('level', t('上一级', 'Up'), '', '', d.tree[node].parent) +
              btn('level', t('根目录', 'Root'), 'folder', '', 0)
          : '',
      ) +
        mapTiles(d.tree, node) +
        `<p>${num(d.files)} ${t('个文件', 'files')} · ${t('已跳过', 'Skipped')} ${num(d.skipped)} · ${size(d.bytes)}</p>`,
      'stack',
    ) +
    panel(
      `<h2>${t('大文件排行', 'Largest files')}</h2>` +
        table(
          [t('文件', 'File'), t('大小', 'Size')],
          d.largest_files.map((f) => [pathText(f.path), size(f.bytes)]),
        ),
      'stack',
    )
  );
}
function groupName(key) {
  if (!key) return '—';
  return (
    {
      temp: t('顶层临时文件', 'Temp files'),
      'temp-tree': t('临时文件（含子目录）', 'Temp (all levels)'),
      dumps: t('崩溃转储', 'Crash dumps'),
      'wechat-logs': t('微信日志', 'WeChat logs'),
      'wecom-logs': t('企业微信日志', 'WeCom logs'),
      'meeting-logs': t('腾讯会议日志', 'Tencent Meeting logs'),
    }[key] || key.replace('-logs', t(' 日志', ' logs'))
  );
}
function cleanup() {
  const reasons = {
    missing_or_nonstandard: t('未找到标准目录', 'Nonstandard or absent'),
    protected: t('受保护', 'Protected'),
    close_application: t('请先退出应用', 'Close application first'),
    cannot_check_application: t('无法确认进程', 'Cannot check process'),
  };
  return (
    heading(
      t(
        '仅处理超过 30 天的指定临时文件、崩溃转储和应用日志。',
        'Only eligible temporary files, crash dumps and logs older than 30 days.',
      ),
      btn('groups', t('检查可清理项', 'Check candidates'), 'scan', 'primary'),
    ) +
    note(
      t('隔离区位于 ', 'Quarantine folder: ') +
        state.options.quarantine_dir +
        t(
          '。同盘隔离不会释放磁盘空间。递归临时文件包含顶层结果。',
          '. Quarantine on the same drive keeps using space. Recursive results include top-level files.',
        ),
    ) +
    panel(
      state.groups
        ? table(
            [
              t('项目', 'Group'),
              t('风险', 'Risk'),
              t('文件数', 'Files'),
              t('大小', 'Size'),
              t('操作', 'Action'),
            ],
            state.groups.map((r) => [
              `<strong>${esc(groupName(r.group))}</strong>${pathText(r.path || reasons[r.reason])}${r.errors ? '<small>' + t('读取失败 ', 'Errors ') + num(r.errors) + '</small>' : ''}`,
              tag(['temp-tree', 'dumps'].includes(r.group) ? 'medium' : 'low'),
              num(r.count),
              size(r.bytes),
              r.count ? btn('clean', t('预览', 'Review'), '', 'small', r.group) : '—',
            ]),
          )
        : empty(
            t('先检查，再决定是否隔离', 'Review before quarantining'),
            t('检查只读取文件信息，不移动文件。', 'Checking reads metadata only.'),
          ),
    )
  );
}
function migration() {
  const messages = {
    move: t(
      '请先退出应用。选择个人目录下的普通数据文件夹和另一盘上尚不存在的目标目录。迁移会保留原件并创建独立备份。',
      'Close the app. Select a normal folder under your user profile and a new folder on another drive. Keeps the original and a separate backup.',
    ),
    release: t(
      '确认应用运行正常且备份可用后，才可永久删除已保留的原件。',
      'Permanently deletes retained originals. Verify the application and backup first.',
    ),
    rollback: t(
      '回滚将解除联接并恢复原路径，目标副本将保留。',
      'Restores the original path and keeps the target copy.',
    ),
    resume: t('仅续传校验匹配的未完成副本。', 'Only continues a verified partial copy.'),
    recover: t(
      '仅用于切换中断且原路径缺失时恢复。',
      'For an interrupted switch with a missing source path only.',
    ),
  };
  return (
    heading(
      t(
        '迁移普通用户数据目录，保留软件原来的访问路径。',
        'Move user data folders while keeping the original access path.',
      ),
      btn('page', t('批量设置存储位置', 'Set app locations'), 'rules', '', 'rules'),
    ) +
    tabs(
      'moveMode',
      Object.keys(messages).map((k) => [k, labels()[k]]),
      state.move,
    ) +
    panel(
      note(messages[state.move], state.move === 'release') +
        field(
          t('原始目录', 'Original path'),
          picker(
            'source',
            state.source,
            t(
              '例如  C:\\Users\\用户名\\Documents\\Tencent Files',
              'e.g. C:\\Users\\Name\\Documents\\Tencent Files',
            ),
          ),
        ) +
        field(
          ['move', 'resume'].includes(state.move)
            ? t('完整目标路径（浏览时选择上级目录）', 'Target path (browse for the parent)')
            : t('迁移时的完整目标路径', 'Target folder used for migration'),
          picker('dest', state.dest, 'D:\\Data\\Tencent Files'),
        ) +
        row(
          `<p>${t('仅限本地 NTFS 卷。请勿迁移整个应用、虚拟磁盘或同步目录。', 'Local NTFS only. Do not move application installs, virtual disks or synced folders.')}</p>`,
          btn('move', t('预览', 'Review') + ' · ' + labels()[state.move], 'move', 'primary'),
        ),
      'stack',
    ) +
    note(
      t(
        '可核对 QQ 的 Tencent Files、企业微信的 WXWork 或微信的 xwechat_files。先在应用设置中确认实际存储目录，迁移后测试正常再单独释放原件。',
        'Check storage paths in QQ, WeCom or WeChat settings first. Test the app after moving before releasing originals.',
      ),
    )
  );
}
function duplicates() {
  const d = state.dupes;
  return (
    heading(
      t(
        '按文件大小、样本和完整 SHA-256 比对，只读检测。',
        'Read-only size, sample and full SHA-256 comparison.',
      ),
    ) +
    panel(
      picker('dupPath', state.dupPath, t('选择要查重的文件夹', 'Select folder to compare')) +
        row(
          field(
            t('最小文件大小（MiB）', 'Minimum file size (MiB)'),
            `<input data-bind="minimum" type="number" min="1" max="1048576" value="${esc(state.minimum)}">`,
          ),
          btn('duplicates', t('开始查重', 'Find duplicates'), 'scan', 'primary'),
        ),
      'stack',
    ) +
    (!d
      ? panel(
          empty(
            t('选择目录后开始查重', 'Choose a folder'),
            t(
              '自动跳过硬链接，不会删除或移动任何文件。',
              'Hard links are skipped. Nothing is moved or deleted.',
            ),
          ),
        )
      : `<div class="metrics">${metric(t('重复组', 'Groups'), num(d.group_count))}${metric(t('重复占用', 'Redundant data'), size(d.extra_bytes))}${metric(t('跳过或出错', 'Skipped or errors'), num(d.skipped + d.errors + d.hardlinks))}</div>` +
        panel(
          pathText(d.root) +
            `<p>${t('按重复占用排序，显示', 'Ranked by extra space, showing')} ${d.groups.length} / ${d.group_count}</p>` +
            d.groups
              .map(
                (g, i) =>
                  `<details ${i === 0 ? 'open' : ''}><summary>${size(g.size)} × ${g.count} · ${t('重复占用', 'Extra')} ${size(g.extra_bytes)}</summary>${g.paths.map(pathText).join('')}</details>`,
              )
              .join(''),
          'stack',
        ))
  );
}
function plot(points) {
  if (points.length < 2)
    return empty(
      t('等待跨日记录', 'More days needed'),
      t(
        '记录今天的空间后，次日再次记录即可查看趋势。',
        'Record today and another day to see the trend.',
      ),
      icon('trend', 34),
    );
  const max = Math.max(...points.map((p) => p.free)),
    min = Math.min(...points.map((p) => p.free));
  const first = points[0].time,
    last = points.at(-1).time;
  const xy = points.map((p) => [
    10 + (660 * (p.time - first)) / (last - first),
    max === min ? 64 : 110 - (96 * (p.free - min)) / (max - min),
  ]);
  return (
    row(
      `<small>${date(first)} · ${size(points[0].free)}</small>`,
      `<small>${date(last)} · ${size(points.at(-1).free)}</small>`,
    ) +
    `<svg role="img" aria-label="${t('可用空间趋势', 'Free space history')}" viewBox="0 0 680 126">
    <path d="M10 14h660m-660 48h660m-660 48h660" stroke="var(--line)" stroke-dasharray="4 4"/>
    <polyline points="${xy.join(' ')}" stroke="var(--blue)" stroke-width="2.5" fill="none" stroke-linejoin="round"/>
    ${xy.map(([x, y], i) => `<circle cx="${x}" cy="${y}" r="3.5" fill="var(--card)" stroke="var(--blue)" stroke-width="2"><title>${date(points[i].time)} · ${size(points[i].free)}</title></circle>`).join('')}</svg>`
  );
}
function scheduleView() {
  const s = state.schedule;
  const call = (key, label) => btn('schedule', label, '', 'small', key);
  const stateRow = s ? tag(s.status) : '';
  return panel(
    row(
      `<h2>${t('每日监控', 'Daily monitoring')}</h2>`,
      stateRow + call('status', t('检查状态', 'Check status')),
    ) +
      `<p>${t('当前账户登录时自动盘点并生成本地报告，按阈值提醒。仅手动启用，不执行自动清理。移动或卸载程序前请先移除任务。', 'When signed in, scans and creates local reports with alerts. No automatic cleanup. Remove the task before relocating or uninstalling the app.')}</p>` +
      (!s
        ? ''
        : s.status === 'not_installed'
          ? row(
              `<input type="time" aria-label="Time" data-bind="at" value="${esc(state.at)}">`,
              call('preview', t('验证计划', 'Validate')) +
                call('install', t('启用每日监控', 'Enable daily task')),
            )
          : row(
              `<small>${t('下次计划', 'Next run')} · ${esc(s.next?.replace('T', ' '))}</small>`,
              (s.status === 'enabled'
                ? call('pause', t('暂停', 'Pause'))
                : call('resume', t('恢复', 'Resume'))) + call('uninstall', t('移除任务', 'Remove task')),
            )),
    'stack',
  );
}
function trend() {
  const vols = state.history.volumes;
  const drive = vols[state.drive] ? state.drive : Object.keys(vols)[0],
    v = vols[drive];
  return (
    heading(
      t(
        '保存当日统计会更新今天的记录，趋势数据不保存文件路径。',
        'Saving replaces today’s sample. History omits file paths.',
      ),
      refresh() + btn('record', t('记录今日空间', 'Record today'), 'trend', 'primary'),
    ) +
    (state.history.error
      ? note(
          t(
            '历史记录不可用，当前仅显示实时容量。',
            'History unavailable. Showing current capacity only.',
          ),
          true,
        )
      : '') +
    (!v
      ? ''
      : tabs(
          'drive',
          Object.keys(vols).map((k) => [k, k]),
          drive,
        ) +
        `<div class="metrics">${metric(t('空间预警线', 'Reserve'), size(v.reserve))}${metric(t('用量变化', 'Usage change'), size(v.delta))}${metric(t('每日增长估计', 'Est. daily growth'), size(v.rate))}</div>` +
        panel(
          row(
            `<h2>${t('可用空间趋势', 'Available space')} · ${esc(drive)}</h2>`,
            `<small>${state.history.days} ${t('天', 'days')} · ${v.points.length} ${t('个样本', 'samples')}</small>`,
          ) +
            plot(v.points) +
            (v.alerts.length ? note(v.alerts.map((x) => labels()[x]).join(' · '), true) : '') +
            (v.changes.length
              ? table(
                  [t('应用', 'App'), t('用量变化', 'Usage change')],
                  v.changes.map((c) => [esc(c.app), size(c.delta)]),
                )
              : ''),
        )) +
    scheduleView()
  );
}
function recovery() {
  const d = state.recovery;
  const head = heading(
    t(
      '恢复时跳过已存在的文件，保留隔离副本。',
      'Restore skips conflicts and retains the quarantined copies.',
    ),
    btn('page', t('撤销存储设置', 'Undo storage settings'), 'rules', 'small', 'rules') +
      btn('rollbackPage', t('迁移回滚', 'Roll back migration'), 'move', '', 'move') +
      refresh(),
  );
  if (!d) return head;
  const action = (verb, b) => btn('batch', labels()[verb], '', 'small', verb + ':' + b);
  return (
    head +
    holdList(d.holds) +
    `<div class="metrics">${metric(t('隔离区占用', 'Quarantined'), size(d.summary.bytes))}${metric(t('待复核批次', 'Review due'), d.summary.review)}${metric(t('中断或异常', 'Interrupted or invalid'), d.summary.interrupted + d.summary.unknown)}</div>` +
    panel(
      `<h2>${t('隔离批次', 'Quarantine batches')}</h2>` +
        pathText(state.options.quarantine_dir) +
        (!d.batches.length
          ? empty(
              t('暂无隔离文件', 'No files in quarantine'),
              t('从智能清理隔离的项目会在这里显示。', 'Quarantined files will appear here.'),
              icon('shield', 36),
            )
          : table(
              [t('批次', 'Batch'), t('状态', 'Status'), t('剩余', 'Remaining'), t('操作', 'Actions')],
              d.batches.map((b) => [
                `<strong>${esc(groupName(b.group))} · ${b.created ? date(b.created) : '—'}</strong>${pathText(b.batch)}`,
                tag(b.status),
                size(b.bytes),
                `<div class="actions">${
                  b.status === 'inspect_manually'
                    ? '—'
                    : action('verify', b.batch) +
                      (b.status === 'interrupted'
                        ? action('repair', b.batch)
                        : b.remaining
                          ? action('restore', b.batch) + action('purge', b.batch)
                          : '')
                }</div>`,
              ]),
            )),
      'stack',
    ) +
    panel(
      `<h2>${t('最近操作', 'Recent operations')}</h2>` +
        (d.operations.length
          ? table(
              [t('日期', 'Date'), t('操作', 'Action'), t('状态', 'Status')],
              d.operations.map((o) => [
                date(o.started),
                esc(labels()[o.action] || o.action),
                tag(o.status),
              ]),
            )
          : `<p>${t('尚无记录', 'No entries yet')}</p>`),
      'stack',
    )
  );
}
function settings() {
  const opts = state.options;
  const basic =
    heading(
      state.tools
        ? t(
            '界面偏好单独保存，扫描和隔离规则与命令行共用。',
            'Appearance is local to the app. Scan and quarantine preferences are shared with the CLI.',
          )
        : '',
    ) +
    panel(
      `<h2>${t('外观与语言', 'Appearance and language')}</h2>` +
        row(
          `<span>${t('界面主题', 'Theme')}</span>`,
          tabs(
            'theme',
            [
              ['light', t('浅色', 'Light')],
              ['dark', t('深色', 'Dark')],
            ],
            state.theme,
          ),
        ) +
        row(
          '<span>界面语言 / Language</span>',
          tabs(
            'language',
            [
              ['zh', '简体中文'],
              ['en', 'English'],
            ],
            state.lang,
          ),
        ),
      'stack',
    ) +
    panel(
      row(
        '<div><h3>' +
          t('其他工具', 'More tools') +
          '</h3><p>' +
          t(
            '如需清理、查重或恢复旧文件，可在本次使用中显示。',
            'Show cleanup, duplicates and recovery for this session.',
          ) +
          '</p></div>',
        btn('tools', state.tools ? t('收起', 'Hide') : t('临时显示', 'Show tools')),
      ),
    );
  const about = watchCard()+'<p>Windows Space Cleanup · Desktop Preview PREVIEW_NUMBER</p>';
  if (!state.tools) return basic + about;
  return (
    basic +
    `<form id="settings" class="panel stack"><h2>${t('扫描与保护', 'Scanning and protection')}</h2><div class="cols">
    ${[
      ['warn_free', t('低空间预警（%）', 'Free space warning (%)'), 50],
      ['days', t('趋势时间范围（天）', 'History window (days)'), 90],
      ['min_mib', t('查重最小文件（MiB）', 'Minimum duplicate size (MiB)'), 1048576],
      ['quarantine_review_days', t('隔离复核提醒（天）', 'Quarantine review (days)'), 3650],
    ]
      .map(([key, label, max]) =>
        field(
          label,
          `<input name="${key}" type="number" min="1" max="${max}" value="${esc(opts[key])}" required>`,
        ),
      )
      .join('')}</div>
    ${field(t('隔离目录', 'Quarantine folder'), `<input name="quarantine_dir" spellcheck="false" required value="${esc(opts.quarantine_dir)}">`)}
    ${row(
      `<p>${t('更换隔离目录时，请使用未创建的新路径。存在批次时禁止切换。到期只提醒。', 'Use a new path. Switching is blocked while batches exist. Expiry only reminds you.')}</p>`,
      btn('save', t('保存设置', 'Save preferences'), 'check', 'primary'),
    )}</form>` +
    scheduleView() +
    about
  );
}
function render() {
  document.documentElement.lang = state.lang === 'zh' ? 'zh-CN' : 'en';
  document.documentElement.classList.toggle('dark', state.theme === 'dark');
  rail();
  const views = {
    home,
    rules: ruleView,
    tree: analysis,
    clean: cleanup,
    dup: duplicates,
    move: migration,
    trend,
    recover: recovery,
    settings,
  };
  $('#content').innerHTML = '<div class="inner">' + views[state.page]() + '</div>';
}
function overview(showTools = false) {
  request('overview', {}, (d) => {
    invalidateGoal();
    state.drives = d.drives;
    state.history = d.history;
    state.health = d.health;
    state.options = d.options;
    state.storageStatus = d.storageStatus;
    state.theme = d.appearance.theme;
    state.lang = d.appearance.language;
    state.minimum = d.options.min_mib;
    if (showTools) {
      state.tools = true;
      return page('home');
    }
    render();
    toast(t('已刷新磁盘和设置', 'Drives and preferences updated'));
  });
}
function recoverList() {
  request('recovery', {}, (d) => {
    state.recovery = d;
    render();
  });
}
function page(key) {
  if (!state.tools && !['rules', 'settings'].includes(key)) return;
  state.page = key;
  $('#content').scrollTop = 0;
  render();
  if (key === 'rules' && (state.tools || !storagePlan)) checkRules();
  if (key === 'recover') recoverList();
  if (key === 'trend') schedule('status');
  if (key === 'settings' && storagePlan?.profile && !dailyCheck) changeWatch('status');
}
function schedule(verb) {
  request('schedule', { verb, at: state.at }, (d) => {
    if (verb === 'preview') {
      toast(t('已验证每日计划，未注册任务。', 'Daily schedule validated. No task created.'));
      return;
    }
    state.schedule = d;
    render();
    if (verb !== 'status') toast(t('已更新任务', 'Task updated'));
  });
}
function compare(d) {
  const rows = [
    ['source', '原路径', 'Source'],
    ['destination', '目标路径', 'Destination'],
    ['original', '保留原件', 'Original copy'],
    ['backup', '备份位置', 'Backup'],
    ['path', '来源', 'Folder'],
    ['quarantine_dir', '隔离区', 'Quarantine'],
    ['batch', '批次', 'Batch'],
    ['group', '分组', 'Group'],
    ['count', '符合条件', 'Eligible'],
    ['files', '文件数', 'Files'],
    ['bytes', '总大小', 'Size'],
    ['required_free', '所需可用空间', 'Free space needed'],
    ['conflicts', '跳过冲突', 'Conflicts'],
    ['missing', '缺失', 'Missing'],
    ['valid', '有效副本', 'Valid copies'],
    ['damaged', '损坏', 'Damaged'],
    ['absent', '原件缺失', 'Missing originals'],
    ['different_or_unverified', '原件已变更或未验证', 'Original changed or unverified'],
    ['original_absent', '原件缺失', 'Missing originals'],
    ['original_different_or_unverified', '无法确认原件一致', 'Unverified originals'],
    ['moved', '已处理', 'Processed'],
    ['free_before', '操作前可用', 'Available before'],
    ['free_after', '操作后可用', 'Available after'],
    ['net_change', '本步净变化', 'Net change'],
    ['remaining', '还差', 'Remaining'],
    ['retained', '未处理', 'Retained'],
    ['completed', '完成数', 'Completed'],
    ['removed', '清除数', 'Removed'],
    ['errors', '读取异常', 'Read errors'],
    ['stop_reason', '停止原因', 'Reason for stopping'],
    ['status', '状态', 'Status'],
  ]
    .filter(([k]) => d[k] != null && !Array.isArray(d[k]))
    .map(([k, zh, en]) => [
      t(zh, en),
      pathText(
        ['bytes', 'required_free', 'free_before', 'free_after', 'net_change', 'remaining'].includes(k)
          ? size(d[k])
          : k === 'status' || k === 'stop_reason'
            ? labels()[d[k]] || d[k]
            : k === 'group'
              ? groupName(d[k])
              : d[k],
      ),
    ]);
  return table([t('项目', 'Field'), t('详情', 'Details')], rows);
}
function preview(args) {
  request(
    'preview',
    args,
    (d) => {
      const v = args.verb,
        irreversible = v === 'release' || v === 'purge';
      let info = compare(d);
      const advice = args.verb === 'goal-step' ? mission.report?.guidance?.[args.step] : null;
      if (advice) info = note(advice.impact, true) + note(advice.recovery) + info;
      if (d.action === 'stage')
        info += note(
          t(
            '逐项核对下方文件。校验通过后会移除源文件，暂存副本可能是唯一副本。',
            'Verify each file below. Sources will be removed after verification. Staged files may be your only copies.',
          ),
          true,
        );
      if (d.action === 'unstage')
        info += note(
          t(
            '恢复不会覆盖同名文件，会保留暂存副本。',
            'Restore keeps staged copies and skips conflicts.',
          ),
        );
      if (d.files?.length)
        info += `<details ${['stage', 'unstage'].includes(d.action) ? 'open' : ''}><summary>${t('文件清单', 'Files')} · ${d.files.length} / ${num(d.count)}</summary>${d.files.map((f) => pathText(f.path + ' · ' + size(f.bytes))).join('')}</details>`;
      if (Array.isArray(d.files) && d.count > d.files.length)
        info += note(
          t(
            '仅列出前 300 项。确认将隔离该批全部文件。',
            'Showing the first 300. Confirmation applies to all files in this batch.',
          ),
          true,
        );
      if (d.same_volume)
        info += note(t('同盘隔离不会释放空间。', 'Same-drive quarantine does not free space.'), true);
      if (d.enough_space === false)
        info += note(t('恢复空间不足。', 'Insufficient space for restore.'), true);
      if (d.canApply) {
        info += note(
          irreversible
            ? t(
                '此操作将永久删除上述副本，无法撤销。请先核实独立备份。',
                'Permanently removes these copies. Check an independent backup first.',
              )
            : t(
                '请核对范围。操作开始后不能取消，内容变化或预览过期时会停止。',
                'Review the scope. No cancellation after starting. Changed or expired previews are rejected.',
              ),
          irreversible,
        );
        if (irreversible)
          info += field(
            t('输入 DELETE 以继续', 'Type DELETE to continue'),
            '<input id="confirm-word" autocomplete="off">',
          );
      } else info += note(t('没有可以安全执行的项目。', 'Nothing eligible for this action.'));
      modal(
        v === 'goal-step' ? t('核对清单', 'Review files') : t('预览 · ', 'Review · ') + labels()[v],
        info,
        d.canApply ? btn('apply', labels()[v], 'check', irreversible ? 'danger' : 'primary') : '',
      );
    },
    t('正在核对文件和路径', 'Verifying paths and files'),
  );
}
function apply() {
  const word = $('#confirm-word');
  if (word && word.value !== 'DELETE') {
    word.focus();
    return;
  }
  $('#modal').close();
  request(
    'apply',
    {},
    (d) => {
      state.groups = null;
      state.folders = null;
      state.recovery = null;
      state.tree = null;
      state.dupes = null;
      invalidateGoal();
      if (d.measured_drives) {
        for (const [drive, stats] of Object.entries(d.measured_drives))
          if (state.drives[drive]) state.drives[drive] = stats;
      }
      const measured = d.target != null || d.mode === 'routine';
      if (measured) {
        mission.receipt = d;
        for (const [k, disk] of Object.entries(state.drives))
          if (k.startsWith(d.source)) {
            disk.free = d.free_after;
            disk.used = disk.total - disk.free;
          }
      }
      if (d.action === 'move' || d.action === 'resume') state.move = 'rollback';
      render();
      modal(
        t('操作结果', 'Result'),
        (measured ? goalReceipt(d) : '') +
          compare(d) +
          (d.status === 'partial'
            ? note(
                t('仅部分完成，请保留副本并核对。', 'Partial result. Keep all copies for review.'),
                true,
              )
            : ''),
        btn('result', t('完成', 'Done'), 'check', 'primary'),
      );
    },
    t('正在验证并执行，请勿关闭', 'Verifying and applying changes'),
  );
}
function action(op, v) {
  if (op === 'cancel') {
    host.postMessage({ op: 'cancel' });
    return;
  }
  if (current) return;
  if (op === 'tools') {
    if (!state.tools) return overview(true);
    state.tools = false;
    storagePlan = null;
    return page('rules');
  }
  if (op.startsWith('rules')) return ruleAction(op, v);
  if (op==='watch')return changeWatch(v);
  if (op.startsWith('goal')) return goalAction(op, v);
  if (op === 'page') {
    if ($('#modal').open) $('#modal').close();
    return page(v);
  }
  if (op === 'rollbackPage') {
    state.move = 'rollback';
    return page('move');
  }
  if (op === 'tray') return host.postMessage({ op: 'tray' });
  if (op === 'close' || op === 'result') {
    $('#modal').close();
    if (state.page === 'recover' && !state.recovery) recoverList();
    return;
  }
  if (op === 'refresh') return state.page === 'recover' ? recoverList() : overview();
  if (op === 'inventoryList') {
    state.tab = 'apps';
    return page('tree');
  }
  if (op === 'inventory' || op === 'record')
    return request(
      op,
      {},
      (d) => {
        Object.assign(state, d);
        state.groups = null;
        render();
        toast(
          op === 'record'
            ? t('今日统计已保存', 'Today’s sample saved')
            : t('扫描完成', 'Scan completed'),
        );
      },
      t('正在扫描常用目录', 'Scanning app folders'),
    );
  if (op === 'export')
    return request(
      'export',
      { language: state.lang },
      (d) => modal(t('已生成新报告', 'Report created'), pathText(d.file)),
      t('重新扫描并导出脱敏报告', 'Scanning and exporting a redacted report'),
    );
  if (op === 'pick')
    return request('pick', {}, (d) => {
      const name = state.source
        .replace(/[\\/]+$/, '')
        .split(/[\\/]/)
        .at(-1);
      state[v] =
        v === 'dest' && name && ['move', 'resume'].includes(state.move)
          ? d.path.replace(/[\\/]+$/, '') + '\\' + name
          : d.path;
      render();
    });
  if (op === 'tab') {
    state.tab = v;
    return render();
  }
  if (op === 'drive') {
    state.drive = v;
    return render();
  }
  if (op === 'level') {
    state.level = Number(v);
    return render();
  }
  if (op === 'tree')
    return request(
      'tree',
      { path: state.root },
      (d) => {
        state.tree = d;
        state.level = 0;
        render();
      },
      t('正在分析目录', 'Analyzing folder'),
    );
  if (op === 'groups')
    return request(
      op,
      {},
      (d) => {
        state.groups = d.rows.sort((a, b) => b.bytes - a.bytes);
        render();
      },
      t('正在检查可隔离文件', 'Checking eligible files'),
    );
  if (op === 'clean') return preview({ verb: op, group: v });
  if (op === 'moveMode') {
    state.move = v;
    return render();
  }
  if (op === 'move') return preview({ verb: state.move, source: state.source, destination: state.dest });
  if (op === 'duplicates')
    return request(
      op,
      { path: state.dupPath, minimum: Number(state.minimum) },
      (d) => {
        state.dupes = { ...d, root: state.dupPath };
        render();
      },
      t('正在比较文件内容', 'Comparing file contents'),
    );
  if (op === 'batch') {
    const [verb, batch] = v.split(':');
    if (verb === 'verify')
      return request('verify', { batch }, (d) => modal(labels().verify, compare(d)));
    return preview({ verb, batch });
  }
  if (op === 'schedule') return schedule(v);
  if (op === 'theme' || op === 'language') {
    const value = { language: state.lang, theme: state.theme, [op]: v };
    return request('appearance', { value }, () => {
      if (state.lang !== value.language) invalidateGoal();
      state.lang = value.language;
      state.theme = value.theme;
      render();
    });
  }
  if (op === 'save') {
    if (!$('#settings').reportValidity()) return;
    const values = Object.fromEntries(new FormData($('#settings')));
    for (const k of Object.keys(values)) if (k !== 'quarantine_dir') values[k] = Number(values[k]);
    return request('settings', { values, previous: state.options }, (d) => {
      state.options = d;
      state.groups = null;
      state.recovery = null;
      state.minimum = d.min_mib;
      overview();
    });
  }
}
document.addEventListener('input', (e) => {
  const k = e.target.dataset.bind;
  if (k) state[k] = e.target.value;
});
document.addEventListener('click', (e) => {
  const b = e.target.closest('button[data-action]');
  if (!b) return;
  e.preventDefault();
  if (b.dataset.action === 'apply') apply();
  else action(b.dataset.action, b.dataset.value);
});
document.addEventListener('submit', (e) => {
  e.preventDefault();
  action('save');
});
$('#modal').addEventListener('close', () => {
  if (!current) host.postMessage({ op: 'dismiss' });
  if (!current && state.page === 'recover' && !state.recovery) recoverList();
});
render();
checkRules(null, true);
