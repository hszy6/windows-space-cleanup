'use strict';
// No language service here. Only explicit controls produce a structured, local goal.
const mission = {
  source: 'C:',
  dest: null,
  mode: 'routine',
  amount: '20',
  unit: 'GB',
  only: 'all',
  minimum: '100',
  protect: [],
  exclude: [],
  selected: [],
  report: null,
  base: null,
  receipt: null,
};
function goalSize(bytes) {
  const unit = mission.unit,
    f = unit === 'GB' ? 1e9 : 2 ** 30;
  return Math.abs(bytes) > 0 && Math.abs(bytes) < f
    ? size(bytes)
    : (bytes / f).toLocaleString('en-US', { maximumFractionDigits: 2 }) + ' ' + unit;
}
function goalSelect(k, values, title) {
  return `<select data-goal="${k}" aria-label="${esc(title)}">${values.map(([v, name]) => `<option value="${esc(v)}" ${mission[k] === v ? 'selected' : ''}>${esc(name)}</option>`).join('')}</select>`;
}
function goalForm() {
  const drives = Object.keys(state.drives)
    .filter((k) => state.drives[k].total)
    .map((k) => k.slice(0, 2));
  if (!drives.length) return '';
  if (!drives.includes(mission.source)) {
    invalidateGoal(true);
    mission.source = drives[0];
    mission.dest = null;
  }
  const other = drives.filter((k) => k !== mission.source);
  if (mission.dest === null) mission.dest = other.includes('D:') ? 'D:' : other[0] || '';
  if (mission.dest && !other.includes(mission.dest)) {
    invalidateGoal();
    mission.dest = '';
  }
  const guard = {
    wechat: t('微信', 'WeChat'),
    wecom: t('企业微信', 'WeCom'),
    qq: 'QQ',
    downloads: t('全部下载', 'All downloads'),
    temp: t('临时文件', 'Temp'),
    logs: t('日志', 'Logs'),
    dumps: t('转储', 'Dumps'),
    installers: t('安装包', 'Installers'),
    archives: t('压缩包', 'Archives'),
    video: t('视频', 'Videos'),
  };
  const routine = mission.mode === 'routine';
  const sentence = routine
    ? routineSentence(drives, other)
    : `<div class="sentence"><span>${t('我希望', 'I want')}</span>
 ${goalSelect(
   'source',
   drives.map((d) => [d, d]),
   t('要腾空间的磁盘', 'Source volume'),
 )}
 ${goalSelect(
   'mode',
   [
     ['routine', t('日常清理', 'Everyday review')],
     ['extra', t('额外腾出', 'to free another')],
     ['final', t('最终可用', 'to have free')],
   ],
   t('计算方式', 'Goal type'),
 )}
 <input aria-label="${t('目标数值', 'Amount')}" data-goal="amount" type="number" min="0.000000001" step="any" required value="${esc(mission.amount)}">
 ${goalSelect(
   'unit',
   [
     ['GB', 'GB'],
     ['GiB', 'GiB'],
   ],
   t('单位', 'Unit'),
 )}
 <span>${t('允许使用', 'using')}</span>
 ${goalSelect('dest', [...other.map((d) => [d, d]), ['', t('不跨盘', 'No other drive')]], t('允许使用的磁盘', 'Destination'))}
 ${btn('goal', t('生成方案', 'Plan'), 'scan', 'primary')}</div>`;
  const locked = `<div class="guarded">${icon('shield', 17)}${t('默认保护聊天记录、照片、工作文档、系统、项目、模型和虚拟磁盘', 'Protected: chats, photos, documents, system, projects, models and virtual disks')}</div>`;
  const filters = `<details id="goal-options" ${mission.open ? 'open' : ''}><summary>${t('范围与保护项', 'Scope & protections')} · ${t('另保护', 'Additional exclusions')} ${mission.protect.length + mission.exclude.length}</summary>
 <div class="stack">
 <div class="sentence">${t('处理范围', 'Consider')}
 ${goalSelect(
   'only',
   [
     ['all', t('全部可恢复项', 'All recoverable')],
     ['temp', t('仅临时文件', 'Temp only')],
     ['logs', t('仅日志', 'Logs only')],
     ['downloads', t('仅下载', 'Downloads only')],
   ],
   t('处理范围', 'Scope'),
 )}
 ${t('下载文件下限', 'Minimum download size')}
 <input data-goal="minimum" aria-label="MiB" type="number" min="1" max="1048576" step="1" required value="${esc(mission.minimum)}"> MiB
 </div><div class="guard-options">${Object.entries(guard)
   .map(
     ([v, name]) =>
       `<label><input type="checkbox" data-protect="${v}" ${routine && ['wechat', 'wecom', 'qq'].includes(v) ? 'checked disabled' : mission.protect.includes(v) ? 'checked' : ''}>${esc(name)}</label>`,
   )
   .join('')}</div>
 ${mission.exclude.map((p, i) => row(pathText(p), btn('goalRemove', t('移除保护', 'Remove'), 'close', 'small', i))).join('')}
 <div>${btn('goalExclude', t('保护指定文件夹', 'Exclude a folder'), 'folder', 'small')}</div>
 <p>1 GB = 1,000,000,000 B · 1 GiB = 1,073,741,824 B</p></div></details>`;
  return (
    panel(
      `<div class="row"><h2 class="cell">${icon('trend', 20)}${routine ? t('日常清理', 'Everyday review') : t('我的空间目标', 'My space goal')}</h2><small>${t('本机计算 · 先预览，后确认', 'Local only · Review before applying')}</small></div>` +
        sentence +
        locked +
        filters,
      'goal-box',
    ) +
    `<div id="goal-result" ${mission.report || mission.receipt ? '' : 'hidden'}>${mission.receipt ? goalReceipt(mission.receipt) : ''}${mission.report ? goalResult(mission.report) : ''}</div>`
  );
}
function goalReason(key, r) {
  return (
    {
      downloads_elsewhere: t(
        '下载目录在 ' + r.downloads_drive + ' 盘，暂存其中的文件无法给 ' + r.source + ' 盘腾空间。',
        'Downloads are on ' + r.downloads_drive + ' and cannot free space on ' + r.source + '.',
      ),
      deferred: t('本轮先看其他项目，这一项暂缓。', 'Deferred while reviewing another step.'),
      nothing_eligible: t(
        '在当前范围、保护项和大小下限内，没有找到符合条件的文件。',
        'No eligible files under this scope, protection list and size filter.',
      ),
      no_destination: t(
        '本次没有可用的目标盘。跨盘恢复需要允许使用另一块本地 NTFS 卷。',
        'No second NTFS volume available.',
      ),
      unavailable_drive: t('指定盘不可用或不符合要求。', 'A selected drive is unavailable.'),
      protected_scope: t('所选范围已受保护，未放宽限制。', 'The selected scope is protected.'),
      same_drive: t(
        '副本会放在同一个盘里，移过去也腾不出空间。要腾空间，可以到设置里查看隔离区的位置。',
        'Same-drive quarantine cannot free space.',
      ),
      not_allowed: t(
        '当前隔离区不在你允许存放副本的盘上，这批文件会留在原处。',
        'Vault is not on an allowed drive.',
      ),
      above_capacity: t('目标超过磁盘总容量。', 'Goal exceeds physical capacity.'),
      unverified: t('无法完整核实，或应用正在运行。', 'Incomplete scan or app in use.'),
      short_space: t(
        '扣除预警保留空间后，目标盘预算不足。',
        'Insufficient space after the safety reserve.',
      ),
      logical_only: t('无法可靠估算释放量。', 'Unreliable estimate.'),
      not_included: t(
        '部分勾选项未计入，请核对执行预览。',
        'Some checked files are not included. Review the preview.',
      ),
      not_needed: t('已有足够的预计收益。', 'Enough space already projected.'),
      downloads_unavailable: t(
        '实际下载目录位于其他盘、受保护或无法安全读取。',
        'Downloads are elsewhere, protected or unreadable.',
      ),
      quarantine_unavailable: t('现有隔离区无法用于本次目标。', 'Configured quarantine is unavailable.'),
    }[key] || key
  );
}
function goalReceipt(d) {
  if (d.mode === 'routine') return routineReceipt(d);
  const initialGap = Math.max(0, d.target - d.baseline);
  const progress =
    d.progress_percent ??
    (initialGap ? Math.max(0, Math.min(100, Math.floor((100 * d.since_start) / initialGap))) : 100);
  return (
    panel(
      row(
        `<h2>${t('操作后实测', 'Measured result')} · ${progress}%</h2>`,
        btn('page', t('查看恢复批次', 'View recovery'), 'recover', 'small', 'recover'),
      ) +
        `<div class="goal-metrics">${[
          [t('本步净变化', 'Step change'), d.net_change],
          [t('现有可用', 'Available'), d.free_after],
          [t('仍需释放', 'Still needed'), d.remaining],
        ]
          .map(([key, n]) => `<div><small>${key}</small><b>${goalSize(n)}</b></div>`)
          .join('')}</div>
 <p>${d.achieved ? t('已经达标。', 'Goal met.') : t('尚未达标，请按原目标重新计算。', 'Recalculate the same goal to continue.')} ${t('净变化包含期间的其他写入。', 'Net change includes other disk activity.')}</p>`,
      'stack',
    ) +
    growthTip(d) +
    restoreShortcut(d)
  );
}
function goalResult(r) {
  if (r.mode === 'routine') return routineResult(r);
  const warnings = [...new Set([...r.warnings, ...r.skipped.map((x) => x.reason)])];
  const pct = r.gap ? Math.min(100, Math.floor((100 * r.immediate) / r.gap)) : 100;
  const metrics = [
    [t('当前可用', 'Currently free'), r.current],
    [t('预计腾出', 'Estimated gain'), r.immediate],
    [t('预计最终可用', 'Projected free'), r.projected],
    [t('预计仍差', 'Remaining gap'), r.remaining],
  ];
  const steps = r.steps
    .map((s) => {
      const download = s.key === 'downloads';
      const a = r.guidance?.[s.key];
      const reason = download
        ? t('仅暂存本次勾选且计入的文件。', 'Only checked and included files.')
        : t(
            '超过 ' + s.days + ' 天保留期，跨盘隔离。',
            'Past ' + s.days + ' days of retention. Quarantine on another drive.',
          );
      return `<div class="recommend"><div><h3>${esc(download ? t('下载暂存', 'Stage downloads') : groupName(s.key))} · ${s.count} ${t('项', 'items')} → ${esc(s.destination)} ${tag(s.risk)}</h3>
  <p>${a ? esc(a.impact) : reason} ${t('还原需原盘有余量，遇同名跳过。', 'Restore needs source space. Conflicts skipped.')}</p>${explanation(a)}</div>
  <b>${goalSize(s.bytes)}</b>${btn('goalStep', t('预览此步', 'Review'), '', 'small', s.key)}</div>`;
    })
    .join('');
  const files = r.files.length
    ? `<div class="stack"><h3>${t('下载目录 · 逐项勾选暂存', 'Downloads · Select individually')} (${r.files.length})</h3>
 <p>${t('只列出符合条件的安装包、压缩包和视频。请自行核对内容，尤其是压缩包。已勾选的项目按大小排序，达到目标后不再追加。', 'Check the contents of installers, archives and videos. Checked files are considered largest first and only until the target is met.')}</p>
 <div class="download-list">${r.files.map((f) => `<label><input type="checkbox" data-download="${esc(f.id)}" ${f.checked ? 'checked' : ''}><bdi>${esc(f.path)}</bdi>${f.included ? `<span class="pill good">${t('计入', 'Included')}</span>` : ''}<b>${goalSize(f.bytes)}</b></label>`).join('')}</div>
 ${r.steps.some((s) => s.key === 'downloads') ? row(`<p>${t('校验后移除源文件。暂存副本可能是唯一副本，请妥善保留。', 'The verified copy may become your only copy.')}</p>`, btn('goalStep', t('预览暂存', 'Review selection'), '', 'small', 'downloads')) : ''}</div>`
    : '';
  const title = r.achieved
    ? t('已达到目标', 'Already met')
    : r.remaining
      ? t('现有方案仍有差额', 'More space needed')
      : t('预计可达标，尚未执行', 'Projected to meet goal');
  return panel(
    row(
      `<h2>${title}</h2>`,
      `<small>${esc(r.source)} · ${t('目标可用', 'Target free')} ${goalSize(r.target)}</small>`,
    ) +
      `<div class="goal-metrics">${metrics.map(([k, n]) => `<div><small>${k}</small><b>${goalSize(n)}</b></div>`).join('')}</div>
 <div class="goal-bar"><i style="width:${pct}%"></i></div>
 <p>${t('当前需释放', 'Needed now')} ${goalSize(r.gap)} · ${t('预计覆盖', 'Projected coverage')} ${pct}% · ${t('以操作后实测为准', 'Verify after applying')}</p>` +
      (Object.keys(r.budgets || {}).length
        ? '<small>' +
          t('扣除预警保留量后可用', 'Available after safety reserve') +
          ' · ' +
          Object.entries(r.budgets)
            .map(([v, b]) => esc(v) + ' ' + goalSize(b))
            .join(' · ') +
          '</small>'
        : '') +
      (steps ||
        (!r.achieved
          ? note(
              t(
                '目前没有可直接计入的项目。不会通过永久删除凑够目标。',
                'No eligible steps yet. Permanent deletion is never included.',
              ),
            )
          : '')) +
      warnings.map((k) => note(goalReason(k, r), true)).join('') +
      (r.skipped.some((x) => ['same_drive', 'not_allowed', 'quarantine_unavailable'].includes(x.reason))
        ? `<div>${btn('page', t('检查隔离区设置', 'Check quarantine settings'), 'settings', 'small', 'settings')}</div>`
        : '') +
      (r.skipped.length
        ? `<details><summary>${t('未计入项目', 'Not counted')} (${r.skipped.length})</summary>${r.skipped.map((s) => `<p>${esc(groupName(s.key))} · ${goalSize(s.bytes)} · ${esc(goalReason(s.reason, r))}</p>`).join('')}</details>`
        : '') +
      files +
      (r.skipped_files || r.hidden_files
        ? `<small>${t('跳过或未展示', 'Skipped or not shown')} ${num(r.skipped_files + r.hidden_files)}</small>`
        : '') +
      row(
        `<small>${t('记录的起点', 'Starting free space')} ${goalSize(r.baseline)}</small>`,
        btn('goalReset', t('重新测量起点', 'Reset baseline'), 'refresh', 'small'),
      ),
    'stack',
  );
}

function goalSpec() {
  return {
    source: mission.source,
    allowed: mission.dest ? [mission.dest] : [],
    mode: mission.mode,
    ...(mission.mode === 'routine' ? {} : { amount: mission.amount + mission.unit }),
    only: mission.only,
    minimum: Number(mission.minimum),
    protect: [...mission.protect],
    exclude: [...mission.exclude],
    selected: [...mission.selected],
    ...(mission.base || {}),
  };
}
function invalidateGoal(reset = false) {
  mission.selected = [];
  mission.report = null;
  mission.receipt = null;
  if (reset) mission.base = null;
  const result = $('#goal-result');
  if (result) {
    result.hidden = true;
    result.innerHTML = '';
  }
}
function goalScan(keepPlace = false) {
  for (const el of document.querySelectorAll('[data-goal]')) if (!el.reportValidity()) return;
  const top = $('#content').scrollTop,
    inside = $('.download-list')?.scrollTop || 0;
  const goal = goalSpec();
  invalidateGoal();
  request(
    'goal',
    { goal },
    (r) => {
      mission.base = { baseline: r.baseline, volume: r.volume };
      mission.report = r;
      mission.selected = r.files.filter((f) => f.checked).map((f) => f.id);
      render();
      if (keepPlace) {
        $('#content').scrollTop = top;
        if ($('.download-list')) $('.download-list').scrollTop = inside;
      } else $('#goal-result').scrollIntoView({ block: 'nearest' });
    },
    t('正在核对可恢复方案', 'Checking recoverable actions'),
  );
}
function goalAction(op, v) {
  if (op === 'goalStop') {
    invalidateGoal(true);
    render();
    toast(t('已停止，没有移动文件。', 'Review stopped. No files moved.'));
    return;
  }
  if (op === 'goalKeep') {
    const r = mission.report;
    if (!r?.steps.some((s) => r.guidance[s.key]?.skip === v)) return;
    if (!mission.protect.includes(v)) mission.protect.push(v);
    invalidateGoal();
    render();
    return goalScan();
  }
  if (op === 'goalUndo') {
    const d = mission.receipt;
    if (!d || !restoreShortcut(d)) return;
    if ($('#modal').open) $('#modal').close();
    return preview({ verb: d.restore_action, batch: d.batch });
  }
  if (op === 'goal') return goalScan();
  if (op === 'goalStep' && mission.report)
    return preview({ verb: 'goal-step', step: v, goal: goalSpec() });
  if (op === 'goalReset') {
    invalidateGoal(true);
    return goalScan();
  }
  if (op === 'goalExclude')
    return request('pick', {}, (d) => {
      if (!mission.exclude.includes(d.path)) mission.exclude.push(d.path);
      invalidateGoal();
      render();
    });
  if (op === 'goalRemove') {
    mission.exclude.splice(Number(v), 1);
    invalidateGoal();
    render();
  }
}
document.addEventListener(
  'toggle',
  (e) => {
    if (e.target.id === 'goal-options') mission.open = e.target.open;
    if (e.target.id === 'guide-files' && e.target.isConnected) mission.openDownloads = e.target.open;
  },
  true,
);
document.addEventListener('input', ({ target: el }) => {
  const { goal: k, protect, download } = el.dataset;
  if (k) {
    mission[k] = el.value;
    invalidateGoal(['source', 'mode', 'unit', 'amount'].includes(k));
    if (k === 'mode') {
      mission.openDownloads = false;
      render();
    }
    if (k === 'source') {
      mission.dest = null;
      render();
    }
  }
  if (protect) {
    if (el.checked) mission.protect.push(protect);
    else mission.protect = mission.protect.filter((v) => v !== protect);
    invalidateGoal();
    mission.open = true;
    render();
    document.querySelector('[data-protect="' + protect + '"]').focus({ preventScroll: true });
  }
  if (download && mission.report && !current) {
    mission.selected = Array.from(
      document.querySelectorAll('[data-download]:checked'),
      (x) => x.dataset.download,
    );
    goalScan(true);
  }
});
function holdList(rows = []) {
  return panel(
    `<h2>${t('下载暂存', 'Staged downloads')} · ${rows.length}</h2>` +
      `<p>${t('与隔离区分开保存。恢复时跳过冲突并保留暂存副本，不会自动清空。', 'Separate from quarantine. Restore skips conflicts and keeps backups. No automatic purge.')}</p>` +
      rows
        .map((b) =>
          row(
            `<div class="cell">${tag(b.status)} <b>${size(b.bytes)}</b> · ${esc(b.batch)}
 ${pathText(b.destination || '')}</div>`,
            ['complete', 'partial'].includes(b.status)
              ? btn('batch', labels().unstage, 'recover', 'small', 'unstage:' + b.batch)
              : note(t('请保留所有副本并人工核实。', 'Keep all copies and review.'), true),
          ),
        )
        .join(''),
    'stack',
  );
}
