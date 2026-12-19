'use strict';
function locationCopy(path) {
  return (
    '<div class="row">' +
    pathText(path) +
    btn('rulesCopy', t('复制目标路径', 'Copy path'), 'dup', 'small', path) +
    '</div>'
  );
}
function dockerStep() {
  return t(
    '打开 Docker Desktop 的设置，在资源的高级选项中将磁盘映像位置改到下方目录。完成后回到这里重新检查。',
    'In Docker Desktop, open Settings, Resources, Advanced. Change Disk image location to the folder below and recheck.',
  );
}
function storageHint(n) {
  const text = {
    account: t(
      '保留账号和会话目录，仅处理可核实的工作区。',
      'Account data stays in place. Only verified workspaces are eligible.',
    ),
    chat: t(
      '请在软件中核对存储位置，用自带的迁移功能搬家后再重新检查。',
      'Check the location in the app. Use its migration tool and recheck.',
    ),
    visualstudio: t(
      '在 Git 设置的全局设置里更改默认仓库位置。新建项目的位置可在“选项”的“项目和解决方案”里调整。',
      'Change the default repository location in Git Global Settings. Review Projects and Solutions in Options.',
    ),
    premiere: n.found
      ? t(
          '目标已发现工程文件。请在 Premiere 中打开工程并核对素材链接。',
          'Project file found. Open it in Premiere and check the media links.',
        )
      : t(
          '打开工程，在“文件”的“项目管理器”中选择“收集文件并复制到新位置”。完成后重新检查。',
          'In File, open Project Manager. Collect Files and Copy to New Location, then recheck.',
        ),
    docker: dockerStep(),
    wsl: t(
      '此发行版不支持自动迁移。请先通过 WSL 备份，保留原发行版。',
      'Automatic move unavailable. Back up with WSL and keep this distribution.',
    ),
  }[n.kind];
  return (
    '<div class="location-note"><strong>' +
    esc(n.app) +
    '</strong><p>' +
    esc(text) +
    '</p>' +
    (['visualstudio', 'premiere', 'docker'].includes(n.kind) ? locationCopy(n.path) : pathText(n.path)) +
    '</div>'
  );
}
function storageName(r) {
  if (r.mode === 'wsl') return 'WSL · ' + esc(r.app);
  if (r.field === 'Drafts') return esc(r.app) + t(' 草稿', ' drafts');
  if (r.field === 'git.defaultCloneDirectory') return esc(r.app) + t(' 新克隆仓库', ' new clones');
  if (r.key === 'downloads') return t('Windows 下载', 'Windows Downloads');
  if (['pictures', 'videos', 'music'].includes(r.key)) return t('我的', 'My ') + ruleLabels()[r.key];
  if (r.group === 'apps') return esc(r.app) + t('接收的文件', ' attachments');
  if (r.key === 'codex-work') return t('Codex 日常工作区', 'Codex workspace');
  return esc(r.app.replace(' · Default', '').replace(' · Profile ', t(' · 用户 ', ' · Profile ')));
}
function folderStateLabel(state) {
  if (state === 'missing') return t('未创建', 'Not created');
  if (state === 'present') return t('已存在', 'Exists');
  return t('待核对', 'Not checked');
}
function folderState(state) {
  return (
    '<span class="folder-state ' +
    (state === 'missing' ? 'missing' : '') +
    '">' +
    folderStateLabel(state) +
    '</span>'
  );
}
function isTransfer(r) {
  return ['copy', 'link', 'wsl'].includes(r.mode);
}
function operationBadge(r, selected) {
  if (r.completed === 'migration') return ['complete', t('已迁移', 'Migrated')];
  if (r.completed === 'setting') return ['complete', t('已改保存位置', 'Location updated')];
  if (r.status !== 'ready') return null;
  if (!selected) return ['idle', t('未选择', 'Not selected')];
  if (r.mode === 'docker') return ['plan', t('计划备份', 'Backup planned')];
  return ['plan', isTransfer(r) ? t('计划迁移', 'Move planned') : t('计划改位置', 'Change planned')];
}
function labeledPath(label, path, extra = '') {
  return (
    '<div class="location-line"><span class="location-key">' +
    label +
    '</span>' +
    pathText(path) +
    extra +
    '</div>'
  );
}
function rowPaths(r, selected) {
  const current = r.inherited ? t('未单独指定', 'Not explicitly set') : r.source;
  const target = r.mode === 'docker' ? r.backup : r.destination;
  const same = target === current;
  const show = target && !same && ['ready', 'busy', 'conflict'].includes(r.status);
  const label =
    r.mode === 'docker'
      ? t('备份', 'Backup')
      : selected
        ? t('目标', 'Target')
        : r.status === 'ready'
          ? t('建议', 'Suggested')
          : t('目标', 'Target');
  return (
    (current
      ? labeledPath(
          t('当前', 'Current'),
          current,
          same && r.targetState === 'missing' ? folderState('missing') : '',
        )
      : '') +
    (show ? labeledPath(label, target, folderState(r.targetState)) : '') +
    (r.diskBytes ? '<small>' + size(r.diskBytes) + '</small>' : '')
  );
}
function storageTask(r) {
  if (r.completed === 'migration') return t('已核对当前保存位置', 'Current location verified');
  if (r.completed === 'setting') return t('新文件使用此位置', 'For future saves');
  if (r.status === 'matched') return t('正在使用此位置', 'Already using this location');
  if (r.status === 'conflict')
    return r.targetState === 'present'
      ? t('目标已存在，不覆盖', 'Destination exists. Will not overwrite.')
      : t('位置冲突，已跳过', 'Location conflict. Skipped.');
  if (r.status !== 'ready') return esc(ruleStatus(r) || t('请手动核对', 'Check manually'));
  if (r.mode === 'docker') return t('仅备份，需在 Docker 内搬家', 'Backup only. Move inside Docker.');
  if (r.mode === 'wsl') return t('先备份，再由 WSL 移动磁盘', 'Back up, then move with WSL');
  if (r.reconnect)
    return t('重新使用已核对的缓存，原文件保留', 'Reconnect verified cache. Keep originals.');
  if (r.field === 'Recording') return t('只改新录像的位置', 'Future recordings only');
  if (r.field === 'git.defaultCloneDirectory')
    return t('只改克隆仓库的默认位置', 'Default clone folder only');
  if (r.mode === 'link')
    return t('复制并备份，仍可用原路径打开', 'Copy and back up. Keep original path working.');
  if (r.mode === 'copy') return t('复制文件并更改保存位置', 'Copy files and update location');
  if (r.group === 'projects') return t('只改新项目的位置', 'Set the folder for new projects');
  return t('只改以后保存的位置', 'Change future saves only');
}
function storageRow(p, r) {
  const ready = r.status === 'ready';
  const selected = ready && p.selected.has(r.key);
  const status = operationBadge(r, selected);
  const select = ready
    ? `<input type="checkbox" data-rule-app="${esc(r.key)}" aria-label="${storageName(r)}" ${p.selected.has(r.key) ? 'checked' : ''}>`
    : icon(
        r.completed
          ? 'check'
          : !r.drift && ['matched', 'elsewhere'].includes(r.status)
            ? 'folder'
            : 'info',
        17,
      );
  const pick =
    ready && r.key === 'downloads'
      ? btn(
          'rulesFiles',
          p.picks.length
            ? t('另复制 ', 'Copy ') + p.picks.length + t(' 个旧文件', ' files')
            : t('选择旧文件', 'Choose files'),
          '',
          'text',
        )
      : '';
  const badge =
    r.event === 'new'
      ? t('新发现', 'New')
      : r.event === 'reset'
        ? t('回到系统盘', 'Back on system drive')
        : r.drift
          ? t('保存位置已变化', 'Location changed')
          : '';
  const mute =
    r.family && !['matched', 'elsewhere'].includes(r.status)
      ? btn('rulesMute', t('不再提醒', 'Mute'), '', 'text', r.family)
      : '';
  const state = status ? '<span class="operation-state ' + status[0] + '">' + status[1] + '</span>' : '';
  return (
    '<div class="rule-item" data-location="' +
    esc(r.key) +
    '"><label>' +
    select +
    '<span><strong>' +
    storageName(r) +
    '</strong>' +
    state +
    (badge ? '<small class="event-tag">' + badge + '</small>' : '') +
    '</span></label>' +
    '<div class="rule-location">' +
    rowPaths(r, selected) +
    '</div>' +
    '<div class="rule-state">' +
    storageTask(r) +
    pick +
    mute +
    '</div></div>'
  );
}
function fold(p, key, glyph, label, subtitle, content, count = '') {
  const show = p.expanded.has(key);
  return `<section class="storage-section"><button class="fold-title" aria-expanded="${show}" aria-controls="part-${key}" data-action="rulesFold" data-value="${key}">
    <span class="section-icon">${icon(glyph, 21)}</span><span><strong>${esc(label)}</strong><small>${esc(subtitle)}</small></span>
    ${count ? '<b>' + esc(count) + '</b>' : ''}${icon(show ? 'up' : 'down', 17)}</button>
    <div id="part-${key}" ${show ? '' : 'hidden'}>${content}</div></section>`;
}
function driveLabel(path) {
  return path.slice(0, 1).toUpperCase() + t(' 盘', ':');
}
function canRemember(p) {
  return !!p.profile && !p.baseline && !storageDirty(p) && !p.selected.size && !p.make.size;
}
function storageBanner(p, selected, blocked) {
  const creating = [...p.make];
  const drives = [
    ...new Set(
      [...selected.map((r) => r.destination), ...creating.map((k) => p.rules[k])].map(driveLabel),
    ),
  ];
  const target = drives.length === 1 ? drives[0] : t('其他盘', 'data drives');
  const count = selected.length;
  const wsl = selected.some((r) => r.mode === 'wsl');
  const docker = selected.some((r) => r.mode === 'docker');
  const onlyDocker = docker && count === 1;
  const custom = storageDirty(p);
  const changed = selected.filter((r) => r.event === 'new' || r.event === 'reset');
  const guided = changed.length && !wsl && !docker;
  const busy = [
    ...new Set(
      p.rows
        .filter((r) => r.status === 'busy')
        .map((r) => (r.key === 'npm' ? 'Node.js' : r.app.split(' · ')[0])),
    ),
  ];
  const done = p.rows.filter((r) => !r.drift && ['matched', 'elsewhere'].includes(r.status));
  const placed = [...new Set(done.map((r) => driveLabel(r.source)))];
  const dataDrive = placed.length === 1 ? placed[0] : t('数据盘', 'data drives');
  const available = p.rows.some((r) => r.status === 'ready' && r.optional);
  const title = blocked
    ? t('上次优化未完成', 'Last change interrupted')
    : onlyDocker
      ? t('先备份 Docker 磁盘', 'Back up Docker first')
      : wsl
        ? t('备份并迁移 WSL', 'Back up and move WSL')
        : count
          ? guided
            ? t('有 ', '') + num(changed.length) + t(' 个保存位置需要调整', ' locations to adjust')
            : selected.every(isTransfer)
              ? t('计划迁移 ', 'Move ') + num(count) + t(' 个文件夹到 ', ' folders to ') + target
              : t('让新文件优先存到 ', 'Save new files on ') + target
          : creating.length
            ? t('在 ', 'Set up folders on ') + target + t(' 准备常用文件夹', '')
            : custom
              ? t('保存你的文件夹设置', 'Save your folders')
              : p.rows.some((r) => r.status === 'ready' && !r.optional)
                ? t('还没有选择要调整的项目', 'Nothing selected')
                : done.length
                  ? num(done.length) + t(' 个位置已在 ', ' locations on ') + dataDrive
                  : busy.length
                    ? t('退出相关软件后再检查', 'Close open apps and check again')
                    : t('目前没有需要自动调整的项目', 'No automatic changes needed');
  const text =
    !blocked && canRemember(p)
      ? t(
          '下次打开时检查新位置和被改回的设置。本次不改软件。',
          'Check new and reset locations next time. No app changes.',
        )
      : blocked
        ? t(
            '请先撤销未完成的操作，原件和副本都会保留。',
            'Undo the interrupted batch first. Copies are retained.',
          )
        : docker || wsl
          ? t('已选 ', 'Selected ') +
            num(count) +
            t(' 项。', ' operations. ') +
            (wsl ? t('WSL 将移动活动磁盘。', 'WSL moves its disk. ') : '') +
            (docker ? t('Docker 只备份。', 'Docker backup only.') : '')
          : count
            ? t('已选 ', 'Selected ') +
              num(count) +
              t(' 项。保留原件，本次不腾出空间。', ' settings. Originals stay. No space is freed now.')
            : creating.length
              ? t(
                  '只创建文件夹，不移动已有文件。',
                  'Only creates folders. Existing files stay in place.',
                )
              : custom
                ? t(
                    '保存位置与偏好，不更改软件设置。',
                    'Save folders and preferences without changing apps.',
                  )
                : busy.length
                  ? busy.slice(0, 3).join('、') +
                    t(' 正在运行，已跳过。退出后可重新检查。', ' in use. Close and recheck.')
                  : available
                    ? t(
                        '如需搬家，请在下方选择个人文件夹。',
                        'Choose personal folders below to relocate them.',
                      )
                    : t('本次检查未修改任何文件。', 'No files were changed.');
  const reasons = ['new', 'reset']
    .map((key) => {
      const labels = changed
        .filter((r) => r.event === key)
        .map((r) => {
          const app = r.app.split(' · ')[0];
          if (r.group === 'downloads') return app + t(' 下载', ' downloads');
          if (r.group === 'cache') return app + t(' 缓存', ' cache');
          if (r.group === 'models') return app + t(' 模型', ' models');
          return app;
        });
      const names = [...new Set(labels)].slice(0, 2).join(t('、', ', '));
      if (!names) return '';
      return key === 'new'
        ? t('新发现 ', 'Found ') + names
        : names + t(' 改回了系统盘', ' reverted to the system drive');
    })
    .filter(Boolean)
    .join(t('，', ', '));
  const action = blocked
    ? btn('rulesUndo', t('撤销上次操作', 'Undo last change'), 'recover', 'primary')
    : canRemember(p)
      ? btn('rulesRemember', t('记住当前规范', 'Remember rules'), '', 'primary')
      : count || creating.length || custom
        ? btn(
            'rulesApply',
            onlyDocker
              ? t('备份 Docker', 'Back up Docker')
              : count
                ? guided
                  ? t('按规范优化', 'Apply rules')
                  : t('一键优化', 'Optimize')
                : creating.length
                  ? t('创建文件夹', 'Create folders')
                  : t('保存位置', 'Save locations'),
            '',
            'primary',
          )
        : btn('rulesRefresh', t('重新检查', 'Check again'), 'refresh', 'primary');
  const capacity = [p.system, ...p.drives]
    .filter(Boolean)
    .slice(0, 3)
    .map((v) => '<span>' + driveLabel(v.drive) + t(' 可用 ', ' free ') + size(v.free) + '</span>')
    .join('');
  return `<section class="storage-hero"><div><div class="space-line">${icon('disk', 17)}${capacity}</div>
    <h1>${esc(title)}</h1><p>${esc(guided ? reasons + t('。已选 ', ' · ') + num(count) + t(' 项，原件保留。', ' selected. Originals kept.') : text)}</p></div>
    <div class="hero-action">${action}${!blocked && (count || creating.length || custom || canRemember(p)) ? '<small>' + t('确认后才会执行', 'Confirmation required') + '</small>' : ''}</div></section>`;
}
function ruleView() {
  const p = storagePlan;
  const retry = btn('rulesRefresh', t('重新检查', 'Recheck'), 'refresh', 'ghost');
  const edit = btn('rulesEdit', t('更改位置', 'Change folders'), 'folder', 'ghost');
  if (!p) return panel(row('<h2>' + t('检查本机的保存位置', 'Check save locations') + '</h2>', retry));
  const last = p.last,
    blocked = last && last.status !== 'applied';
  const recordOnly = last && !blocked && last.count === 0;
  const undo = last
    ? panel(
        row(
          '<div><h3>' +
            (blocked
              ? t('上次操作未完成', 'Interrupted batch')
              : recordOnly
                ? last.folderCount
                  ? t('上次仅准备了文件夹', 'Folders prepared only')
                  : t('上次仅保存了规范', 'Preferences saved only')
                : t('上次优化', 'Last change')) +
            '</h3><p>' +
            esc(new Date(last.created * 1000).toLocaleString()) +
            ' · ' +
            (recordOnly
              ? last.folderCount
                ? t('未迁移文件', 'No files moved')
                : t('未创建文件夹，未迁移文件', 'No folders created or files moved')
              : num(last.count) + t(' 项', ' settings')) +
            '</p></div>',
          p.originals?.some((i) => i.batch === last.batch && i.state !== 'retained')
            ? esc(t('请先恢复原件，再撤销设置', 'Restore originals before undoing settings'))
            : btn('rulesUndo', t('撤销上次操作', 'Undo last change'), 'recover', 'small'),
        ) + originalActions(p),
      )
    : '';
  const wrap = (html) => '<div class="storage-home" data-storage-home>' + html + '</div>';
  if (!p.drives.length)
    return wrap(
      undo +
        panel(
          row(
            '<div><h2>' +
              t('需要另一个本地磁盘', 'Another local drive is needed') +
              '</h2><p>' +
              t(
                '没有找到可用的 NTFS 数据盘，所有文件保持原位。',
                'No NTFS data drive found. No files changed.',
              ) +
              '</p></div>',
            retry,
          ),
        ),
    );
  if (p.edit) return wrap(panel(ruleEditor(p)));
  if (p.invalid)
    return wrap(
      undo +
        panel(
          row(note(t('已保存的位置不可用，请重新选择。', 'Saved folders are unavailable.'), true), edit),
        ),
    );
  const ready = p.rows.filter((r) => r.status === 'ready');
  const selected = ready.filter((r) => p.selected.has(r.key));
  const extra = (r) => ['projects', 'creative', 'virtual'].includes(r.group);
  const personal = ready.filter((r) => r.optional && !extra(r));
  const work = ready.filter((r) => r.optional && extra(r));
  const automatic = ready.filter((r) => !r.optional);
  const busy = p.rows.filter((r) => r.status === 'busy');
  const skipped = p.rows.filter(
    (r) =>
      (r.drift && r.status === 'elsewhere') ||
      !['ready', 'busy', 'matched', 'elsewhere'].includes(r.status),
  );
  const done = p.rows.filter((r) => !r.drift && ['matched', 'elsewhere'].includes(r.status));
  const migrated = done.filter((r) => r.completed === 'migration');
  const inUse = done.filter((r) => r.completed !== 'migration');
  const list = (rows) => rows.map((r) => storageRow(p, r)).join('');
  const targetSummary = (rows) => {
    const count = new Set(
      rows
        .filter((r) => r.targetState === 'missing')
        .map((r) => (r.mode === 'docker' ? r.backup : r.destination)),
    ).size;
    return count ? ' · ' + num(count) + t(' 个目标未创建', ' targets not created') : '';
  };
  const headline = (rows, label) =>
    rows.some((r) => r.event === 'new')
      ? t('新发现 · ', 'Detected · ') + label
      : rows.some((r) => r.event === 'reset')
        ? t('已变化 · ', 'Changed · ') + label
        : label;
  const names = (rows) =>
    [
      ...new Set(
        rows.map((r) => {
          const app = r.app.split(' · ')[0];
          if (r.key === 'downloads') return t('Windows 下载', 'Windows Downloads');
          if (r.group === 'apps') return app + t(' 接收文件', ' attachments');
          if (['pictures', 'music', 'videos'].includes(r.key)) return ruleLabels()[r.key];
          if (r.group === 'cache') return app + t(' 缓存', ' cache');
          if (r.group === 'models') return app + t(' 模型', ' models');
          if (r.group === 'downloads') return app + t(' 下载', ' downloads');
          if (r.field === 'git.defaultCloneDirectory') return app + t(' 新克隆仓库', ' clones');
          if (r.field === 'Recording') return app + t(' 录像', ' recordings');
          if (r.field === 'Drafts') return app + t(' 草稿', ' drafts');
          if (r.mode === 'wsl') return 'WSL · ' + app;
          if (r.mode === 'docker' && r.status === 'ready') return t('Docker 备份', 'Docker backup');
          if (r.group === 'projects')
            return (
              app +
              (r.mode === 'link' ? t(' 已有项目', ' existing projects') : t(' 新项目', ' projects'))
            );
          return app;
        }),
      ),
    ].join(t('、', ', '));
  const chosen = (rows) =>
    t('已选 ', 'Selected ') + num(rows.filter((r) => p.selected.has(r.key)).length) + t(' 项', '');
  const make = [...p.make];
  const setup = make.length
    ? '<div class="make-list">' +
      make
        .map((k) => labeledPath(ruleLabels()[k], p.rules[k], folderState(folderStatus(p, k))))
        .join('') +
      '</div>'
    : '';
  const notes = (p.notes || []).map(storageHint).join('');
  const docker = p.docker;
  const followUp = docker
    ? panel(
        '<h3>Docker Desktop</h3><p>' +
          esc(
            docker.evidence === 'located'
              ? t(
                  '新位置已发现磁盘文件，请在 Docker 中确认容器、镜像和卷。',
                  'Disk found at new location. Verify containers, images and volumes.',
                )
              : docker.evidence === 'prepared'
                ? dockerStep()
                : t('请先核对 Docker 备份及磁盘位置。', 'Check the Docker backup and location.'),
          ) +
          '</p>' +
          locationCopy(docker.destination),
      )
    : '';
  return wrap(
    storageBanner(p, selected, blocked) +
      (!blocked ? followUp : '') +
      (!blocked
        ? '<div class="plan-title"><h2>' +
          t('本次安排', 'Plan') +
          '</h2><div class="actions">' +
          (p.profile ? btn('rulesPrefs', t('存储偏好', 'Preferences'), 'settings', 'ghost') : '') +
          edit +
          (selected.length || p.make.size || storageDirty(p) || canRemember(p) ? retry : '') +
          '</div></div>'
        : '') +
      (!blocked ? profileLine(p) : '') +
      (p.events?.missing
        ? note(
            num(p.events.missing) +
              t(
                ' 项曾经管理的位置未找到，请核对软件是否仍在使用。',
                ' managed locations missing. Check if the apps are still installed.',
              ),
            true,
          )
        : '') +
      (p.events?.review
        ? note(
            num(p.events.review) +
              t(
                ' 项位置暂时无法核实，已保留现状。',
                ' locations could not be verified. Nothing will be moved.',
              ),
            true,
          )
        : '') +
      (!blocked
        ? '<div class="plan-list">' +
          (automatic.length || make.length
            ? fold(
                p,
                'auto',
                'check',
                automatic.length
                  ? t('自动调整保存位置', 'Automatic changes')
                  : t('准备常用文件夹', 'Prepare folders'),
                [
                  names(automatic) + targetSummary(automatic),
                  make.length
                    ? t('准备文件夹 · ', 'Prepare folders · ') +
                      [...p.make].map((k) => ruleLabels()[k]).join(t('、', ', '))
                    : '',
                ]
                  .filter(Boolean)
                  .join('　'),
                list(automatic) + setup,
                automatic.length ? chosen(automatic) : '',
              )
            : '') +
          (work.length
            ? fold(
                p,
                'work',
                'folder',
                headline(work, t('已有项目与大型数据', 'Projects and large data')),
                names(work) + targetSummary(work),
                '<p class="consent-note">' +
                  t(
                    '仅处理你勾选的内容。请先保存工作并退出相关软件。',
                    'Only selected items. Save work and close affected apps first.',
                  ) +
                  '</p>' +
                  list(work),
                chosen(work),
              )
            : '') +
          (personal.length
            ? fold(
                p,
                'personal',
                'shield',
                personal.some((r) => p.selected.has(r.key))
                  ? t('个人文件，按需迁移', 'Personal folders · optional')
                  : headline(personal, t('个人文件，默认不动', 'Personal files · opt in')),
                names(personal) + targetSummary(personal),
                '<p class="consent-note">' +
                  t(
                    '勾选并确认后才会创建目标文件夹、复制文件，原件保留。',
                    'Only confirmed selections create folders and copy files. Originals stay in place.',
                  ) +
                  (personal.some((r) => r.group === 'apps')
                    ? t(
                        '聊天软件只复制接收的文件。',
                        ' Only received attachments are copied from chat apps.',
                      )
                    : '') +
                  '</p>' +
                  list(personal),
                chosen(personal),
              )
            : '') +
          (busy.length
            ? fold(
                p,
                'busy',
                'moon',
                headline(busy, t('使用中，已跳过', 'In use · skipped')),
                t('退出后重新检查 · ', 'Close and recheck · ') + names(busy),
                list(busy),
                num(busy.length),
              )
            : '') +
          (skipped.length || notes
            ? fold(
                p,
                'manual',
                'info',
                headline(skipped, t('需要在软件中核对', 'Review in app')),
                [
                  names(skipped),
                  ...(p.notes || []).map(
                    (n) =>
                      n.app + (n.kind === 'account' ? t(' 账号与会话', ' account and sessions') : ''),
                  ),
                ]
                  .filter(Boolean)
                  .join('、'),
                list(skipped) + notes,
              )
            : '') +
          (migrated.length
            ? fold(
                p,
                'migrated',
                'check',
                t('已完成迁移', 'Completed moves'),
                names(migrated),
                list(migrated),
                num(migrated.length),
              )
            : '') +
          (inUse.length
            ? fold(
                p,
                'done',
                'disk',
                t('已在使用的位置', 'Locations in use'),
                names(inUse),
                list(inUse),
                num(inUse.length),
              )
            : '') +
          '</div>' +
          (p.profile &&
          !canRemember(p) &&
          (!p.baseline || storageDirty(p)) &&
          (selected.length || p.make.size) > 0
            ? '<div class="profile-save">' +
              btn('rulesRemember', t('只记住规范，不调整软件', 'Save rules only'), '', 'text') +
              '</div>'
            : '') +
          undo
        : ''),
  );
}
