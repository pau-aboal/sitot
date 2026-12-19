// A small neural network for the same exam as our parts model. No libraries. Called by analysis/compare_models.py,
// which sends the breakdowns on standard input and reads one JSON line back.
// Customer's words, machine type and brand -> hidden layer (ReLU) -> softmax over the parts already used on that brand. Trained with Adam.
const all = JSON.parse(require('fs').readFileSync(0));
const random = (s) => () => { s |= 0; s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };

// Returns the top-3 hit rate on `exam` after each epoch.
function train(cases, { hidden: H, epochs, l2, dropout }, seed, exam) {
  const R = random(seed), lr = 0.003, features = new Map(), parts = new Map(), ofBrand = {};
  const describe = (c) => [...c.words.map((w) => 'w:' + w), 'k:' + c.kind, 'b:' + c.brand, 'kb:' + c.kind + c.brand];
  const lessons = cases.filter((c) => c.part);
  for (const c of lessons) {
    for (const f of describe(c)) if (!features.has(f)) features.set(f, features.size);
    if (!parts.has(c.part)) parts.set(c.part, parts.size);
    (ofBrand[c.brand] ??= new Set()).add(parts.get(c.part));
  }
  for (const b in ofBrand) ofBrand[b] = [...ofBrand[b]];
  const start = (n) => { const a = new Float32Array(n); for (let i = 0; i < n; i++) a[i] = (R() * 2 - 1) * 0.1; return a; };
  const W = start(features.size * H), V = start(parts.size * H), B = new Float32Array(parts.size), names = [...parts.keys()];
  const memory = [W, V, B].map((a) => [new Float32Array(a.length), new Float32Array(a.length)]);
  const step = (a, [m, v], i, g) => { g += l2 * a[i]; m[i] = 0.9 * m[i] + 0.1 * g; v[i] = 0.999 * v[i] + 0.001 * g * g; a[i] -= lr * m[i] / (Math.sqrt(v[i]) + 1e-6); };
  const forward = (c, learning) => {
    const x = describe(c).map((f) => features.get(f)).filter((i) => i !== undefined), h = new Float32Array(H), on = [];
    for (const f of x) for (let j = 0; j < H; j++) h[j] += W[f * H + j];
    for (let j = 0; j < H; j++) { on[j] = !(h[j] < 0 || (learning && R() < dropout)); h[j] = on[j] ? (learning ? h[j] / (1 - dropout) : h[j]) : 0; }
    const options = ofBrand[c.brand] || [];
    const score = options.map((p) => { let z = B[p]; for (let j = 0; j < H; j++) z += V[p * H + j] * h[j]; return z; });
    const top = Math.max(...score), e = score.map((z) => Math.exp(z - top)), sum = e.reduce((a, b) => a + b, 0);
    return { x, h, on, options, odds: e.map((v) => v / sum) };
  };
  const rates = [];
  for (let epoch = 0; epoch < epochs; epoch++) {
    for (let i = lessons.length - 1; i > 0; i--) { const j = Math.floor(R() * (i + 1)); [lessons[i], lessons[j]] = [lessons[j], lessons[i]]; }
    for (const c of lessons) {
      const o = forward(c, true), truth = parts.get(c.part), back = new Float32Array(H), error = o.options.map((p, i) => o.odds[i] - (p === truth ? 1 : 0));
      o.options.forEach((p, i) => { for (let j = 0; j < H; j++) if (o.on[j]) back[j] += error[i] * V[p * H + j]; });
      o.options.forEach((p, i) => { if (Math.abs(error[i]) < 1e-3) return; for (let j = 0; j < H; j++) if (o.on[j]) step(V, memory[1], p * H + j, error[i] * o.h[j]); step(B, memory[2], p, error[i]); });
      for (const f of o.x) for (let j = 0; j < H; j++) if (o.on[j]) step(W, memory[0], f * H + j, back[j] / (1 - dropout));
    }
    let hits = 0;
    for (const c of exam) { const o = forward(c, false); hits += o.options.map((p, i) => [o.odds[i], names[p]]).sort((a, b) => b[0] - a[0]).slice(0, 3).some((t) => t[1] === c.part); }
    rates.push(hits / exam.length);
  }
  return { rates, weights: W.length + V.length + B.length };
}
const before = (m) => all.filter((c) => c.month < m), stalled = (a, b) => all.filter((c) => c.stalled && c.month >= a && c.month < b);
// The shape is chosen on March to May 2026, never on the exam.
let best = null, tried = 0;
for (const hidden of [16, 64]) for (const l2 of [1e-5, 1e-3]) for (const dropout of [0, 0.3]) {
  const { rates } = train(before('2026-03'), { hidden, epochs: 8, l2, dropout }, 1, stalled('2026-03', '2026-06'));
  const rate = Math.max(...rates); tried += 1;
  if (!best || rate > best.rate) best = { rate, hidden, l2, dropout, epochs: rates.indexOf(rate) + 1 };
}
const exam = stalled('2026-06', '2026-12'), runs = [1, 2, 3].map((seed) => train(before('2026-06'), best, seed, exam));
console.log(JSON.stringify({ exam: exam.length, rates: runs.map((r) => r.rates.at(-1)), weights: runs[0].weights, tried, hidden: best.hidden, epochs: best.epochs }));
