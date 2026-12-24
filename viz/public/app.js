// Ledger map: Program → Surface → Goal (primitive @ tier) → Vector (catalog) → Candidate.
// Reads /api/ledger (build/ledger.json from ledger.py). No dependencies.
'use strict';

const $ = s => document.querySelector(s);
const svg = $('#map');
const NS = 'http://www.w3.org/2000/svg';
const COL = { program: 190, surface: 250, goal: 160, row: 230, candidate: 360 };
const GAP_X = 36, GAP_Y = 8, PILL_H = 15;
const DEPTH_TYPES = ['program', 'surface', 'goal', 'row', 'candidate'];

let D = null;                 // ledger.json
let nodes = new Map();        // id -> node
let roots = [];
const expanded = new Set();
let selected = null, hotFact = null, whatIf = null, query = '';

const css = name => getComputedStyle(document.documentElement).getPropertyValue('--' + name).trim() || '#999';
const color = st => css(st === 'n/a' ? 'na' : st || 'untouched');
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const trunc = (s, n) => (s = String(s ?? ''), s.length > n ? s.slice(0, n - 1) + '…' : s);
const STATUS_TEXT = { 'found-if': 'found if', 'closed-if': 'closed if', 'works-if': 'works if', 'blocked-if': 'blocked if',
  'not-started': 'not started', untouched: 'no goals yet' };
const stText = s => STATUS_TEXT[s] || s;

function best(list) {
  const order = D.statuses;
  const xs = list.map(s => (s === 'not-started' ? 'open' : s)).filter(s => order.includes(s) && s !== 'n/a');
  if (!xs.length) return list.length && list.every(s => s === 'n/a') ? 'n/a' : null;
  return xs.reduce((a, b) => (order.indexOf(a) <= order.indexOf(b) ? a : b));
}

// ---------------------------------------------------------------- what-if overrides
function flipOf(kind, key) {
  if (!whatIf) return null;
  const f = D.facts[whatIf].flips[kind] || {};
  return f[key] ? f[key][1] : null;
}
const candStatus = c => flipOf('candidates', c.ref) || c.status;
const vecStatus = v => flipOf('vectors', v.id) || v.status;
function goalStatus(g) {
  const k = `${g.surface}|${g.primitive}|${g.attacker}`;
  return flipOf('goals', k) || g.status;
}

// ---------------------------------------------------------------- tree
function build() {
  nodes = new Map(); roots = [];
  const add = (n, parent) => {
    n.parent = parent || null; n.children = n.children || [];
    nodes.set(n.id, n); if (parent) parent.children.push(n); else roots.push(n);
    return n;
  };
  const progs = Object.entries(D.programs).sort((a, b) => a[0].localeCompare(b[0]));
  for (const [name, p] of progs) {
    const pn = add({ id: 'P:' + name, type: 'program', label: name, sub: p.platform, data: p });
    for (const sid of p.surfaces.sort()) {
      const s = D.surfaces[sid];
      const sn = add({ id: 'S:' + sid, type: 'surface', label: s.title, sub: `${sid} · ${s.class || ''}`, data: s }, pn);
      const goals = D.goals.filter(g => g.surface === sid).sort((a, b) => a.primitive.localeCompare(b.primitive));
      for (const g of goals) {
        const gn = add({ id: 'G:' + g.key, type: 'goal', label: `${g.primitive}`, sub: `@ ${g.attacker}`, data: g }, sn);
        const cat = D.catalog.vectors[g.primitive] || {};
        for (const row of g.vectors) {
          const entry = cat[row.key] || {};
          const rn = add({ id: `R:${g.key}:${row.key}`, type: 'row', label: entry.title || row.key,
            sub: row.records.join(' '), data: { row, entry, goal: g } }, gn);
          for (const vid of row.records) {
            for (const c of D.vectors[vid].candidates) {
              add({ id: 'C:' + c.ref, type: 'candidate', label: c.title || c.ref, sub: c.ref, data: { c, v: D.vectors[vid] } }, rn);
            }
          }
        }
      }
    }
  }
}

function sortRoots() { roots.sort(order); }

// ---------------------------------------------------------------- last updated
// A case uses the newest date recorded on it (checks, follow-ups), since every case in a vector
// shares one file. Anything undated uses the file's modification time. Parents take the newest
// time beneath them. Returns [ms, dated]; ms is 0 when nothing is known.
const newer = (a, b) => (b[0] - a[0] || b[1] - a[1]) > 0 ? b : a;
function newestDate(...holders) {
  const days = holders.flatMap(h => [h?.date, h?.added, h?.done_on]).filter(Boolean).map(d => String(d).slice(0, 10)).sort();
  return days.length ? Date.parse(days.at(-1) + 'T23:59:59.999Z') || 0 : 0;
}
function recordUpdated(r) {
  return [D.mtimes[r.id] || newestDate(r, r.enumeration, ...(r.followups || [])), 0];
}
function updated(n) {
  if (n.updated) return n.updated;
  let t = [0, 0];
  if (n.type === 'candidate') {
    const { c, v } = n.data;
    const day = newestDate(...Object.values(c.checks), ...(c.followups || []));
    // a date covers its whole day, but the case can't be newer than its file
    t = day ? [Math.min(day, D.mtimes[v.id] || day), 1] : recordUpdated(v);
  } else {
    if (n.type === 'surface') t = recordUpdated(n.data);
    if (n.type === 'row') for (const id of n.data.row.records) t = newer(t, recordUpdated(D.vectors[id]));
    for (const k of n.children) t = newer(t, updated(k));
  }
  return (n.updated = t);
}

function status(n) {
  switch (n.type) {
    case 'candidate': return candStatus(n.data.c);
    case 'row': return n.data.row.records.length ? best(n.data.row.records.map(id => vecStatus(D.vectors[id]))) : 'not-started';
    case 'goal': return goalStatus(n.data);
    default: return best(n.children.filter(passes).map(status)) || 'untouched';   // within the filters
  }
}

// ---------------------------------------------------------------- pills (conditions on a candidate)
function pills(c) {
  const out = [];
  for (const [name, ch] of Object.entries(c.checks)) {
    for (const g of ch.guards || []) {
      const f = D.facts[g.fact] || {};
      if (g.applies === 'no') out.push({ kind: 'na', fact: g.fact, text: `${g.fact} doesn't apply (${name})` });
      else out.push({ kind: 'guard', fact: g.fact, weak: isWeak(f) || g.applies === 'unknown',
        text: `blocked if ${g.fact} ${trunc(f.title, 26)} · ${g.applies === 'unknown' ? 'applies?' : f.evidence_level || 'asserted'}` });
    }
    for (const q of ch.requires || []) {
      const f = D.facts[q] || {};
      out.push({ kind: 'requires', fact: q, weak: f.currently === false,
        text: `works if ${q} ${trunc(f.title, 26)}${f.currently === false ? ' · false now' : ''}` });
    }
    for (const n of ch.needs || []) {
      const st = needStatus(n);
      out.push({ kind: 'needs', ref: n, status: st, weak: !['found', 'works', null].includes(st), text: `needs ${n}${st ? ' · ' + stText(st) : ''}` });
    }
  }
  return out;
}
function isWeak(f) {
  return ['inferred', 'asserted', undefined].includes(f.evidence_level) || ['customer-config', 'product-config'].includes(f.controlled_by);
}
function needStatus(ref) {
  if (ref.startsWith('tier:')) return null;
  const n = nodes.get(ref.includes('#') ? 'C:' + ref : 'G:' + ref);
  return n ? status(n) : 'missing';
}

// ---------------------------------------------------------------- layout + draw
function nodeH(n) {
  if (n.type !== 'candidate') return n.sub || n.children.length || openFollowups(n) ? 40 : 24;   // one line or two
  const p = Math.min(pills(n.data.c).length, 4);
  return 40 + p * PILL_H + (p ? 4 : 0);
}
const colX = []; { let x = 14; for (const t of DEPTH_TYPES) { colX.push(x); x += COL[t] + GAP_X; } }

// Attacker-favourable first, closed work last (and greyed). "Hide closed" drops settled nodes,
// except the selected one and anything a what-if just changed.
const RANK = ['found', 'works', 'found-if', 'works-if', 'disputed', 'unproven', 'open', 'untested', 'not-started',
  'untouched', 'closed-if', 'blocked-if', 'closed', 'blocked', 'n/a'];
const SETTLED = new Set(['closed-if', 'blocked-if', 'closed', 'blocked', 'n/a']);
const rankOf = n => { const i = RANK.indexOf(status(n)); return i < 0 ? 50 : i; };
const isSettled = n => SETTLED.has(status(n));
let hideClosed = false, hideNotStarted = false, sortBy = 'status';
function order(a, b) {
  const ua = updated(a), ub = updated(b);
  return (sortBy === 'recent' && (ub[0] - ua[0] || ub[1] - ua[1])) || rankOf(a) - rankOf(b) || a.label.localeCompare(b.label);
}

// ---------------------------------------------------------------- filters
// Three questions, each a dropdown: where does the attacker start, what do they get, and what
// does the answer depend on. Choices in one are alternatives; the three combine. The first two pick
// goals, the third picks cases. The values and their meanings come from schema.yaml.
const LABELS = {
  foothold: { 'local-user': 'Local user', container: 'Inside a container', 'service-account': 'Service account', admin: 'Host admin',
    'network-peer': 'Another machine', 'app-visitor': 'Visitor of a monitored app', 'on-path': 'On the path to the cloud',
    internet: 'Internet, no account', 'credential-holder': 'Stolen agent token', 'tenant-user': 'Tenant user',
    'tenant-admin': 'Tenant admin', 'other-tenant': 'Another tenant', vendor: 'Vendor or relay' },
  gain: { escalate: 'Escalate privileges', disclose: 'Read secrets', forge: 'Forge data',
    'unauth-access': 'Skip authentication', crash: 'Crash' },
  rests: { none: 'Nothing', product: 'Product facts', os: 'OS defaults', admin: "An admin's setting", finding: 'Another finding' },
};
const SIDE_TEXT = { host: 'On the host', network: 'On the network', cloud: 'In the cloud' };
const REST_HELP = { none: 'no fact or other finding decides these cases', finding: 'needs another goal or case on the map first' };
const filt = { foothold: new Set(), gain: new Set(), rests: new Set() };
const filtering = () => Object.values(filt).some(s => s.size);
const restsOf = c => (c.rests_on.length ? c.rests_on : ['none']);
const goalPasses = (g, skip) => ['foothold', 'gain'].every(k => k === skip || !filt[k].size || filt[k].has(g[k]));
function passes(n) {
  if (!filtering()) return true;
  switch (n.type) {
    case 'candidate': return !filt.rests.size || restsOf(n.data.c).some(r => filt.rests.has(r));
    case 'row': return !filt.rests.size || n.children.some(passes);
    case 'goal': return goalPasses(n.data) && (!filt.rests.size || n.children.some(passes));
    default: return n.children.some(passes);
  }
}
const FILTERS = { foothold: ['From', 'anywhere'], gain: ['Gets', 'anything'], rests: ['Depends on', 'anything'] };
function drawFilters() {
  const goals = [...nodes.values()].filter(n => n.type === 'goal');
  const cases = [...nodes.values()].filter(n => n.type === 'candidate' && goalPasses(n.parent.parent.data));
  const note = name => v => (D.enums[name].notes || {})[v] || v;
  const countGoals = k => v => {
    const xs = goals.filter(n => n.data[k] === v && goalPasses(n.data, k) && (!filt.rests.size || n.children.some(passes)));
    return [xs.length, xs.filter(n => ['found', 'found-if'].includes(status(n))).length];
  };
  const countCases = v => {
    const xs = cases.filter(n => restsOf(n.data.c).includes(v));
    return [xs.length, xs.filter(n => ['works', 'works-if'].includes(status(n))).length];
  };
  const items = (key, values, count, help) => values.map(v => {
    const [n, found] = count(v);
    return `<label class="${n ? '' : 'zero'}" title="${esc(`${help(v)}${found ? ` (${found} found)` : ''}`)}"><input type="checkbox" data-f="${key}" data-v="${v}"${filt[key].has(v) ? ' checked' : ''}><span>${esc(LABELS[key][v])}</span><b>${n}</b></label>`;
  }).join('');
  const focused = document.activeElement?.dataset?.v;     // redrawing must not lose the keyboard position
  $('#m-foothold').innerHTML = Object.entries(D.sides).map(([side, feet]) => `<div><h4>${esc(SIDE_TEXT[side])}</h4>` +
    items('foothold', feet.filter(f => !D.positions_out[f]), countGoals('foothold'), note('foothold')) + '</div>').join('');
  $('#m-gain').innerHTML = items('gain', D.enums.gain.values, countGoals('gain'), note('gain'));
  $('#m-rests').innerHTML = items('rests', ['none', ...D.enums.decided_by.values, 'finding'], countCases, v => REST_HELP[v] || note('decided_by')(v));
  for (const [key, [name, none]] of Object.entries(FILTERS)) {
    const on = [...filt[key]].map(v => LABELS[key][v]);
    $('#b-' + key).innerHTML = `<span class="k">${esc(name)}</span> ${esc(on.length ? on[0] + (on.length > 1 ? ` +${on.length - 1}` : '') : none)}`;
    $('#b-' + key).title = on.length > 1 ? on.join(', ') : '';
    $('#b-' + key).classList.toggle('on', on.length > 0);
  }
  $('#clearf').hidden = !filtering();
  document.querySelectorAll('.menu [data-f]').forEach(b => b.onchange = () => {
    filt[b.dataset.f][b.checked ? 'add' : 'delete'](b.dataset.v);
    refilter();
  });
  if (focused) document.querySelector(`.menu:popover-open [data-v="${focused}"]`)?.focus();
}
$('#clearf').onclick = () => { Object.values(filt).forEach(s => s.clear()); refilter(); };
// a menu opens under its button, and stays on screen
document.querySelectorAll('.menu').forEach(m => m.addEventListener('toggle', e => {
  if (e.newState !== 'open') return;
  const r = document.querySelector(`[popovertarget="${m.id}"]`).getBoundingClientRect();
  m.style.left = `${Math.max(8, Math.min(r.left, innerWidth - m.offsetWidth - 8))}px`;
  m.style.top = `${r.bottom + 4}px`;
}));
function refilter() { drawFilters(); draw(); legend(); }

function keep(n) {
  if (!passes(n)) return false;
  if (hideNotStarted && n.type === 'row' && !n.data.row.records.length && n.id !== selected) return false;
  if (!hideClosed || !isSettled(n)) return true;
  if (n.id === selected) return true;
  return whatIf && n.type === 'candidate' && D.facts[whatIf].flips.candidates[n.data.c.ref];
}
function visibleChildren(n) {
  if (!expanded.has(n.id)) return [];
  return n.children.filter(keep).sort(order);
}

function layout() {
  let y = 14;
  const place = (n, depth) => {
    n.x = colX[depth]; n.w = COL[n.type]; n.h = nodeH(n);
    const kids = visibleChildren(n);
    if (!kids.length) { n.y = y; y += n.h + GAP_Y; return; }
    const top = y;
    kids.forEach(k => place(k, depth + 1));
    const span = y - GAP_Y - top;
    if (span < n.h) { y = top + n.h + GAP_Y; n.y = top; }
    else n.y = top + (span - n.h) / 2;
  };
  roots.filter(keep).forEach(r => place(r, 0));
  return y;
}

function el(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
}

function citing(fid) {
  if (!fid) return new Map();
  const c = D.facts[fid].cited, m = new Map();
  for (const x of c.guards) m.set(x.ref, 'guard');
  for (const x of c.requires) m.set(x.ref, 'requires');
  for (const x of c.not_applying) if (!m.has(x.ref)) m.set(x.ref, 'na');
  return m;
}

function draw() {
  const height = layout();
  svg.innerHTML = '';
  svg.setAttribute('width', colX[4] + COL.candidate + 30);
  svg.setAttribute('height', Math.max(height + 20, 200));
  const links = el('g', {}, svg), layer = el('g', {}, svg);
  const hot = citing(hotFact);
  const flipped = new Set(whatIf ? Object.keys(D.facts[whatIf].flips.candidates).map(r => 'C:' + r) : []);
  const q = query.toLowerCase();
  const visit = n => {
    const kids = visibleChildren(n);
    for (const k of kids) {
      const x1 = n.x + n.w, y1 = n.y + n.h / 2, x2 = k.x, y2 = k.y + k.h / 2, mx = (x1 + x2) / 2;
      el('path', { class: 'link', d: `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}` }, links);
      visit(k);
    }
    drawNode(n, layer, hot, flipped, q);
  };
  roots.filter(keep).forEach(visit);
  if (!roots.some(keep)) {
    const t = el('text', { x: 20, y: 40, class: 'none' }, svg);
    t.textContent = filtering() ? 'Nothing matches these filters. If that surprises you, nobody has asked the question yet.' : 'Everything is hidden.';
  }
  $('#expand').textContent = isExpanded() ? 'Collapse' : 'Expand';
  const hidden = [hideClosed && 'closed', hideNotStarted && 'not started'].filter(Boolean).join(' and ');
  $('#b-view').classList.toggle('on', !!hidden);
  $('#b-view').title = hidden ? `Hiding ${hidden}` : '';
  saveView();
}

function drawNode(n, layer, hot, flipped, q) {
  const st = status(n);
  const cls = ['node'];
  if (n.id === selected) cls.push('sel');
  if (st === 'not-started') cls.push('notstarted');
  if (SETTLED.has(st)) cls.push('settled');
  if (n.type === 'candidate' && hot.has(n.data.c.ref)) cls.push('hit');
  if (flipped.has(n.id)) cls.push('flip');
  if (q && !matches(n, q) && !subtreeMatches(n, q)) cls.push('dim');
  const g = el('g', { class: cls.join(' '), transform: `translate(${n.x},${n.y})` }, layer);
  g.addEventListener('click', e => { e.stopPropagation(); clickNode(n); });
  if (updated(n)[0]) el('title', {}, g).textContent = `updated ${new Date(updated(n)[0]).toLocaleDateString()}`;
  el('rect', { class: 'box', width: n.w, height: n.h, rx: 6 }, g);
  el('rect', { x: 0, y: 0, width: 4, height: n.h, rx: 2, fill: color(st) }, g);
  const room = n.w - 22 - stText(st).length * 6.3 - (saved().has(n.id) ? 14 : 0);
  const t = el('text', { x: 12, y: 16 }, g); t.textContent = trunc(n.label, Math.floor(room / 6.6));
  const s = el('text', { x: 12, y: 31, class: 'sub' }, g);
  const sl = el('text', { x: n.w - 8, y: 16, 'text-anchor': 'end', class: 'stl', fill: color(st) }, g);
  sl.textContent = stText(st);
  if (saved().has(n.id)) el('text', { x: n.w - 13 - stText(st).length * 6.3, y: 16, 'text-anchor': 'end', class: 'heart' }, g).textContent = '♥';
  let caretW = 0;
  if (n.children.length) {
    const c = el('text', { x: n.w - 8, y: 31, 'text-anchor': 'end', class: 'caret' }, g);
    const kids = n.children.filter(passes), closed = kids.filter(isSettled).length;
    c.textContent = (expanded.has(n.id) ? '− ' : '+ ') + kids.length + (closed && hideClosed ? ` (${closed} closed)` : '');
    caretW = c.textContent.length * 6.2 + 8;
  }
  s.textContent = trunc(n.sub, Math.floor((n.w - 20 - (n.type === 'candidate' ? 70 : caretW)) / 6.4));
  const fu = openFollowups(n);
  if (fu) {
    const fx = n.type === 'candidate' ? n.w - 72 : n.w - 8 - caretW;
    const f = el('text', { x: fx, y: 31, 'text-anchor': 'end', class: 'flag' }, g);
    f.textContent = `⚑${fu.count}${fu.next ? ' next' : ''}`;
    el('title', {}, f).textContent = `${fu.count} open follow-up(s)${fu.next ? ', flagged next' : ''}`;
  }
  if (n.type === 'candidate') {
    drawChecks(n, g);
    pills(n.data.c).slice(0, 4).forEach((p, i) => {
      const y = 44 + i * PILL_H;
      const fill = p.kind === 'na' ? css('muted') : p.kind === 'needs' ? (p.status ? color(p.status) : css('muted'))
        : p.kind === 'requires' ? css('found-if') : css('closed-if');
      const pt = el('text', { x: 12, y: y + 8, class: 'pill', fill }, g);
      const off = whatIf && p.fact === whatIf && p.kind !== 'na';
      if (off) pt.setAttribute('fill', css('found'));
      pt.textContent = (off ? '✕ ' : p.weak ? '⚠ ' : '') + trunc(p.text, 58);
      pt.addEventListener('click', e => { e.stopPropagation(); clickPill(p); });
    });
  }
  // when a fact is hovered, mark collapsed ancestors that contain a citing candidate
  if (hot.size && n.type !== 'candidate' && !expanded.has(n.id)) {
    const refs = [...descCandidates(n)].filter(r => hot.has(r));
    if (refs.length) {
      el('circle', { class: 'marker', cx: n.w, cy: 6, r: 7, fill: css('ink') }, g);
      const m = el('text', { x: n.w, y: 9.5, 'text-anchor': 'middle', 'font-size': 9, fill: css('panel') }, g);
      m.textContent = refs.length;
    }
  }
}

function drawChecks(n, g) {
  const checks = n.data.c.checks;
  ['reach', 'control', 'effect'].forEach((k, i) => {
    const o = checks[k].outcome;
    const map = { holds: 'works', fails: 'blocked', 'fails-if': 'blocked-if', untested: 'untested', disputed: 'disputed' };
    const x = n.w - 64 + i * 20, y = 24;
    const r = el('rect', { x, y, width: 16, height: 11, rx: 2, fill: color(map[o] || 'untested') }, g);
    el('title', {}, r).textContent = `${k}: ${o}`;
    const t = el('text', { x: x + 8, y: y + 9, 'text-anchor': 'middle', 'font-size': 8.5, fill: '#fff' }, g);
    t.textContent = k[0].toUpperCase();
  });
}

function* descCandidates(n) {
  for (const k of n.children) {
    if (k.type === 'candidate') yield k.data.c.ref; else yield* descCandidates(k);
  }
}
function text(n) {
  const extra = n.type === 'candidate' ? `${n.data.c.where || ''} ${n.data.v.id}` : n.type === 'surface' ? n.data.id
    : n.type === 'row' ? (n.data.entry.cwe || []).join(' ') : '';     // findable, though only the panel shows it
  return `${n.label} ${n.sub} ${extra}`.toLowerCase();
}
const matches = (n, q) => text(n).includes(q);
const subtreeMatches = (n, q) => n.children.some(k => matches(k, q) || subtreeMatches(k, q));

// ---------------------------------------------------------------- interaction
function reveal(n) { for (let p = n.parent; p; p = p.parent) expanded.add(p.id); }
function clickNode(n) {
  if (n.children.length) expanded.has(n.id) ? expanded.delete(n.id) : expanded.add(n.id);
  selected = n.id;
  panel(n); draw(); crumbs(n);
}
function focus(id) {
  const n = nodes.get(id);
  if (!n) return;
  if (!passes(n)) { Object.values(filt).forEach(s => s.clear()); refilter(); }   // a link must not land on nothing
  reveal(n); selected = id; panel(n); draw(); crumbs(n);
  requestAnimationFrame(() => $('#canvas').scrollTo({ top: n.y - 120, left: Math.max(0, n.x - 300), behavior: 'smooth' }));
}
function clickPill(p) {
  if (p.fact) return factPanel(p.fact);
  if (p.ref && !p.ref.startsWith('tier:')) focus(p.ref.includes('#') ? 'C:' + p.ref : 'G:' + p.ref);
}
function crumbs(n) {
  const parts = [];
  for (let p = n; p; p = p.parent) parts.unshift(p.type === 'goal' ? `${p.label} ${p.sub}` : trunc(p.label, 28));
  $('#crumbs').textContent = parts.map(p => '› ' + p).join(' ');
}

// ---------------------------------------------------------------- side panel
const stBadge = s => `<span class="st" style="background:${color(s)}">${esc(stText(s))}</span>`;
const row = (k, v) => (v === undefined || v === null || v === '' ? '' : `<tr><td class="k">${esc(k)}</td><td>${v}</td></tr>`);
const jump = (id, label) => `<a class="jump" data-jump="${esc(id)}">${esc(label || id)}</a>`;
const factLink = fid => `<a class="jump" data-fact="${esc(fid)}">${esc(fid)} ${esc(D.facts[fid]?.title)}</a>`;

let panelFact = null;          // fact shown in the panel, if any (so a refresh can redraw it)
const canEdit = () => D && D.editable;
const btn = (act, label, data = {}, cls = '') => canEdit()
  ? `<button class="${cls}" data-act="${act}" ${Object.entries(data).map(([k, v]) => `data-${k}="${esc(v)}"`).join(' ')}>${esc(label)}</button>` : '';
const mdBlock = text => (text && text.trim() ? `<div class="markdown body-md">${md(text)}</div>` : '');

function panel(n) {
  panelFact = null;
  drawHeart(n);
  const P = $('#panel'), st = status(n);
  let h = '';
  if (n.type === 'program') {
    h = `<h2>${esc(n.label)}</h2>${stBadge(st)} <span class="hint">${esc(n.data.platform)}</span><h3>Surfaces</h3><ul>` +
      n.children.map(c => `<li>${stBadge(status(c))} ${jump(c.id, c.label)}</li>`).join('') + '</ul>';
  } else if (n.type === 'surface') {
    const s = n.data;
    h = `<h2>${esc(s.title)}</h2>${stBadge(st)} <code>${esc(s.id)}</code>` +
      `<div class="actions">${btn('followup', 'Follow up…', { id: s.id })}${btn('notes', 'Edit notes', { id: s.id })}</div>` +
      followupList(s.id, s.followups) + `<table>` +
      ['class', 'consumer', 'consumer_priv', 'access', 'sweep_class', 'discovered_by'].map(k => row(k, esc(s[k]))).join('') +
      `</table><h3>Goals</h3><ul>` + (n.children.map(c => `<li>${stBadge(status(c))} ${jump(c.id, c.label + ' ' + c.sub)}</li>`).join('') || '<li class="reason">no vectors recorded for this surface yet</li>') +
      `</ul>${mdBlock(s.body)}`;
  } else if (n.type === 'goal') {
    const g = n.data;
    h = `<h2>${esc(g.primitive)} @ ${esc(g.attacker)}</h2>${stBadge(st)} <code>${esc(g.key)}</code>
      <p class="reason">A goal is closed only when every catalog vector below is closed or marked n/a.</p><table>` +
      row('attacker starts as', esc(LABELS.foothold[g.foothold])) + row('and gets to', esc(LABELS.gain[g.gain]).toLowerCase()) +
      n.children.map(c => row(c.label, `${stBadge(status(c))} <span class="mono">${esc(c.sub)}</span>`)).join('') + '</table>';
  } else if (n.type === 'row') {
    const { row: r, entry, goal } = n.data;
    h = `<h2>${esc(entry.title || r.key)}</h2>${stBadge(st)}<table>` +
      row('catalog key', `<code>${esc(r.key)}</code>`) + row('CWE', esc((entry.cwe || []).join(', ')))  + row('ask', esc(entry.ask)) + '</table>';
    if (!r.records.length) {
      const d = { goal: goal.key, vector: r.key };
      h += `<p class="reason">Not started: no vector record. This keeps the goal open.</p>
        <div class="actions">${btn('start', 'Start this vector', d)}${btn('followup', 'Follow up…', d)}${btn('na-new', 'Mark n/a…', d)}</div>`;
    }
    for (const vid of r.records) h += vectorBlock(D.vectors[vid]);
  } else if (n.type === 'candidate') {
    const { c, v } = n.data;
    const d = { id: v.id, cand: c.id };
    h = `<h2>${esc(c.title)}</h2>${stBadge(candStatus(c))} <code>${esc(c.ref)}</code>` +
      (c.weakest ? ` <span class="badge weak">weakest: ${esc(c.weakest)}</span>` : '') +
      `<div class="actions">${btn('infeasible', 'Not feasible…', d)}${btn('check', 'Edit a check…', d)}${btn('case', 'Edit case…', d)}${btn('followup', 'Follow up…', d)}</div>` +
      followupList(c.ref, c.followups) +
      `<table>${row('depends on', esc(restsOf(c).map(r => LABELS.rests[r]).join(', ').toLowerCase()))}${row('on a default install', esc(c.default_install))}${row('where', c.where ? `<code>${esc(c.where)}</code>` : '')}${row('vector', esc(v.id + ' ' + v.title))}</table>` +
      (c.reasons.length ? `<h3>Why this status</h3><ul>${c.reasons.map(r => `<li class="reason">${esc(r)}</li>`).join('')}</ul>` : '') +
      `<h3>Checks (all three must hold)</h3><table>` +
      ['reach', 'control', 'effect'].map(k => {
        const ch = c.checks[k];
        const conds = [
          ...(ch.guards || []).map(g => `${g.applies === 'no' ? 'not applying: ' : 'guard: '}${factLink(g.fact)}${g.applies === 'unknown' ? ' (applies?)' : ''}${g.why ? ` — ${esc(g.why)}` : ''}`),
          ...(ch.requires || []).map(q => `requires: ${factLink(q)}`),
          ...(ch.needs || []).map(x => `needs: ${x.startsWith('tier:') ? esc(x) : jump(x.includes('#') ? 'C:' + x : 'G:' + x, x)}`)];
        return row(k, `<b>${esc(ch.outcome)}</b>${ch.evidence_level ? ` <span class="badge${['inferred', 'asserted'].includes(ch.evidence_level) ? ' weak' : ''}">${esc(ch.evidence_level)}</span>` : ''}` +
          (ch.by ? ` <span class="reviewed">${esc(ch.by)}${ch.date ? ', ' + esc(ch.date) : ''}</span>` : '') +
          (ch.note ? `<div class="markdown">${md(String(ch.note))}</div>` : '') + (conds.length ? `<ul>${conds.map(x => `<li>${x}</li>`).join('')}</ul>` : ''));
      }).join('') + '</table>' + vectorBlock(v, true);
  }
  P.innerHTML = h;
  $('#side').hidden = false;
  wire(P);
}

function vectorBlock(v, short) {
  const e = v.enumeration || {};
  const na = v.applicable === false;
  let h = `<h3>${esc(v.id)} ${short ? '' : esc(v.title)}</h3>` +
    (short ? '' : `<div class="actions">${na ? btn('na-undo', 'Undo n/a', { id: v.id }) : btn('na', 'Mark n/a…', { id: v.id })}` +
      `${btn('followup', 'Follow up…', { id: v.id })}${btn('notes', 'Edit notes', { id: v.id })}</div>` + followupList(v.id, v.followups)) +
    `<table>` +
    row('status', stBadge(vecStatus(v)) + (v.reasons || []).map(r => `<div class="reason">${esc(r)}</div>`).join('')) +
    (na ? row('n/a because', `<div class="markdown">${md(String(v.reason || ''))}</div>`) : '') +
    row('enumeration', `${e.complete ? 'complete' : '<b>not complete</b>'}${e.method ? ' — ' + esc(e.method) : ''}${e.note ? `<div class="reason">${esc(e.note)}</div>` : ''}`) +
    row('gaps', (e.gaps || []).map(g => `<div>${esc(g)}</div>`).join('')) +
    row('program', esc(v.program)) +
    row('record', esc([v.author && `by ${v.author}`, v.verified_by && `verified by ${v.verified_by}`].filter(Boolean).join(', '))) + '</table>';
  const ev = v.evidence || {};
  const list = ['docs', 'scripts', 'outputs', 'functions'].filter(k => (ev[k] || []).length);
  if (list.length) {
    h += '<h3>Evidence</h3><table>' + list.map(k => row(k, ev[k].map(x => k === 'functions'
      ? `<div><code>${esc(x)}</code></div>`
      : `<div><a class="jump" data-doc="${esc(x)}" data-vec="${esc(v.id)}"><code>${esc(x)}</code></a></div>`).join(''))).join('') + '</table>';
  }
  return h + mdBlock(v.body);
}

function factPanel(fid) {
  if (!D.facts[fid]) return toast(`No record for ${fid}`, true);
  if (panelFact !== fid) $('#panel').scrollTop = 0;
  panelFact = fid;
  drawHeart(null);
  $('#side').hidden = false;
  const from = nodes.get(selected);
  const f = D.facts[fid], c = f.cited, fl = f.flips;
  const refList = xs => xs.length ? '<ul>' + xs.map(x => `<li>${jump('C:' + x.ref, x.ref)} (${esc(x.check)})${x.why ? ` — ${esc(x.why)}` : ''}</li>`).join('') + '</ul>' : '<div class="reason">none</div>';
  $('#panel').innerHTML = (from ? `<div class="hint">‹ ${jump(from.id, `Back to ${from.label}`)}</div>` : '') + `<h2>${esc(f.title)}</h2><code>${esc(fid)}</code>` +
    `<div class="actions">${btn('fact', 'Edit fact…', { id: fid })}${btn('followup', 'Follow up…', { id: fid })}${btn('notes', 'Edit notes', { id: fid })}</div>` +
    followupList(fid, f.followups) + `<table>` +
    ['platform', 'scope', 'program', 'function', 'applies_when', 'evidence_level', 'controlled_by', 'currently', 'on_default_install', 'observed', 'breaks_if', 'note']
      .map(k => row(k, esc(f[k]))).join('') + '</table>' +
    `<h3>Blocks (guard)</h3>${refList(c.guards)}<h3>Required by</h3>${refList(c.requires)}` +
    `<h3>Cited but doesn't apply</h3>${refList(c.not_applying)}` +
    `<h3>If this were ${f.currently === false ? 'true' : 'false'}</h3>${Object.keys(fl.candidates).length ? '<ul>' + Object.entries(fl.candidates).map(([r, [a, b]]) => `<li>${jump('C:' + r, r)} ${stBadge(a)} → ${stBadge(b)}</li>`).join('') + '</ul>' : '<div class="reason">nothing changes</div>'}` +
    mdBlock(f.body);
  wire($('#panel'));
  saveView();
}

// Make fact IDs in plain text (status reasons, notes) clickable like the other fact links.
function linkFacts(root) {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const texts = [];
  while (walker.nextNode()) if (!walker.currentNode.parentElement.closest('a, button')) texts.push(walker.currentNode);
  for (const t of texts) {
    const parts = t.data.split(/\b(F-[A-Z]\d{3})\b/);
    if (!parts.some(p => D.facts[p] && p !== panelFact)) continue;
    t.replaceWith(...parts.map(p => {
      if (!D.facts[p] || p === panelFact) return p;
      const a = document.createElement('a');
      a.className = 'jump'; a.dataset.fact = p; a.title = D.facts[p].title; a.textContent = p;
      return a;
    }));
  }
}

function wire(root) {
  linkFacts(root);
  root.querySelectorAll('[data-jump]').forEach(a => a.onclick = () => focus(a.dataset.jump));
  root.querySelectorAll('[data-fact]').forEach(a => a.onclick = () => factPanel(a.dataset.fact));
  root.querySelectorAll('[data-doc]').forEach(a => a.onclick = () => openDoc(a.dataset.doc, a.dataset.vec));
  root.querySelectorAll('[data-act]').forEach(b => b.onclick = () => act(b.dataset.act, b.dataset));
  root.querySelectorAll('[data-fu]').forEach(b => b.onclick = e => followupAction(b.dataset, e));
  // links inside rendered markdown: open cited files in the doc viewer, external links in a new tab
  root.querySelectorAll('.markdown a[href]').forEach(a => {
    const href = a.getAttribute('href');
    if (/^https?:/.test(href)) { a.target = '_blank'; a.rel = 'noopener'; }
  });
}

// ---------------------------------------------------------------- facts
// Three decks, by who decides the fact. Closed, a deck is one button. Clicked, its cards fan out below.
// On a card: hover to find it on the map, click for its record, flip the switch to ask "what if".
const DECKS = { product: ['Product', 'Set by the product, so the same on every install of a build'],
  os: ['OS', 'Operating system defaults, which vary by distribution'], admin: ['Admin', 'Settings someone on site can change'] };
const openDecks = new Set();
const isTrue = fid => (D.facts[fid].currently !== false) !== (whatIf === fid);
function drawFacts(fanning) {
  const by = {};
  for (const [fid, f] of Object.entries(D.facts).sort((a, b) => a[0].localeCompare(b[0]))) (by[f.decided_by] ??= []).push(fid);
  const shown = Object.keys(DECKS).filter(d => by[d]);
  $('#decks').innerHTML = shown.length ? '<span class="k">Facts</span>' + shown.map(d =>
    `<button class="deck${openDecks.has(d) ? ' open' : ''}" data-deck="${d}" aria-expanded="${openDecks.has(d)}" title="${esc(DECKS[d][1])}">${DECKS[d][0]} <b>${by[d].length}</b></button>`).join('') : '';
  $('#decks').querySelectorAll('[data-deck]').forEach(b => b.onclick = () => {
    const d = b.dataset.deck, open = !openDecks.has(d);
    openDecks[open ? 'add' : 'delete'](d);
    drawFacts(open ? d : null); saveView();
    document.querySelector(`[data-deck="${d}"]`).focus();
  });
  const fan = $('#fan'), open = shown.filter(d => openDecks.has(d));
  fan.hidden = !open.length;
  fan.innerHTML = open.map(d => `<div class="spread" data-spread="${d}"><h4>${DECKS[d][0]}</h4><div class="cards">${by[d].map(factCard).join('')}</div></div>`).join('');
  fan.querySelectorAll('.fact').forEach(c => {
    const fid = c.dataset.id, hot = v => () => { if (hotFact !== v) { hotFact = v; draw(); } };
    c.onmouseenter = hot(fid); c.onmouseleave = hot(null);
    c.querySelector('.open').onfocus = hot(fid); c.querySelector('.open').onblur = hot(null);
    c.querySelector('.open').onclick = () => factPanel(fid);
    c.querySelector('input').onchange = () => toggleWhatIf(fid);
  });
  if (fanning) fanOut(fanning);
}
function factCard(fid) {
  const f = D.facts[fid], c = f.cited, weak = ['inferred', 'asserted', undefined].includes(f.evidence_level);
  const meta = [c.requires.length && `needed by ${c.requires.length}`, c.guards.length && `blocks ${c.guards.length}`,
    weak && `<em>${esc(f.evidence_level || 'asserted')}</em>`, f.currently === false && '<em>false now</em>',
    f.decided_by !== 'product' && f.default !== true && `<em>${f.default === false ? 'not the default' : 'default varies'}</em>`].filter(Boolean).join(' · ');
  return `<div class="fact${whatIf === fid ? ' off' : ''}" data-id="${esc(fid)}">
    <button class="open" title="${esc(f.title)}"><span class="ft">${esc(f.title)}</span><span class="meta"><code>${esc(fid)}</code> ${meta}</span></button>
    <input type="checkbox" role="switch" ${isTrue(fid) ? 'checked' : ''} aria-label="${esc(fid)} is true" title="What if this were ${isTrue(fid) ? 'false' : 'true'}?"></div>`;
}
// Cards travel from their deck to their place, one after another.
function fanOut(deck) {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const from = document.querySelector(`[data-deck="${deck}"]`).getBoundingClientRect();
  document.querySelectorAll(`[data-spread="${deck}"] .fact`).forEach((c, i) => {
    const to = c.getBoundingClientRect();
    c.animate([{ transform: `translate(${from.left - to.left}px, ${from.top - to.top}px) rotate(${-6 + i * 2}deg) scale(.5)`, opacity: 0 },
      { transform: 'none', opacity: 1 }], { duration: 260, delay: i * 22, easing: 'cubic-bezier(.2,.8,.3,1)', fill: 'backwards' });
  });
}

function toggleWhatIf(fid) {
  whatIf = whatIf === fid ? null : fid;
  const bar = $('#whatif');
  if (whatIf) {
    const f = D.facts[fid], fl = f.flips;
    for (const ref of Object.keys(fl.candidates)) { const n = nodes.get('C:' + ref); if (n) reveal(n); }
    const nc = Object.keys(fl.candidates).length, ng = Object.keys(fl.goals).length, s = (n, w) => `${n} ${w}${n === 1 ? '' : 's'}`;
    bar.innerHTML = `<b title="${esc(f.title)}">What if ${esc(fid)} were ${isTrue(fid) ? 'true' : 'false'}?</b> ` +
      (nc ? `${s(nc, 'case')}${ng ? ` and ${s(ng, 'goal')}` : ''} change${nc + ng === 1 ? 's' : ''}, outlined in red.` : 'Nothing changes.') + ' <button id="clearwi">Undo</button>';
    bar.hidden = false;
    $('#clearwi').onclick = () => toggleWhatIf(fid);
    factPanel(fid);
  } else bar.hidden = true;
  drawFacts(); draw(); legend();
}

// ---------------------------------------------------------------- footer: the colours, and how many goals have each
function legend() {
  const MEANS = { found: 'the attacker wins', 'found-if': 'the attacker wins if a fact holds', disputed: 'two records disagree',
    open: 'not decided, or not fully enumerated', 'closed-if': 'closed only because of a fact', closed: 'closed', 'n/a': "doesn't apply here" };
  const goals = D.goals.filter(g => passes(nodes.get('G:' + g.key))), c = {};
  for (const g of goals) { const s = goalStatus(g); c[s] = (c[s] || 0) + 1; }
  $('#legend').innerHTML = `<span>${goals.length}${filtering() ? ` of ${D.goals.length}` : ''} goals</span>` + D.statuses.filter(s => s !== 'n/a' || c[s])
    .map(s => `<span class="${c[s] ? '' : 'zero'}" title="${esc(MEANS[s])}"><i style="background:${color(s)}"></i><b>${c[s] || 0}</b> ${esc(stText(s))}</span>`).join('');
}

// Is anything visible below the programs' own children?
function isExpanded() {
  const open = n => !n || (expanded.has(n.id) && open(n.parent));
  return [...expanded].some(id => { const n = nodes.get(id); return n && n.parent && passes(n) && open(n); });
}
function collapseAll() { expanded.clear(); roots.forEach(r => expanded.add(r.id)); draw(); }
function expandInteresting() {
  const want = new Set(['found', 'found-if', 'disputed', 'works', 'works-if', 'unproven']);
  // with filters on, open everything that's left and isn't closed
  const shown = n => { for (let p = n; p; p = p.parent) if (!passes(p)) return false; return true; };
  for (const n of nodes.values()) {
    if (n.type === 'candidate' && (filtering() ? shown(n) && !isSettled(n) : want.has(status(n)))) reveal(n);
  }
  draw();
}

// ---------------------------------------------------------------- load
async function load() {
  const r = await fetch('/api/ledger', { cache: 'no-store' });
  if (!r.ok) return showFailure(await r.text());
  try { refresh(await r.json()); } catch (e) { console.error(e); showFailure(`The map couldn't be drawn: ${e.message}\n\nRestart the viewer and rebuild the ledger. If it still fails, this is a bug in viz/.\n\n${e.stack}`); }
}
function showFailure(text) { document.body.innerHTML = `<pre class="failure">${esc(text)}</pre>`; }

// Redraw from a new ledger.json, keeping what's expanded, selected and switched off.
function refresh(data) {
  D = data;
  if (whatIf && !D.facts[whatIf]) whatIf = null;
  $('#eng').textContent = D.engagement || 'ledger';
  document.title = `${D.engagement || 'ledger'} · map`;
  build(); sortRoots();
  if (!viewLoaded) loadView();
  if (!expanded.size && !query) roots.forEach(r => expanded.add(r.id));
  drawFilters(); legend(); drawFacts(); draw(); todoCount(); drawSaved();
  if (panelFact && D.facts[panelFact]) factPanel(panelFact);
  else if (selected && nodes.get(selected)) panel(nodes.get(selected));
  if (nodes.get(selected)) crumbs(nodes.get(selected));
  const errs = $('#errors');
  if (D.errors && D.errors.length) {
    errs.hidden = false;
    errs.innerHTML = `<b>${D.errors.length} schema error(s)</b> (statuses may be wrong):<ul>${D.errors.slice(0, 30).map(e => `<li>${esc(e)}</li>`).join('')}</ul>`;
  } else errs.hidden = true;
}

// A search opens only the branches that lead to a match. Clearing it puts back what was open before,
// plus the path to whatever was selected meanwhile.
let beforeSearch = null;
$('#q').oninput = e => {
  const was = query;
  query = e.target.value.trim();
  if (query === was) return;
  if (!was) beforeSearch = [...expanded];
  expanded.clear();
  if (query) {
    for (const n of nodes.values()) if (matches(n, query.toLowerCase())) reveal(n);
  } else {
    beforeSearch.forEach(id => expanded.add(id));
    if (nodes.get(selected)) reveal(nodes.get(selected));
  }
  draw();
};
$('#expand').onclick = () => (isExpanded() ? collapseAll() : expandInteresting());
document.querySelectorAll('[name=sort]').forEach(r => r.onchange = () => { sortBy = r.value; sortRoots(); draw(); });
$('#reload').onclick = load;
$('#hideclosed').onchange = e => { hideClosed = e.target.checked; draw(); };
$('#hidens').onchange = e => { hideNotStarted = e.target.checked; draw(); };
$('#canvas').addEventListener('scroll', () => saveView());

function closePanel() { panelFact = null; selected = null; $('#side').hidden = true; crumbs(null); draw(); }
$('#closepanel').onclick = closePanel;
svg.addEventListener('click', closePanel);
document.addEventListener('keydown', e => {
  if (e.key !== 'Escape' || e.defaultPrevented || document.querySelector('dialog[open], :popover-open') || e.target.closest('input, textarea')) return;
  if (!$('#side').hidden) closePanel();
});

// ---------------------------------------------------------------- saved: vectors and cases to come back to
// Kept in this browser's local storage, one list per engagement. Never written to the ledger, so agents don't see it.
const savedKey = () => 'saved_' + engagementKey();
let savedIds = null;
function saved() {
  if (!savedIds) {
    try { savedIds = new Set([].concat(JSON.parse(localStorage.getItem(savedKey())) || [])); } catch { savedIds = new Set(); }
  }
  return savedIds;
}
function toggleSaved(id) {
  const on = !saved().has(id);
  saved()[on ? 'add' : 'delete'](id);
  try { localStorage.setItem(savedKey(), JSON.stringify([...saved()])); } catch (e) { toast(`Couldn't save: ${e.message}`, true); }
  drawSaved(); draw();
  if (!panelFact) drawHeart(nodes.get(selected));
}
function drawHeart(n) {
  const b = $('#heart');
  b.hidden = !n || !['row', 'candidate'].includes(n.type);
  if (b.hidden) return;
  const on = saved().has(n.id);
  b.textContent = on ? '♥' : '♡';
  b.classList.toggle('on', on);
  b.setAttribute('aria-pressed', on);
  b.title = on ? 'Remove from Saved' : 'Save';
  b.setAttribute('aria-label', b.title);
  b.onclick = () => toggleSaved(n.id);
}
function drawSaved() {
  // a record that has gone from the ledger stays in the list's storage, in case it comes back, but isn't shown
  const list = [...saved()].map(id => nodes.get(id)).filter(Boolean).reverse();
  $('#b-saved').innerHTML = `Saved${list.length ? ` <b>${list.length}</b>` : ''}`;
  $('#m-saved').innerHTML = list.map(n => {
    const path = [];
    for (let p = n.parent; p; p = p.parent) path.unshift(p.label);
    return `<div class="saved"><button class="go" data-id="${esc(n.id)}" title="${esc(n.label)}"><span><b>${esc(n.label)}</b></span>
      <span class="hint">${esc(path.join(' › '))}</span></button>${stBadge(status(n))}<button class="icon unsave" data-id="${esc(n.id)}" title="Remove from Saved" aria-label="Remove ${esc(n.label)} from Saved">♥</button></div>`;
  }).join('') || '<div class="hint">Nothing saved yet. Use ♡ on a vector or case.</div>';
  $('#m-saved').querySelectorAll('.go').forEach(b => b.onclick = () => { $('#m-saved').hidePopover(); focus(b.dataset.id); });
  $('#m-saved').querySelectorAll('.unsave').forEach(b => b.onclick = () => toggleSaved(b.dataset.id));
}
addEventListener('storage', e => { if (D && e.key === savedKey()) { savedIds = null; drawSaved(); draw(); if (!panelFact) drawHeart(nodes.get(selected)); } });   // another tab

// ---------------------------------------------------------------- side panel width: drag its left edge, or arrow keys on it
let panelWidth = null;                    // null = the stylesheet's default
function setPanelWidth(w) {
  panelWidth = w === null ? null : Math.round(Math.max(280, Math.min(w, Math.max(280, innerWidth - 240))));
  $('#side').style.width = panelWidth === null ? '' : `${panelWidth}px`;
  saveView();
}
const grip = $('#grip');
grip.onpointerdown = e => {
  if (e.button) return;
  e.preventDefault();
  grip.focus({ focusVisible: false }); grip.setPointerCapture(e.pointerId); grip.classList.add('drag');
  const edge = e.clientX + $('#side').offsetWidth;
  grip.onpointermove = m => setPanelWidth(edge - m.clientX);
};
grip.onlostpointercapture = () => { grip.onpointermove = null; grip.classList.remove('drag'); };
grip.ondblclick = () => setPanelWidth(null);
grip.onkeydown = e => {
  const step = { ArrowLeft: 24, ArrowRight: -24 }[e.key];
  if (step) { e.preventDefault(); setPanelWidth($('#side').offsetWidth + step); }
};

// ---------------------------------------------------------------- the last view, kept in a cookie per engagement
// Filters, sort, what's hidden, open decks, open branches, the record in the panel, its width and the scroll position.
// Not kept: the search text and a what-if, so the map never opens showing something that isn't in the ledger.
let viewLoaded = false, viewTimer = 0;
const engagementKey = () => String(D.engagement || 'ledger').replace(/[^\w-]/g, '_');
const viewCookie = () => 'view_' + engagementKey();
// five characters per open branch: a hash of its id
const short = id => { let h = 2166136261; for (const ch of id) h = Math.imul(h ^ ch.charCodeAt(0), 16777619); return ((h >>> 0) % 36 ** 5).toString(36).padStart(5, '0'); };
const depthOf = n => (n.parent ? 1 + depthOf(n.parent) : 0);
// Every request to 127.0.0.1 carries these, and servers refuse large headers, so a cookie stays under about 2 KB.
// Past that the deepest branches are the ones forgotten.
const MAX_BRANCHES = 320;
function saveView() {
  if (!viewLoaded) return;
  clearTimeout(viewTimer);
  viewTimer = setTimeout(writeView, 250);
}
function writeView() {
  const cv = $('#canvas');
  const open = (query ? beforeSearch : [...expanded]).map(id => nodes.get(id)).filter(n => n && n.children.length)
    .sort((a, b) => depthOf(a) - depthOf(b)).slice(0, MAX_BRANCHES);
  const v = { f: [...filt.foothold], g: [...filt.gain], r: [...filt.rests], s: sortBy, c: +hideClosed, n: +hideNotStarted, d: [...openDecks],
    sel: selected, pf: panelFact, w: panelWidth, at: [Math.round(cv.scrollLeft), Math.round(cv.scrollTop)], x: open.map(n => short(n.id)).join('') };
  document.cookie = `${viewCookie()}=${encodeURIComponent(JSON.stringify(v))}; path=/; max-age=31536000; samesite=strict`;
}
addEventListener('pagehide', () => { if (viewLoaded) writeView(); });
function loadView() {
  viewLoaded = true;
  let v = {};
  try { v = JSON.parse(decodeURIComponent(document.cookie.split('; ').find(c => c.startsWith(viewCookie() + '='))?.split('=')[1] || '{}')) || {}; } catch { /* start fresh */ }
  const known = (xs, ok) => (Array.isArray(xs) ? xs : []).filter(x => ok.includes(x));
  known(v.f, D.enums.foothold.values).forEach(x => filt.foothold.add(x));
  known(v.g, D.enums.gain.values).forEach(x => filt.gain.add(x));
  known(v.r, Object.keys(LABELS.rests)).forEach(x => filt.rests.add(x));
  known(v.d, Object.keys(DECKS)).forEach(x => openDecks.add(x));
  if (v.s === 'recent') sortBy = 'recent';
  hideClosed = !!v.c; hideNotStarted = !!v.n;
  document.querySelector(`[name=sort][value=${sortBy}]`).checked = true;
  $('#hideclosed').checked = hideClosed; $('#hidens').checked = hideNotStarted;
  sortRoots();
  if (typeof v.x === 'string') { const open = new Set(v.x.match(/.{5}/g)); for (const id of nodes.keys()) if (open.has(short(id))) expanded.add(id); }
  if (nodes.has(v.sel)) selected = v.sel;
  if (D.facts[v.pf]) panelFact = v.pf;
  if (v.w > 0) setPanelWidth(+v.w);
  if (Array.isArray(v.at)) requestAnimationFrame(() => $('#canvas').scrollTo(+v.at[0] || 0, +v.at[1] || 0));
}
load();
