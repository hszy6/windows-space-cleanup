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
    pictures: t('图片', 'Pictures'),
    music: t('音乐', 'Music'),
    videos: t('视频', 'Videos'),
  };
}
function ruleStatus(r) {
  return {
    busy:
      r.key === 'npm'
        ? t('检测到 Node.js，无法确认缓存空闲，已跳过', 'Node.js detected. Cache may be in use.')
        : r.mode === 'wsl'
          ? t('请先停止此发行版，再检查', 'Stop this distribution and recheck')
          : t('请先完全退出软件，再检查', 'Close the app and recheck'),
    'project-review': t(
      '含版本库或私密配置，请用开发工具迁移',
      'Repository or private settings. Relocate in your IDE.',
    ),
    'draft-review': t(
      '未识别草稿格式，请在软件里更改位置',
      'Unknown draft format. Set the location in the app.',
    ),
    'disk-review': t('无法确认离线状态或磁盘格式，已跳过', 'Offline status or disk layout unconfirmed'),
    custom: t('软件另有存储设置，请在软件内核对', 'Check the storage setting in the app'),
    mixed: t('检测到自定义 Gradle 配置，保留原位', 'Custom Gradle files, skipped'),
    managed: t('由管理策略控制', 'Managed by policy'),
    matched: t('位置相符', 'Matches'),
    elsewhere: t('已在其他盘，保持现状', 'Already on a data drive'),
    review: t('位置、配置或占用无法核实，已跳过', 'Unverified, skipped'),
    ready:
      r.mode === 'copy'
        ? t('校验并复制已有数据，再改设置', 'Verify, copy and switch')
        : t('仅修改保存位置', 'Update location'),
  }[r.status];
}
function openRules(d, edit = false, previous = null) {
  d.rows = d.rows.filter((r) => !r.skip);
  if (previous && d.revision !== previous.revision) previous = null;
  const make = d.saved
    ? []
    : ['projects', 'workspace'].filter(
        (k) => !d.existing?.includes(k) && !d.rows.some((r) => r.group === k && r.mode === 'link'),
      );
  const named = d.focus?.length;
  const selected = new Set(
    d.rows
      .filter((r) => r.status === 'ready' && !r.optional && (!named || d.focus.includes(r.group)))
      .map((r) => r.key),
  );
  if (previous) {
    for (const row of d.rows) {
      const old = previous.rows.find((x) => x.key === row.key);
      if (!old || old.status !== 'ready' || row.status !== 'ready') continue;
      if (!previous.selected.has(row.key) && !named) selected.delete(row.key);
      else if (
        row.optional &&
        previous.selected.has(row.key) &&
        !named &&
        old.source === row.source &&
        old.destination === row.destination
      )
        selected.add(row.key);
    }
  }
  if (d.startup !== undefined) state.storageStatus = d.startup;
  storagePlan = {
    ...d,
    edit,
    explicit: previous?.explicit || edit,
    dirs: { ...d.rules },
    make: new Set(
      [...(previous && (previous.edit || previous.explicit) ? previous.make : make)].filter(
        (k) =>
          (!named || d.focus.includes(k)) && (!d.profile?.groups.length || d.profile.groups.includes(k)),
      ),
    ),
    selected,
    expanded: new Set(previous?.expanded),
    picks: [],
    files: null,
  };
  render();
}
function checkRules(rules, first = false) {
  return request(
    'rules',
    rules ? { rules, profile: storagePlan?.profile, revision: storagePlan?.revision } : {},
    (d) => {
      if (first && d.appearance) {
        state.theme = d.appearance.theme;
        state.lang = d.appearance.language;
      }
      openRules(d, false, storagePlan);
      if (first) host.postMessage({ op: 'ready' });
    },
    t('核对软件的存储设置', 'Checking storage settings'),
  );
}
function folderStatus(p, key) {
  if (!p.existing || p.invalid || p.dirs[key] !== p.rules[key]) return 'unknown';
  return p.existing.includes(key) ? 'present' : 'missing';
}
function ruleEditor(p) {
  const names = ruleLabels();
  return `<div class="rule-edit"><div class="row"><h2>${t('选择保存位置', 'Folders')}</h2><div class="actions">
 ${btn('rulesImport', t('导入', 'Import'), 'folder', 'small')}${btn('rulesExport', t('导出', 'Export'), 'export', 'small')}
 </div></div>
 <p>${t('勾选可单独创建文件夹。迁移个人文件时请在首页选择，无需提前创建。', 'Select folders to create separately. For personal moves, choose the folders on Home and let the app create them.')}</p>
 <div class="rule-drives">${p.drives.map((v) => btn('rulesDrive', t('套用 ', 'Use ') + volumeName(v.drive) + ' · ' + size(v.free), 'disk', 'small', v.drive)).join('')}</div>
 <div class="rule-inputs">${Object.keys(names)
   .map(
     (
       k,
     ) => `<div><label><input type="checkbox" data-create="${k}" ${p.make.has(k) ? 'checked' : ''}>${names[k]}<span data-folder-check="${k}">${folderState(folderStatus(p, k))}</span></label>
 <div class="pathpick"><input spellcheck="false" aria-label="${names[k]}" data-rule="${k}" value="${esc(p.dirs[k])}">${btn('rulesPick', t('浏览', 'Browse'), 'folder', 'small', k)}</div></div>`,
   )
   .join('')}</div>
 <div class="actions">${btn('rulesCancel', t('取消', 'Cancel'), '', 'ghost')}${btn('rulesCheck', t('查看方案', 'Review changes'), 'check', 'primary')}</div></div>`;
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
function runRules(p, undo, remember = false) {
  const q = undo
    ? { verb: 'undo-rules', batch: p.last.batch }
    : {
        verb: 'apply-rules',
        rules: p.rules,
        profile: p.profile,
        revision: p.revision,
        remember,
        folders: remember ? [] : [...p.make],
        keys: remember ? [] : [...p.selected],
        files: !remember && p.selected.has('downloads') ? p.picks : [],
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
          render();
          request('rules', {}, (fresh) => {
            openRules(fresh);
            if (!undo && !receipt.rows.length) {
              const folders = receipt.folders || [];
              return modal(
                folders.length
                  ? t('已准备文件夹', 'Folders prepared')
                  : t('已记住存储规范', 'Storage preferences saved'),
                '<p>' +
                  (folders.length
                    ? t('仅准备了以下目录，未迁移文件。', 'Folders prepared. No files moved.')
                    : t(
                        '仅保存了设置，未创建文件夹或迁移文件。',
                        'Preferences saved. No folders created or files moved.',
                      )) +
                  '</p>' +
                  folders
                    .map((k) =>
                      labeledPath(
                        ruleLabels()[k],
                        receipt.rules[k],
                        folderState(folderStatus(storagePlan, k)),
                      ),
                    )
                    .join(''),
                btn('close', t('完成', 'Done'), 'check', 'primary'),
              );
            }
            const complete = (i) =>
              !undo &&
              receipt.batch === fresh.last?.batch &&
              fresh.rows.some((r) => r.key === i.key && r.completed === 'migration');
            const needsReview = !undo && receipt.rows.some((i) => isTransfer(i) && !complete(i));
            if (receipt.rows.some(complete)) {
              storagePlan.expanded.add('migrated');
              render();
            }
            const docker = receipt.rows.find((i) => i.mode === 'docker');
            const hasWsl = receipt.rows.some((i) => i.mode === 'wsl');
            const onlyDocker = docker && receipt.rows.length === 1;
            modal(
              undo
                ? onlyDocker
                  ? t('已撤销本批记录，Docker 备份保留', 'Batch undone. Docker backup retained.')
                  : t('已撤销上次优化', 'Previous settings restored')
                : onlyDocker
                  ? t('Docker 已备份，尚未搬家', 'Docker backed up. Move still pending.')
                  : needsReview
                    ? t('请复查迁移结果', 'Review the move')
                    : receipt.rows.every(complete)
                      ? t('已完成迁移', 'Move complete')
                      : t('已完成所选操作', 'Selected operations complete'),
              `<p>${num(receipt.count)} ${t('项操作', 'operations')} · ${size(receipt.bytes)} ${t('涉及数据', 'data')}</p>` +
                (onlyDocker
                  ? ''
                  : note(
                      undo
                        ? t(
                            '已恢复设置。请核对原路径和新位置，备份不会自动清除。',
                            'Settings restored. Check both locations. Backups kept.',
                          )
                        : t(
                            '请重新打开相关软件，试存一个文件确认新位置。',
                            'Restart apps and verify a test save.',
                          ),
                    )) +
                (hasWsl
                  ? note(
                      t(
                        'WSL 登记位置和磁盘内容已核对。请启动发行版检查工作环境。',
                        'WSL path and disk verified. Start the distribution to check your environment.',
                      ),
                    )
                  : '') +
                (docker
                  ? note(
                      undo
                        ? t(
                            'Docker 的备份和软件内的设置保持不变。',
                            'Docker backups and settings remain unchanged.',
                          )
                        : dockerStep(),
                    )
                  : '') +
                (receipt.notified === false
                  ? note(
                      t('环境变更通知未送达，请重新登录。', 'Sign in again to reload the environment.'),
                      true,
                    )
                  : '') +
                receipt.rows
                  .map(
                    (i) =>
                      `<div><b>${storageName(i)}</b>${!undo && isTransfer(i) ? (complete(i) ? '<span class="operation-state complete">' + t('已迁移', 'Migrated') + '</span>' : '<span class="folder-state missing">' + t('待核对', 'Review') + '</span>') : ''}${i.mode === 'docker' ? '' : pathText(undo ? i.source : i.destination)}${i.backup ? '<small>' + t('备份', 'Backup') + '</small>' + pathText(i.backup) : ''}${!undo && i.mode === 'docker' ? locationCopy(i.destination) : ''}</div>`,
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
function originalActions(p) {
  return (p.originals || [])
    .map((item, index) => {
      const r = p.rows.find((r) => r.key === item.key);
      const restore = item.state !== 'retained';
      if (!restore && (!r || r.completed !== 'migration' || storageDirty(p))) return '';
      const label = r ? storageName(r) : esc(item.key);
      const status = !restore
        ? t('原件保留，确认新位置可用后再释放', 'Originals retained. Check the new folder first.')
        : item.state === 'released'
          ? t('已释放，独立备份保留', 'Space reclaimed. Backup retained.')
          : t('上次未完成，可从备份补回', 'Interrupted. Restore from backup.');
      return row(
        '<div><b>' + label + '</b><p>' + status + '</p></div>',
        btn(
          'rulesOriginal',
          restore ? t('恢复原件', 'Restore originals') : t('核对并释放原件', 'Review and reclaim'),
          restore ? 'recover' : 'check',
          'small',
          String(index),
        ),
      );
    })
    .join('');
}
function runOriginal(p, index) {
  const item = p.originals?.[index];
  if (!item) return;
  const restore = item.state !== 'retained';
  const verb = restore ? 'restore-originals' : 'release-originals';
  request(
    'preview',
    { verb, key: item.key, batch: item.batch },
    (plan) => {
      if (!plan.canApply) return error(t('请重新核对。', 'Check again.'));
      request(
        'apply',
        {},
        (d) => {
          invalidateGoal(true);
          state.drives = d.measured_drives;
          state.tree = state.dupes = state.recovery = state.folders = state.groups = null;
          request('rules', {}, (fresh) => {
            openRules(fresh);
            modal(
              restore
                ? t('已恢复原件', 'Originals restored')
                : t('原件已安全转存', 'Originals backed up'),
              '<p>' +
                num(d.count) +
                t(' 个文件 · 源盘可用空间变化 ', ' files · Change in free space ') +
                (d.delta < 0 ? '−' : '+') +
                size(Math.abs(d.delta)) +
                '</p>' +
                note(
                  restore
                    ? t(
                        '当前保存位置不变。需要时可再撤销设置。',
                        'Storage location unchanged. You can now undo the settings.',
                      )
                    : t(
                        '可在上次优化中恢复原件。备份不会自动清除。',
                        'Restore from Last change. Backups are kept.',
                      ),
                ) +
                labeledPath(t('备份', 'Backup'), d.backup, ''),
              btn('close', t('完成', 'Done'), 'check', 'primary'),
            );
          });
        },
        t('正在逐个核对文件', 'Verifying files'),
      );
    },
    t('核对原件、备份和可用空间', 'Checking originals, backup and available space'),
  );
}
function ruleAction(op, v) {
  const p = storagePlan;
  if (op === 'rulesOriginal' && p) return runOriginal(p, v);
  if (op === 'rulesRefresh') return checkRules(p?.explicit && !p.invalid ? p.rules : null);
  if (!p) return;
  if (
    [
      'rulesPrefs',
      'rulesDiscard',
      'rulesRemember',
      'rulesAddPref',
      'rulesRemovePref',
      'rulesPreset',
      'rulesReview',
      'rulesMute',
    ].includes(op)
  )
    return preferenceAction(op, v, p);
  if (op === 'rulesCopy')
    return request('copy-location', { path: v }, () => toast(t('已复制目标路径', 'Location copied')));
  if (op === 'rulesEdit') {
    p.initialMake = [...p.make];
    p.edit = true;
    render();
    $('#content').scrollTop = 0;
    return;
  }
  if (op === 'rulesCancel') {
    p.dirs = { ...p.rules };
    p.make = new Set(p.initialMake || []);
    p.edit = false;
    render();
    $('#content').scrollTop = 0;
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
    return request('rules', { rules: p.dirs, profile: p.profile, revision: p.revision }, (d) => {
      openRules(d, false, p);
      storagePlan.explicit = true;
      render();
      $('#content').scrollTop = 0;
    });
  if (op === 'rulesExport')
    return request('rules-export', { rules: p.dirs }, (d) =>
      modal(t('已导出目录规范', 'Rules exported'), pathText(d.file)),
    );
  if (op === 'rulesImport')
    return request('rules-import', {}, (d) => {
      p.dirs = { ...d.rules };
      render();
      toast(t('仅载入预览，尚未应用。', 'Imported for review only.'));
    });
  if (op === 'rulesFiles')
    return p.files
      ? showRuleFiles(p, p.files)
      : request('rules-downloads', {}, (d) => showRuleFiles(p, d));
  if (op === 'rulesPicked') {
    p.picks = [...document.querySelectorAll('[data-rule-file]:checked')].map(
      (el) => el.dataset.ruleFile,
    );
    if (p.picks.length) p.selected.add('downloads');
    $('#modal').close();
    render();
    return;
  }
  if (op === 'rulesFold') {
    p.expanded[p.expanded.has(v) ? 'delete' : 'add'](v);
    render();
    document
      .querySelector('[data-action=rulesFold][data-value="' + v + '"]')
      ?.focus({ preventScroll: true });
    return;
  }
  if (op === 'rulesApply' || op === 'rulesUndo') return runRules(p, op === 'rulesUndo');
}
document.addEventListener('input', (e) => {
  const el = e.target,
    d = el.dataset,
    p = storagePlan;
  if (!p) return;
  if (d.rule) {
    p.dirs[d.rule] = el.value;
    const status = el.closest('.pathpick').parentElement.querySelector('[data-folder-check]');
    status.innerHTML = folderState(folderStatus(p, d.rule));
  }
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
