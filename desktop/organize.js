'use strict';
let storagePlan = null;
function storageLaunchLabel() {
  const info = state.storageStatus;
  if (info?.interrupted) return t('存储任务待恢复', 'Resume recovery');
  if (info?.unavailable) return t('核对目录规范', 'Review rules');
  if (info?.changed) return t('存储设置待复核 · ', 'Review changes · ') + num(info.changed);
  return t('一键优化存储', 'Optimize storage');
}
function ruleLabels() {
  return {
    projects: t('开发项目', 'Projects'),
    workspace: t('日常工作', 'Workspace'),
    downloads: t('下载文件', 'Downloads'),
    cache: t('工具缓存', 'Caches'),
    models: t('AI 模型', 'AI models'),
    apps: t('软件数据', 'App data'),
    creative: t('创作工程', 'Creative'),
    virtual: t('虚拟环境', 'Virtual'),
    temp: t('临时文件', 'Temp'),
    backup: t('备份目录', 'Backups'),
  };
}
function ruleStatus(r) {
  return {
    busy: t('请先完全退出软件，再检查', 'Close the app and recheck'),
    mixed: t('检测到自定义 Gradle 配置，保留原位', 'Custom Gradle files, skipped'),
    managed: t('由管理策略控制', 'Managed by policy'),
    matched: t('位置相符', 'Matches'),
    elsewhere: t('已在其他盘，保持现状', 'Already on a data drive'),
    review: t('位置、配置或占用无法核实，已跳过', 'Unverified, skipped'),
    conflict: t('目标已有数据，不覆盖', 'Target occupied, skipped'),
    ready:
      r.mode === 'copy'
        ? t('校验并复制已有数据，再改设置', 'Verify, copy and switch')
        : t('仅修改保存位置', 'Update location'),
  }[r.status];
}
function openRules(d, edit = false) {
  if (d.startup !== undefined) state.storageStatus = d.startup;
  storagePlan = {
    ...d,
    edit,
    dirs: { ...d.rules },
    make: new Set(d.saved ? [] : ['projects', 'workspace']),
    selected: new Set(d.rows.filter((r) => r.status === 'ready').map((r) => r.key)),
    picks: [],
    files: null,
  };
  render();
}
function checkRules(rules) {
  return request(
    'rules',
    rules ? { rules } : {},
    (d) => openRules(d),
    t('核对软件的存储设置', 'Checking storage settings'),
  );
}
function ruleEditor(p) {
  const names = ruleLabels();
  return `<div class="rule-edit"><div class="row"><h2>${t('目录规范', 'Folders')}</h2><div class="actions">
 ${btn('rulesImport', t('导入', 'Import'), 'folder', 'small')}${btn('rulesExport', t('导出', 'Export'), 'export', 'small')}
 </div></div>
 <p>${t('勾选希望预先创建的目录。软件需要的目录会自动建立。每个工具使用独立子目录。', 'Check folders to create now. Required folders are automatic. Each tool uses its own subfolder.')}</p>
 <div class="rule-drives">${p.drives.map((v) => btn('rulesDrive', t('套用 ', 'Use ') + volumeName(v.drive) + ' · ' + size(v.free), 'disk', 'small', v.drive)).join('')}</div>
 <div class="rule-inputs">${Object.keys(names)
   .map(
     (
       k,
     ) => `<div><label><input type="checkbox" data-create="${k}" ${p.make.has(k) ? 'checked' : ''}>${names[k]}</label>
 <div class="pathpick"><input spellcheck="false" aria-label="${names[k]}" data-rule="${k}" value="${esc(p.dirs[k])}">${btn('rulesPick', t('浏览', 'Browse'), 'folder', 'small', k)}</div></div>`,
   )
   .join('')}</div>
 <div class="actions">${btn('rulesCancel', t('取消', 'Cancel'), '', 'ghost')}${btn('rulesCheck', t('按此规范检查', 'Review these rules'), 'check', 'primary')}</div></div>`;
}
function storageRow(p, r) {
  const pick = r.status === 'ready';
  const dest = r.status !== 'matched' && r.status !== 'elsewhere' && r.destination;
  const downloads = r.key === 'downloads' && pick;
  const indicator = pick
    ? `<input type="checkbox" data-rule-app="${esc(r.key)}" aria-label="${esc(r.app)}" ${p.selected.has(r.key) ? 'checked' : ''}>`
    : icon(r.status === 'matched' ? 'check' : 'info', 16);
  return `<div class="rule-item"><label>${indicator}<span><strong>${esc(r.app)}</strong><small>${esc(r.field)}</small></span></label>
 <div class="rule-location">${r.source ? pathText(r.source) : ''}${dest ? `<b>${t('目标　', 'To  ')}${esc(dest)}</b>` : ''}</div>
 <div class="rule-state">${r.drift ? `<b>${t('位置已变化', 'Changed')}</b>` : ''}${esc(ruleStatus(r))}
 ${downloads ? btn('rulesFiles', p.picks.length ? t('已选 ', 'Selected ') + p.picks.length : t('选已有下载', 'Pick downloads'), '', 'text') : ''}</div></div>`;
}
function ruleView() {
  const p = storagePlan;
  const head = heading(
    t('统一新文件的保存位置，按需迁移已有数据。', 'Choose where apps save files and copy existing data.'),
    btn('rulesRefresh', t('重新检查', 'Recheck'), 'refresh', 'ghost'),
  );
  if (!p) return head;
  const last = p.last;
  const blocked = last && last.status !== 'applied';
  const undo = last
    ? panel(
        row(
          `<div><h3>${blocked ? t('检测到未完成的操作', 'Interrupted batch') : t('最近一次应用', 'Last batch')}</h3><p>${esc(new Date(last.created * 1000).toLocaleString())} · ${num(last.count)} ${t('项', 'items')} · ${size(last.bytes)}</p></div>`,
          btn('rulesUndo', t('撤销上批设置', 'Undo last batch'), 'recover', 'small'),
        ),
      )
    : '';
  if (!p.drives.length)
    return (
      head +
      undo +
      note(t('没有可用的非系统本地 NTFS 盘。', 'No local NTFS data drive is available.'), true)
    );
  if (p.edit) return head + panel(ruleEditor(p)) + undo;
  const edit = btn('rulesEdit', t('自定义', 'Customize'), 'settings', 'small');
  if (p.invalid)
    return (
      head +
      undo +
      panel(row(note(t('保存的目录不可用，请重新选择。', 'Saved folders unavailable.'), true), edit))
    );
  const ready = p.rows.filter((r) => r.status === 'ready');
  const unavailable = p.rows.filter((r) => !['matched', 'elsewhere', 'ready'].includes(r.status));
  const ok = p.rows.filter((r) => ['matched', 'elsewhere'].includes(r.status));
  const group = (list) => list.map((r) => storageRow(p, r)).join('');
  const selected = p.selected.size;
  const targets = `<div class="rule-roots">${['projects', 'cache', 'downloads', 'models'].map((k) => `<div><small>${ruleLabels()[k]}</small><b>${esc(p.rules[k])}</b></div>`).join('')}</div>`;
  const header = panel(
    `<div class="row"><h2>${p.saved && JSON.stringify(p.rules) === JSON.stringify(p.saved) ? t('我的存储规范', 'My rules') : t('待应用的存储规范', 'Proposed folders')}</h2>${edit}</div>${targets}`,
    'rule-overview',
  );
  const apply = btn(
    'rulesApply',
    selected ? t('一键应用 · ', 'Apply · ') + num(selected) : t('保存规范', 'Save rules'),
    'check',
    'primary',
  );
  const summary = `<section class="rule-summary">${row(`<div><h2>${t('软件设置', 'App settings')}</h2><p>${t('仅处理勾选项。保留原件，暂不释放原盘空间。', 'Only checked items. Originals stay on the source drive.')}</p></div>`, blocked || (!selected && !p.make.size && JSON.stringify(p.saved) === JSON.stringify(p.rules)) ? '' : apply)}
 ${ready.length ? group(ready) : `<p class="rule-empty">${t('当前没有可直接切换的软件。', 'No settings available to switch right now.')}</p>`}
 ${p.make.size ? `<p>${t('同时建立或沿用　', 'Prepare  ')}${[...p.make].map((k) => esc(p.rules[k])).join(' · ')}</p>` : ''}</section>`;
  return (
    head +
    header +
    (blocked ? undo : '') +
    summary +
    (unavailable.length
      ? `<details class="rule-fold" open><summary>${t('暂不处理', 'Skipped')} · ${unavailable.length}</summary>${group(unavailable)}</details>`
      : '') +
    (ok.length
      ? `<details class="rule-fold"><summary>${t('已在其他盘或符合规范', 'Already relocated or matched')} · ${ok.length}</summary>${group(ok)}</details>`
      : '') +
    (blocked ? '' : undo) +
    `<p>${t('未列出的软件不会修改。预设目录只负责建文件夹。下载文件默认不复制，旧项目保持原位。', 'Unlisted apps stay unchanged. Extra folders only create directories. Downloads are opt-in. Existing projects stay in place.')}</p>`
  );
}
function showRuleFiles(p, d) {
  p.files = d;
  modal(
    t('复制已有下载', 'Copy downloads'),
    `<p>${t('可选择 1 MiB 起的安装包、压缩包和视频。保留原件。跳过或未展示 ', 'Eligible installers, archives and video from 1 MiB. Originals retained. Skipped ')}${num(d.skipped)}</p>
 <div class="rule-files">${d.rows.map((i) => `<label><input type="checkbox" data-rule-file="${esc(i.id)}" ${p.picks.includes(i.id) ? 'checked' : ''}>${pathText(i.path)}<b>${size(i.bytes)}</b></label>`).join('') || t('未发现可选下载。', 'No eligible files.')}</div>`,
    btn('rulesPicked', t('保留选择', 'Use selection'), 'check', 'primary'),
  );
}
function runRules(p, undo) {
  const q = undo
    ? { verb: 'undo-rules', batch: p.last.batch }
    : {
        verb: 'apply-rules',
        rules: p.rules,
        folders: [...p.make],
        keys: [...p.selected],
        files: p.selected.has('downloads') ? p.picks : [],
      };
  request(
    'preview',
    q,
    (d) => {
      if (!d.canApply) return error(t('请重新检查。', 'Check again.'));
      request(
        'apply',
        {},
        (receipt) => {
          invalidateGoal(true);
          if (receipt.measured_drives) state.drives = receipt.measured_drives;
          state.recovery = state.groups = state.folders = state.tree = state.dupes = null;
          storagePlan = null;
          request('rules', {}, (fresh) => {
            openRules(fresh);
            modal(
              undo
                ? t('已恢复上一批设置', 'Previous settings restored')
                : t('配置已写入并回读', 'Settings saved and read back'),
              `<p>${num(receipt.count)} ${t('项设置', 'settings')} · ${size(receipt.bytes)} ${t('涉及数据', 'data')}</p>` +
                note(
                  undo
                    ? t(
                        '新位置上的副本及新增文件均已保留，不会自动搬回。',
                        'Copies and new files remain at the new locations.',
                      )
                    : t(
                        '原件仍在原处。请重启相关软件，试存一个文件核对实际路径。',
                        'Originals retained. Restart apps and verify a test save.',
                      ),
                ) +
                (receipt.notified === false
                  ? note(
                      t('环境变更通知未送达，请重新登录。', 'Sign in again to reload the environment.'),
                      true,
                    )
                  : '') +
                receipt.rows
                  .map(
                    (i) => `<div><b>${esc(i.app)}</b>${pathText(undo ? i.source : i.destination)}</div>`,
                  )
                  .join(''),
              btn('close', t('完成', 'Done'), 'check', 'primary'),
            );
          });
        },
        t('正在校验、复制并切换设置，请勿关闭', 'Verifying, copying and switching settings'),
      );
    },
    t('核对文件、目标空间和软件占用', 'Verifying data, free space and apps'),
  );
}
function ruleAction(op, v) {
  const p = storagePlan;
  if (op === 'rulesRefresh') return checkRules();
  if (!p) return;
  if (op === 'rulesEdit') {
    p.initialMake = [...p.make];
    p.edit = true;
    render();
    return;
  }
  if (op === 'rulesCancel') {
    p.dirs = { ...p.rules };
    p.make = new Set(p.initialMake || []);
    p.edit = false;
    render();
    return;
  }
  if (op === 'rulesDrive') {
    for (const k in p.defaults) p.dirs[k] = v + '\\' + p.defaults[k];
    render();
    return;
  }
  if (op === 'rulesPick')
    return request('pick', {}, (d) => {
      p.dirs[v] = d.path;
      render();
    });
  if (op === 'rulesCheck')
    return request('rules', { rules: p.dirs }, (d) => {
      openRules(d);
      storagePlan.make = new Set(p.make);
      for (const row of p.rows)
        if (row.status === 'ready' && !p.selected.has(row.key)) storagePlan.selected.delete(row.key);
      render();
      $('#content').scrollTop = 0;
    });
  if (op === 'rulesExport')
    return request('rules-export', { rules: p.dirs }, (d) =>
      modal(t('已导出目录规范', 'Rules exported'), pathText(d.file)),
    );
  if (op === 'rulesImport')
    return request('rules-import', {}, (d) => {
      openRules(d, true);
      toast(t('仅载入预览，尚未应用。', 'Imported for review only.'));
    });
  if (op === 'rulesFiles')
    return p.files
      ? showRuleFiles(p, p.files)
      : request('rules-downloads', {}, (d) => showRuleFiles(p, d));
  if (op === 'rulesPicked') {
    p.picks = [...document.querySelectorAll('[data-rule-file]:checked')].map((el) => el.dataset.ruleFile);
    if (p.picks.length) p.selected.add('downloads');
    $('#modal').close();
    render();
    return;
  }
  if (op === 'rulesApply' || op === 'rulesUndo') return runRules(p, op === 'rulesUndo');
}
document.addEventListener('input', (e) => {
  const el = e.target,
    d = el.dataset,
    p = storagePlan;
  if (!p) return;
  if (d.rule) p.dirs[d.rule] = el.value;
  if (d.create) p.make[el.checked ? 'add' : 'delete'](d.create);
  if (d.ruleApp) {
    p.selected[el.checked ? 'add' : 'delete'](d.ruleApp);
    if (!el.checked && d.ruleApp === 'downloads') p.picks = [];
    render();
    [...document.querySelectorAll('[data-rule-app]')]
      .find((x) => x.dataset.ruleApp === d.ruleApp)
      ?.focus({ preventScroll: true });
  }
});
