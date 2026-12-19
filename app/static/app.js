// Sitôt: the three screens. Plain JavaScript, no build step. Every number shown comes from the server.
const S = {
  lang: localStorage.getItem('lang') || ((navigator.language || 'fr').toLowerCase().startsWith('fr') ? 'fr' : 'en'),
  role: (location.hash || '#customer').slice(1), meta: null,
  examples: [], found: [], customer: null, mine: null, form: newForm(),
  office: null, pick: null, techs: [], tech: null, day: [], open: null, leaving: null, closing: null, result: null,
  known: {}, quiet: true, offline: false, tab: 'plan', vq: '', vsite: null, vtab: null, vopen: null, more: null, late: null, ptab: null, mtab: null, steps: false, call: null,
};
function newForm() { return { step: 1, machine: null, code: null, text: '', guess: undefined, priority: null, days: [], slots: [] }; }

const T = (fr, en) => (S.lang === 'fr' ? fr : en);
const h = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const api = (path, body) => fetch(path, body ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) } : {}).then((r) => { S.offline = false; return r.json(); }, (e) => { S.offline = true; throw e; });
const locale = () => (S.lang === 'fr' ? 'fr-FR' : 'en-GB');
const money = (x) => new Intl.NumberFormat(locale(), { style: 'currency', currency: 'EUR' }).format(x);
const money0 = (x) => new Intl.NumberFormat(locale(), { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 }).format(Math.round(x));  // whole euros
const dayName = (iso) => new Date(iso).toLocaleDateString(locale(), { weekday: 'short', day: 'numeric', month: 'short' });
const hour = (iso) => iso.slice(11, 16);
const slot = (s) => s.replace('-', ' – ');
const pct = (p) => (100 * p).toFixed(0) + ' %';
const pct1 = (p) => (100 * p).toLocaleString(locale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 }) + ' %';
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

// --- Words. Brévane's files are in French; the English screen translates their vocabulary.
const CODES = {
  'FROID-01': ['Ne fait plus de froid', 'No cooling at all'],
  'FROID-02': ['Trop chaud, alarme de température', 'Too warm, temperature alarm'],
  'FROID-03': ['Givre ou glace', 'Frost or ice build-up'],
  'FROID-04': ['Bruit anormal', 'Unusual noise'],
  'FROID-05': ["Fuite d'eau", 'Water leak'],
  'ELEC-01': ["Ne s'allume plus ou disjoncte", 'Will not start, or trips the breaker'],
  'MECA-01': ['Porte ou joint abîmé', 'Door or gasket damaged'],
  'MECA-02': ['Vibrations ou bruit très fort', 'Strong vibration or noise'],
  'GLACE-01': ['Ne produit plus de glaçons', 'Makes no ice'],
  'GLACE-02': ["Fait de l'eau au lieu de glaçons", 'Makes water instead of ice'],
  'CHAUD-01': ['Ne chauffe plus', 'No heat'],
  'EAU-01': ["Fuite d'eau", 'Water leak'],
  'EAU-02': ['Ne vidange plus ou lave mal', 'Will not drain, or washes badly'],
};
const TYPES = {
  'Armoire réfrigérée': 'Upright fridge', 'Vitrine réfrigérée': 'Refrigerated display case', 'Chambre froide positive': 'Walk-in cooler',
  'Saladette / table réfrigérée': 'Refrigerated prep table', 'Lave-vaisselle à capot': 'Hood dishwasher', 'Machine à glaçons': 'Ice machine',
  'Four mixte': 'Combi oven', 'Groupe de condensation': 'Condensing unit', 'Chambre froide négative': 'Walk-in freezer',
  "Hotte d'extraction": 'Extraction hood', 'Fourneau / plaque': 'Range or hob', 'Cellule de refroidissement': 'Blast chiller',
};
const ROOMS = {
  cour: 'yard', comptoir: 'counter', cave: 'cellar', laboratoire: 'prep room', salle: 'dining room', 'sous-sol': 'basement',
  'réserve': 'storeroom', 'toit (groupe)': 'roof', 'arrière-boutique': 'back room', cuisine: 'kitchen',
};
const PARTS = [
  ['Surchauffeur / chaudière', 'Booster heater or boiler'], ['Pompe de vidange', 'Drain pump'], ["Électrovanne d'arrivée d'eau", 'Water inlet valve'],
  ["Moteur d'extraction", 'Extraction motor'], ['Résistance de dégivrage', 'Defrost heater'], ['Compresseur hermétique', 'Hermetic compressor'],
  ['Bras de lavage / rinçage', 'Wash or rinse arm'], ['Détendeur thermostatique', 'Thermostatic expansion valve'], ['Ventilateur condenseur', 'Condenser fan'],
  ['Générateur de vapeur / résistance four', 'Steam generator or oven element'], ['Ventilateur évaporateur EC', 'Evaporator fan'],
  ['Régulateur électronique / carte de commande', 'Electronic controller or control board'], ['Filtre déshydrateur', 'Filter drier'],
  ['Recharge fluide frigorigène (kg)', 'Refrigerant top-up (kg)'], ['Joint de porte magnétique', 'Magnetic door gasket'], ['Contacteur / relais', 'Contactor or relay'],
  ['Thermostat mécanique universel', 'Universal mechanical thermostat'], ['Condensateur de démarrage', 'Start capacitor'],
  ['Charnière / ferme-porte', 'Hinge or door closer'], ['Sonde de température NTC', 'Temperature probe'],
];
const code = (c) => (CODES[c] ? T(...CODES[c]) : '');
const kindOf = (t) => (S.lang === 'fr' ? t : TYPES[t] || t);
const room = (t) => (S.lang === 'fr' ? t : ROOMS[t] || t);
function partName(name) {
  if (S.lang === 'fr' || !name) return name;
  const hit = PARTS.find(([fr]) => name.startsWith(fr));
  return hit ? hit[1] + name.slice(hit[0].length) : name;
}
const KIND = { depannage: ['Dépannage', 'Breakdown'], revisite: ['Retour avec la pièce', 'Return with the part'], preventive: ['Entretien', 'Maintenance'] };
const PRIO = { P1: ['Urgent', 'Urgent'], P2: ['Normal', 'Normal'], P3: ['Peut attendre', 'Can wait'] };
const STEPS = [['Reçue', 'Received'], ['Planifiée', 'Scheduled'], ['En route', 'En route'], ['Sur place', 'On site'], ['Terminée', 'Done']];
const STEP = { received: 0, waiting_part: 0, assigned: 1, on_the_way: 2, on_site: 3, done: 4, to_review: 5, invoiced: 5, paid: 5 };
const STATUS = {
  received: ['À planifier', 'To schedule'], waiting_part: ['Pièce manquante', 'Part missing'], assigned: ['Planifiée', 'Scheduled'],
  on_the_way: ['En route', 'On the way'], on_site: ['Sur place', 'On site'], done: ['Le client doit confirmer', 'Customer to confirm'],
  to_review: ['Facture à vérifier', 'Invoice to check'], invoiced: ['À encaisser', 'Payment pending'], paid: ['Payée', 'Paid'],
};
const LEVEL = { senior: ['senior', 'senior'], 'confirmé': ['confirmé', 'experienced'], junior: ['junior', 'junior'] };

// The planner writes its reasons in English; this says them in the language of the screen.
function reason(t) {
  let m;
  if (/^arrives before the customer's choice/.test(t)) return T('Arrive au moment choisi par le client', 'Arrives when the customer asked');
  if ((m = t.match(/^arrives before the (.+?) promise/))) return T(`Arrive dans le délai promis de ${m[1]}`, `Arrives within the promised time (${m[1]})`);
  if (/^late for the customer's choice/.test(t)) return T('Arrive après le moment choisi par le client', 'Arrives later than the customer asked');
  if ((m = t.match(/^late for the (.+?) promise/))) return T(`Arrive après le délai promis de ${m[1]}`, `Arrives later than the promised time (${m[1]})`);
  if ((m = t.match(/^has (.+) in the van$/))) {
    const names = m[1].replace(/([A-Z]+-[A-Z]+-\d+) \(\d+%\)/g, (_, ref) => partName((S.meta.catalogue.find((p) => p.ref === ref) || {}).name || ref));
    return T(`A déjà une pièce probable dans son camion : ${names}`, `Already carries a likely part: ${names}`);
  }
  if (t === 'none of the likely parts in the van') return T('Aucune pièce probable dans son camion', 'Carries none of the likely parts');
  if (t === 'senior') return T('Technicien senior', 'Senior technician');
  if (t === 'experienced') return T('Technicien confirmé', 'Experienced technician');
  if (t === 'did the first visit') return T('A fait la première visite', 'Did the first visit');
  if ((m = t.match(/^urgent customer waits (\d+) min$/))) {
    const wait = [Math.floor(m[1] / 60) && `${Math.floor(m[1] / 60)} h`, m[1] % 60 && `${m[1] % 60} min`].filter(Boolean).join(' ') || '0 min';
    return T(`Le client attend ${wait}`, `The customer waits ${wait}`);
  }
  if ((m = t.match(/^(\d+) visit/))) return T(`A déjà ${plural(+m[1], 'visite', 'visites')} ce jour-là`, `Already has ${plural(+m[1], 'visit', 'visits')} that day`);
  if ((m = t.match(/^(\d+) km detour from (the site|the visit before)/))) {
    return T(`${m[1]} km de détour depuis ${m[2] === 'the site' ? "l'agence" : 'la visite précédente'}`, `${m[1]} km detour from ${m[2] === 'the site' ? 'the depot' : 'the visit before'}`);
  }
  return t;
}

// --- Shared pieces
function track(r) {
  const at = STEP[r.status];
  return `<div><div class="track">${STEPS.map((_, i) => `<span class="${i < at ? 'past' : i === at ? 'now' : ''}"></span>`).join('')}</div>
    <div class="track-labels">${STEPS.map((s, i) => `<span class="${i === at ? 'now' : ''}">${T(...s)}</span>`).join('')}</div></div>`;
}
// Where one unit of a part is: the nearest place only, and how easy it is to get.
function place(w) {
  if (w && w.reserved) {
    const who = h((w.who || [])[0]);
    return `<span class="where ${w.place.startsWith('other') ? 'wait' : 'ok'}">${{
      van: T('Réservée, déjà dans le camion', 'Reserved, already in the van'), warehouse: T("Réservée au magasin de l'agence", 'Reserved in the depot warehouse'),
      colleague: T(`Réservée dans le camion de ${who}`, `Reserved in the van of ${who}`), other_site: T("Réservée au magasin de l'autre agence, à transférer", "Reserved in the other site's warehouse, to transfer"),
      other_site_van: T(`Réservée dans le camion de ${who}, autre agence, à transférer`, `Reserved in the van of ${who} at the other site, to transfer`),
    }[w.place]}</span>`;
  }
  if (!w) return `<span class="where no">${T('Nulle part en stock : à commander', 'Not in stock anywhere: to order')}</span>`;
  if (w.place === 'van') return `<span class="where ok">${T('Déjà dans le camion', 'Already in the van')}</span>`;
  if (w.place === 'warehouse') return `<span class="where ok">${T(`Au magasin de l'agence, ${w.qty} en stock`, `In the depot warehouse, ${w.qty} in stock`)}</span>`;
  if (w.place === 'colleague') {
    const more = w.vans > 1 ? T(` et ${w.vans - 1} autres`, ` and ${w.vans - 1} more`) : '';
    return `<span class="where wait">${T('Dans le camion de ', 'In the van of ')}${h(w.who[0])}${more}</span>`;
  }
  if (w.place === 'other_site_van') return `<span class="where wait">${T("Dans un camion de l'autre agence", 'In a van of the other site')}</span>`;
  return `<span class="where wait">${T("Au magasin de l'autre agence", "In the other site's warehouse")}</span>`;
}
const spot = (r, p) => (r.reserved && p.ref === r.need ? r.reserved : p.where[0]);  // the reserved unit, or else the nearest one
// The technician can only take what is at their own site: the depot or a colleague's van.
const canTake = (w) => !!w && ['warehouse', 'colleague'].includes(w.place);
function partRow(r, p, take) {
  const loaded = r.loaded.includes(p.ref);
  const button = loaded ? `<span class="tag ok">${T('Chargée', 'Loaded')}</span>` : !take || !canTake(spot(r, p)) ? ''
    : `<button class="btn ghost small" data-act="take" data-id="${r.id}" data-ref="${p.ref}">${T('Je la prends', 'I take it')}</button>`;
  return `<div class="part ${r.need ? 'known' : ''}">${r.need ? '' : `<div><span class="pct">${pct(p.p)}</span><div class="meter"><i style="width:${Math.round(100 * p.p)}%"></i></div></div>`}
      <div class="between"><div><div>${h(partName(p.name))}</div><div class="faint">${place(spot(r, p))} <span class="ref">${h(p.ref)}</span></div></div>${button}</div></div>`;
}
function parts(r, take, brief) {
  if (!r.parts.length) return `<p class="soft">${T('Machine non identifiée : pas de suggestion de pièce.', 'Machine not identified: no part suggested.')}</p>`;
  const rows = r.parts.map((p) => partRow(r, p, take)).join('');
  const none = r.no_part == null ? '' : `<p class="hint">${T(`Sur les pannes semblables déjà réparées, ${pct(r.no_part)} n'ont demandé aucune pièce.`, `Of similar breakdowns already repaired, ${pct(r.no_part)} needed no part at all.`)}</p>`;
  return `<div><h3>${r.need ? T('Pièce à apporter', 'Part to bring') : T('Pièces les plus probables', 'Most likely parts')}</h3>${brief ? none : trustLine(r.reliability) + none}<div class="parts">${rows}</div></div>`;
}
function invoiceTable(v, plan) {
  const free = (l) => !(l.amount > 0 || l.list === 0);
  const why = (l) => (l.again ? T('Non refacturé au retour', 'Not billed again on a return') : T(`Inclus dans le contrat ${h(plan)}`, `Included in the ${h(plan)} contract`));
  const name = (l) => (l.what === 'callout' ? T('Déplacement', 'Call-out') : l.what === 'labour' ? T(`Main-d'œuvre, ${l.hours.toLocaleString('fr-FR')} h`, `Labour, ${l.hours} h`) : l.what === 'leak_check' ? `${T('Contrôle d’étanchéité', 'Leak check')} <small>${h(l.machine)}</small>` : `${h(partName(l.name))}${l.qty !== 1 ? ' × ' + l.qty : ''}`)
    + (free(l) ? `<br><span class="faint">${why(l)}</span>` : '');
  const price = (l) => (free(l) ? `<s>${money(l.list)}</s>${money(0)}` : money(l.amount));
  return `<table class="invoice">${v.invoice.lines.map((l) => `<tr><td>${name(l)}</td><td>${price(l)}</td></tr>`).join('')}
    <tr class="total"><td>${T('Total hors taxes', 'Total excluding VAT')}</td><td>${money(v.invoice.total)}</td></tr></table>`;
}
const heardAs = (words) => partName((words || '').trim());  // a catalogue name reads in the screen's language; the technician's own words stay as said
const nameOf = (ref) => (S.meta.catalogue.find((p) => p.ref === ref) || {}).name || ref;
const partLabel = (ref) => `${h(partName(nameOf(ref)))} <small>${h(ref)}</small>`;
const total = (r) => r.visits.reduce((a, v) => a + v.invoice.total, 0);
// One bill per request: the lines of every visit it took, so a return visit never hides what the first one cost.
const bill = (r) => { const last = r.visits[r.visits.length - 1].invoice; return { invoice: { ...last, lines: r.visits.flatMap((v) => v.invoice.lines), total: total(r), doubts: [...new Set(r.visits.flatMap((v) => v.invoice.doubts))], status: r.visits.some((v) => v.invoice.status === 'to_review') ? 'to_review' : 'ready' } }; };
function symptom(r) {
  if (r.need) return T('Retour avec la pièce qui manquait', 'Return visit with the missing part');
  if (r.code) return code(r.code);
  if (r.kind === 'preventive') return T('Entretien prévu au contrat', 'Maintenance planned in the contract');
  if (r.text) return T('Décrit avec les mots du client', 'Described in the customer’s words');
  return T('Symptôme non noté au planning', 'Symptom not noted in the schedule');
}
const said = (r) => (r.text ? `<p class="quote">« ${h(r.text)} »</p>` : '');
const machine = (m) => m.type ? `${h(kindOf(m.type))} ${h(m.brand)}${m.where ? ', ' + h(room(m.where)) : ''}` : T('Machine non identifiée', 'Machine not identified');
const planTag = (p) => p ? `<span class="tag plan">${T('Contrat ', '')}${h(p)}${T('', ' contract')}</span>` : `<span class="tag">${T('Sans contrat', 'No contract')}</span>`;
const prioTag = (p) => `<span class="tag ${p === 'P1' ? 'p1' : ''}">${T(...(PRIO[p] || [p, p]))}</span>`;
const step = (n, text) => `<h3><span class="step">${n}</span>${text}</h3>`;
const foot = () => `<p class="faint foot">${T('La démo est figée au mardi 1 décembre 2026 à 09:30, le moment du planning réel de Brévane. Entreprise et données fictives.', 'The demo is frozen at Tuesday 1 December 2026, 09:30, the moment of Brévane’s real schedule. Fictional company and data.')}</p>`;

// A request that just arrived or just changed step is tinted for a moment, so the eye finds it.
function fresh(r) {
  const key = r.id + r.status;
  if (!(key in S.known)) { S.known[key] = S.quiet ? 0 : Date.now(); if (!S.quiet) announce(r); }
  const age = Date.now() - S.known[key];
  return age < 2400 ? ` data-fresh style="animation-delay:-${age}ms"` : '';
}
const skeleton = (n, cls = '') => `<div class="list" aria-hidden="true">${`<div class="sk ${cls}"></div>`.repeat(n)}</div>`;
const SAID = [['Dit', 'Said'], ['Planifié', 'Scheduled'], ['En route', 'En route'], ['Sur place', 'On site'], ['Fait', 'Done']];

// --- Customer
function viewCustomer() {
  if (!S.customer) {
    const row = (c) => `<button class="pick" data-act="enter" data-ref="${h(c.ref)}"><span class="grow"><strong>${h(c.name)}</strong><br><span class="faint">${h(c.city)}, ${plural(c.machines, 'machine', 'machines')}</span></span>${c.plan !== undefined ? planTag(c.plan) : ''}</button>`;
    const list = S.found.length ? S.found : S.examples;
    return `<div class="hero"><div class="narrow">
        <h1>${T('Une panne ? Dites-le, c’est parti.', 'Something broke? Say it, and it is under way.')}</h1>
        <p class="lede">${T('Sitôt mène une panne du client au bureau, au technicien et à la facture. Sans appel, sans papier.', 'Sitôt takes a breakdown from the customer to the office, to the technician and to the invoice. No phone call, no paper.')}</p>
        <div class="said">${SAID.map((x, i) => `<div style="--i:${i}"><i></i><span>${T(...x)}</span></div>`).join('')}</div>
        <p class="motto">${T('Sitôt dit, sitôt fait.', 'Sitôt dit, sitôt fait: no sooner said than done.')}</p>
      </div></div>
      <div class="narrow stack-l land">
      <div class="stack"><div><h2>${T('Essayez comme client', 'Try it as a customer')}</h2>
        <p class="hint">${T('Choisissez un client de Brévane pour voir son écran. En réel, chacun reçoit un lien privé, sans mot de passe.', 'Pick a Brévane customer to see their screen. In real use each one gets a private link, with no password.')}</p></div>
      <input type="search" id="q" placeholder="${T('Chercher un client par son nom', 'Search a customer by name')}" value="${h(S.q || '')}">
      ${list.length ? `<div class="list">${list.map(row).join('')}</div>` : skeleton(6)}</div>${foot()}</div>`;
  }
  if (!S.mine || S.mine.customer.ref !== S.customer) return `<div class="narrow stack-l"><div class="sk title"></div>${skeleton(4)}</div>`;
  const d = S.mine, f = S.form, c = d.customer;
  const open = d.requests.filter((r) => r.status !== 'paid').sort((a, b) => (b.source === 'app') - (a.source === 'app'));
  const paid = d.requests.filter((r) => r.status === 'paid');
  return `<div class="narrow stack-l">
    <div><h1>${h(c.name)}</h1><p class="lede">${h(c.address)}, ${h(c.postcode)} ${h(c.city)}</p>
      <p class="switch faint">${T('Démo : vous voyez l’écran de ce client.', 'Demo: you are seeing this customer’s screen.')} <button class="link" data-act="leave">${T('Changer de client', 'Switch customer')}</button></p></div>
    ${open.length ? `<section class="stack"><div><h2>${T('Vos demandes en cours', 'Your open requests')}</h2><p class="hint">${T('Cette page se met à jour toute seule. Pas besoin d’appeler.', 'This page updates by itself. No need to call.')}</p></div>${open.map(customerCard).join('')}</section>` : ''}
    ${reportForm(d, f)}
    ${paid.length ? `<section class="stack"><h2>${T('Terminées et payées', 'Done and paid')}</h2><div class="list">${paid.map((r) => `<div class="card between"><span>${machine(r.machine)}<br><span class="faint">${symptom(r)}</span></span><span class="tag ok">${money(total(r))}</span></div>`).join('')}</div></section>` : ''}
    ${foot()}</div>`;
}
// What a visit costs under the machine's contract. The figures come from the invoice rules on the server.
function costLine(t) {
  const free = [], billed = [];
  (t.callout ? billed : free).push(t.callout ? T(`déplacement ${money(t.callout)}`, `call-out ${money(t.callout)}`) : T('le déplacement', 'the call-out'));
  (t.hour ? billed : free).push(t.hour ? T(`main-d’œuvre ${money(t.hour)} par heure`, `labour ${money(t.hour)} per hour`) : T('la main-d’œuvre', 'the labour'));
  (t.parts_billed ? billed : free).push(t.parts_billed ? T('les pièces changées', 'the parts replaced') : T('les pièces', 'the parts'));
  const list = (x) => (x.length > 1 ? x.slice(0, -1).join(', ') + T(' et ', ' and ') + x[x.length - 1] : x[0]);
  const covered = free.length ? T(`Votre contrat ${h(t.plan)} couvre ${list(free)}.`, `Your ${h(t.plan)} contract covers ${list(free)}.`) : T('Cette machine n’a pas de contrat.', 'This machine has no contract.');
  const pay = billed.length ? T(` À votre charge : ${list(billed)}. Prix hors taxes.`, ` You pay: ${list(billed)}. Prices exclude VAT.`) : T(' Rien à payer pour cette visite.', ' Nothing to pay for this visit.');
  return covered + pay;
}
const guessLine = (f) => (f.code || !f.text.trim() ? '' : f.guess === undefined ? T('Nous lisons…', 'Reading…') : f.guess
  ? `${T('Nous comprenons : ', 'We understand: ')}<strong>${code(f.guess)}</strong>` : T('Nous transmettons vos mots au bureau tels quels.', 'We pass your words to the office as they are.'));
// The visits the customer accepts that have not started yet. No choice means any.
const windowsOf = (days, slots) => (days.length ? days : S.meta.days).flatMap((d) => (slots.length ? slots : S.meta.slots).map((s) => ({ start: `${d}T${s.slice(0, 5)}:00`, end: `${d}T${s.slice(6)}:00` }))).filter((w) => w.start > S.meta.now);
const slotGone = (f, s) => !windowsOf(f.days, [s]).length;
const choiceLine = (f, by) => ((f.days.length || f.slots.length) && windowsOf(f.days, f.slots).every((w) => w.end > by)
  ? `<p class="hint" role="status">${T('C’est plus tard que notre promesse', 'This is later than our promise')} (${dayName(by)}, ${hour(by)}). ${T('Nous suivrons votre choix.', 'We will follow your choice.')}</p>` : '');
// Four questions, one open at a time. An answered one folds into a line the customer can reopen.
function reportForm(d, f, call) {
  const m = d.machines.find((x) => x.id === f.machine);
  const answers = [
    m ? `${h(kindOf(m.type))} ${h(m.brand)}, ${h(room(m.where))}` : '',
    f.code ? code(f.code) : f.text.trim() ? `${f.guess ? code(f.guess) + ' : ' : ''}« ${h(f.text.trim())} »` : '',
    f.priority ? `${T(...PRIO[f.priority])}${m ? T(', visite avant ', ', visit before ') + dayName(m.promise[f.priority].by) + ', ' + hour(m.promise[f.priority].by) : ''}` : '',
  ];
  const titles = [T('Quelle machine ?', 'Which machine?'), T('Que se passe-t-il ?', 'What is wrong?'), T('Est-ce urgent ?', 'Is it urgent?'), T('Quand pouvons-nous venir ?', 'When can we come?')];
  const open = [
    () => `<div class="list">${d.machines.map((x) => x.open
      ? `<div class="pick off"><span class="grow"><strong>${h(kindOf(x.type))}</strong><br><span class="faint">${h(x.brand)} ${h(x.model)}, ${h(room(x.where))}</span></span><span class="tag wait">${T('Demande en cours', 'Request already open')}</span></div>`
      : `<button class="pick" aria-pressed="${f.machine === x.id}" data-act="machine" data-id="${x.id}"><span class="grow"><strong>${h(kindOf(x.type))}</strong><br><span class="faint">${h(x.brand)} ${h(x.model)}, ${h(room(x.where))}</span></span></button>`).join('')}</div>`,
    () => `<div class="chips">${m.codes.map((k) => `<button class="chip" aria-pressed="${f.code === k}" data-act="code" data-code="${k}">${code(k)}</button>`).join('')}</div>
      <textarea id="text" placeholder="${T('Ou décrivez-le avec vos mots', 'Or describe it in your own words')}">${h(f.text)}</textarea>
      <p class="hint" id="guess" role="status">${guessLine(f)}</p>
      ${f.text.trim() ? `<button class="btn" data-act="next">${T('Continuer', 'Continue')}</button>` : ''}`,
    () => `<div class="list">${[['P1', T('Oui : marchandise en danger ou cuisine à l’arrêt', 'Yes: food at risk or kitchen stopped')], ['P2', T('C’est gênant, mais on travaille', 'It gets in the way, but we can work')], ['P3', T('Ça peut attendre', 'It can wait')]]
      .map(([k, label]) => `<button class="pick" aria-pressed="${f.priority === k}" data-act="priority" data-p="${k}"><span class="grow"><strong>${label}</strong><br><span class="faint">${T('Visite avant ', 'Visit before ')}${dayName(m.promise[k].by)}, ${hour(m.promise[k].by)}</span></span>${k === 'P1' ? prioTag(k) : ''}</button>`).join('')}</div>`,
    () => `<p class="hint">${T('Ne choisissez rien pour une visite dès que possible.', 'Pick nothing for a visit as soon as possible.')}</p>
      <div class="chips">${S.meta.days.map((x) => `<button class="chip" aria-pressed="${f.days.includes(x)}" data-act="day" data-d="${x}">${dayName(x)}</button>`).join('')}</div>
      <div class="chips">${S.meta.slots.map((x) => `<button class="chip num" aria-pressed="${f.slots.includes(x)}" data-act="slot" data-s="${x}"${slotGone(f, x) ? ' disabled' : ''}>${slot(x)}</button>`).join('')}</div>
      ${choiceLine(f, m.promise[f.priority].by)}
      <p class="cost">${call ? `<strong>${T('À dire au client :', 'Tell the customer:')}</strong> ` : ''}${costLine(m.terms)}</p>
      <button class="btn big" data-act="send">${call ? T('Enregistrer la demande', 'Save the request') : T('Envoyer la demande', 'Send the request')}</button>`,
  ];
  const part = (n) => {
    const i = n - 1;
    if (n === f.step) return `<div class="stack ${S.opened === n ? 'reveal' : ''}">${step(n, titles[i])}${open[i]()}</div>`;
    if (n < f.step) return `<button class="step-done" data-act="step" data-n="${n}"><span class="step ok">✓</span><span class="grow"><span class="faint">${titles[i]}</span><br>${answers[i]}</span><span class="link">${T('Modifier', 'Change')}</span></button>`;
    return `<div class="step-next"><span class="step">${n}</span>${titles[i]}</div>`;
  };
  if (call) return `<div class="steps">${[1, 2, 3, 4].map(part).join('')}</div>`;
  return `<section class="stack"><div><h2>${d.requests.some((r) => r.status !== 'paid') ? T('Signaler une autre panne', 'Report another breakdown') : T('Signaler une panne', 'Report a breakdown')}</h2><p class="hint">${T('Quatre questions, une minute. Pas besoin d’appeler.', 'Four questions, one minute. No need to call.')}</p></div>
    <div class="steps">${[1, 2, 3, 4].map(part).join('')}</div></section>`;
}
function customerCard(r) {
  const last = r.visits[r.visits.length - 1], who = r.tech ? `<strong>${h(r.tech.name)}</strong>` : '';
  let body = '';
  if (r.status === 'received') body = r.works === false
    ? `<p>${T('Désolés que ça ne marche toujours pas. Le bureau renvoie quelqu’un ; la facture attend.', 'Sorry it still does not work. The office is sending someone again; the invoice waits.')}</p>`
    : `<p>${T('Demande reçue. Nous choisissons le technicien. Visite avant ', 'Request received. We are choosing the technician. Visit before ')}<strong>${dayName(r.deadline)}, ${hour(r.deadline)}</strong>.</p>`;
  if (r.status === 'waiting_part') body = `<p>${T('Il manque une pièce. Nous la localisons et vous proposons une date de retour.', 'A part is missing. We are locating it and will offer you a return date.')}</p>`;
  if (r.status === 'assigned') body = `<p>${who} ${T('vient', 'is coming')} <strong>${dayName(r.day)}, ${slot(r.slot)}</strong>.${r.waiting ? ' ' + T('La visite attend une pièce.', 'The visit is waiting for a part.') : ''} ${T('Vous verrez ici quand il part et à quelle heure il arrive.', 'You will see here when they leave and what time they arrive.')}</p>`;
  if (r.status === 'on_the_way') body = `<div><p class="eta">${T('Arrivée vers ', 'Arriving at about ')}${hour(r.eta)}</p><p class="soft">${who} ${T('est en route. À dix minutes près.', 'is on the way. Give or take ten minutes.')}</p></div>`;
  if (r.status === 'on_site') body = `<p>${who} ${T('est sur place. Quand la réparation est finie, nous vous demandons ici si ça marche.', 'is on site. When the repair is finished, we ask you here whether it works.')}</p>`;
  const checking = r.visits.length && bill(r).invoice.status === 'to_review';
  const wait = T('Le bureau vérifie la facture. Rien à payer pour l’instant : elle apparaîtra ici.', 'The office is checking the invoice. Nothing to pay for now: it will appear here.');
  if (r.status === 'done') body = `<p><strong>${T('Réparation terminée. Est-ce que ça marche ?', 'Repair finished. Does it work?')}</strong></p>${checking ? `<p class="soft">${wait}</p>` : invoiceTable(bill(r), r.plan)}
    <div class="row"><button class="btn grow" data-act="works" data-id="${r.id}" data-yes="1">${T('Oui, ça marche', 'Yes, it works')}</button><button class="btn ghost grow" data-act="works" data-id="${r.id}">${T('Non, toujours en panne', 'No, still broken')}</button></div>`;
  if (r.status === 'to_review') body = `<p>${T('Merci.', 'Thank you.')} ${wait}</p>`;
  if (r.status === 'invoiced') body = `<p>${total(r) > 0 ? `${T('Merci. Facture à régler avant le ', 'Thank you. Invoice to pay by ')}<strong>${dayName(last.invoice.due)}</strong>.` : T('Merci. Rien à payer pour cette réparation.', 'Thank you. Nothing to pay for this repair.')}</p>${invoiceTable(bill(r), r.plan)}`;
  const bell = !['received', 'assigned', 'waiting_part'].includes(r.status) || !('Notification' in window) ? ''
    : Notification.permission === 'granted' ? `<p class="faint">${T('Vous serez prévenu sur cet appareil.', 'You will be notified on this device.')}</p>`
    : Notification.permission === 'default' ? `<button class="link" data-act="notify">${T('Me prévenir sur cet appareil quand le technicien part', 'Notify me on this device when the technician leaves')}</button>` : '';
  return `<article class="card stack"${fresh(r)}><div><h3>${machine(r.machine)}</h3><p class="soft">${symptom(r)}</p>${said(r)}</div>${track(r)}${body}${bell}${liveDispatch.cancel(r)}</article>`;
}
// Tell the customer on their device when their visit moves on, if they asked for it.
function announce(r) {
  if (S.role !== 'customer' || !('Notification' in window) || Notification.permission !== 'granted') return;
  const text = { assigned: () => T(`${r.tech.name} vient ${dayName(r.day)}, ${slot(r.slot)}.`, `${r.tech.name} is coming ${dayName(r.day)}, ${slot(r.slot)}.`),
    on_the_way: () => T(`${r.tech.name} est en route. Arrivée vers ${hour(r.eta)}.`, `${r.tech.name} is on the way. Arriving at about ${hour(r.eta)}.`),
    on_site: () => T(`${r.tech.name} est sur place.`, `${r.tech.name} is on site.`), done: () => T('Réparation terminée. Est-ce que ça marche ?', 'Repair finished. Does it work?') }[r.status];
  if (text) try { new Notification('Sitôt', { body: text() }); } catch (e) { /* some browsers only allow it from a service worker */ }
}

// --- Office
const table = (head, rows) => `<div class="table-wrap"><table class="table"><thead><tr>${head.map((x) => `<th${x.startsWith('>') ? ' class="r"' : ''}>${x.replace(/^>/, '')}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;

function viewOffice() {
  const o = S.office;
  if (!o) return `<div class="desk"><div class="stats" aria-hidden="true">${'<div class="sk stat-sk"></div>'.repeat(4)}</div><div class="wide">${skeleton(3)}${skeleton(3, 'tall')}</div></div>`;
  const found = o.stuck.filter((r) => r.found), held = o.stuck.filter((r) => r.reserved).length;
  const urgent = o.queue.filter((r) => r.priority === 'P1').length;
  const stat = (key, n, label, hint, alert) => `<button class="stat ${alert ? 'alert' : ''}" data-act="tab" data-tab="${key}" aria-pressed="${S.tab === key}"><b class="num">${n}</b><span>${label}</span><small>${hint}</small></button>`;
  const body = { plan: officePlan, visits: officeVisits, parts: officeParts, money: officeMoney }[S.tab](o);
  return `<div class="desk office">
    <div class="stats">
      ${stat('plan', o.queue.length, T('demandes à planifier', 'requests to schedule'), urgent ? plural(urgent, T('urgente', 'urgent'), T('urgentes', 'urgent')) : o.queue.length ? T('aucune urgente', 'none urgent') : T('rien n’attend', 'nothing is waiting'), o.queue.length)}
      ${stat('visits', o.counts.today, T('visites aujourd’hui', 'visits today'), `${o.counts.out} ${T('en route ou sur place', 'on the way or on site')}`)}
      ${stat('parts', `${found.length} / ${o.stuck.length}`, T('pièces attendues déjà chez nous', 'awaited parts we already have'), held ? plural(held, T('réservée', 'reserved'), T('réservées', 'reserved')) : T('aucune réservée', 'none reserved yet'))}
      ${stat('money', (o.late.count + o.counts.owed).toLocaleString(locale()), T('factures à encaisser', 'invoices to collect'), o.counts.review ? plural(o.counts.review, T('à vérifier avant envoi', 'to check before sending'), T('à vérifier avant envoi', 'to check before sending')) : o.counts.owed ? `${plural(o.counts.owed, T('nouvelle', 'new'), T('nouvelles', 'new'))}, ${o.late.count.toLocaleString(locale())} ${T('en retard', 'overdue')} (${money0(o.late.total)})` : `${money0(o.late.total)} ${T('en retard', 'overdue')}`, o.counts.review)}
    </div>
    ${liveDispatch.conflicts(o.dispatch)}
    ${body}
    <footer class="desk-foot">${S.tab === 'plan' && !S.call ? dispatchTools(o) : ''}
    <section class="stack"><button class="fold" data-act="log" aria-expanded="${!!S.log}">${T('Journal', 'Activity log')}<span class="faint">${o.log.length ? '' : T('aucune action pour le moment', 'no action yet')}</span></button>
      ${S.log && o.log.length ? `<div class="log">${o.log.slice(0, 8).map(logLine).join('')}</div>` : ''}</section></footer>
  </div>`;
}
// A customer who phones: the office answers the same four questions for them.
function callForm() {
  const c = S.call, close = `<button class="btn ghost small" data-act="endcall">${T('Annuler', 'Cancel')}</button>`;
  const head = (title, hint) => `<div class="between"><div><h2>${title}</h2><p class="hint">${hint}</p></div>${close}</div>`;
  if (!c.mine) return `<section class="narrow stack call">${head(T('Qui appelle ?', 'Who is calling?'), T('Le client n’utilise pas le site : vous remplissez la demande pour lui.', 'The customer is not using the website: you fill in the request for them.'))}
      <input type="search" id="cq" placeholder="${T('Nom du client', 'Customer name')}" value="${h(c.q)}">
      <div class="list">${c.found.map((x) => `<button class="pick" data-act="caller" data-ref="${h(x.ref)}"><span class="grow"><strong>${h(x.name)}</strong><br><span class="faint">${h(x.city)}, ${plural(x.machines, 'machine', T('machines', 'machines'))}</span></span></button>`).join('')}</div>
      ${c.q.trim().length > 1 && !c.found.length ? `<p class="hint">${T('Aucun client à ce nom.', 'No customer with this name.')}</p>` : ''}</section>`;
  const x = c.mine.customer;
  return `<section class="narrow stack call">${head(h(x.name), `${h(x.address)}, ${h(x.postcode)} ${h(x.city)}`)}${reportForm(c.mine, S.form, true)}</section>`;
}
function officePlan(o) {
  if (S.call) return callForm();
  const open = S.pick === '' ? null : o.queue.find((r) => r.id === S.pick) || o.queue[0];
  return `<section class="stack"><div class="between"><div><h2>${T('Demandes à planifier', 'Requests to schedule')}</h2>${o.queue.length > 1 ? `<p class="hint">${T('Les plus urgentes d’abord.', 'Most urgent first.')}</p>` : ''}</div>
      <button class="btn ghost small" data-act="call">${T('+ Un client appelle', '+ A customer is calling')}</button></div>
    ${o.queue.length ? o.queue.map((r) => requestCard(r, open === r)).join('') : `<div class="empty">${T('Rien à planifier. Les demandes des clients arrivent ici.', 'Nothing to schedule. Customer requests arrive here.')}</div>`}</section>`;
}
// What is set once and rarely touched: folded at the foot of the page.
function dispatchTools(o) {
  return `<section class="stack"><button class="fold" data-act="tools" aria-expanded="${!!S.tools}">${T('Réglages des tournées', 'Dispatch settings')}<span class="faint">${o.dispatch && o.dispatch.auto ? T('affectation automatique', 'automatic dispatch is on') : T('le bureau valide chaque visite', 'the office approves every visit')}</span></button>
    ${S.tools ? liveDispatch.settings(o.dispatch) : ''}</section>`;
}
// Today's visits: one list, seen by where each visit is. A search looks in all of them.
function officeVisits(o) {
  const q = S.vq.trim().toLowerCase(), now = S.meta.now, today = now.slice(0, 10), clock = now.slice(11, 16), ours = new Set(o.live.map((r) => r.id));
  const all = [...o.live.map((r) => ({ ...r, customer: r.customer.name, city: r.customer.city, tech: r.tech && r.tech.name, isNew: true, flash: fresh(r) })), ...o.today.filter((r) => !ours.has(r.id))];
  const rows = all.filter((r) => (!S.vsite || r.site === S.vsite) && (!q || `${r.customer} ${r.tech || ''} ${r.city}`.toLowerCase().includes(q)));
  const day = (r) => (r.day ? r.day.slice(0, 10) : today);
  const where = (r) => ['on_the_way', 'on_site'].includes(r.status) ? 'now' : r.status !== 'assigned' ? 'done' : day(r) === today && r.slot.slice(0, 5) < clock ? 'wait' : 'next';
  const tabs = [['wait', T('Pas commencées', 'Not started')], ['now', T('En cours', 'In progress')], ['next', T('Plus tard', 'Later')], ['done', T('Terminées', 'Done')]]
    .map(([key, label]) => ({ key, label, rows: rows.filter((r) => where(r) === key) }));
  const open = all.find((r) => r.id === S.vopen);
  if (open) S.vtab = where(open);  // the open visit is followed: when it moves on, so does the list
  const tab = tabs.find((t) => t.key === S.vtab) || tabs.find((t) => t.rows.length) || tabs[0];
  const when = (r) => `${day(r) === today ? '' : dayName(r.day) + ', '}${slot(r.slot)}`;
  const state = (r) => ({ wait: () => `<span class="where wait">${T('Attendu avant ', 'Expected before ')}${r.slot.slice(6)}</span>`,
    now: () => r.status === 'on_the_way' ? `<span class="where wait">${T('Arrive vers ', 'Arriving at about ')}${hour(r.eta)}</span>` : `<span class="where ok">${T(...STATUS.on_site)}</span>`,
    next: () => '', done: () => `<span class="where ${r.status === 'paid' ? 'ok' : 'wait'}">${T(...STATUS[r.status])}</span>` })[where(r)]();
  // Open, a visit shows the same steps the customer and the technician see. They move by themselves.
  const row = (r) => `<div class="vitem"${r.flash || ''}><button class="vrow" data-act="visit" data-id="${h(r.id)}" aria-expanded="${r === open}"><span class="num">${r.slot ? when(r) : ''}</span><span><strong>${h(r.customer)}</strong>${r.isNew ? ` <span class="tag">${T('Nouvelle', 'New')}</span>` : ''}<br><span class="faint">${h(r.city)} · ${machine(r.machine)}</span></span><span>${h(r.tech || '')}</span><span class="vstate">${state(r)}</span></button>
    ${r === open ? `<div class="vlive">${track(r)}<p class="soft">${symptom(r)}</p></div>` : ''}</div>`;
  const list = (q ? tabs.flatMap((t) => t.rows) : tab.rows).slice().sort((a, b) => (!!b.isNew - !!a.isNew) || when(a).localeCompare(when(b)));
  const site = (k, label) => `<button aria-pressed="${S.vsite === k}" data-act="site" data-site="${k || ''}">${label}</button>`;
  return `<section class="stack"><div class="between vhead"><h2>${T('Visites d’aujourd’hui', 'Today’s visits')}</h2><input type="search" id="vq" placeholder="${T('Client, ville ou technicien', 'Customer, town or technician')}" value="${h(S.vq)}"></div>
    <div class="between vhead"><div class="segment">${tabs.map((t) => `<button aria-pressed="${!q && t === tab}" data-act="vtab" data-key="${t.key}">${t.label} <span class="num">${t.rows.length}</span></button>`).join('')}</div>
      <div class="segment">${site(null, T('Toutes', 'All'))}${site('PARIS', 'Paris')}${site('LYON', 'Lyon')}</div></div>
    ${list.length ? `<div class="card vlist">${list.map(row).join('')}</div>` : `<div class="empty">${q ? T('Aucune visite ne correspond.', 'No visit matches.') : T('Aucune visite ici.', 'No visits here.')}</div>`}</section>`;
}
// Visits waiting for a part: the ones we can serve from our own stock, what is set aside, and what must be ordered.
function officeParts(o) {
  const rows = o.stuck.filter((r) => !S.vsite || r.site === S.vsite).sort((a, b) => `${a.day || '9'}${a.slot}`.localeCompare(`${b.day || '9'}${b.slot}`) || a.priority.localeCompare(b.priority));
  const where = (r) => (r.reserved ? 'held' : r.found ? 'ours' : 'order');
  const tabs = [['ours', T('Déjà chez nous', 'We have it')], ['held', T('Réservées', 'Reserved')], ['order', T('À commander', 'To order')]].map(([key, label]) => ({ key, label, rows: rows.filter((r) => where(r) === key) }));
  const tab = tabs.find((t) => t.key === S.ptab) || tabs[0];
  const action = (r) => !r.found || ['on_the_way', 'on_site'].includes(r.status) ? '' : !r.tech ? `<span class="faint">${T('Planifiez d’abord la visite', 'Schedule the visit first')}</span>`
    : r.reserved ? `<button class="btn ghost small" data-act="reserve" data-id="${r.id}">${T('Annuler', 'Undo')}</button>`
    : `<button class="btn small" data-act="reserve" data-on="1" data-id="${r.id}">${T('Réserver', 'Reserve')}</button>`;
  const row = (r) => `<div class="vrow prow"><span class="num">${r.day ? `${dayName(r.day)}<br><span class="faint">${slot(r.slot)}</span>` : ''}</span><span><strong>${h(r.customer.name)}</strong>${r.priority === 'P1' ? ' ' + prioTag('P1') : ''}<br><span class="faint">${h(partName(r.parts[0] ? r.parts[0].name : r.need))} · ${h(r.need)}</span></span>
    <span>${place(r.found)}${r.tech ? `<br><span class="faint">${T('pour ', 'for ')}${h(r.tech.name)}</span>` : ''}</span><span class="vstate">${action(r)}</span></div>`;
  const n = tab.rows.length;
  const [title, hint] = { ours: [T(plural(n, 'visite n’a pas besoin d’attendre la livraison', 'visites n’ont pas besoin d’attendre la livraison'), plural(n, 'visit doesn’t need to wait for a delivery', 'visits don’t need to wait for a delivery')), T('La pièce est déjà dans un de nos magasins ou camions. Réservez-la pour le technicien.', 'The part is already in one of our warehouses or vans. Reserve it for the technician.')],
    held: [T(plural(n, 'pièce réservée', 'pièces réservées'), plural(n, 'part reserved', 'parts reserved')), T('Mises de côté : le technicien voit où les prendre.', 'Set aside: the technician sees where to take them.')],
    order: [T(plural(n, 'visite doit attendre la livraison', 'visites doivent attendre la livraison'), plural(n, 'visit has to wait for a delivery', 'visits have to wait for a delivery')), T('La pièce n’est nulle part dans l’entreprise.', 'The part is nowhere in the company.')] }[tab.key];
  const site = (k, label) => `<button aria-pressed="${S.vsite === k}" data-act="site" data-site="${k || ''}">${label}</button>`;
  return `<section class="stack"><div><h2>${title}</h2><p class="hint">${hint}</p></div>
    <div class="between vhead"><div class="segment">${tabs.map((t) => `<button aria-pressed="${t === tab}" data-act="ptab" data-key="${t.key}">${t.label} <span class="num">${t.rows.length}</span></button>`).join('')}</div>
      <div class="segment">${site(null, T('Toutes', 'All'))}${site('PARIS', 'Paris')}${site('LYON', 'Lyon')}</div></div>
    ${n ? `<div class="card vlist">${tab.rows.map(row).join('')}</div>` : `<div class="empty">${T('Aucune pièce ici.', 'No parts here.')}</div>`}</section>`;
}
// What changing the kits costs, and the first step that fits under the court's €10k limit (kit.switch in app/kit.py).
function kitSwitch(w) {
  const p = w.pilot;
  return `<div class="card stack"><h3>${T('Changer de kit', 'Switching the kit')}</h3>
    <p><strong>${T(`Commencer par un pilote : ${plural(p.vans, 'camion', 'camions')} à ${h(p.name)}, ${money0(p.cost)}.`, `Start with a pilot: ${plural(p.vans, 'van', 'vans')} in ${h(p.name)}, ${money0(p.cost)}.`)}</strong>
      ${T(`C’est le site qui évite le plus de retours par euro, et cela reste sous ${money0(w.limit)}. Changer les ${w.vans} camions coûte ${money0(w.buy)} : il faut l’accord du tribunal (procédure de sauvegarde), à demander avec les résultats du pilote.`,
        `It is the site that avoids most return visits per euro, and it stays under ${money0(w.limit)}. Switching all ${w.vans} vans costs ${money0(w.buy)}: that needs the court’s approval (safeguard procedure), to ask for with the pilot’s results.`)}</p>
    ${table(['', '>' + T('Montant', 'Amount')], [
      [T(`Achat des pièces ajoutées, ${w.vans} camions`, `Buying the added parts, ${w.vans} vans`), money0(w.buy)],
      [T('Pièces retirées, rendues au magasin', 'Parts taken out, back to the warehouse'), '− ' + money0(w.back)],
      [`<strong>${T('Net, si le magasin utilise toutes ces pièces', 'Net, if the warehouse uses all those parts')}</strong>`, `<strong>${money0(w.net)}</strong>`]].map(([a, b]) => `<tr><td>${a}</td><td class="r num">${b}</td></tr>`))}
    <p class="faint">${T('Seuil', 'Limit')}${T(' : ', ': ')}docs/challenge/01-context-and-mission.md, ${T('ligne', 'line')} 49.</p></div>`;
}
// Van kit (app/kit.py), shown on the learning page: the same money in each van, spent on the parts that stop breakdowns. Loaded once; the €/hour is editable.
function vanKit() {
  const k = S.kit;
  if (!k) { if (!S.kitAsked) { S.kitAsked = true; api('/api/kit').then((x) => { S.kit = x; render(true); }, () => { S.kitAsked = false; }); } return skeleton(2); }
  S.kitRate = S.kitRate || Object.fromEntries(k.sites.map((s) => [s.site, s.labour]));
  const pct = (x) => `${Math.round(x * 100)} %`, n0 = (x) => x.toLocaleString(locale());
  const hours = k.sites.reduce((a, s) => a + s.hours_year, 0), visits = k.sites.reduce((a, s) => a + s.avoided_year, 0);
  const parts = (list) => list.map((p) => `<tr><td>${h(partName(p.name))}<br><span class="faint">${h(p.ref)}</span></td><td class="r nw">${money(p.price)}</td><td class="r">${p.uses}</td><td class="faint">${h(p.source)}</td></tr>`).join('');
  const head = [T('Pièce', 'Part'), '>' + T('Prix d’achat', 'Purchase price'), '>' + T('Poids', 'Weight'), T('Source', 'Source')];
  return `<div class="stack"><h2>${T('Kit du camion : même budget, autres pièces', 'Van kit: same budget, different parts')}</h2>
    <p class="hint">${T(`Le kit de 2019 est le même dans les ${k.vans} camions : ${k.current_refs} références, ${k.current_units} pièces, ${money0(k.budget)} par camion. Nous gardons ce budget et cette place, et choisissons par site une unité des pièces les plus utilisées par euro. Une panne bloquée faute de pièce compte ${k.stall_weight} fois. Choisi sur les visites avant le 1er juin 2026, mesuré sur ${h(k.window)}, que le calcul n’a pas vu.`,
      `The 2019 kit is the same in all ${k.vans} vans: ${k.current_refs} references, ${k.current_units} parts, ${money0(k.budget)} a van. We keep that money and that room, and choose per site one unit of the parts used most per euro. A breakdown stalled for a part counts ${k.stall_weight} times. Chosen on visits before 1 June 2026, measured on ${h(k.window)}, which it had not seen.`)}</p>
    ${table(['', '>' + T('Kit 2019', '2019 kit'), '>' + T('Kit proposé', 'Proposed kit')], k.sites.flatMap((s) => [
      `<tr><td colspan="3"><strong>${h(s.name)}</strong></td></tr>`,
      `<tr><td>${T('Pannes bloquées faute de pièce, pièce dans le camion', 'Breakdowns stalled for a part, part in the van')}<br><span class="faint">${T(`sur ${n0(s.now.stalled_n)}`, `of ${n0(s.now.stalled_n)}`)}</span></td><td class="r num">${pct(s.now.stalled)}</td><td class="r num"><strong>${pct(s.new.stalled)}</strong></td></tr>`,
      `<tr><td>${T('Pièces nécessaires présentes dans le camion', 'Needed parts already in the van')}</td><td class="r num">${pct(s.now.all)}</td><td class="r num">${pct(s.new.all)}</td></tr>`,
      `<tr><td>${T(`Si les camions sont réassortis toutes les 2 semaines au lieu de chaque semaine`, `If vans are refilled every 2 weeks instead of every week`)}<br><span class="faint">${T('pannes bloquées, pièce dans le camion', 'stalled breakdowns, part in the van')}</span></td><td class="r num">${pct(s.fortnight.now)}</td><td class="r num">${pct(s.fortnight.new)}</td></tr>`,
      `<tr><td>${T('Coût et place par camion', 'Cost and room a van')}</td><td class="r num">${money0(k.budget)} · ${k.current_units} ${T('pièces', 'parts')}</td><td class="r num">${money0(s.cost)} · ${s.units} ${T('pièces', 'parts')}</td></tr>`]))}
    <div class="card stack"><p><strong class="num">≈ ${n0(visits)}</strong> ${T('retours évités par an', 'return visits avoided a year')} · <strong class="num">≈ ${n0(hours)} h</strong> ${T('de technicien', 'of technician time')} · <strong class="num" id="kit-eur">≈ ${money0(k.sites.reduce((a, s) => a + s.hours_year * S.kitRate[s.site], 0))}</strong> ${T('par an, estimation', 'a year, estimated')}</p>
      <div class="chips">${k.sites.map((s) => `<label class="faint">${h(s.name)}, € / h <input class="kitrate" type="number" min="0" step="1" data-site="${s.site}" value="${S.kitRate[s.site]}" style="width:5em"></label>`).join(' ')}</div>
      <p class="faint">${T(`Hypothèses : une panne dont la pièce est dans le camion se répare à la première visite ; une unité de chaque pièce, réassortie tous les ${k.restock_days} jours, et chaque usage en prend une ; pas de compresseur (trop encombrant, notre choix) ; ${k.hours_per_return} h par retour (8 900 h pour 5 744 retours, trajets de Paris seulement : un minimum) ; l’heure vaut le tarif de main-d’œuvre (grille_tarifaire_2026.md), modifiable. Le même argent reste dans chaque camion.`,
        `Assumptions: a breakdown whose part is in the van is fixed on the first visit; one unit of each part, refilled every ${k.restock_days} days, and each use takes one; no compressor (too bulky, our choice); ${k.hours_per_return} h a return visit (8,900 h for 5,744 return visits, Paris travel only: a floor); an hour is worth the labour list price (grille_tarifaire_2026.md), editable. The same money stays in each van.`)} ${T('Sources : ', 'Sources: ')}${h(k.source)}.</p></div>
    ${kitSwitch(k.switch)}
    ${k.sites.map((s) => `<details><summary>${h(s.name)}${T(' : ', ': ')}${T(`${s.added.length} pièces à ajouter, ${s.removed.length} à retirer`, `${s.added.length} parts to add, ${s.removed.length} to take out`)}</summary>
      <h3>${T('À ajouter', 'Add')}</h3>${table(head, [parts(s.added)])}<h3>${T('À retirer', 'Take out')}</h3>${table(head, [parts(s.removed)])}</details>`).join('')}</div>`;
}
// A doubtful visit: what the technician wrote, what is unclear, and the parts and minutes to correct. Each change recalculates the invoice.
function reviewVisit(r, v, i) {
  const why = { total: T('Le total ne correspond pas au tarif.', 'The total does not match the price list.'), duration: T('La durée est inhabituelle.', 'The duration is unusual.'),
    unknown_part: T('Une pièce n’est pas au catalogue.', 'A part is not in the catalogue.'), part_not_billed: T('Le compte rendu cite une pièce qui n’est pas facturée.', 'The report names a part that is not billed.') };
  const at = `data-id="${r.id}" data-v="${i}"`, used = v.used.map((p) => p.ref);
  const chip = (ref, label) => `<button class="chip" aria-pressed="${used.includes(ref)}" data-act="fixpart" ${at} data-ref="${h(ref)}">${label}</button>`;
  return `<div class="review stack"><p class="where wait">${T('À vérifier avant envoi.', 'To check before sending.')} ${v.invoice.doubts.map((d) => why[d] || h(d)).join(' ')}</p>
    ${v.text ? `<p class="quote">« ${h(v.text)} »</p>` : ''}
    ${v.missing.map((n) => `<div><p class="hint">${T(`Quelle référence pour « ${h(heardAs(n.words))} » ?`, `Which reference for “${h(heardAs(n.words))}”?`)}</p><div class="chips">${n.refs.map((ref) => chip(ref, h(ref))).join('')}</div></div>`).join('')}
    ${v.outcome === 'resolu' ? `<div class="chips">${used.map((ref) => chip(ref, partLabel(ref))).join('')}</div><select class="fixother" ${at} aria-label="${T('Ajouter une pièce', 'Add a part')}"><option value="">${T('Ajouter une pièce du catalogue', 'Add a part from the catalogue')}</option>${S.meta.catalogue.map((p) => `<option value="${p.ref}">${h(partName(p.name))}, ${p.ref}</option>`).join('')}</select>` : ''}
    <div class="stepper small"><button data-act="fixtime" ${at} data-by="-15" aria-label="-15">−</button><strong class="num">${v.minutes} min</strong><button data-act="fixtime" ${at} data-by="15" aria-label="+15">+</button></div></div>`;
}
function officeMoney(o) {
  const STEP_NAME = { first: T('Rappel avec la facture', 'Reminder with the invoice'), second: T('Deuxième rappel, avec les pénalités légales', 'Second reminder, with the legal late fees'),
    formal: T('Mise en demeure', 'Formal notice'), lawyer: T('Avocat ou cabinet de recouvrement', 'Lawyer or collection agency') };
  const STEP_WHY = { first: T('aucun rappel envoyé', 'no reminder sent yet'), second: T('un rappel déjà envoyé', 'one reminder already sent'),
    formal: T('deux rappels déjà envoyés', 'two reminders already sent'), lawyer: T('trois relances ou plus déjà envoyées', 'three or more already sent') };
  const n0 = (x) => x.toLocaleString(locale()), euros = money0;
  const nextStep = (x) => `${x.step === 'wait' ? T(`Rien avant le ${dayName(x.on)}`, `Nothing until ${dayName(x.on)}`) : STEP_NAME[x.step]}${x.person ? `<br><span class="faint">${x.chain ? T('Chaîne : une personne décide', 'Chain: a person decides') : T('Une personne décide', 'A person decides')}</span>` : ''}`;
  const billCard = (r) => {
    const v = bill(r), review = v.invoice.status === 'to_review';
    const state = r.status === 'paid' ? ['ok', T('Payée', 'Paid')] : r.status === 'invoiced' ? ['wait', T('À encaisser avant le ', 'To collect by ') + dayName(v.invoice.due)]
      : r.status === 'to_review' ? ['now', T('À valider', 'To approve')] : r.status === 'done' ? ['', T('Le client doit confirmer que ça marche', 'Customer to confirm it works')] : ['', T('Retour à faire', 'Return visit to come')];
    const action = review ? `<button class="btn small" data-act="approve" data-id="${r.id}">${T('Valider', 'Approve')}</button>` : r.status === 'invoiced' ? `<button class="btn ghost small" data-act="paid" data-id="${r.id}">${T('Marquer payée', 'Mark as paid')}</button>` : '';
    return `<article class="card stack"${fresh(r)}><div class="between"><h3>${h(r.customer.name)}</h3><span class="tag ${state[0]}">${state[1]}</span></div>
      ${invoiceTable(v, r.plan)}
      ${review ? r.visits.map((x, i) => (x.invoice.status === 'to_review' ? reviewVisit(r, x, i) : '')).join('') : ''}
      <p class="faint source">${T('Calculée avec ', 'Calculated from ')}${h(v.invoice.source)}</p>
      ${action ? `<div>${action}</div>` : ''}</article>`;
  };
  const file = (site, label) => o.export[site] ? `<a class="btn ghost small" href="/api/export/${site.toLowerCase()}" download>${label} (${plural(o.export[site], T('facture', 'invoice'), T('factures', 'invoices'))})</a>` : '';
  const files = file('PARIS', T('Télécharger pour Sage, Paris', 'Download for Sage, Paris')) + file('LYON', T('Télécharger pour EBP, Lyon', 'Download for EBP, Lyon'));
  const L = o.late, U = o.earn.unbilled, O = o.earn.offers, R = o.follow.renewals, F = o.follow.fgas;
  const city = (k) => (k === 'PARIS' ? 'Paris' : 'Lyon'), left = (d) => `<span class="tag ${d <= 7 ? 'now' : d <= 30 ? 'wait' : ''}">${d ? T(`${d} j`, plural(d, 'day', 'days')) : T('aujourd’hui', 'today')}</span>`;
  // Every list reads the same: the money, who, what comes next, and the one thing to do.
  const row = (sum, under, name, about, next, act, more = '') => `<div class="vrow mrow"><span class="num"><strong>${sum}</strong><br><span class="faint">${under}</span></span><span><strong>${h(name)}</strong><br><span class="faint">${about}</span>${more}</span><span>${next}</span><span class="vstate">${act}</span></div>`;
  const rows = (list) => `<div class="card vlist">${list.join('')}</div>`, letter = (title, text) => `<details><summary>${title}</summary><p class="quote">${h(text).replace(/\n/g, '<br>')}</p></details>`;
  const follow = (kind, id, label) => `<button class="btn small" data-act="follow" data-kind="${kind}" data-id="${h(id)}">${label}</button>`;
  const chased = (x) => T(`${x.late} jours de retard, `, `${x.late} days late, `) + (x.reminders ? plural(x.reminders, T('rappel', 'reminder'), T('rappels', 'reminders')) : T('jamais relancée', 'never chased'));
  const TODO = { sales: T('Appeler et envoyer la proposition', 'Call and send the proposal'), 'contract manager': T('Envoyer la proposition', 'Send the proposal') };
  const lists = {
    new: { label: T('Nouvelles', 'New'), n: o.billed.length, title: T('Factures des visites faites avec Sitôt', 'Invoices of the visits done through Sitôt'),
      hint: T('Calculées au tarif et selon le contrat. Seules les douteuses attendent votre validation.', 'Calculated from the price list and the contract. Only doubtful ones wait for your approval.'),
      body: () => o.billed.length ? `<div class="two">${[...o.billed].sort((a, b) => (bill(b).invoice.status === 'to_review') - (bill(a).invoice.status === 'to_review')).map(billCard).join('')}</div>${files ? `<div class="chips">${files}</div>` : ''}`
        : `<div class="empty">${T('Pas encore de facture. Elle apparaît ici dès qu’un technicien termine une visite.', 'No invoice yet. It appears here as soon as a technician finishes a visit.')}</div>`,
      foot: files ? T('Fichiers : factures confirmées par le client, aux colonnes du logiciel de chaque agence, qui attribue le numéro.', 'Files: invoices confirmed by the customer, with the columns of each site’s software, which assigns the number.') : '' },
    late: { label: T('En retard', 'Overdue'), n: L.count, title: T(`${n0(L.count)} factures en retard : ${euros(L.total)}`, `${n0(L.count)} overdue invoices: ${euros(L.total)}`),
      hint: T(`${n0(L.never)} n’ont jamais été relancées. Commencez par ces ${L.top.length} : c’est là qu’il y a le plus à perdre.`, `${n0(L.never)} were never chased. Start with these ${L.top.length}: they have the most to lose.`),
      body: () => rows(L.top.map((x) => row(money(x.amount), T(`risque ${pct(x.chance)}`, `${pct(x.chance)} risk`), x.customer, `${h(x.number)} · ${city(x.site)} · ${chased(x)}`, nextStep(x), '')))
        + `<button class="fold" data-act="steps" aria-expanded="${!!S.steps}">${T('Comment chaque facture est relancée', 'How each invoice is chased')}</button>${S.steps ? `<div class="four">${Object.keys(STEP_NAME).map((k) => `<div class="card"><b class="num">${n0(L.steps[k] || 0)}</b>${STEP_NAME[k]}<div class="faint">${STEP_WHY[k]}. ${L.person[k] === L.steps[k] ? T('Une personne décide.', 'A person decides.') : T(`Automatique, sauf ${n0(L.person[k] || 0)} pour des chaînes.`, `Automatic, except ${n0(L.person[k] || 0)} for chains.`)}</div></div>`).join('')}</div>
          <p class="hint">${T(`Aucune étape n’est sautée. Pour ${n0(L.steps.wait || 0)} factures, le dernier rappel est récent : rien à faire aujourd’hui.`, `No step is skipped. For ${n0(L.steps.wait || 0)} invoices the last reminder is recent: nothing to do today.`)}</p>` : ''}`,
      foot: T(`Montants TTC, au ${dayName(L.on)}. Risque : part des factures semblables, en retard il y a trois mois, toujours impayées. À ce rythme, environ ${euros(L.at_risk)} resteraient impayés (estimation). Dans cette démo rien n’est envoyé. Source : `, `Amounts including VAT, on ${dayName(L.on)}. Risk: share of similar invoices, overdue three months ago, that are still unpaid. At that rate about ${euros(L.at_risk)} would stay unpaid (estimate). In this demo nothing is sent. Source: `) + h(L.source) },
    bill: { label: T('À facturer', 'To bill'), n: U.count, title: T(`${n0(U.count)} visites faites, pas encore facturées : ${euros(U.total)}`, `${n0(U.count)} visits done, not billed yet: ${euros(U.total)}`),
      hint: T(`Après ${U.limit} jours, une visite n’est plus jamais facturée. ${n0(U.soon)} sont perdues dans 7 jours (${euros(U.soon_total)}).`, `After ${U.limit} days a visit is never billed. ${n0(U.soon)} are lost within 7 days (${euros(U.soon_total)}).`),
      body: () => rows(U.top.map((x) => row(money(x.amount), T('HT', 'excl. VAT'), x.customer, `${h(x.visit)} · ${city(x.site)}`, `${T('Faite le ', 'Done on ')}${dayName(x.day)}`, `${left(x.days_left)} <span class="faint">${T('restants', 'left')}</span>`))),
      foot: T(`Les ${U.top.length} plus urgentes, au tarif de l’agence. ${n0(U.late)} attendent depuis plus d’une semaine (${euros(U.late_total)}). Source : `, `The ${U.top.length} most urgent, at the site’s price list. ${n0(U.late)} have waited over a week (${euros(U.late_total)}). Source: `) + 'interventions_idf.csv, interventions_lyon.csv' },
    renew: { label: T('Contrats à renouveler', 'Contracts to renew'), n: R.todo, title: T(`${n0(R.count)} contrats finissent dans les 90 jours : ${euros(R.total)} par an`, `${n0(R.count)} contracts end within 90 days: ${euros(R.total)} a year`),
      hint: T('Sans la signature du client, ils s’arrêtent.', 'Without the customer’s signature they stop.') + (R.count > R.todo ? ` ${T(`${plural(R.count - R.todo, 'proposition envoyée', 'propositions envoyées')}.`, `${plural(R.count - R.todo, 'proposal', 'proposals')} sent.`)}` : ''),
      body: () => rows(R.top.map((x) => row(euros(x.price), T('HT par an', 'excl. VAT a year'), x.customer, `${h(x.contract)} · ${h(x.tier)} · ${TODO[x.who] || h(x.step)}`, `${T('Finit le ', 'Ends ')}${dayName(x.end)} ${left(x.days_left)}`, follow('renewal', x.contract, T('Marquer envoyé', 'Mark as sent'))))),
      foot: T(`Les ${R.top.length} plus proches. La proposition part au plus tard un mois avant la fin. ${n0(R.lapsed)} autres ont fini ces 90 derniers jours. Source : `, `The ${R.top.length} closest. The proposal goes out one month before the end at the latest. ${n0(R.lapsed)} others ended in the last 90 days. Source: `) + h(R.source) },
    leaks: { label: T('Contrôles de fuite', 'Leak checks'), n: F.nearby, title: T(`${n0(F.nearby)} contrôles de fuite en retard, sans trajet en plus : ${euros(F.nearby_total)}`, `${n0(F.nearby)} overdue leak checks with no extra trip: ${euros(F.nearby_total)}`),
      hint: T('Un technicien va déjà chez ces clients cette semaine. Il demande l’accord du client ; la lettre est prête.', 'A technician already goes to these customers this week, and asks them first. The letter is ready.')
        + (F.added ? ` ${T(`${plural(F.added, 'contrôle ajouté', 'contrôles ajoutés')} aux visites (${euros(F.added_total)}).`, `${plural(F.added, 'check', 'checks')} added to visits (${euros(F.added_total)}).`)}` : '') + (F.done ? ` ${T(`${plural(F.done, 'fait', 'faits')}.`, `${F.done} done.`)}` : ''),
      body: () => rows(F.top.map((x) => row(money(x.price), T('HT', 'excl. VAT'), x.customer, `${h(x.machine)} · ${city(x.site)} · ${x.last ? T('dernier contrôle ', 'last check ') + new Date(x.last).toLocaleDateString(locale(), { day: 'numeric', month: 'short', year: 'numeric' }) : T('aucun contrôle connu', 'no check on record')}`, x.visit ? `${T('Visite ', 'Visit ')}${dayName(x.visit.day)}, ${x.visit.slot.slice(0, 5)}<br><span class="faint">${h(x.visit.id)}</span>` : `<span class="faint">${T('Aucune visite prévue', 'No visit planned')}</span>`,
        follow('fgas', x.machine, x.visit ? T('Ajouter', 'Add to visit') : T('Marquer lettre envoyée', 'Mark letter as sent')), letter(T('Lettre au client', 'Letter to the customer'), x.letter)))),
      foot: T(`${n0(F.count)} machines sans contrat sont en retard en tout (${euros(F.total)} HT au tarif). Obligatoire dès 5 t CO2 équivalent (règlement F-gas). Lettre rédigée par le code, pas par l’IA. Source : `, `${n0(F.count)} machines without a contract are overdue in all (${euros(F.total)} excl. VAT at the price list). Required from 5 t CO2 equivalent (F-gas regulation). Letter written by code, not by AI. Source: `) + h(F.source) },
    offers: { label: T('Contrats à proposer', 'Contracts to offer'), n: O.count, title: T(`${n0(O.count)} clients auraient payé moins avec un contrat`, `${n0(O.count)} customers would have paid less with a contract`),
      hint: T('L’offre s’imprime sur leur prochaine facture.', 'The offer is printed on their next invoice.'),
      body: () => rows(O.top.map((x) => row(euros(x.saving), T('économie', 'saving'), x.customer, T(`${plural(x.breakdowns, 'panne', 'pannes')}, ${euros(x.paid)} payés en 12 mois`, `${plural(x.breakdowns, 'breakdown', 'breakdowns')}, ${euros(x.paid)} paid in 12 months`), `${h(x.tier)}, ${euros(x.fee)} ${T('par an', 'a year')}<br><span class="faint">${T(`total avec ce contrat ${euros(x.total)}`, `total with this contract ${euros(x.total)}`)}</span>`, '', x.footer ? letter(T('Texte sur sa facture', 'Text on their invoice'), x.footer) : ''))),
      foot: T(`Les ${O.top.length} premiers, sans contrat et avec 3 pannes ou plus en 12 mois, au tarif 2026. ${euros(O.saving)} d’économie au total sur le passé : pas une promesse. Source : `, `The first ${O.top.length}, without a contract and with 3 or more breakdowns in 12 months, at 2026 prices. ${euros(O.saving)} saved in all on past visits: not a promise. Source: `) + `${h(O.source)}, conditions_contrats_2026.md` },
  };
  const key = lists[S.mtab] ? S.mtab : o.counts.review || o.counts.owed ? 'new' : 'late', it = lists[key];
  S.mtab = key;  // stay on this list when its last invoice is dealt with
  return `<section class="stack"><div><h2>${it.title}</h2><p class="hint">${it.hint}</p></div>
    <div class="segment">${Object.entries(lists).map(([k, t]) => `<button aria-pressed="${k === key}" data-act="mtab" data-key="${k}">${t.label} <span class="num">${n0(t.n)}</span></button>`).join('')}</div>
    ${it.body()}${it.foot ? `<p class="faint source">${it.foot}</p>` : ''}</section>`;
}
// One request: closed it is a line; open it answers who to send, then what to load.
function requestCard(r, open) {
  const c = r.customer, options = r.proposals || [];
  const head = `<button class="req-head" data-act="pick" data-id="${r.id}" aria-expanded="${open}"><span class="grow"><strong>${h(c.name)}</strong><br><span class="soft">${machine(r.machine)} · ${symptom(r)}</span></span>
    <span class="req-when">${prioTag(r.priority)}<br><span class="faint">${T('avant ', 'before ')}${dayName(r.deadline)}, ${hour(r.deadline)}</span></span></button>`;
  if (!open) return `<article class="card req"${fresh(r)}>${head}</article>`;
  const why = S.why === r.id;
  return `<article class="card req open"${fresh(r)}>${head}<div class="req-body">
    ${said(r)}${liveDispatch.delivery(r)}
    <div><h3>${T('Qui envoyer', 'Who to send')}</h3>
      ${options.map((p, i) => `<div class="send"><div class="grow"><strong>${h(p.name)}</strong> <span class="soft">${dayName(p.day)}, ${slot(p.slot)}</span><br><span class="faint">${facts(p)}</span>${warnings(p)}
        ${why ? `<ul class="reasons why">${p.reasons.filter((x) => x[0]).map((x) => `<li class="${x[0] > 0 ? '' : 'minus'}" title="${x[0] > 0 ? '+' : ''}${x[0]} points">${h(reason(x[1]))}</li>`).join('')}</ul>` : ''}</div>
        <button class="btn small ${i ? 'ghost' : ''}" data-act="assign" data-move="${h(p.move?.id)}" data-owner="${h(p.hold?.owner)}" data-id="${r.id}" data-tech="${p.tech}" data-day="${p.day}" data-slot="${p.slot}">${T('Envoyer', 'Send')} ${h(p.name.split(' ')[0])}</button></div>`).join('')
        || `<p class="soft">${T('Aucun technicien libre sur ces créneaux.', 'No technician is free in these slots.')}</p>`}
      ${options.length ? `<button class="link" data-act="why" data-id="${r.id}" aria-expanded="${why}">${why ? T('Masquer les raisons', 'Hide the reasons') : T('Pourquoi cet ordre ?', 'Why this order?')}</button>` : ''}</div>
    <div>${parts(r, false, true)}</div>
    <p class="faint">${h(c.address || '')}, ${h(c.postcode || '')} ${h(c.city || '')} · ${r.plan ? T(`Contrat ${h(r.plan)}`, `${h(r.plan)} contract`) : T('Sans contrat', 'No contract')} · ${r.site === 'PARIS' ? T('Agence de Paris', 'Paris site') : T('Agence de Lyon', 'Lyon site')}</p></div></article>`;
}
// The few things that tell one technician from another, in one line.
const facts = (p) => [p.strategies.includes('balanced') && T('Recommandé', 'Recommended'), p.km != null && `+${p.km.toLocaleString(locale(), { maximumFractionDigits: 1 })} km`,
  h(T(...(LEVEL[p.level] || [p.level, p.level]))), p.strategies.includes('same') && T('déjà venu pour cette panne', 'came for this breakdown before'),
  p.hold && `${p.hold.pickup || p.pickup ? T('prend la pièce au dépôt', 'picks the part up at the depot') : T('pièce dans son camion', 'part in the van')} (${h(p.hold.ref)})`].filter(Boolean).join(' · ');
const warnings = (p) => [!p.on_time && T('Après le délai promis', 'Later than promised'),
  p.move && T(`Il faut d’abord l’accord de ${h(p.move.name)} pour passer au ${dayName(p.move.day)}, ${slot(p.move.slot)}`, `${h(p.move.name)} must first agree to move to ${dayName(p.move.day)}, ${slot(p.move.slot)}`)].filter(Boolean).map((t) => `<br><span class="where wait">${t}</span>`).join('');
function logLine(l) {
  const who = { customer: T('Le client', 'The customer'), office: T('Le bureau', 'The office'), technician: T('Le technicien', 'The technician'), ai: T('L’IA', 'The AI') }[l.who];
  const what = {
    cancelled: T('annule la demande','cancels the request'), received_part: T('livraison','delivery')+' '+h(l.part),
    rescheduled: T('reporte la visite','reschedules the visit')+' '+h(l.day)+' '+h(l.slot),
    delay: T('signale un retard de ', 'reports an overrun of ') + l.minutes + ' min', reassigned: T('remplace par ', 'reassigns to ') + h(l.tech),
    created: l.who === 'office' ? T('a noté une demande par téléphone', 'noted a request by phone') : T('a envoyé une demande', 'sent a request'), assigned: T('a envoyé ', 'sent ') + h(l.tech || ''), loaded: T('a chargé ', 'loaded ') + h(l.part || ''),
    reserved: T(`a réservé ${h(l.part)} pour ${h(l.tech)}`, `reserved ${h(l.part)} for ${h(l.tech)}`), released: T(`a annulé la réservation de ${h(l.part)}`, `released ${h(l.part)}`),
    on_the_way: T(`est parti, arrivée dans ${l.minutes} min`, `left, arriving in ${l.minutes} min`), arrived: T('est arrivé', 'arrived'), read_report: T('a lu le compte rendu', 'read the report'), read_symptom: `${T('a compris', 'understood')} « ${code(l.code)} »`,
    closed: T('a clos la visite', 'closed the visit') + (l.total != null ? ` (${money(l.total)})` : ''), confirmed: T('confirme que ça marche', 'confirms it works'),
    renewal_sent: T(`a envoyé la proposition de renouvellement ${h(l.contract)}`, `sent the renewal proposal ${h(l.contract)}`),
    leak_check_added: T(`a ajouté le contrôle d’étanchéité de ${h(l.machine)} à la visite ${h(l.visit)}`, `added the leak check of ${h(l.machine)} to visit ${h(l.visit)}`),
    leak_letter_sent: T(`a envoyé la lettre de contrôle d’étanchéité pour ${h(l.machine)}`, `sent the leak check letter for ${h(l.machine)}`),
    still_broken: T('dit que c’est toujours en panne', 'says it is still broken'), approved: T('a validé la facture', 'approved the invoice') + (l.total != null ? ` (${money(l.total)})` : ''), paid: T('a marqué la facture payée', 'marked the invoice paid'),
  }[l.action] || l.action;
  return `<div><strong>${who}</strong> ${l.automatic ? '[Auto]' : ''} ${what}, ${h(l.customer)}</div>`;
}

// --- Technician
function viewTech() {
  if (!S.techs.length) return `<div class="phone stack-l"><div class="sk title"></div>${skeleton(4)}</div>`;
  const me = S.techs.find((t) => t.id === S.tech), today = S.meta.now.slice(0, 10);
  const now = S.day.filter((r) => r.day === today);
  const open = S.day.some((r) => r.id === S.open) ? S.open : ((S.day.find((r) => r.status !== 'assigned') || S.day[0] || {}).id);
  const days = [...new Set(S.day.map((r) => r.day))];
  return `<div class="phone stack-l">
    <div class="stack"><div><h1>${T('Bonjour', 'Hello')} ${h(me.name.split(' ')[0])}</h1>
      <p class="lede">${now.length ? T(`${plural(now.length, 'visite', 'visites')} aujourd’hui.`, `${plural(now.length, 'visit', 'visits')} today.`) : T('Pas de visite aujourd’hui.', 'No visit today.')}</p></div>
      <label class="switch faint">${T('Démo : technicien', 'Demo: technician')} <select id="tech">${S.techs.map((t) => `<option value="${t.id}" ${t.id === S.tech ? 'selected' : ''}>${h(t.name)}, ${t.site === 'PARIS' ? 'Paris' : 'Lyon'}, ${((n) => T(`${n} aujourd’hui`, `${n} today`))(t.id === S.tech ? now.length : t.visits)}</option>`).join('')}</select></label></div>
    ${S.result ? resultCard(S.result) : ''}
    ${vanCard(now)}
    ${S.day.length ? days.map((d) => `<section class="stack"><h2>${d === today ? T('Aujourd’hui, ', 'Today, ') : ''}${dayName(d)}</h2>
      ${S.day.filter((r) => r.day === d).map((r) => (r.id === open ? visitCard(r) : visitRow(r))).join('')}</section>`).join('') : `<div class="empty">${T('Aucune visite prévue cette semaine.', 'No visit planned this week.')}</div>`}${foot()}</div>`;
}
const visitKind = (r) => T(...(KIND[r.kind] || KIND.depannage));
const visitRow = (r) => `<button class="pick" data-act="open" data-id="${r.id}"${fresh(r)}><strong class="num time">${r.slot.slice(0, 5)}</strong><span class="grow"><strong>${h(r.customer.name)}</strong><br><span class="faint">${visitKind(r)} · ${machine(r.machine)}</span></span>${r.status !== 'assigned' ? `<span class="tag wait">${T(...STATUS[r.status])}</span>` : r.priority === 'P1' ? prioTag('P1') : ''}</button>`;
// What to put in the van before leaving: the parts today's visits need for sure, and the likely ones.
const LIKELY = 0.1;
function vanCard(visits) {
  const rows = [];
  for (const r of visits) {
    if (r.status !== 'assigned' || r.kind === 'preventive') continue;
    for (const p of r.parts) {
      const at = spot(r, p), inVan = !!at && at.place === 'van', loaded = r.loaded.includes(p.ref);
      if (r.need || (p.p >= LIKELY && (inVan || loaded || canTake(at)))) rows.push({ r, p, at, inVan, loaded });  // a likely part out of reach is not something to take
    }
  }
  if (!rows.length) return '';
  rows.sort((a, b) => !!b.r.need - !!a.r.need || b.p.p - a.p.p);
  const left = rows.filter((x) => canTake(x.at) && !x.loaded).length;
  const stuck = rows.filter((x) => x.r.need && !x.inVan && !x.loaded && !canTake(x.at)).length;
  const todo = [left && T(`${plural(left, 'pièce', 'pièces')} à prendre pour les visites d’aujourd’hui.`, `${plural(left, 'part', 'parts')} to take for today’s visits.`),
    stuck && T(`${plural(stuck, 'pièce indispensable n’est', 'pièces indispensables ne sont')} pas à l’agence : appelez le bureau avant de partir.`, `${plural(stuck, 'needed part is', 'needed parts are')} not at your site: call the office before you leave.`)].filter(Boolean).join(' ');
  return `<section class="card stack van"><div><h2>${T('Avant de quitter l’agence', 'Before you leave the depot')}</h2>
    <p class="hint">${todo || (rows.every((x) => x.inVan || x.loaded) ? T('Votre camion a ce qu’il faut pour aujourd’hui.', 'Your van has what today’s visits need.') : T('Rien à prendre à l’agence.', 'Nothing to pick up at the depot.'))}</p></div>
    <div class="parts">${rows.map(({ r, p, at, inVan, loaded }) => `<div class="part known"><div class="between"><div><div>${h(partName(p.name))} ${r.need ? '' : `<span class="tag">${T(`probable à ${pct(p.p)}`, `${pct(p.p)} likely`)}</span>`}</div>
      <div class="faint">${r.slot.slice(0, 5)}, ${h(r.customer.name)}</div><div class="faint">${place(at)}</div></div>
      ${inVan ? '' : loaded ? `<span class="tag ok">${T('Chargée', 'Loaded')}</span>` : canTake(at) ? `<button class="btn ghost small" data-act="take" data-id="${r.id}" data-ref="${p.ref}">${T('Je la prends', 'I take it')}</button>` : ''}</div></div>`).join('')}</div></section>`;
}
// The likely parts, or the plain answer that none stands out. The rest waits behind a link.
function visitParts(r) {
  if (r.kind === 'preventive') return '';
  if (!r.parts.length) return parts(r);
  const likely = r.parts.filter((p) => r.need || p.p >= LIKELY), rest = r.parts.filter((p) => !likely.includes(p)), open = S.more === r.id;
  const waiting = r.status === 'assigned', listed = r.day === S.meta.now.slice(0, 10);  // today's likely parts are already in "Before you leave the depot"
  const usual = r.no_part == null ? '' : T(`${pct(r.no_part)} des pannes semblables n’ont demandé aucune pièce.`, `${pct(r.no_part)} of similar breakdowns needed no part.`);
  return `<div><h3>${r.need ? T('Pièce à apporter', 'Part to bring') : likely.length ? T('Pièces probables', 'Likely parts') : T('Aucune pièce ne se détache', 'No part stands out')}</h3>
    ${r.need || !usual ? '' : `<p class="hint">${usual}</p>`}
    ${likely.length ? `<div class="parts">${likely.map((p) => partRow(r, p, waiting && !listed)).join('')}</div>` : ''}
    ${r.need || (!rest.length && !r.reliability) ? '' : `<button class="link" data-act="more" data-id="${r.id}" aria-expanded="${open}">${open ? T('Masquer', 'Hide') : rest.length ? T('Voir les pièces possibles', 'See the possible parts') : T('Peut-on s’y fier ?', 'How reliable is this?')}</button>`}
    ${open ? `${trustLine(r.reliability)}${rest.length ? `<div class="parts">${rest.map((p) => partRow(r, p, waiting)).join('')}</div>` : ''}` : ''}</div>`;
}
// Leak checks the office added to this visit (core.follow_up). The technician asks the customer, and says at the end which ones were done.
const leakCard = (r) => (r.extras.length ? `<div><h3>${T('Aussi sur place : contrôle d’étanchéité', 'Also on site: leak check')}</h3>
    <p class="hint">${T('En retard et obligatoire. Demandez l’accord du client avant de commencer.', 'Overdue and required by law. Ask the customer before you start.')}</p>
    ${r.extras.map((x) => `<p>${machine(x)}<br><span class="faint">${h(x.machine)} · ${money(x.price)} ${T('HT', 'excl. VAT')}</span></p>`).join('')}</div>` : '');
function visitCard(r) {
  const c = r.customer, addr = `${c.address || ''}, ${c.postcode || ''} ${c.city || ''}`;
  const map = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(addr)}`;
  const busy = [S.leaving, S.closing].some((x) => x && x.id === r.id), back = `<button class="link center" data-act="back">${T('Retour', 'Back')}</button>`;
  let act = '';
  if (S.leaving && S.leaving.id === r.id) {
    const eta = new Date(new Date(S.meta.now).getTime() + S.leaving.minutes * 60000);
    act = `<div class="stack"><div><h3>${T('Combien de minutes de trajet ?', 'How many minutes of travel?')}</h3>
      <p class="hint">${T('43 min est le trajet habituel à Paris. Corrigez avec votre GPS.', '43 min is the usual trip in Paris. Correct it with your sat nav.')} <a href="${map}" target="_blank" rel="noopener">${T('Ouvrir l’itinéraire', 'Open the route')}</a></p></div>
      <div class="stepper"><button data-act="minutes" data-by="-5" aria-label="-5">−</button><strong class="num">${S.leaving.minutes}</strong><button data-act="minutes" data-by="5" aria-label="+5">+</button></div>
      <p class="soft center">${T('Le client verra : arrivée vers ', 'The customer will see: arriving at about ')}<strong>${String(eta.getHours()).padStart(2, '0')}:${String(eta.getMinutes()).padStart(2, '0')}</strong></p>
      <button class="btn big" data-act="go" data-id="${r.id}">${T('Je pars, prévenir le client', 'I am leaving, tell the customer')}</button>${back}</div>`;
  } else if (S.closing && S.closing.id === r.id) act = closingForm(r) + back;
  else if (r.status === 'assigned') act = `<button class="btn big" data-act="leaving" data-id="${r.id}">${T('En route', 'On my way')}</button>`;
  else if (r.status === 'on_the_way') act = `<p class="soft center">${T('Le client attend votre arrivée vers ', 'The customer expects you at about ')}<strong>${hour(r.eta)}</strong></p><button class="btn big" data-act="arrive" data-id="${r.id}">${T('Je suis arrivé', 'I have arrived')}</button>`;
  else if (r.status === 'on_site') act = `<button class="btn big red" data-act="closing" data-id="${r.id}">${T('Terminer la visite', 'Finish the visit')}</button>${liveDispatch.delay(r)}`;
  return `<article class="card stack"${fresh(r)}>
    <div class="between"><strong class="num">${slot(r.slot)}</strong>${r.priority === 'P1' ? prioTag('P1') : ''}</div>
    <div><h3>${h(c.name)}</h3><a class="faint" href="${map}" target="_blank" rel="noopener">${h(addr)}</a></div>
    <div><p>${machine(r.machine)}</p><p class="soft">${r.need || r.code || r.text || r.kind === 'preventive' ? symptom(r) : visitKind(r)}</p>${said(r)}</div>
    ${track(r)}
    ${act}
    ${busy ? '' : leakCard(r) + liveDispatch.stock(r) + visitParts(r)}</article>`;
}
// Voice: the browser turns speech into text and the report is read as soon as the technician stops talking.
// Browsers without speech recognition keep the text box, which does the same job.
const Speech = () => window.SpeechRecognition || window.webkitSpeechRecognition;
let mic = null;
function listen(id) {
  const f = S.closing, before = f.text.trim(), rec = mic = new (Speech())();
  rec.lang = S.lang === 'fr' ? 'fr-FR' : 'en-US';  // it listens in the language of the screen
  rec.interimResults = true;
  f.listening = true; f.unheard = null; f.read = null;
  rec.onresult = (e) => {
    if (S.closing !== f) return rec.abort();
    f.text = [before, ...Array.from(e.results, (x) => x[0].transcript.trim())].filter(Boolean).join(' ').slice(0, 800);
    const box = document.getElementById('said');
    if (box) { box.value = f.text; box.scrollTop = box.scrollHeight; }
  };
  rec.onerror = (e) => { f.unheard = e.error; };
  rec.onend = async () => {
    if (mic === rec) mic = null;
    f.listening = false;
    if (S.closing !== f || S.role !== 'tech') return;
    if (f.text.trim() === before) { f.unheard = f.unheard || 'no-speech'; return render(true); }
    f.unheard = null; progress(true);
    try { await ACTIONS.read({ id }); await refresh(true); } finally { progress(false); }
  };
  try { rec.start(); } catch (e) { mic = null; f.listening = false; f.unheard = 'failed'; }
}
// What the reading left open, in words.
function doubts(x) {
  const doubt = (d) => ({
    minutes_missing: T('La durée n’est pas dite : vérifiez les minutes.', 'No duration mentioned: check the minutes.'),
    minutes_implausible: T(`Durée de ${h(d.value)} min écartée : vérifiez les minutes.`, `${h(d.value)} min ignored: check the minutes.`),
    missing_part_not_named: T('Choisissez la pièce qui manque.', 'Pick the missing part.'),
    unknown_part: T(`${h(d.value)} ne va pas avec cette machine.`, `${h(d.value)} does not match this machine.`),
    odd_quantity: T(`Quantité à vérifier : ${h(d.value)}.`, `Check the quantity: ${h(d.value)}.`),
    part_in_text_not_read: T(`${h(d.value)} est dans votre texte mais n’est pas sélectionnée.`, `${h(d.value)} is in your text but not selected.`),
  }[d.code] || h(d.value));
  return x && x.ok && x.doubts.length ? `<ul class="reasons">${x.doubts.map((d) => `<li>${doubt(d)}</li>`).join('')}</ul>` : '';
}
// The AI model fills in the form from one sentence. The technician still checks it and sends it.
function dictation(r) {
  const f = S.closing, x = f.read;
  const why = { no_connection: T('Pas de réseau.', 'No connection.'), too_long: T('Texte trop long : deux ou trois phrases suffisent.', 'Too long: two or three sentences are enough.') };
  const unheard = { 'not-allowed': T('Le micro est bloqué. Autorisez-le dans le navigateur ou écrivez.', 'The microphone is blocked. Allow it in the browser, or type.'), 'no-speech': T('Je n’ai rien entendu. Réessayez ou écrivez.', 'I did not hear anything. Try again, or type.') };
  return `<div class="stack"><h3>${T('Racontez la visite', 'Describe the visit')}</h3>
    ${Speech() ? `<button class="btn big ${f.listening ? 'red' : ''}" data-act="dictate" data-id="${r.id}" ${f.reading ? 'disabled' : ''}>${f.listening ? T('J’écoute… Touchez pour finir', 'Listening… Tap to finish') : T('Dicter', 'Dictate')}</button>` : ''}
    ${f.unheard ? `<p class="soft" role="status">${unheard[f.unheard] || T('La dictée ne marche pas ici. Écrivez dans la case.', 'Dictation does not work here. Type in the box.')}</p>` : ''}
    <textarea id="said" maxlength="800" ${f.listening ? 'readonly' : ''} placeholder="${T('Ex. : compresseur changé, 1 h 15 sur place, ça marche', 'E.g. compressor replaced, 1 h 15 on site, works again')}">${h(f.text)}</textarea>
    <button class="btn ghost" data-act="read" data-id="${r.id}" ${f.reading || f.listening ? 'disabled' : ''}>${f.reading ? T('Lecture en cours…', 'Reading…') : T('Remplir le rapport', 'Fill in the report')}</button>
    ${x && !x.ok ? `<p class="soft" role="status">${why[x.reason] || T('Lecture impossible pour le moment.', 'Cannot read it right now.')} ${T('Réessayez ou remplissez à la main.', 'Try again, or fill it in by hand.')}</p>` : ''}
    <button class="link center" data-act="byhand">${T('Remplir à la main', 'Fill it in by hand')}</button></div>`;
}
function closingForm(r) {
  const f = S.closing, missing = f.outcome === 'piece_a_commander';
  const choose = (f.read && f.read.ok && f.read.choose) || [], asked = choose.flatMap((c) => c.refs);
  const options = [...new Set([...r.parts.map((p) => p.ref), ...r.loaded, ...f.parts])].filter((ref) => !asked.includes(ref));
  const chip = (ref, label) => `<button class="chip" aria-pressed="${f.parts.includes(ref)}" data-act="used" data-ref="${ref}">${label}${f.parts.includes(ref) && f.qty[ref] && f.qty[ref] !== 1 ? ` × ${f.qty[ref]}` : ''}</button>`;
  // Which of the references that fit is the likely one: what is in the van first, then what the parts model expects.
  const hint = (c, ref) => { const p = r.parts.find((x) => x.ref === ref);
    const why = [(c.van || []).includes(ref) && T('dans votre camion', 'in your van'), p && T(`probable à ${pct(p.p)}`, `${pct(p.p)} likely`)].filter(Boolean);
    return why.length ? `<small>${why.join(', ')}</small>` : ''; };
  const unclear = choose.filter((c) => !c.refs.some((ref) => f.parts.includes(ref)));
  const ask = (c) => `<div class="ask ${unclear.includes(c) ? '' : 'ok'}"><p><strong>${T(`Quelle référence pour « ${h(heardAs(c.words))} » ?`, `Which reference for “${h(heardAs(c.words))}”?`)}</strong></p>
      ${c.refs.length ? `<p class="hint">${h(partName(nameOf(c.refs[0])).replace(/\s*\d*$/, ''))}. ${T('Vérifiez la référence sur la pièce.', 'Check the reference on the part.')}</p><div class="chips">${c.refs.map((ref) => chip(ref, h(ref) + hint(c, ref))).join('')}</div>` : `<p class="hint">${T('Rien de tel au catalogue pour cette machine. Cherchez-la dans la liste.', 'Nothing like it in the catalogue for this machine. Look for it in the list.')}</p>`}</div>`;
  const told = f.read && f.read.ok, checked = r.extras.map((x) => `<button class="chip" aria-pressed="${f.checks.includes(x.machine)}" data-act="checked" data-m="${h(x.machine)}">${machine(x)} <small>${h(x.machine)}</small></button>`).join('');
  const send = `${f.outcome === 'resolu' && unclear.length ? `<p class="where wait">${T('Pièce non choisie : le bureau vérifiera la facture avant de l’envoyer.', 'Part not chosen: the office will check the invoice before it goes out.')}</p>` : ''}
      <button class="btn big" data-act="close" data-id="${r.id}" ${missing && !f.parts.length ? 'disabled' : ''}>${T('Envoyer le rapport au bureau', 'Send the report to the office')}</button>`;
  if (S.meta.ai && !f.hand && !told) return dictation(r);
  if (told && !f.hand) {  // read: a short summary to check, with only the questions still open
    const line = (label, value) => `<div class="sum"><span class="faint">${label}</span><span>${value}</span></div>`;
    const named = f.parts.map((ref) => `${h(partName(nameOf(ref)))}${f.qty[ref] && f.qty[ref] !== 1 ? ` × ${f.qty[ref]}` : ''} <span class="faint">${h(ref)}</span>`).join('<br>');
    return `<div class="stack"><div role="status"><h3>${T('Vérifiez et envoyez', 'Check and send')}</h3><p class="hint">${T('Rempli par l’IA à partir de vos mots.', 'Filled in by AI from your words.')}</p></div>
      <div><p class="quote">« ${h(f.text.trim())} »</p><button class="link" data-act="retell">${T('Modifier le texte', 'Change the text')}</button></div>
      <div>${line(T('Résultat', 'Result'), `<strong>${{ resolu: T('Réparé', 'Fixed'), piece_a_commander: T('Il manque une pièce', 'A part is missing'), non_resolu: T('Cause non trouvée', 'Cause not found') }[f.outcome]}</strong>`)}
      ${f.outcome === 'non_resolu' ? '' : line(missing ? T('Pièce manquante', 'Missing part') : T('Pièces changées', 'Parts replaced'), named || (unclear.length ? `<span class="where wait">${T('À préciser ci-dessous', 'Choose below')}</span>` : T('Aucune', 'None')))}
      ${line(T('Sur place', 'On site'), `<span class="stepper small"><button data-act="spent" data-by="-15" aria-label="-15">−</button><strong class="num">${f.minutes} min</strong><button data-act="spent" data-by="15" aria-label="+15">+</button></span>`)}</div>
      ${doubts(f.read)}${unclear.map(ask).join('')}
      ${r.extras.length ? `<div><h3>${T('Contrôles d’étanchéité faits', 'Leak checks done')}</h3><p class="hint">${T('Seuls ceux que vous choisissez sont facturés.', 'Only the ones you pick are billed.')}</p><div class="chips">${checked}</div></div>` : ''}
      ${send}<button class="link center" data-act="byhand">${T('Corriger à la main', 'Correct it by hand')}</button></div>`;
  }
  return `<div class="stack">${S.meta.ai ? `<button class="link" data-act="retell">${T('Plutôt raconter la visite', 'Describe the visit instead')}</button>` : ''}${doubts(f.read)}${step(1, T('Comment ça s’est passé ?', 'How did it go?'))}<div class="chips">
      <button class="chip" aria-pressed="${f.outcome === 'resolu'}" data-act="outcome" data-o="resolu">${T('Réparé', 'Fixed')}</button>
      <button class="chip" aria-pressed="${missing}" data-act="outcome" data-o="piece_a_commander">${T('Il manque une pièce', 'A part is missing')}</button>
      <button class="chip" aria-pressed="${f.outcome === 'non_resolu'}" data-act="outcome" data-o="non_resolu">${T('Cause non trouvée', 'Cause not found')}</button></div>
    ${f.outcome && f.outcome !== 'non_resolu' ? `${step(2, missing ? T('Quelle pièce manque ?', 'Which part is missing?') : T('Quelles pièces avez-vous changées ?', 'Which parts did you replace?'))}
      ${missing || choose.length ? '' : `<p class="hint">${T('Aucune ? Ne choisissez rien.', 'None? Pick nothing.')}</p>`}
      ${choose.map(ask).join('')}
      <div class="chips">${options.map((ref) => chip(ref, partLabel(ref))).join('')}</div>
      <select id="other" aria-label="${T('Autre pièce', 'Another part')}"><option value="">${T('Une autre pièce du catalogue', 'Another part from the catalogue')}</option>${S.meta.catalogue.map((p) => `<option value="${p.ref}">${h(partName(p.name))}, ${p.ref}</option>`).join('')}</select>` : ''}
    ${f.outcome && r.extras.length ? `${step(f.outcome === 'non_resolu' ? 2 : 3, T('Quels contrôles d’étanchéité avez-vous faits ?', 'Which leak checks did you do?'))}
      <p class="hint">${T('Seuls ceux que vous choisissez sont facturés. Les autres retournent au bureau.', 'Only the ones you pick are billed. The others go back to the office.')}</p>
      <div class="chips">${checked}</div>` : ''}
    ${f.outcome ? `${step((f.outcome === 'non_resolu' ? 2 : 3) + (r.extras.length ? 1 : 0), T('Combien de minutes sur place ?', 'How many minutes on site?'))}
      ${f.checks.length ? `<p class="hint">${T('Sans le temps du contrôle d’étanchéité, qui a son propre prix.', 'Without the time of the leak check, which has its own price.')}</p>` : ''}
      <div class="stepper"><button data-act="spent" data-by="-15" aria-label="-15">−</button><strong class="num">${f.minutes}</strong><button data-act="spent" data-by="15" aria-label="+15">+</button></div>
      ${send}` : ''}</div>`;
}
function resultCard(x) {
  const v = x.visits[x.visits.length - 1], fixed = v.outcome === 'resolu';
  return `<article class="card stack"><div class="between"><h3>${fixed ? T('Rapport envoyé. Voici la facture calculée.', 'Report sent. Here is the invoice, calculated.') : T('Rapport envoyé. Le bureau planifie le retour.', 'Report sent. The office schedules the return visit.')}</h3><button class="btn ghost small" data-act="dismiss">${T('Fermer', 'Close')}</button></div>
    <p class="soft">${h(x.customer.name)}</p>${v.invoice.status === 'to_review' ? `<p class="where wait">${T('Le bureau vérifie cette facture avant de l’envoyer au client.', 'The office checks this invoice before it goes to the customer.')}</p>` : ''}${invoiceTable(v, x.plan)}
    ${v.learned ? `<div><h3>${T('Le modèle de pièces a appris de cette visite', 'The parts model learned from this visit')}</h3>
      <p class="hint">${T('Probabilité de chaque pièce pour la prochaine panne semblable.', 'Likelihood of each part for the next similar breakdown.')}</p>
      <ul class="reasons">${v.learned.map((l) => `<li><b class="w">${pct1(l.after)}</b>${h(partName((S.meta.catalogue.find((p) => p.ref === l.ref) || {}).name || l.ref))} <span class="faint">${T('avant', 'was')} ${pct1(l.before)}</span></li>`).join('')}</ul></div>` : ''}</article>`;
}

// --- Chrome, data and events
function chrome() {
  document.documentElement.lang = S.lang;
  const roles = [['customer', T('Client', 'Customer')], ['office', T('Bureau', 'Office')], ['tech', T('Technicien', 'Technician')]];
  document.getElementById('roles').innerHTML = `<span class="as">${T('Voir comme', 'View as')}</span>` + roles.map(([k, v]) => `<button type="button" data-role="${k}" aria-pressed="${S.role === k}">${v}</button>`).join('');
  document.getElementById('lang').innerHTML = [['fr', 'Français'], ['en', 'English']].map(([k, v]) => `<button type="button" data-lang="${k}" aria-pressed="${S.lang === k}">${v}</button>`).join('');
  const notice = document.getElementById('notice');
  notice.hidden = !S.offline;
  notice.textContent = T('Connexion perdue. Nouvel essai en cours.', 'Connection lost. Trying again.');
}
let shown = '';
function progress(on) {
  const p = document.getElementById('progress');
  p.className = 'progress';
  if (on) { void p.offsetWidth; p.className = 'progress on'; } else p.className = 'progress done';
}
function render(force) {
  const a = document.activeElement;
  if (!force && a && ['TEXTAREA', 'INPUT', 'SELECT'].includes(a.tagName)) return;
  chrome();
  const html = S.role === 'learn' ? viewLearn() : S.role === 'office' ? viewOffice() : S.role === 'tech' ? viewTech() : viewCustomer();
  if (shown !== html) { document.getElementById('app').innerHTML = html; shown = html; }
  if (!document.querySelector('#app .sk')) S.quiet = false;  // still loading: what comes next is not news
  S.opened = null;
}
async function refresh(force) {
  try {
    if (!S.meta) S.meta = await api('/api/meta');
    if (S.role === 'learn') await loadLearning();
    else if (S.role === 'office') S.office = await api('/api/office');
    else if (S.role === 'tech') {
      if (!S.techs.length) S.techs = await api('/api/technicians');
      if (!S.tech) S.tech = S.techs[0].id;
      S.day = await api(`/api/technicians/${S.tech}/day`);
    } else if (S.customer) S.mine = await api(`/api/customers/${S.customer}`);
    else if (!S.examples.length) S.examples = await api('/api/customers');
  } catch (e) { /* api() has raised the connection notice; the next tick tries again */ }
  render(force);
}
// Change screen: show what we have at once, then bring fresh data.
function go(role) {
  if (S.call) ACTIONS.endcall();
  S.role = role; S.quiet = true;
  if (mic) mic.abort();
  if (location.hash.slice(1) !== role) location.hash = role;
  const app = document.getElementById('app');
  app.classList.remove('in'); void app.offsetWidth; app.classList.add('in');
  render(true); window.scrollTo(0, 0); progress(true);
  return refresh(true).finally(() => progress(false));
}
const toggle = (list, x) => (list.includes(x) ? list.filter((y) => y !== x) : [...list, x]);
const post = async (id, action, body) => {
  const result = await api(`/api/requests/${id}/${action}`, body || {});
  if (result.error) {
    window.alert(T('Visite modifiee. Verifiez le planning.', 'Visit changed. Check the latest schedule.'));
    await refresh(true);
    throw new Error(result.error);
  }
  return result;
};

// The office corrects one visit of a doubtful invoice; the server calculates it again.
const fix = (d, change) => { const v = S.office.billed.find((r) => r.id === d.id).visits[d.v]; change(v); return post(d.id, 'invoice', { visit: Number(d.v), minutes: v.minutes, parts: v.used }); };

const ACTIONS = {
  ...LEARN_ACTIONS,
  enter: (d) => { S.customer = d.ref; S.form = newForm(); },
  leave: () => { S.customer = null; S.mine = null; },
  machine: (d) => { S.form = { ...newForm(), machine: d.id, step: 2 }; S.opened = 2; },
  code: (d) => { S.form.code = d.code; S.form.step = S.opened = 3; },
  next: () => { S.form.step = S.opened = 3; },
  priority: (d) => { S.form.priority = d.p; S.form.step = S.opened = 4; },
  step: (d) => { S.form.step = S.opened = Number(d.n); },
  notify: async () => { await Notification.requestPermission(); },
  day: (d) => { const f = S.form; f.days = toggle(f.days, d.d); f.slots = f.slots.filter((s) => !slotGone(f, s)); },
  slot: (d) => { S.form.slots = toggle(S.form.slots, d.s); },
  send: async () => { const f = S.form; const call = S.call; const r = await api('/api/requests', { customer: call ? call.mine.customer.ref : S.customer, machine: f.machine, code: f.code || f.guess || null, read_by: f.code ? null : f.readBy, text: f.text.trim(), priority: f.priority, days: f.days, slots: f.slots, by: call ? 'office' : 'customer' }); if (call) { S.pick = r.id; S.call = null; } S.form = newForm(); window.scrollTo({ top: 0, behavior: 'smooth' }); },
  works: (d) => post(d.id, 'confirm', { works: !!d.yes }),
  pick: (d) => { const open = S.pick === '' ? null : (S.office.queue.find((r) => r.id === S.pick) || S.office.queue[0] || {}).id; S.pick = open === d.id ? '' : d.id; },
  why: (d) => { S.why = S.why === d.id ? null : d.id; },
  tools: () => { S.tools = !S.tools; },
  log: () => { S.log = !S.log; },
  tab: (d) => { S.tab = d.tab; S.mtab = null; S.quiet = true; if (S.call) ACTIONS.endcall(); },
  call: () => { S.call = { q: '', found: [], mine: null }; S.form = newForm(); },
  endcall: () => { S.call = null; S.form = newForm(); },
  caller: async (d) => { S.call.mine = await api('/api/customers/' + d.ref); },
  site: (d) => { S.vsite = d.site || null; },
  mtab: (d) => { S.mtab = d.key; S.quiet = true; },
  steps: () => { S.steps = !S.steps; },
  ptab: (d) => { S.ptab = d.key; },
  vtab: (d) => { S.vtab = d.key; S.vq = ''; S.vopen = null; },
  more: (d) => { S.more = S.more === d.id ? null : d.id; },
  back: () => { S.leaving = S.closing = null; },
  late: (d) => { S.late = S.late === d.id ? null : d.id; },
  visit: (d) => { S.vopen = S.vopen === d.id ? null : d.id; },
  approve: (d) => post(d.id, 'invoice'),
  ...liveDispatch.actions,
  fixpart: (d) => fix(d, (v) => { v.used = v.used.some((p) => p.ref === d.ref) ? v.used.filter((p) => p.ref !== d.ref) : [...v.used, { ref: d.ref, qty: (v.missing.find((n) => n.refs.includes(d.ref)) || {}).qty || 1 }]; }),
  fixtime: (d) => fix(d, (v) => { v.minutes = Math.max(15, v.minutes + Number(d.by)); }),
  assign: async (d) => {
    const r = await liveDispatch.actions.assign(d);
    if (!r || r.error) return;  // the slot was taken meanwhile: the office sees the new proposals
    S.tech = d.tech; S.open = d.id; S.techs = []; S.day = []; S.leaving = S.closing = S.result = null;  // the technician's screen opens on this visit
  },
  paid: (d) => post(d.id, 'paid'),
  open: (d) => { S.open = d.id; S.leaving = S.closing = null; },
  reserve: (d) => post(d.id, 'reserve', { on: !!d.on }),
  follow: (d) => api('/api/follow', { kind: d.kind, id: d.id }),
  take: (d) => post(d.id, 'parts', { ref: d.ref }),
  leaving: (d) => { S.leaving = { id: d.id, minutes: S.meta.usual_trip }; },
  minutes: (d) => { S.leaving.minutes = Math.max(5, S.leaving.minutes + Number(d.by)); },
  go: async (d) => { await post(d.id, 'travel', { tech: S.tech, action: 'leave', minutes: S.leaving.minutes }); S.leaving = null; S.quiet = true; },
  arrive: async (d) => { await post(d.id, 'travel', { tech: S.tech, action: 'arrive' }); S.quiet = true; },
  closing: (d) => { S.closing = { id: d.id, outcome: null, parts: [], checks: [], qty: {}, minutes: 60, text: '', reading: false, read: null }; },
  dictate: (d) => { if (mic) mic.stop(); else listen(d.id); },
  read: async (d) => {
    const f = S.closing;
    if (!f.text.trim()) return;
    f.reading = true; f.read = null; render(true);
    const x = await post(d.id, 'report', { text: f.text }).catch(() => ({ ok: false, reason: 'no_connection' }));
    f.reading = false; f.read = x;
    if (x.ok) {
      f.outcome = x.outcome; f.parts = x.parts.map((p) => p.ref); f.qty = Object.fromEntries(x.parts.map((p) => [p.ref, p.qty]));
      if (x.minutes) f.minutes = x.minutes;
      f.hand = !f.outcome || x.choose.some((c) => !c.refs.length) || (f.outcome === 'piece_a_commander' && !f.parts.length && !x.choose.length);  // something only the form can settle
    }
  },
  byhand: () => { S.closing.hand = true; },
  retell: () => { S.closing.hand = false; S.closing.read = null; },
  outcome: (d) => { S.closing.outcome = d.o; if (d.o === 'non_resolu') S.closing.parts = []; },
  used: (d) => {
    const f = S.closing, c = f.read && f.read.ok && f.read.choose.find((x) => x.refs.includes(d.ref));
    f.parts = toggle(f.parts, d.ref);
    if (c) f.qty[d.ref] = c.qty;
  },
  spent: (d) => { S.closing.minutes = Math.max(15, S.closing.minutes + Number(d.by)); },
  checked: (d) => { S.closing.checks = toggle(S.closing.checks, d.m); },
  close: async (d) => { const f = S.closing; S.result = await post(d.id, 'close', { outcome: f.outcome, minutes: f.minutes, parts: f.parts.map((ref) => ({ ref, qty: f.qty[ref] || 1 })), checks: f.checks, text: f.text }); S.closing = null; window.scrollTo({ top: 0, behavior: 'smooth' }); },
  dismiss: () => { S.result = null; },
};

const NET = new Set(['reserve', 'follow','liveCap', 'availability', 'cancelVisit', 'receive', 'dispatchMode', 'delay', 'send', 'works', 'assign', 'paid', 'take', 'go', 'arrive', 'close', 'read', 'approve', 'fixpart', 'fixtime', 'caller']);  // these talk to the server
const NAV = new Set(['enter', 'leave']);
document.addEventListener('click', async (e) => {
  if (e.target.closest('[data-home]')) { e.preventDefault(); S.customer = S.mine = null; return go('customer'); }
  const role = e.target.closest('[data-role]');
  if (role) return go(role.dataset.role);
  const lang = e.target.closest('[data-lang]');
  if (lang) { S.lang = lang.dataset.lang; localStorage.setItem('lang', S.lang); return render(true); }
  const el = e.target.closest('[data-act]');
  if (!el || el.disabled || el.classList.contains('busy')) return;
  const act = el.dataset.act;
  if (Object.hasOwn(scenarios.actions, act)) {
    await scenarios.actions[act](el.dataset);
    return render(true);
  }
  if (!NET.has(act) && !NAV.has(act)) { ACTIONS[act](el.dataset); return render(true); }
  if (NAV.has(act)) S.quiet = true;
  el.classList.add('busy'); progress(true);
  try { await ACTIONS[act](el.dataset); await refresh(true); } catch (err) { render(true); } finally { el.classList.remove('busy'); progress(false); }
});
let guessing = 0;
document.addEventListener('input', async (e) => {
  if (e.target.matches('.kitrate')) {  // update the euros in place: a re-render would take the focus away
    S.kitRate[e.target.dataset.site] = Math.max(0, Number(e.target.value) || 0);
    document.getElementById('kit-eur').textContent = '≈ ' + money0(S.kit.sites.reduce((a, s) => a + s.hours_year * S.kitRate[s.site], 0));
    return;
  }
  if (e.target.id === 'text') {
    const f = S.form, had = !!f.text.trim();
    f.text = e.target.value; f.code = null; f.guess = undefined; f.readBy = null;
    const line = document.getElementById('guess'); if (line) line.innerHTML = guessLine(f);
    if (had !== !!f.text.trim() || document.querySelector('.chip[data-act=code][aria-pressed=true]')) { render(true); const t = document.getElementById('text'); t.focus(); t.setSelectionRange(t.value.length, t.value.length); }
    clearTimeout(guessing);
    if (f.text.trim()) guessing = setTimeout(async () => {
      const text = f.text, x = await api('/api/understand', { machine: f.machine, text }).catch(() => null);
      if (f !== S.form || text !== f.text) return;
      f.guess = x ? x.code : null; f.readBy = x && x.by;
      const g = document.getElementById('guess'); if (g) g.innerHTML = guessLine(f); else render(true);  // already on the next question
    }, 600);
  }
  if (e.target.id === 'said') S.closing.text = e.target.value;
  if (e.target.id === 'vq') {
    S.vq = e.target.value; render(true);
    const v = document.getElementById('vq'); v.focus(); v.setSelectionRange(v.value.length, v.value.length);
  }
  if (e.target.id === 'cq') {
    const text = S.call.q = e.target.value, found = await api('/api/customers?q=' + encodeURIComponent(text));
    if (!S.call || S.call.q !== text) return;
    S.call.found = found; render(true);
    const q = document.getElementById('cq'); q.focus(); q.setSelectionRange(q.value.length, q.value.length);
  }
  if (e.target.id === 'q') {
    S.q = e.target.value;
    S.found = await api('/api/customers?q=' + encodeURIComponent(S.q));
    render(true);
    const q = document.getElementById('q'); q.focus(); q.setSelectionRange(q.value.length, q.value.length);
  }
});
document.addEventListener('change', async (e) => {
  if (e.target.matches('.fixother') && e.target.value) { await ACTIONS.fixpart({ ...e.target.dataset, ref: e.target.value }); return refresh(true); }
  if (e.target.id === 'tech') { S.tech = e.target.value; S.open = S.leaving = S.closing = S.result = null; S.quiet = true; refresh(true); }
  if (e.target.id === 'other' && e.target.value) { S.closing.parts = toggle(S.closing.parts, e.target.value); render(true); }
});
window.addEventListener('hashchange', () => { const r = location.hash.slice(1); if (r && r !== S.role) go(r); });
render(true);
refresh(true);
setInterval(refresh, 2500);
