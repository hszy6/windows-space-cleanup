'use strict';
function routineSentence(drives, other) {
  return `<div class="line-guide">
 <div class="sentence"><span>${t('帮我清理一下', 'Help me clean up')}</span>
 ${goalSelect(
   'source',
   drives.map((d) => [d, t(d[0] + ' 盘', d)]),
   t('要腾空间的磁盘', 'Source volume'),
 )}
 ${btn('goal', t('先检查', 'Check now'), 'scan', 'primary')}</div>
 <small>${t('只读检查 · 每次只看一个建议', 'Read-only check · One suggestion at a time')}</small></div>
 <div class="choices">${t('清理方式', 'Mode')}
 ${goalSelect(
   'mode',
   [
     ['routine', t('日常清理', 'Everyday review')],
     ['extra', t('额外腾出', 'Free another')],
     ['final', t('最终可用', 'Target free')],
   ],
   t('计算方式', 'Goal type'),
 )}
 ${t('可用来存放副本的盘', 'Allowed backup drive')}
 ${goalSelect('dest', [...other.map((d) => [d, d]), ['', t('不跨盘', 'None')]], t('允许使用的磁盘', 'Destination'))}</div>`;
}

function explanation(a) {
  if (!a) return '';
  return `<details class="explanation"><summary>${t('为什么建议这一步？会影响系统吗？', 'Why consider this? What about Windows?')}</summary>
 <p>${esc(a.meaning)}</p><p>${esc(a.evidence)}</p>
 <p>${t('此步骤不改 Windows 设置、注册表或驱动。', 'This step does not change Windows settings, the registry or drivers.')}</p>
 <p><b>${t('怎么恢复', 'How to restore')}</b>　${esc(a.recovery)}</p></details>`;
}

function everydayName(key) {
  if (key === 'temp' || key === 'temp-tree') return t('软件留下的旧临时文件', 'Old temporary files');
  if (key === 'dumps') return t('软件闪退时保存的文件', 'Files saved during a crash');
  return groupName(key);
}
function impactCard(s, a) {
  const download = s.key === 'downloads';
  const prompt = download
    ? btn('goalKeep', t('全部保留', 'Keep all'), '', 'small', a.skip)
    : btn(
        'goalKeep',
        t('有或不确定，保留这类文件', 'Yes or unsure, keep this category'),
        'shield',
        'small',
        a.skip,
      );
  return `<div class="impact">
 <div class="row"><h3>${esc(download ? t('暂存已选下载', 'Stage selected files') : everydayName(s.key))} · ${num(s.count)} ${t('项', 'items')} → ${esc(s.destination)}</h3>
 <b>${t('预计腾出', 'Estimated gain')} ${goalSize(s.bytes)}</b></div>
 <p>${esc(a.impact)}</p>${explanation(a)}
 <h3>${esc(a.question)}</h3>
 <div class="actions">${prompt}${btn('goalStep', download ? t('核对清单', 'Review list') : t('没有，先看预览', 'No, review first'), '', 'primary', s.key)}</div></div>`;
}
function downloadChoices(r) {
  if (!r.files.length) return '';
  const label =
    t('自己挑选下载文件', 'Choose downloads') + ' · ' + num(r.files.length) + t(' 项', ' items');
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
  const title = step
    ? t('先看这一项', 'Start with one step')
    : r.files.length
      ? t('个人文件由你决定', 'Your files, your choice')
      : t('这次先保留', 'Leave these files in place');
  const keyNote = step
    ? t('本步完成后预计可用 ', 'Projected free after this step ') + goalSize(r.projected)
    : t('还没有能计入的释放空间。', 'No eligible gain yet.');
  let reason = '';
  if (!step) {
    if (vault)
      reason = note(
        everydayName(vault.key) +
          ' · ' +
          goalSize(vault.bytes) +
          t('。', '. ') +
          goalReason(vault.reason, r),
        true,
      );
    else if (reasons.length) reason = note(goalReason(reasons[0], r), true);
    else if (!r.files.length) reason = note(goalReason('nothing_eligible', r));
  }
  const rest = reasons.filter((k) => step || k !== (vault?.reason || reasons[0]));
  const summaryText = t('其余检查结果', 'Other checks');
  const extra =
    r.skipped.length || rest.length || r.skipped_files || r.hidden_files
      ? `<details><summary>${summaryText}</summary>
 ${rest.map((k) => `<p>${esc(goalReason(k, r))}</p>`).join('')}
 ${r.skipped.map((i) => `<p>${esc(everydayName(i.key))} · ${i.bytes ? goalSize(i.bytes) + ' · ' : ''}${esc(goalReason(i.reason, r))}</p>`).join('')}
 ${r.skipped_files || r.hidden_files ? `<p>${t('跳过或未展示的下载项目', 'Skipped or hidden downloads')} ${num((r.skipped_files || 0) + (r.hidden_files || 0))}</p>` : ''}</details>`
      : '';
  const moved = r.warnings.includes('downloads_elsewhere');
  return panel(
    row(`<h2>${title}</h2>`, tagReadOnly()) +
      `<p>${esc(r.source)} ${t('当前可用', 'free now')} <b>${goalSize(r.current)}</b> · ${keyNote}</p>` +
      reason +
      (vault && !step
        ? `<div>${btn('page', t('查看隔离区设置', 'Check quarantine location'), 'settings', 'small', 'settings')}</div>`
        : '') +
      (info ? impactCard(step, info) : '') +
      (moved && !reasons.slice(0, 1).includes('downloads_elsewhere') && !step
        ? `<p>${esc(goalReason('downloads_elsewhere', r))}</p>`
        : '') +
      downloadChoices(r) +
      extra +
      row(
        `<small>${t('系统、聊天记录和工作文档不参与日常清理。', 'System files, chats and work documents are excluded.')}</small>`,
        btn('goalStop', t('到这里就好', 'Stop here'), '', 'small'),
      ),
    'stack',
  );
}
function tagReadOnly() {
  return `<span class="pill good">${t('只读 · 未移动文件', 'Read only · No files moved')}</span>`;
}
function restoreShortcut(d) {
  if (!d.batch || !['restore', 'unstage'].includes(d.restore_action)) return '';
  return btn('goalUndo', t('撤销这一步 · 先预览', 'Undo this step · Review'), 'recover', 'small');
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
      `<p>${t('操作前', 'Before')} ${goalSize(d.free_before)} → ${t('实测可用', 'Available now')} ${goalSize(d.free_after)}</p>
 <p>${t('已处理', 'Processed')} ${num(d.moved)} · ${t('保留原件', 'Originals retained')} ${num(d.retained)} · ${t('净变化受同期写入影响。', 'Other writes can affect net change.')}</p>` +
      (d.status === 'partial'
        ? note(t('仅部分完成。请保留副本并核对批次。', 'Partial. Keep all copies and review.'), true)
        : '') +
      growthTip(d) +
      `<div>${btn('page', t('查看恢复批次', 'View recovery'), 'recover', 'small', 'recover')}</div>`,
    'stack',
  );
}
