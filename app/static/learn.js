// The learning screen: Brévane's 24 months replayed, one exam and one lesson a month. The server works out every result (app/learning.py).
// Loaded before app.js and drawn by its render(), so it can use its helpers (T, h, S, pct...).
const L = { data: null, at: 0, stop: 3, timer: null, seen: false };
const monthName = (m, opt) => new Date(m + '-15').toLocaleDateString(locale(), opt || { month: 'long', year: 'numeric' });
const share = (n, m) => (m.exam ? n / m.exam : 0);
const points = (x) => (100 * x).toLocaleString(locale(), { maximumFractionDigits: 0 });

async function loadLearning() {
  L.data = await api('/api/learning');
  if (!L.seen && L.data.months.length) { L.seen = true; playLearning(); }
}
function playLearning() {
  clearInterval(L.timer);
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) { L.at = 1e3; L.timer = null; return; }
  L.at = 1;
  L.timer = setInterval(() => {
    if (S.role !== 'learn') return;
    if (L.at < L.data.months.length) L.at += 1; // never past what the server has worked out
    if (L.data.total && L.at >= L.data.total) { clearInterval(L.timer); L.timer = null; }
    render(true);
  }, 260);
}
const LEARN_ACTIONS = {
  replay: () => playLearning(),
  stopat: (d) => { L.stop = Number(d.n); },
};

function learnChart(all, shown) {
  const W = 860, H = 300, left = 44, right = 150, top = 16, bottom = 30, max = 0.8;
  const x = (i) => left + (i * (W - left - right)) / Math.max(1, (L.data.total || all.length) - 1);
  const y = (v) => top + (1 - v / max) * (H - top - bottom);
  const path = (from, value) => shown.slice(from).map((m, i) => `${i ? 'L' : 'M'}${x(i + from).toFixed(1)} ${y(value(m)).toFixed(1)}`).join('');
  const keeps = (m) => share(m.right, m), stopped = (m) => share(m.stopped[L.stop], m);
  const n = shown.length - 1, last = shown[n], apart = n >= L.stop;
  let a = y(keeps(last)), b = y(stopped(last));
  if (apart && Math.abs(a - b) < 32) { const mid = (a + b) / 2, up = a <= b ? 1 : -1; a = mid - 16 * up; b = mid + 16 * up; } // keep the two labels apart
  const label = (yy, v, text, cls) => `<text x="${x(n) + 12}" y="${yy}" class="lab ${cls}"><tspan class="val">${points(v)} %</tspan><tspan x="${x(n) + 12}" dy="15">${text}</tspan></text>`;
  return `<svg class="learn-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${T('Part de bonnes réponses, mois par mois', 'Share of right answers, month by month')}">
    ${[0, 0.25, 0.5, 0.75].map((v) => `<line class="grid" x1="${left}" x2="${W - right}" y1="${y(v)}" y2="${y(v)}"/><text class="tick" x="${left - 8}" y="${y(v) + 4}" text-anchor="end">${points(v)} %</text>`).join('')}
    ${shown.map((m, i) => (i % 6 === 1 ? `<text class="tick" x="${x(i)}" y="${H - 8}" text-anchor="middle">${monthName(m.month, { month: 'short', year: 'numeric' })}</text>` : '')).join('')}
    ${apart ? `<path class="line stopped" d="${path(L.stop, stopped)}"/><circle class="dot-end stopped" cx="${x(n)}" cy="${y(stopped(last))}" r="4.5"/>` : ''}
    <path class="line keeps" d="${path(0, keeps)}"/><circle class="dot-end keeps" cx="${x(n)}" cy="${y(keeps(last))}" r="4.5"/>
    ${label(a, keeps(last), T('continue d’apprendre', 'keeps learning'), 'keeps')}
    ${apart ? label(b, stopped(last), T(`arrêté après ${L.stop} mois`, `stopped after ${plural(L.stop, 'month', 'months')}`), 'stopped') : ''}
    ${L.timer ? '' : shown.map((m, i) => {
      const tx = Math.min(Math.max(x(i) - 92, left), W - right - 60), w = (W - left - right) / shown.length;
      return `<g class="hit" tabindex="0"><rect class="area" x="${x(i) - w / 2}" y="${top}" width="${w}" height="${H - top - bottom}"/><g class="tip"><line x1="${x(i)}" x2="${x(i)}" y1="${top}" y2="${H - bottom}"/>
        <rect x="${tx}" y="${H - bottom - 92}" width="196" height="84" rx="8"/><text x="${tx + 12}" y="${H - bottom - 72}"><tspan class="val">${h(monthName(m.month))}</tspan>
        <tspan x="${tx + 12}" dy="18">${T('Continue', 'Keeps learning')}: ${m.right} / ${m.exam} (${points(keeps(m))} %)</tspan><tspan x="${tx + 12}" dy="16">${T('Arrêté', 'Stopped')}: ${m.stopped[L.stop]} / ${m.exam} (${points(stopped(m))} %)</tspan>
        <tspan x="${tx + 12}" dy="16">${T('Connaissait', 'Knew')} ${m.before.toLocaleString(locale())} ${T('pannes', 'breakdowns')}</tspan></text></g></g>`;
    }).join('')}
  </svg>`;
}

const TRUST = { high: ['Fiabilité haute', 'High reliability', 'ok'], medium: ['Fiabilité moyenne', 'Medium reliability', ''], low: ['Fiabilité basse', 'Low reliability', 'wait'] };
const trustTag = (level) => `<span class="tag ${TRUST[level][2]}">${T(TRUST[level][0], TRUST[level][1])}</span>`;
// Shown next to the suggested parts. The rate is what happened in past exams at this level, not what the model thinks of itself.
function trustLine(x) {
  if (!x || !x.exams) return '';
  const rate = points(x.right / x.exams), exams = x.exams.toLocaleString(locale()), cases = x.cases.toLocaleString(locale());
  return `<div class="trust">${trustTag(x.level)}<p class="hint">${T(`Des propositions de ce niveau contenaient la pièce manquante ${rate} fois sur 100 (${exams} visites passées). Pannes semblables avec pièce : ${cases}.`, `Suggestions at this level held the missing part ${rate} times in 100 (${exams} past visits). Similar breakdowns with a part: ${cases}.`)}</p></div>`;
}
function learnTrust(d) {
  const rate = ([right, exams]) => (exams ? `${points(right / exams)} %` : '');
  return `<section class="stack"><div><h2>${T('Sait-il quand se méfier de lui-même ?', 'Does it know when not to trust itself?')}</h2>
    <p class="hint">${T('Chaque proposition porte un niveau de fiabilité. Il tient sur les six derniers mois, que le modèle n’avait pas vus.', 'Each suggestion carries a level of reliability. It holds in the last six months, which the model had not seen.')}</p></div>
    ${table([T('Niveau', 'Level'), '>' + T('Trouvées avant juin 2026', 'Found before June 2026'), '>' + T('Trouvées de juin à novembre', 'Found June to November'), '>' + T('Visites de juin à novembre', 'Visits June to November')],
      d.trust.map((x) => `<tr><td>${trustTag(x.level)}</td><td class="r">${rate(x.before)}</td><td class="r"><strong>${rate(x.last)}</strong></td><td class="r">${x.last[1].toLocaleString(locale())}</td></tr>`))}</section>`;
}

const guessList = (refs, part) => (refs.length ? refs.map((r) => `<span class="guess${r === part ? ' hit' : ''}">${r === part ? '✓ ' : ''}${h(partName(nameOf(r)))} <small>${h(r)}</small></span>`).join('') : `<span class="faint">${T('aucune idée', 'no idea yet')}</span>`);
function learnCase(x) {
  return `<article class="card stack"><div class="between"><h3>${h(kindOf(x.kind))} ${h(x.brand)}</h3><span class="tag ${x.right ? 'ok' : 'now'}">${x.right ? T('Trouvée', 'Found') : T('Ratée', 'Missed')}</span></div>
    <p class="quote">« ${h(x.text)} »</p>
    <p>${T('Pièce nécessaire', 'Part it needed')}: <strong>${partLabel(x.part)}</strong></p>
    <div><p class="faint">${T('Propositions du modèle qui apprend', 'Suggested by the one that keeps learning')}</p><div class="guesses">${guessList(x.guesses.map((g) => g.ref), x.part)}</div></div>
    <div><p class="faint">${T('Propositions de celui arrêté après 3 mois', 'Suggested by the one stopped after 3 months')}</p><div class="guesses">${guessList(x.stopped, x.part)}</div></div>
    <p class="faint">${h(x.source)}, ${h(x.id)}</p></article>`;
}
function learnLive(x) {
  return `<article class="card stack"><div class="between"><h3>${h(kindOf(x.kind))} ${h(x.brand)}</h3>${x.forgotten ? `<span class="tag now">${x.failed ? T('Oublié : toujours en panne', 'Forgotten: still broken') : T('Remplacé par la visite de retour', 'Replaced by the return visit')}</span>` : `<span class="faint">${x.back ? `${T('Visite de retour', 'Return visit')}, ` : ''}${h(x.id)}</span>`}</div>
    <p>${code(x.code)}. ${x.parts.length ? `${x.parts.length > 1 ? T('Pièces utilisées', 'Parts used') : T('Pièce utilisée', 'Part used')}: <strong>${x.parts.map(partLabel).join(', ')}</strong>` : T('Aucune pièce nécessaire.', 'No part needed.')}</p>
    <ul class="reasons">${x.learned.map((l) => `<li><b class="w">${pct1(l.before)} → ${pct1(l.after)}</b> ${h(partName(nameOf(l.ref)))}</li>`).join('')}</ul></article>`;
}

function viewLearn() {
  const d = L.data;
  if (d && d.error) return `<div class="desk"><p class="empty">${T('Le calcul a échoué', 'The calculation failed')}: ${h(d.error)}</p></div>`;
  if (!d || !d.months.length || !S.meta) return `<div class="desk">${skeleton(1, 'title')}${skeleton(2, 'tall')}</div>`;
  const shown = d.months.slice(0, Math.max(1, L.at)), now = shown[shown.length - 1], done = shown.length === d.total;
  const six = shown.slice(-6), sum = (f) => six.reduce((a, m) => a + f(m), 0), exam = sum((m) => m.exam);
  const keeps = sum((m) => m.right) / exam, stopped = sum((m) => m.stopped[L.stop]) / exam;
  const loop = [
    [T('Le client décrit la panne', 'The customer describes the fault'), T('Le modèle propose trois pièces.', 'The model suggests three parts.')],
    [T('Le technicien répare', 'The technician fixes it'), T('Il confirme la pièce vraiment utilisée.', 'They confirm the part really used.')],
    [T('Le modèle apprend', 'The model learns'), T('La visite rejoint l’historique, tout de suite.', 'The visit joins the history, at once.')],
    [T('La panne suivante profite', 'The next one benefits'), T('À Paris comme à Lyon.', 'In Paris and in Lyon alike.')],
  ];
  return `<div class="desk">
    <div><h1>${T('Chaque visite le rend meilleur', 'Every visit makes it better')}</h1>
      <p class="lede learn-lede">${T('Nous rejouons les 24 mois de Brévane. Chaque mois, le modèle répond d’abord à des pannes qu’il n’a jamais vues. Ensuite seulement, il apprend ce que les techniciens ont trouvé.', 'We replay Brévane’s 24 months. Each month the model first answers breakdowns it has never seen. Only then does it learn what the technicians found.')}</p></div>
    <ol class="loop">${loop.map(([t, s], i) => `<li class="${L.timer && shown.length % 4 === i ? 'on' : ''}"><strong>${t}</strong><span>${s}</span></li>`).join('')}</ol>
    <section class="card stack">
      <div class="between learn-head"><div><h2>${T('La pièce manquante était-elle parmi nos trois propositions ?', 'Was the missing part among our three suggestions?')}</h2>
        <p class="hint">${T('Visites où le technicien est reparti sans réparer, faute de pièce.', 'Visits where the technician left without fixing it, for lack of a part.')}</p></div>
        <button class="btn small ghost" data-act="replay">${T('Rejouer', 'Replay')}</button></div>
      <div class="three learn-stats"><div><b class="num">${h(monthName(now.month))}</b><span>${T('mois rejoué', 'month replayed')}</span></div>
        <div><b class="num">${now.after.toLocaleString(locale())}</b><span>${T('pannes apprises', 'breakdowns learned')}</span></div>
        <div><b class="num">${pct1(keeps)}</b><span>${shown.length > L.stop ? T(`sur ${six.length} mois, contre ${pct1(stopped)} s’il avait arrêté`, `over ${plural(six.length, 'month', 'months')}, against ${pct1(stopped)} had it stopped`) : T('de pièces trouvées', 'of parts found')}</span></div></div>
      <div class="learn-scroll">${learnChart(d.months, shown)}</div>
      <div class="chips"><span class="as learn-as">${T('Et s’il avait arrêté d’apprendre après', 'What if it had stopped learning after')}</span>${Object.keys(now.stopped).map((k) => `<button class="chip" data-act="stopat" data-n="${k}" aria-pressed="${L.stop === Number(k)}">${T(`${k} mois`, plural(Number(k), 'month', 'months'))}</button>`).join('')}</div>
      <details><summary>${T('Voir les chiffres', 'See the figures')}</summary>${table([T('Mois', 'Month'), '>' + T('Pannes connues avant', 'Breakdowns known before'), '>' + T('Visites de l’examen', 'Visits in the exam'), '>' + T('Continue', 'Keeps learning'), ...Object.keys(now.stopped).map((k) => '>' + T(`Arrêté à ${k}`, `Stopped at ${k}`))],
        shown.map((m) => `<tr><td class="nw">${h(monthName(m.month))}</td><td class="r">${m.before.toLocaleString(locale())}</td><td class="r">${m.exam}</td><td class="r">${points(share(m.right, m))} %</td>${Object.values(m.stopped).map((v) => `<td class="r">${points(share(v, m))} %</td>`).join('')}</tr>`))}</details>
    </section>
    ${done ? `${learnTrust(d)}<section class="stack"><div><h2>${T('Appris aujourd’hui dans l’application', 'Learned today in the app')}</h2><p class="hint">${T('Ce que chaque visite clôturée vient de changer. Si le client dit que c’est toujours en panne, le modèle l’oublie et apprend de la visite qui répare.', 'What each closed visit has just changed. If the customer says it is still broken, the model forgets it and learns from the visit that fixes it.')}</p></div>
      ${d.live.length ? `<div class="two">${d.live.slice().reverse().map(learnLive).join('')}</div>` : `<p class="empty">${T('Clôturez un dépannage côté technicien : il apparaît ici.', 'Close a breakdown on the technician screen and it shows up here.')}</p>`}</section>
    <section class="stack"><div><h2>${T('Des pannes réelles de', 'Real breakdowns from')} ${h(monthName(now.month))}</h2><p class="hint">${T('Choisies : deux qu’il a trouvées et une qu’il a ratée.', 'Picked by us: two it found and one it missed.')}</p></div><div class="two">${now.examples.map(learnCase).join('')}</div></section>` : ''}
    ${scenarios.panel()}
    ${vanKit()}
    <p class="faint foot">${T('Calculé par le serveur à son démarrage, sur les données synthétiques fournies. Le modèle propose, le technicien décide. Deux pannes sur trois ne demandent aucune pièce.', 'Worked out by the server when it starts, on the synthetic data provided. The model suggests, the technician decides. Two breakdowns in three need no part at all.')}</p>
  </div>`;
}
