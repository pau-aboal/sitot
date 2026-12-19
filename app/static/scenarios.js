// Frozen replay, kept separate from Office's polling and assignment actions.
const scenarios = (() => {
  let controller;
  let data, failed = false, open = false, site = '', mode = 'limit', cap = '5', chosen = null;
  const titles = () => ({
    eco: T('Trajets courts', 'Short routes'),
    proposal: T('Équilibre', 'Balanced'),
    continuity: T('Même technicien', 'Same technician'),
  });
  const km = n => n.toLocaleString(locale(), { maximumFractionDigits: 1 }) + ' km';
  const actions = {
    async compare() {
      open = !open;
      if (!open) { controller?.abort(); return; }
      if (data) return;
      const request = controller = new AbortController();
      const timer = setTimeout(() => request.abort(), 20000);
      failed = false;
      render(true);
      try {
        const response = await fetch('/api/scenarios', {signal: request.signal});
        if (!response.ok) throw Error(response.status);
        const result = await response.json();
        if (controller === request) data = result;
      } catch {
        if (!open || controller !== request) return;
        failed = true;
        open = false;
      } finally { clearTimeout(timer); }
    },
    limit(d) { mode = 'limit'; cap = d.cap; },
    policy(d) { mode = d.mode; },
    region(d) { site = d.site; chosen = null; },
    example(d) { chosen = d.id; },
  };
  function stats(key, plan = data.plans[key]) {
    const routes = plan.filter(r => !site || r.site === site);
    const jobs = {};
    let same = 0, known = 0, specialty = 0;
    for (const route of routes) {
      for (const s of route.stops) {
        if (s.kind !== 'visit') continue;
        const job = data.jobs[s.id];
        if (job.origin) known++;
        if (job.origin === route.tech) same++;
        if (s.specialty) specialty++;
        jobs[s.id] = { route, ...s };
      }
    }
    const distance = Math.round(routes.reduce((n, r) => n + r.km, 0) * 10) / 10;
    return { jobs, distance, same, known, specialty, count: Object.keys(jobs).length };
  }
  function diagram(trip, bounds) {
    const { x, y } = bounds;
    const dots = trip.stops.map(s => [x(s.point[1]), y(s.point[0])]);
    const labels = trip.stops.map((s, i) => {
      if (!i) return '';
      const [a, b] = dots[i];
      const active = s.id === chosen;
      return `<g transform="translate(${a} ${b})"><circle r="${active ? 11 : 8}" fill="${active ? 'var(--ok)' : 'var(--ink)'}" stroke="white" stroke-width="2"/>
        <text fill="white" font-size="10" text-anchor="middle" y="3.5">${s.kind === 'depot' ? 'D' : i}</text></g>`;
    });
    return `<svg viewBox="0 0 280 126" aria-hidden="true"><polyline fill="none" stroke="#899a97" stroke-width="2" points="${dots.map(d => d.join(',')).join(' ')}"/>${labels.join('')}</svg>`;
  }
  function proof(options, ids) {
    const j = data.jobs[chosen];
    const current = options[mode].jobs[chosen];
    const trip = current.route;
    const points = Object.values(options).flatMap(o => o.jobs[chosen].route.stops.map(s => s.point));
    const lat = points.map(p => p[0]), lon = points.map(p => p[1]);
    const mid = v => (Math.min(...v) + Math.max(...v)) / 2;
    const span = v => Math.max(...v) - Math.min(...v);
    const cos = Math.cos(mid(lat) * Math.PI / 180);
    const scale = Math.min(244 / Math.max(.001, span(lon) * cos), 96 / Math.max(.001, span(lat)));
    const bounds = { x: v => 140 + (v - mid(lon)) * cos * scale, y: v => 63 - (v - mid(lat)) * scale };
    const next = ids[(ids.indexOf(chosen) + 1) % ids.length];
    const supply = current.supply;
    const methods = {
      van: T('En véhicule', 'In van'), load: T('À charger au dépôt', 'Load at depot'),
      handoff: T('Transfert au départ', 'Handoff before departure'), pickup: T('Retrait en tournée', 'Pickup en route'),
      transfer: T('Transfert à vérifier', 'Check transfer'), missing: T('Pièce à trouver', 'Find part'),
    };
    return `<div class="compare-proof">
      <div><h3>${h(j.label)}</h3><div class="soft">${j.site} · ${dayName(j.day)} · ${slot(j.slot)}</div>
      <p>${T('Première visite','First visit')} · ${h(data.names[j.origin] || j.origin)}</p>
      <strong>${T('Proposé','Proposed')} · ${h(data.names[trip.tech])}</strong>
      <span class="tag ${j.origin === trip.tech ? 'ok' : ''}">${j.origin === trip.tech ? T('Même technicien','Same technician') : T('Autre technicien','Different technician')}</span>
      ${supply ? `<p>${methods[supply.method]} · ${h(supply.ref)}</p>` : ''}
      <p class="faint">interventions_planifiees.csv · ${h(chosen)} · ${T('ligne','row')} ${j.row}</p>
      ${ids.length > 1 ? `<button class="btn small ghost" data-act="example" data-id="${h(next)}">${T('Autre exemple','Next example')} →</button>` : ''}</div>
      <div class="compare-trip">${diagram(trip, bounds)}<div class="faint">${T('Tournée complète','Full route')} · ${km(trip.km)} · D = ${T('dépôt','depot')}</div></div></div>`;
  }
  function content() {
    const opts = Object.fromEntries(Object.keys(data.plans).map(k => [k, stats(k)]));
    const mix = n => Object.entries(data.plans).flatMap(([key, routes]) =>
      routes.filter(r => data.budgets[n][r.site][r.day] === key));
    opts.limit = stats('limit', mix(cap));
    const examplePlan = stats('limit', mix('5'));
    const base = opts.office, selected = opts[mode];
    const ids = Object.keys(base.jobs).filter(id => {
      const first = data.jobs[id].origin;
      return first && opts.eco.jobs[id].route.tech !== first && opts.continuity.jobs[id].route.tech === first;
    }).sort((a,b) => {
      const rank = id => 2 * (examplePlan.jobs[id].route.tech === data.jobs[id].origin) + Number(!!opts.eco.jobs[id].supply);
      return rank(b) - rank(a) || a.localeCompare(b);
    });
    if (!ids.includes(chosen)) chosen = ids[0];
    const diff = selected.distance - opts.eco.distance;
    const more = selected.same - opts.eco.same;
    const saving = base.distance - selected.distance;
    return `<div class="compare-regions">${['','PARIS','LYON'].map(s => `<button data-act="region" data-site="${s}" aria-pressed="${site === s}">${s || T('Les deux agences','Both sites')}</button>`).join('')}</div>
      <p class="soft">${T('Planning initial', 'Original schedule')} · ${base.count} ${T('visites','visits')} · ${km(base.distance)} · ${base.same}/${base.known} ${T('avec le même technicien','with the same technician')}</p>
      <div class="compare-plans">${Object.entries(titles()).map(([k, title]) => `<button data-act="policy" data-mode="${k}" aria-pressed="${k === mode}">
        ${title}<strong class="num">${km(opts[k].distance)}</strong>
        <span>${opts[k].same}/${base.known} ${T('même technicien','same technician')}</span>
        <span>${opts[k].specialty}/${base.count} ${T('spécialité adaptée','specialty matches')}</span></button>`).join('')}</div>
      <div class="compare-limit"><div><h3>${T('Quel détour accepter pour retrouver le même technicien ?', 'How much farther would you travel to keep the same technician?')}</h3>
        <p class="hint">${T('Plafond par agence par rapport aux trajets courts. Le moteur combine les journées des trois plans.', 'Limit per site above short routes. The engine combines whole days from the three plans.')}</p></div>
        <div class="compare-regions">${Object.keys(data.budgets).map(n => `<button data-act="limit" data-cap="${n}" aria-pressed="${mode==='limit' && cap===n}">+${n}%</button>`).join('')}</div>
      </div>
      ${mode==='limit' ? `<div class="compare-result"><strong>${km(selected.distance)}</strong> · ${selected.same}/${selected.known} ${T('même technicien','same technician')} · ${selected.specialty}/${selected.count} ${T('spécialité adaptée','specialty matches')}</div>` : ''}
      <div aria-live="polite"><strong>${km(saving)} ${T('de moins que le planning initial','less than the original schedule')} (${pct(saving / base.distance)})</strong>
      ${mode !== 'eco' ? `<p>${T('Par rapport aux trajets courts','Compared with short routes')} · ${diff >= 0 ? '+' : ''}${km(diff)} · ${more >= 0 ? '+' : ''}${more} ${T('retours avec le même technicien','return visits with the same technician')}</p>` : ''}</div>
      ${ids.length ? proof(opts, ids) : ''}
      <p class="faint">${T('Simulation du 1 au 5 décembre 2026. Créneaux conservés. Distances estimées à vol d’oiseau × 1,3. Aucune affectation modifiée.', 'Replay of 1–5 December 2026. All slots preserved. Straight-line distance × 1.3, without traffic. Live assignments are unchanged.')}</p>`;
  }
  function panel() {
    return `<section class="card stack compare"><div class="between"><div><h2>${T('Moins de kilomètres ou le même technicien ?', 'Fewer kilometres or the same technician?')}</h2>
      <p class="hint">${T('Comparez la semaine du 1 au 5 décembre sans modifier le planning.', 'Compare 1–5 December without changing the schedule.')}</p></div>
      <button class="btn small" aria-expanded="${open}" data-act="compare">${open ? T('Fermer','Close') : T('Comparer','Compare')}</button></div>
      ${failed ? T('Chargement impossible. Réessayez.', 'Could not load. Try again.') : ''}
      ${open ? data ? content() : T('Calcul des tournées…','Calculating routes…') : ''}</section>`;
  }
  return { actions, panel };
})();
