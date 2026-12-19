// The same profile is reviewed, confirmed and journaled with the selected locations.
function storageDirty(p) {
  return (
    JSON.stringify(p.savedProfile) !== JSON.stringify(p.profile) ||
    (p.explicit && JSON.stringify(p.saved) !== JSON.stringify(p.rules))
  );
}
function appName(p, id) {
  const english = {
    wechat: 'WeChat',
    wecom: 'WeCom',
    jianying: 'Jianying',
    projects: 'Existing projects',
    downloads: 'Windows Downloads',
  };
  return t(p.apps[id], english[id] || ruleLabels()[id] || p.apps[id]);
}
function profileLine(p) {
  if (!p.profile) return '';
  const names = ruleLabels();
  const parts = [];
  if (p.profile.groups.length)
    parts.push(t('只检查 ', 'Include ') + p.profile.groups.map((k) => names[k]).join(t('、', ', ')));
  for (const [key, label] of [
    ['protect', t('保护 ', 'Protected ')],
    ['mute', t('不再提醒 ', 'Muted ')],
  ])
    if (p.profile[key].length)
      parts.push(label + p.profile[key].map((k) => appName(p, k)).join(t('、', ', ')));
  if (!parts.length && !storageDirty(p)) return '';
  return (
    '<div class="storage-profile">' +
    esc(parts.join('　·　')) +
    (storageDirty(p) ? btn('rulesDiscard', t('放弃本次修改', 'Discard edits'), '', 'text') : '') +
    '</div>'
  );
}
function sameGroups(a, b) {
  return a.length === b.length && a.every((x) => b.includes(x));
}
function showProfile(p) {
  const profile = p.profile;
  const scope = Object.keys(p.presets).find((k) => sameGroups(p.presets[k], profile.groups)) || 'custom';
  const options = Object.keys(p.apps)
    .map((k) => '<option value="' + esc(k) + '">' + esc(appName(p, k)) + '</option>')
    .join('');
  p.prefDraft = structuredClone(profile);
  modal(
    t('存储偏好', 'Storage preferences'),
    (state.lang === 'zh'
      ? '<label class="stack">用一句话定规则<input id="pref-text" maxlength="480" placeholder="项目和缓存放 D 盘，微信不要动"></label>'
      : '') +
      '<div class="stack"><strong>' +
      t('平时关注什么', 'What to check') +
      '</strong>' +
      '<div class="actions" id="pref-options">' +
      [
        ['all', t('全部', 'All')],
        ['developer', t('开发', 'Development')],
        ['creator', t('创作', 'Creative')],
      ]
        .map(([id, label]) =>
          btn('rulesPreset', label, '', scope === id ? 'small active-pref' : 'small', id),
        )
        .join('') +
      '</div>' +
      '<p id="pref-groups">' +
      esc(groupText(profile.groups)) +
      '</p></div>' +
      '<div class="stack"><strong>' +
      t('排除软件', 'Exclude apps') +
      '</strong>' +
      '<div class="actions"><select id="pref-app" aria-label="' +
      t('软件', 'App') +
      '">' +
      options +
      '</select>' +
      btn('rulesAddPref', t('保护', 'Protect'), '', 'small', 'protect') +
      btn('rulesAddPref', t('不再提醒', 'Mute'), '', 'small', 'mute') +
      '</div>' +
      '<div class="pref-tags" id="pref-protect"></div><div class="pref-tags" id="pref-mute"></div></div>' +
      '<p>' +
      t(
        '保护或关闭提醒的软件会跳过。查看方案后仍需确认才生效。',
        'Protected and muted apps are skipped. Review and confirm before applying.',
      ) +
      '</p>',
    btn('rulesReview', t('查看方案', 'Review plan'), 'check', 'primary'),
  );
  preferenceTags(p);
}
function groupText(groups) {
  return groups.length
    ? groups.map((k) => ruleLabels()[k]).join(t('、', ', '))
    : t('按已保存的位置检查所有支持的软件', 'Check all supported apps against your locations');
}
function preferenceTags(p) {
  for (const [k, label] of [
    ['protect', t('保护', 'Protected')],
    ['mute', t('不再提醒', 'Muted')],
  ]) {
    const tags = p.prefDraft[k];
    const box = $('#pref-' + k);
    box.hidden = !tags.length;
    box.innerHTML = tags.length
      ? '<small>' +
        label +
        '</small> ' +
        tags
          .map((id) => btn('rulesRemovePref', appName(p, id) + ' ×', '', 'small', k + '|' + id))
          .join('')
      : '';
  }
}
function preferenceAction(op, v, p) {
  if (op === 'rulesPrefs') return showProfile(p);
  if (op === 'rulesDiscard') {
    storagePlan = null;
    render();
    return checkRules(null);
  }
  if (op === 'rulesRemember') return runRules(p, false, true);
  if (op === 'rulesPreset') {
    p.prefDraft.groups = p.presets[v];
    $('#pref-groups').textContent = groupText(p.prefDraft.groups);
    for (const el of document.querySelectorAll('#pref-options button'))
      el.classList.toggle('active-pref', el.dataset.value === v);
    return;
  }
  if (op === 'rulesAddPref') {
    const id = $('#pref-app').value;
    if (!p.prefDraft[v].includes(id)) p.prefDraft[v].push(id);
    return preferenceTags(p);
  }
  if (op === 'rulesRemovePref') {
    const [k, id] = v.split('|');
    p.prefDraft[k] = p.prefDraft[k].filter((i) => i !== id);
    return preferenceTags(p);
  }
  const profile = op === 'rulesMute' ? structuredClone(p.profile) : p.prefDraft;
  const sentence = op === 'rulesReview' ? $('#pref-text')?.value.trim() : null;
  if (op === 'rulesMute') profile.mute.push(v);
  if ($('#modal').open) $('#modal').close();
  request(
    'rules',
    { rules: p.rules, revision: p.revision, profile, ...(sentence ? { sentence } : {}) },
    (d) => {
      openRules(d, false, p);
      storagePlan.explicit = true;
      render();
      $('#content').scrollTop = 0;
    },
  );
}
let dailyCheck = null;
function watchCard() {
  const d = dailyCheck;
  const installed = d && d.status !== 'not_installed';
  const active = d?.status === 'enabled';
  let detail = t(
    '默认关闭。仅在本机提醒，不自动更改设置。',
    'Off by default. Local notifications only.',
  );
  if (installed)
    detail =
      (active ? t('每天 ', 'Daily ') + esc(d.start?.slice(11, 16) || '') : t('已暂停', 'Paused')) +
      (d.current === false
        ? t(
            ' · 任务来自其他版本，请移除后重新开启。',
            ' · Different installation. Remove and re-enable.',
          )
        : '') +
      (d.last
        ? t(' · 上次检查 ', ' · Last checked ') +
          esc(new Date(d.last.time * 1000).toLocaleString()) +
          t('，需核对 ', ' · Review ') +
          num(d.last.count) +
          t(' 项', ' locations')
        : '');
  const control = !d
    ? btn('watch', t('查看状态', 'Status'), '', 'small', 'status')
    : installed
      ? (d.current === false
          ? ''
          : btn(
              'watch',
              active ? t('暂停', 'Pause') : t('恢复', 'Resume'),
              '',
              'small',
              active ? 'pause' : 'resume',
            )) + btn('watch', t('关闭', 'Remove'), '', 'small', 'uninstall')
      : storagePlan?.baseline
        ? '<input id="watch-time" aria-label="' +
          t('每日时间', 'Daily time') +
          '" type="time" value="09:00">' +
          btn('watch', t('开启', 'Enable'), '', 'small', 'install')
        : btn('page', t('先在首页保存规范', 'Save rules on Home'), '', 'small', 'rules');
  return panel(
    row(
      '<div><h3>' + t('每日检查保存位置', 'Daily location check') + '</h3><p>' + detail + '</p></div>',
      '<div class="actions">' + control + '</div>',
    ),
  );
}
function changeWatch(verb) {
  const at = $('#watch-time')?.value || '09:00';
  return request(
    'storage-watch',
    { verb, at },
    (d) => {
      dailyCheck = d;
      render();
    },
    t('核对本机检查任务', 'Checking local task'),
  );
}
