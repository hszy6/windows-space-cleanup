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
  const download = s.key === 'downloads';
  const title = download ? t('已选下载文件', 'Selected downloads') : everydayName(s.key);
  const [value, unit] = goalSize(s.bytes).split(' ');
  const dest = esc(/^[A-Za-z]:$/.test(s.destination) ? volumeName(s.destination) : s.destination);
  const count = num(s.count);
  const keep = download ? t('全部保留', 'Keep all') : t('保留这类文件', 'Keep these files');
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
function downloadChoices(r) {
  if (!r.files.length) return '';
  const label = t('下载文件', 'Choose downloads') + ' · ' + num(r.files.length) + t(' 项', ' items');
  const kinds = {
    installers: t('安装包', 'Installer'),
    video: t('视频', 'Video'),
    archives: t('压缩包', 'Archive'),
  };
  return `<details id="guide-files" ${mission.openDownloads || mission.selected.length ? 'open' : ''}>
  <summary>${label}</summary>
  <p>${t('只勾选你认识且暂时不用的文件。移动后原路径会失效，请先确认压缩包内容。', 'Select only files you know and can move. Links may break. Check archives first.')}</p>
  <div class="download-list">${r.files
    .map(
      (f) => `<label>
  <input type="checkbox" data-download="${esc(f.id)}" ${f.checked ? 'checked' : ''}>
  <bdi>${esc(f.path)}</bdi><small>${esc(kinds[f.kind])}</small>
  ${f.included ? tagIncluded() : ''}<b>${goalSize(f.bytes)}</b></label>`,
    )
    .join('')}</div>
  <p>${t('仅暂存标有“计入”的项目。其他文件留在原处。', 'Only included files will be staged. All others stay where they are.')}</p></details>`;
}
function tagIncluded() {
  return `<span class="pill good">${t('计入', 'Included')}</span>`;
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
  return `<div class="review">${info ? impactCard(step, info, r) : emptyState}${downloadChoices(r)}${extra}</div>`;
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
