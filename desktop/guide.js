'use strict';
function explanation(a) {
  if (!a) return '';
  const lines = [
    [t('文件来源', 'Origin'), a.meaning],
    [t('检查依据', 'Evidence'), a.evidence],
    [
      t('系统影响', 'Windows'),
      t(
        '这一步不更改 Windows 设置、注册表或驱动。',
        'This step leaves Windows settings, the registry and drivers unchanged.',
      ),
    ],
    [t('如何恢复', 'Recovery'), a.recovery],
  ];
  return `<details class="explanation"><summary>${t('文件说明与恢复方式', 'File details and recovery')}</summary>
   <dl>${lines.map(([label, text]) => `<div><dt>${label}</dt><dd>${esc(text)}</dd></div>`).join('')}</dl></details>`;
}
function everydayName(key) {
  if (key === 'temp' || key === 'temp-tree') return t('旧临时文件', 'Old temporary files');
  if (key === 'dumps') return t('软件崩溃记录', 'Crash reports');
  return groupName(key);
}
function impactCard(s, a, r) {
  const title = everydayName(s.key);
  const [value, unit] = goalSize(s.bytes).split(' ');
  const dest = esc(/^[A-Za-z]:$/.test(s.destination) ? volumeName(s.destination) : s.destination);
  const count = num(s.count);
  const keep = t('保留这类文件', 'Keep these files');
  return `<section class="impact">
    <div class="proposal">
     <div>
      <h2>${esc(title)}</h2>
      <p>${t(count + ' 项，拟暂存到 ' + dest, count + ' item(s) to store on ' + dest)}</p>
     </div>
     <div class="estimate"><span>${t('预计腾出', 'Estimated gain')}</span><b>${value} <small>${unit}</small></b></div>
    </div>
    <div class="decision">
      <h3>${esc(a.question)}</h3>
      <p>${esc(a.impact)}</p>
      <div class="actions">
        ${btn('goalKeep', keep, '', '', a.skip)}
        ${btn('goalStep', t('查看预览', 'Preview'), '', 'primary', s.key)}
      </div>
    </div>
    ${explanation(a)}
    <div class="projected">${t('当前可用 ', 'Free now ')}${goalSize(r.current)}<span>${t('预计可用 ', 'Projected ')}${goalSize(r.projected)}</span></div>
  </section>`;
}
// Estimates use only this read-only snapshot. Preview and apply run the full planner again.
function downloadEstimate(r) {
  const limits = r.download_limits;
  const selected = new Set(mission.selected);
  const included = new Set();
  let bytes = 0,
    cost = 0,
    reason = '';
  if (!selected.size) return { included, bytes, reason };
  for (const f of r.files) {
    if (bytes >= limits.gap) break;
    if (!selected.has(f.id)) continue;
    included.add(f.id);
    bytes += f.bytes;
    cost += f.required;
  }
  const dest = Object.keys(limits.budgets).find((d) => limits.budgets[d] >= cost);
  if (!included.size) reason = 'not_needed';
  else if (!dest) reason = 'short_space';
  else if (bytes > limits.available) reason = 'logical_only';
  if (reason) return { included: new Set(), bytes: 0, reason };
  return { included, bytes, dest, reason: included.size < selected.size ? 'not_included' : '' };
}

function selectionBar(r, estimate) {
  const { bytes, included, reason, dest } = estimate;
  const count = mission.selected.length;
  const summary = count
    ? t('已选 ' + num(count) + ' 项', num(count) + ' selected')
    : t('未选择文件', 'No files selected');
  const detail = bytes
    ? t(
        '计入 ' + included.size + ' 项，预计腾出 ' + goalSize(bytes) + '，暂存到 ' + volumeName(dest),
        included.size + ' included · ' + goalSize(bytes) + ' to store on ' + dest,
      )
    : '';
  const projected =
    bytes && r.mode === 'routine'
      ? t('，预计可用 ', ' · Projected free ') + goalSize(r.current + bytes)
      : '';
  const message =
    reason === 'not_included'
      ? t('只计入达到目标所需的文件。', 'Only files needed for the goal count.')
      : reason
        ? goalReason(reason, r)
        : '';
  return `<div class="selection-info" role="status"><b>${summary}</b> ${esc(detail + projected)}
    ${message ? `<div>${esc(message)}</div>` : ''}</div>
    <div class="actions">
    ${count ? btn('goalClear', t('清空选择', 'Clear selection'), '', 'ghost') : ''}
    ${bytes ? btn('goalStep', t('预览暂存', 'Review selection'), '', 'primary', 'downloads') : `<button disabled>${t('预览暂存', 'Review selection')}</button>`}
    </div>`;
}

function downloadChoices(r) {
  if (!r.files.length) return '';
  const routine = r.mode === 'routine';
  const label = t('下载文件', 'Downloads') + ' · ' + num(r.files.length) + t(' 项', ' items');
  const kinds = {
    installers: t('安装包', 'Installer'),
    video: t('视频', 'Video'),
    archives: t('压缩包', 'Archive'),
  };
  const estimate = downloadEstimate(r);
  const selected = new Set(mission.selected);
  const body = `<p>${t('只选择认识且暂时不用的文件。暂存后原路径会失效，请先核对压缩包内容。', 'Choose only files you know and can move. Links may break. Check archive contents first.')}</p>
    <div class="download-list">${r.files
      .map(
        (f) => `<label>
       <input type="checkbox" data-download="${esc(f.id)}" ${selected.has(f.id) ? 'checked' : ''}>
       <bdi>${esc(f.path)}</bdi><small>${esc(kinds[f.kind])}</small>
       <span class="pill good" data-included="${estimate.included.has(f.id)}">${t('计入', 'Included')}</span><b>${goalSize(f.bytes)}</b>
    </label>`,
      )
      .join('')}</div>
    <div class="selection-bar">${selectionBar(r, estimate)}</div>
    ${explanation(r.guidance?.downloads)}`;
  if (!routine) return `<section class="stack"><h3>${label}</h3>${body}</section>`;
  return `<details id="guide-files" ${mission.openDownloads || selected.size ? 'open' : ''}>
    <summary>${label}</summary>${body}</details>`;
}

function refreshSelection() {
  const r = mission.report;
  const estimate = downloadEstimate(r);
  // Keep the actual inputs in place so rapid clicks, keyboard focus and scroll survive.
  for (const input of document.querySelectorAll('[data-download]')) {
    input.closest('label').querySelector('.pill').dataset.included = String(
      estimate.included.has(input.dataset.download),
    );
  }
  $('.selection-bar').innerHTML = selectionBar(r, estimate);
  if (r.mode !== 'routine') $('#goal-numbers').innerHTML = goalNumbers(r, estimate.bytes);
}
function routineResult(r) {
  const step = r.steps[0];
  const info = r.guidance?.[step?.key];
  const hold = r.skipped.filter((x) => x.reason !== 'deferred' && x.reason !== 'not_needed');
  const reasons = [...new Set([...hold.map((x) => x.reason), ...r.warnings])];
  const vaultReasons = ['same_drive', 'not_allowed', 'quarantine_unavailable'];
  const vault = hold.find((s) => vaultReasons.includes(s.reason));
  const title = r.files.length
    ? t('选择要暂存的下载文件', 'Choose downloads to store')
    : t('暂时没有合适的清理项', 'No eligible items');
  const cause = !step && (vault?.reason || reasons[0]);
  const more = r.skipped.filter((i) => i !== vault || step);
  const rest = [...new Set(r.warnings)].filter((k) => k !== cause && !more.some((s) => s.reason === k));
  const extra =
    more.length || rest.length || r.skipped_files || r.hidden_files
      ? `<details><summary>${t('其他检查结果', 'Other checks')}</summary>
       ${rest.map((k) => `<p>${esc(goalReason(k, r))}</p>`).join('')}
       ${more.map((i) => `<p>${esc(everydayName(i.key))} · ${i.bytes ? goalSize(i.bytes) + ' · ' : ''}${esc(goalReason(i.reason, r))}</p>`).join('')}
       ${r.skipped_files || r.hidden_files ? `<p>${t('跳过或未展示的下载项目', 'Skipped or hidden downloads')} ${num((r.skipped_files || 0) + (r.hidden_files || 0))}</p>` : ''}</details>`
      : '';
  const emptyState = `<div class="no-step">
   <h2>${title}</h2>
   ${cause || !r.files.length ? `<p>${vault ? esc(everydayName(vault.key)) + ' · ' + goalSize(vault.bytes) + ' · ' : ''}${esc(goalReason(cause || 'nothing_eligible', r))}</p>` : ''}
   ${vault ? btn('page', t('查看隔离区设置', 'Quarantine settings'), 'settings', 'small', 'settings') : ''}</div>`;
  return `<div class="review"><div class="initial-review">${info ? impactCard(step, info, r) : emptyState}</div>${downloadChoices(r)}${extra}</div>`;
}
function restoreShortcut(d) {
  if (!d.batch || !['restore', 'unstage'].includes(d.restore_action)) return '';
  return btn('goalUndo', t('预览恢复', 'Review restore'), '', 'small');
}
function growthTip(d) {
  if (!d.growth) return '';
  const amount = goalSize(d.growth.used_increase);
  return note(
    t(
      '最近 ' +
        d.growth.samples +
        ' 个采样点显示，占用净增 ' +
        amount +
        '。可在空间监控中检查增长来源。仅凭磁盘余量无法判断具体应用。',
      'Usage grew by ' +
        amount +
        ' across ' +
        d.growth.samples +
        ' samples. Review trends before attributing this to an app.',
    ),
  );
}
function routineReceipt(d) {
  const summary =
    d.net_change < 0
      ? t('可用空间减少了 ', 'Free space fell by ')
      : d.net_change > 0
        ? t('可用空间净增加 ', 'Net free space gained ')
        : t('可用空间没有变化', 'No net change');
  return panel(
    row(
      `<h2>${summary}${d.net_change ? goalSize(Math.abs(d.net_change)) : ''}</h2>`,
      restoreShortcut(d),
    ) +
      `<p>${t('操作前', 'Before')} ${goalSize(d.free_before)}　${t('实测可用', 'Available now')} ${goalSize(d.free_after)}</p>
 <p>${t('已处理', 'Processed')} ${num(d.moved)} · ${t('保留原件', 'Originals retained')} ${num(d.retained)} · ${t('净变化受同期写入影响。', 'Other writes can affect net change.')}</p>` +
      (d.status === 'partial'
        ? note(t('仅部分完成。请保留副本并核对批次。', 'Partial. Keep all copies and review.'), true)
        : '') +
      growthTip(d) +
      `<div>${btn('page', t('查看恢复批次', 'View recovery'), 'recover', 'small', 'recover')}</div>`,
    'stack',
  );
}
