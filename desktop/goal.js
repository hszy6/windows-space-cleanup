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
  const options = `<div class="option-fields">
   ${field(
     t('清理方式', 'Mode'),
     goalSelect(
       'mode',
       [
         ['routine', t('日常清理', 'Everyday review')],
         ['extra', t('额外腾出', 'Free another')],
         ['final', t('最终可用', 'Target free space')],
       ],
       t('清理方式', 'Mode'),
     ),
   )}
   ${field(t('允许存放副本', 'Backup drive'), goalSelect('dest', [...other.map((d) => [d, volumeName(d)]), ['', t('不跨盘', 'None')]], t('存放副本', 'Backup drive')))}
   ${field(
     t('处理范围', 'Scope'),
     goalSelect(
       'only',
       [
         ['all', t('全部可恢复项', 'All recoverable')],
         ['temp', t('仅临时文件', 'Temp only')],
         ['logs', t('仅日志', 'Logs only')],
         ['downloads', t('仅下载', 'Downloads only')],
       ],
       t('处理范围', 'Scope'),
     ),
   )}
   ${field(t('下载文件下限 (MiB)', 'Minimum (MiB)'), `<input data-goal="minimum" type="number" min="1" max="1048576" step="1" required value="${esc(mission.minimum)}">`)}
  </div>`;
  const filters = `<section id="goal-options" class="stack" ${mission.open ? '' : 'hidden'}>
   ${options}
   <h3>${t('保护项', 'Protected items')}</h3>
   <p>${t('默认保护系统、聊天记录、照片、工作文档、项目、模型和虚拟磁盘。', 'System files, chats, photos, work documents, projects, models and virtual disks are protected.')}</p>
   <div class="guard-options">${Object.entries(guard)
     .map(
       ([v, name]) =>
         `<label><input type="checkbox" data-protect="${v}" ${routine && ['wechat', 'wecom', 'qq'].includes(v) ? 'checked disabled' : mission.protect.includes(v) ? 'checked' : ''}>${esc(name)}</label>`,
     )
     .join('')}</div>
   ${mission.exclude.map((p, i) => row(pathText(p), btn('goalRemove', t('移除保护', 'Remove'), 'close', 'small', i))).join('')}
   <div>${btn('goalExclude', t('保护指定文件夹', 'Exclude a folder'), 'folder', 'small')}</div>
   </section>`;
  const number = routine
    ? ''
    : `<div class="sentence">
    <span>${mission.mode === 'extra' ? t('额外腾出', 'Free another') : t('最终可用', 'Target free')}</span>
    <input aria-label="${t('目标数值', 'Amount')}" data-goal="amount" type="number" min="0.000000001" step="any" required value="${esc(mission.amount)}">
    ${goalSelect(
      'unit',
      [
        ['GB', 'GB'],
        ['GiB', 'GiB'],
      ],
      t('单位', 'Unit'),
    )}</div>`;
  const disk = Object.entries(state.drives).find(([k]) => k.startsWith(mission.source))[1];
  const [free, unit] = goalSize(disk.free).split(' ');
  const source = esc(volumeName(mission.source));
  const result = mission.receipt
    ? goalReceipt(mission.receipt)
    : mission.report
      ? goalResult(mission.report)
      : '';
  const label = routine ? t('开始检查', 'Check now') : t('生成方案', 'Plan');
  return `<section id="goal-result" ${result ? '' : 'hidden'}>
   <header><h1>${source} ${mission.receipt ? t('操作结果', 'Results') : t('检查结果', 'Review')}</h1>
   ${btn('goalStop', t('结束', 'Done'), '', 'ghost')}</header>${result}
  </section>
  <section class="goal-box">
   <div class="hero">
    <div class="reading">
     <div class="free-label">${source} ${t('可用空间', 'free space')}</div>
     <div class="capacity ${free.length > 8 ? 'large-number' : ''}">${free}<span>${unit}</span></div>
    </div>
    ${number}
    <div class="launch">
     <button data-action="goal" class="primary"><span class="initial">${label}</span><span class="again">${t('重新检查', 'Recheck')}</span></button>
     <button class="ghost" data-action="goalOptions" aria-controls="goal-options" aria-expanded="${!!mission.open}">${icon('settings', 17)}${t('清理选项', 'Options')}</button>
    </div>
    ${dial(disk)}
   </div>${filters}
  </section>`;
}
function goalReason(key, r) {
  if (key === 'downloads_elsewhere') {
    if (!r.downloads_drive) return t('下载目录在其他盘。', 'Downloads are on another drive.');
    return t(
      '下载目录已在 ' +
        volumeName(r.downloads_drive) +
        '，移动其中的文件无法给 ' +
        volumeName(r.source) +
        ' 腾空间。',
      'Downloads are on ' + r.downloads_drive + ' and cannot free space on ' + r.source + '.',
    );
  }
  return (
    {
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
        '隔离区与原文件在同一盘，移过去无法腾出空间。',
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
function goalNumbers(base, downloadBytes) {
  const immediate = base.immediate + downloadBytes;
  const r = {
    ...base,
    immediate,
    projected: base.current + immediate,
    remaining: Math.max(0, base.gap - immediate),
  };
  const pct = r.gap ? Math.min(100, Math.floor((100 * r.immediate) / r.gap)) : 100;
  const metrics = [
    [t('当前可用', 'Currently free'), r.current],
    [t('预计腾出', 'Estimated gain'), r.immediate],
    [t('预计最终可用', 'Projected free'), r.projected],
    [t('预计仍差', 'Remaining gap'), r.remaining],
  ];
  const title = r.achieved
    ? t('已达到目标', 'Already met')
    : r.remaining
      ? t('现有方案仍有差额', 'More space needed')
      : t('预计可达标，尚未执行', 'Projected to meet goal');
  return (
    row(
      `<h2>${title}</h2>`,
      `<small>${esc(r.source)} · ${t('目标可用', 'Target free')} ${goalSize(r.target)}</small>`,
    ) +
    `<div class="goal-metrics">${metrics.map(([k, n]) => `<div><small>${k}</small><b>${goalSize(n)}</b></div>`).join('')}</div>
 <div class="goal-bar"><i style="width:${pct}%"></i></div>
 <p>${t('当前需释放', 'Needed now')} ${goalSize(r.gap)} · ${t('预计覆盖', 'Projected coverage')} ${pct}% · ${t('以操作后实测为准', 'Verify after applying')}</p>`
  );
}
function goalResult(r) {
  if (r.mode === 'routine') return routineResult(r);
  const warnings = [
    ...new Set([
      ...r.warnings,
      ...r.skipped.filter((i) => !['not_needed', 'deferred'].includes(i.reason)).map((i) => i.reason),
    ]),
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
      return `<div class="recommend"><div><h3>${esc(download ? t('下载暂存', 'Stage downloads') : groupName(s.key))} · ${s.count} ${t('项', 'items')} · ${t('暂存到', 'Store on')} ${esc(s.destination)} ${tag(s.risk)}</h3>
  <p>${a ? esc(a.impact) : reason} ${t('还原需原盘有余量，遇同名跳过。', 'Restore needs source space. Conflicts skipped.')}</p>${explanation(a)}</div>
  <b>${goalSize(s.bytes)}</b>${btn('goalStep', t('预览此步', 'Review'), '', 'small', s.key)}</div>`;
    })
    .join('');
  return panel(
    `<div class="stack" id="goal-numbers">${goalNumbers(r, downloadEstimate(r).bytes)}</div>` +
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
        (!r.achieved && !r.files.length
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
      downloadChoices(r) +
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

function goalSpec(selected = []) {
  return {
    source: mission.source,
    allowed: mission.dest ? [mission.dest] : [],
    mode: mission.mode,
    ...(mission.mode === 'routine' ? {} : { amount: mission.amount + mission.unit }),
    only: mission.only,
    minimum: Number(mission.minimum),
    protect: [...mission.protect],
    exclude: [...mission.exclude],
    selected,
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
function goalScan(previous = null) {
  for (const el of document.querySelectorAll('[data-goal]')) {
    if (!el.validity.valid) {
      if (el.closest('#goal-options[hidden]')) goalAction('goalOptions');
      el.reportValidity();
      return;
    }
  }
  const goal = goalSpec();
  request(
    'goal',
    { goal, checkup: !previous && goal.mode === 'routine' && goal.only === 'all' },
    (r) => {
      if (previous) r.checkup = previous;
      invalidateGoal();
      mission.base = { baseline: r.baseline, volume: r.volume };
      mission.report = r;
      mission.open = false;
      render();
      $('#content').scrollTop = 0;
    },
    goal.mode === 'routine' && goal.only === 'all' && !previous
      ? t('正在检查文件和软件保存位置', 'Checking files and storage settings')
      : t('正在核对可恢复方案', 'Checking recoverable actions'),
  );
}
function goalAction(op, v) {
  if (op === 'goalOptions') {
    mission.open = !mission.open;
    $('#goal-options').hidden = !mission.open;
    $('[data-action=goalOptions]').setAttribute('aria-expanded', String(mission.open));
    if (mission.open) $('#goal-options').scrollIntoView({ block: 'nearest' });
    return;
  }
  if (op === 'goalSource') {
    if (v === mission.source) return;
    mission.source = v;
    mission.dest = null;
    mission.openDownloads = false;
    invalidateGoal(true);
    render();
    $('.disk[aria-pressed=true]').focus({ preventScroll: true });
    $('#content').scrollTop = 0;
    return;
  }
  if (op === 'goalStop') {
    const measured = !!mission.receipt;
    mission.open = false;
    mission.openDownloads = false;
    invalidateGoal(true);
    render();
    if (!measured) toast(t('本次检查未移动文件。', 'Review ended. No files moved.'));
    return;
  }
  if (op === 'goalKeep') {
    const r = mission.report;
    if (!r?.steps.some((s) => r.guidance[s.key]?.skip === v)) return;
    if (!mission.protect.includes(v)) mission.protect.push(v);
    const previous = r.checkup;
    if (previous) {
      previous.sections.clean = previous.sections.clean.filter(
        (item) =>
          item.action !== 'preview' ||
          (v === 'temp'
            ? !item.group.startsWith('temp')
            : v === 'logs'
              ? !item.group.endsWith('logs')
              : item.group !== v),
      );
    }
    invalidateGoal();
    render();
    return goalScan(previous);
  }
  if (op === 'goalUndo') {
    const d = mission.receipt;
    if (!d || !restoreShortcut(d)) return;
    if ($('#modal').open) $('#modal').close();
    return preview({ verb: d.restore_action, batch: d.batch });
  }
  if (op === 'goal') return goalScan();
  if (op === 'goalClear' && mission.report) {
    for (const input of document.querySelectorAll('[data-download]:checked')) input.checked = false;
    mission.selected = [];
    refreshSelection();
    return;
  }
  if (op === 'goalStep' && mission.report) {
    const selected = v === 'downloads' ? [...downloadEstimate(mission.report).included] : [];
    if (v === 'downloads' && !selected.length) return;
    return preview({ verb: 'goal-step', step: v, goal: goalSpec(selected) });
  }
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
    if (e.target.id === 'guide-files' && e.target.isConnected) mission.openDownloads = e.target.open;
  },
  true,
);
document.addEventListener('input', ({ target: el }) => {
  const { goal: k, protect, download } = el.dataset;
  if (k) {
    mission[k] = el.value;
    invalidateGoal(['mode', 'unit', 'amount'].includes(k));
    if (k === 'mode') {
      mission.openDownloads = false;
      render();
    }
    if (k === 'unit') render();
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
    refreshSelection();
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
