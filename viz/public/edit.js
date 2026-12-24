// Editing, follow-ups, the to-do list and the evidence-doc viewer.
// Off-the-shelf parts: marked (markdown), DOMPurify (sanitising), highlight.js (code),
// EasyMDE (markdown editor), native <dialog>. The server writes edits into the ledger's
// markdown records and rebuilds; nothing here computes statuses.
'use strict';

const today = () => new Date().toISOString().slice(0, 10);
const md = t => DOMPurify.sanitize(marked.parse(String(t ?? ''), { gfm: true }));

// ---------------------------------------------------------------- server calls
function toast(msg, bad) {
  const t = $('#toast');
  t.textContent = msg; t.hidden = false;
  t.style.background = bad ? css('found') : '';
  clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, bad ? 7000 : 2500);
}
async function api(url, body) {
  const r = await fetch(url, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });
  if (!r.ok) {
    toast(await r.text(), true);
    if (r.status === 409) load();
    return null;
  }
  const data = await r.json();
  refresh(data);
  return data;
}
const edit = (id, ops) => api('/api/edit', { id, mtime: D.mtimes[id], ops });
const splitTarget = t => { const [id, cand] = String(t).split('#'); return { id, cand }; };

function holderOf(target) {
  const { id, cand } = splitTarget(target);
  const rec = D.vectors[id] || D.facts[id] || D.surfaces[id];
  if (!rec) return null;
  return cand ? (rec.candidates || []).find(c => c.id === cand) : rec;
}

// ---------------------------------------------------------------- dialog (one, reused)
let editors = [];
function dialog({ title, html, ok = 'Save', onOpen, onSave }) {
  const d = $('#dlg');
  $('#dlgtitle').textContent = title;
  $('#dlgbody').innerHTML = html;
  $('#dlgok').textContent = ok;
  editors = [];
  if (onOpen) onOpen($('#dlgbody'));
  d.returnValue = '';
  d.onclose = async () => {
    const save = d.returnValue === 'ok';
    const values = editors.map(e => e.value());
    editors.forEach(e => e.toTextArea());
    editors = [];
    if (save && onSave) await onSave($('#dlgbody'), values);
  };
  d.showModal();
  editors.forEach(e => e.codemirror.refresh());
}
function markdownEditor(textarea, value) {
  const m = new EasyMDE({
    element: textarea, initialValue: value || '', autoDownloadFontAwesome: false, spellChecker: false,
    status: false, minHeight: '120px', forceSync: true, previewRender: t => md(t),
    toolbar: ['bold', 'italic', 'code', '|', 'unordered-list', 'ordered-list', 'link', '|', 'preview', 'side-by-side'],
  });
  editors.push(m);
  return m;
}
const val = (root, sel) => root.querySelector(sel).value;
const options = (xs, cur) => xs.map(([v, label]) => `<option value="${esc(v)}" ${v === cur ? 'selected' : ''}>${esc(label)}</option>`).join('');

// ---------------------------------------------------------------- actions from the panel
async function act(name, ds) {
  if (name === 'followup') return followupDialog(ds);
  if (name === 'infeasible' || name === 'check') return checkDialog(ds, name === 'infeasible');
  if (name === 'na') return naDialog(ds.id);
  if (name === 'case') return caseDialog(ds);
  if (name === 'na-undo') return edit(ds.id, [{ op: 'delete', path: ['applicable'] }, { op: 'delete', path: ['reason'] }]);
  if (name === 'notes') return notesDialog(ds.id);
  if (name === 'fact') return factDialog(ds.id);
  if (name === 'start') {
    const data = await startVector(ds, []);
    if (data) { focus(`C:${data.created}#c1`); caseDialog({ id: data.created, cand: 'c1' }); }
  }
  if (name === 'na-new') return naDialog(null, ds);
}

// a catalog vector nobody has started: create its record via `ledger.py new vector`
function startVector(ds, ops) {
  const g = nodes.get('G:' + ds.goal).data;
  const s = D.surfaces[g.surface];
  const title = ((D.catalog.vectors[g.primitive] || {})[ds.vector] || {}).title || ds.vector;
  return api('/api/new-vector', { platform: s.platform, surface: g.surface, primitive: g.primitive, vector: ds.vector,
    attacker: g.attacker, title: `${title}: ${s.title}`.slice(0, 90), ops });
}

// ---------------------------------------------------------------- follow-ups
function followupList(target, list) {
  list = list || [];
  if (!list.length) return '';
  const { id, cand } = splitTarget(target);
  return '<div class="fus">' + list.map((f, i) => {
    const d = `data-id="${esc(id)}" data-cand="${esc(cand || '')}" data-i="${i}"`;
    return `<div class="fu${f.done ? ' done' : ''}">
      ${canEdit() ? `<input type="checkbox" data-fu="done" ${d} ${f.done ? 'checked' : ''} title="Done">` : ''}
      <span class="star${f.next ? ' on' : ''}" data-fu="next" ${d} title="Next">${f.next ? '★' : '☆'}</span>
      <span class="txt">${md(f.text)}<span class="who">${esc([f.by, f.added].filter(Boolean).join(', '))}</span></span>
      ${canEdit() ? `<span class="x" data-fu="del" ${d} title="Remove">✕</span>` : ''}</div>`;
  }).join('') + '</div>';
}
function followupAction(ds) {
  if (!canEdit()) return;
  const target = ds.cand ? `${ds.id}#${ds.cand}` : ds.id;
  const f = (holderOf(target).followups || [])[Number(ds.i)];
  const at = k => ({ cand: ds.cand || undefined, path: ['followups', Number(ds.i), ...(k ? [k] : [])] });
  if (ds.fu === 'done') {
    return edit(ds.id, f.done ? [{ op: 'set', ...at('done'), value: false }, { op: 'delete', ...at('done_on') }]
      : [{ op: 'set', ...at('done'), value: true }, { op: 'set', ...at('done_on'), value: today() }]);
  }
  if (ds.fu === 'next') return edit(ds.id, [{ op: 'set', ...at('next'), value: !f.next }]);
  if (ds.fu === 'del' && confirm(`Remove this follow-up?\n\n${f.text}`)) return edit(ds.id, [{ op: 'delete', ...at() }]);
}
function followupDialog(ds) {
  dialog({
    title: 'Follow up',
    ok: 'Add',
    html: `<label class="f">What needs doing</label><textarea id="futext"></textarea>
      <label class="toggle" style="margin-top:8px"><input type="checkbox" id="funext" checked> Next: put it at the top of the to-do list</label>`,
    onOpen: b => markdownEditor(b.querySelector('#futext'), ''),
    onSave: async (b, [text]) => {
      if (!text.trim()) return;
      const item = { text: text.trim(), next: b.querySelector('#funext').checked, done: false, by: D.user, added: today() };
      if (ds.goal) return startVector(ds, [{ op: 'push', path: ['followups'], value: item }]);
      await edit(ds.id, [{ op: 'push', cand: ds.cand || undefined, path: ['followups'], value: item }]);
      toast('Added to the to-do list');
    },
  });
}

// ---------------------------------------------------------------- checks ("not feasible")
// Allowed values come from schema.yaml (via ledger.json `enums`), never from this file.
const enumOptions = name => {
  const e = (D.enums || {})[name] || { values: [], notes: {} };
  return e.values.map(v => [String(v), e.notes[v] ? `${v}: ${e.notes[v]}` : String(v)]);
};

function checkDialog(ds, infeasible) {
  const c = holderOf(`${ds.id}#${ds.cand}`);
  const v = D.vectors[ds.id];
  const first = infeasible ? (['reach', 'control', 'effect'].find(k => c.checks[k].outcome !== 'fails') || 'reach') : 'reach';
  const facts = Object.entries(D.facts).filter(([, f]) => ['any', 'both', v.platform].includes(f.platform));
  dialog({
    title: infeasible ? `Not feasible: ${c.title}` : `Edit a check: ${c.title}`,
    html: `<p class="hint">Which of the three steps can't happen, and how do you know? The build recomputes the status from this.</p>
      <label class="f">Check</label><select id="ck">${options([['reach', 'reach: the attacker gets the input to this code'], ['control', 'control: the attacker controls what matters'], ['effect', 'effect: the operation does something useful']], first)}</select>
      <label class="f">Result</label><select id="cres">${options(enumOptions('check_result'), infeasible ? 'fails' : c.checks[first].result)}</select>
      <label class="f">Evidence</label><select id="clev" required>${options([['', '— choose: how do you know? —'], ...enumOptions('evidence_level')], infeasible ? '' : (c.checks[first].evidence_level || ''))}</select>
      <label class="f">Because of a fact about the target? (optional)</label>
      <select id="cfact">${options([['', 'no: the code or setup itself'], ...facts.map(([id, f]) => [id, `${id} ${trunc(f.title, 60)}`])], '')}</select>
      <input type="text" id="cwhy" placeholder="why the fact applies to this case" hidden>
      <label class="f">Why (markdown)</label><textarea id="cnote"></textarea>
      <div class="effect" id="ceffect"></div>`,
    onOpen: b => {
      const m = markdownEditor(b.querySelector('#cnote'), c.checks[first].note || '');
      const upd = () => {
        const k = val(b, '#ck'), res = val(b, '#cres'), lev = val(b, '#clev'), fact = val(b, '#cfact');
        b.querySelector('#cwhy').hidden = !fact;
        b.querySelector('#ceffect').innerHTML = effectText(res, lev, fact);
        b.dataset.check = k;
      };
      b.querySelector('#ck').onchange = () => {
        const k = val(b, '#ck');
        b.querySelector('#cres').value = infeasible ? 'fails' : c.checks[k].result;
        b.querySelector('#clev').value = infeasible ? '' : (c.checks[k].evidence_level || '');
        m.value(c.checks[k].note || '');
        upd();
      };
      ['#cres', '#clev', '#cfact'].forEach(s => { b.querySelector(s).onchange = upd; });
      upd();
    },
    onSave: (b, [note]) => {
      const k = val(b, '#ck'), fact = val(b, '#cfact');
      const old = c.checks[k];
      const ch = {};
      for (const [key, x] of Object.entries(old)) if (key !== 'outcome' && !(Array.isArray(x) && !x.length)) ch[key] = x;
      Object.assign(ch, { result: val(b, '#cres'), evidence_level: val(b, '#clev'), by: D.user, date: today() });
      if (note.trim()) ch.note = note.trim(); else delete ch.note;
      delete ch.unconditional;
      if (fact) {
        ch.guards = [...(ch.guards || []).filter(g => g.fact !== fact), { fact, applies: 'yes', why: val(b, '#cwhy') || 'marked in the map' }];
      } else if (ch.result === 'fails' && (ch.guards || []).length) {
        ch.unconditional = true;   // the failure stands on its own, whatever guards are also cited
      }
      return edit(ds.id, [{ op: 'set', cand: ds.cand, path: ['checks', k], value: ch }]);
    },
  });
}
function effectText(res, lev, fact) {
  if (!lev) return 'Pick the evidence level: it decides whether this closes the case.';
  if (res === 'fails') {
    if (lev === 'asserted') return '<b>Recorded, but the case stays open.</b> Asserted evidence decides nothing, so this counts as untested. Pick the level you can back, or cite a fact. (Use a follow-up if you just want to park it.)';
    if (fact) return `<b>blocked if ${esc(fact)}</b>: closed while that fact holds. It sinks and greys out, and flipping the fact's switch reopens it.`;
    if (lev === 'inferred') return '<b>blocked if</b>: closed, but marked as resting on inference.';
    return '<b>blocked</b>: the case is closed. It sinks and greys out. Its vector closes only if its enumeration is also complete.';
  }
  if (res === 'holds') return lev === 'asserted' ? 'Asserted: counts as untested.' : 'If the other two checks hold, the case works and its goal shows found.';
  if (res === 'disputed') return 'The case shows disputed until someone settles it.';
  return 'The case stays open.';
}

// ---------------------------------------------------------------- n/a, notes, facts
function caseDialog(ds) {
  const c = holderOf(`${ds.id}#${ds.cand}`);
  dialog({
    title: `Edit case ${ds.id}#${ds.cand}`,
    html: `<label class="f">Title</label><input type="text" id="ct" value="${esc(c.title || '')}" required>
      <label class="f">Where (program:FUN_addr, 0xaddr or symbol)</label><input type="text" id="cw" value="${esc(c.where || '')}">`,
    onSave: b => {
      const w = val(b, '#cw').trim();
      return edit(ds.id, [{ op: 'set', cand: ds.cand, path: ['title'], value: val(b, '#ct').trim() },
        w ? { op: 'set', cand: ds.cand, path: ['where'], value: w } : { op: 'delete', cand: ds.cand, path: ['where'] }]);
    },
  });
}

function naDialog(id, ds) {
  dialog({
    title: 'Mark this vector n/a',
    html: `<p class="hint">For a catalog vector that can't apply here at all (for example: no path is built from input). The goal stops waiting on it. Say why; a reviewer reads this.</p><textarea id="nareason"></textarea>`,
    onOpen: b => markdownEditor(b.querySelector('#nareason'), ''),
    onSave: async (b, [reason]) => {
      if (!reason.trim()) return toast('A reason is required for n/a', true);
      const ops = [{ op: 'set', path: ['applicable'], value: false }, { op: 'set', path: ['reason'], value: `${reason.trim()} (${D.user}, ${today()})` }];
      return id ? edit(id, ops) : startVector(ds, ops);
    },
  });
}
async function notesDialog(id) {
  const r = await fetch(`/api/record?id=${encodeURIComponent(id)}`);
  if (!r.ok) return toast(await r.text(), true);
  const rec = await r.json();
  D.mtimes[id] = rec.mtime;
  dialog({
    title: `Notes: ${id}`,
    html: '<textarea id="body"></textarea>',
    onOpen: b => markdownEditor(b.querySelector('#body'), rec.body),
    onSave: (b, [text]) => edit(id, [{ op: 'body', value: text }]),
  });
}
function factDialog(id) {
  const f = D.facts[id];
  dialog({
    title: `Edit fact: ${id} ${f.title}`,
    html: `<label class="f">Evidence</label><select id="fe">${options(enumOptions('evidence_level'), f.evidence_level)}</select>
      <label class="f">Who controls it</label><select id="fc">${options(enumOptions('controlled_by'), f.controlled_by)}</select>
      <label class="f">True on the current build / host?</label><select id="fn">${options(enumOptions('currently'), String(f.currently ?? 'unknown'))}</select>
      <label class="f">True on a default install?</label><select id="fd">${options(enumOptions('on_default_install'), String(f.on_default_install ?? 'unknown'))}</select>
      <label class="f">Only protects when (applies_when)</label><input type="text" id="fa" value="${esc(f.applies_when || '')}">`,
    onSave: b => {
      const cur = val(b, '#fn');
      const ops = [
        { op: 'set', path: ['evidence_level'], value: val(b, '#fe') },
        { op: 'set', path: ['controlled_by'], value: val(b, '#fc') },
        { op: 'set', path: ['currently'], value: cur === 'unknown' ? 'unknown' : cur === 'true' },
        { op: 'set', path: ['on_default_install'], value: { true: true, false: false }[val(b, '#fd')] ?? 'unknown' },
      ];
      const aw = val(b, '#fa').trim();
      ops.push(aw ? { op: 'set', path: ['applies_when'], value: aw } : { op: 'delete', path: ['applies_when'] });
      return edit(id, ops);
    },
  });
}

// ---------------------------------------------------------------- follow-up markers on the map
let fuData = null, fuIndex = new Map(), fuSub = new Map();
function ownTargets(n) {
  if (n.type === 'surface') return [n.data.id];
  if (n.type === 'row') return n.data.row.records;
  if (n.type === 'candidate') return [n.data.c.ref];
  return [];
}
function openFollowups(n) {
  if (fuData !== D) {
    fuData = D; fuIndex = new Map(); fuSub = new Map();
    for (const t of D.todo || []) {
      if (t.done) continue;
      const e = fuIndex.get(t.target) || { count: 0, next: false };
      e.count++; e.next = e.next || t.next;
      fuIndex.set(t.target, e);
    }
  }
  const sub = x => {
    if (fuSub.has(x.id)) return fuSub.get(x.id);
    const r = { count: 0, next: false };
    for (const t of ownTargets(x)) { const e = fuIndex.get(t); if (e) { r.count += e.count; r.next = r.next || e.next; } }
    for (const k of x.children) { const e = sub(k); r.count += e.count; r.next = r.next || e.next; }
    fuSub.set(x.id, r);
    return r;
  };
  const own = { count: 0, next: false };
  const src = expanded.has(n.id) ? ownTargets(n).map(t => fuIndex.get(t)).filter(Boolean) : [sub(n)];
  for (const e of src) { own.count += e.count; own.next = own.next || e.next; }
  return own.count ? own : null;
}

// ---------------------------------------------------------------- to-do
function todoCount() {
  const open = (D.todo || []).filter(t => !t.done);
  const next = open.filter(t => t.next).length;
  $('#todobtn').innerHTML = `To-do${open.length ? ` <b>${open.length}</b>` : ''}`;
  $('#todobtn').title = open.length ? `${open.length} open, ${next} marked next` : 'Nothing to do';
}
function drawTodo() {
  const items = D.todo || [];
  const group = (name, xs) => xs.length ? `<div class="todo-group"><h3>${name}</h3>` + xs.map(t => {
    const nodeId = t.kind === 'candidate' ? 'C:' + t.target : t.kind === 'vector' ? null : t.kind === 'surface' ? 'S:' + t.target : null;
    const link = t.kind === 'fact' ? `<a class="jump" data-fact="${esc(t.target)}">${esc(t.target)}</a>`
      : nodeId ? `<a class="jump" data-jump="${esc(nodeId)}">${esc(t.target)}</a>`
        : `<a class="jump" data-vecjump="${esc(t.target)}">${esc(t.target)}</a>`;
    const { id, cand } = splitTarget(t.target);
    const d = `data-id="${esc(id)}" data-cand="${esc(cand || '')}" data-i="${t.index}"`;
    return `<div class="fu${t.done ? ' done' : ''}">
      ${canEdit() ? `<input type="checkbox" data-fu="done" ${d} ${t.done ? 'checked' : ''}>` : ''}
      <span class="star${t.next ? ' on' : ''}" data-fu="next" ${d}>${t.next ? '★' : '☆'}</span>
      <span class="txt">${link} ${t.status ? stBadge(t.status) : ''} <b>${esc(t.label)}</b>${md(t.text)}
        <span class="who">${esc([t.by, t.added].filter(Boolean).join(', '))}</span></span></div>`;
  }).join('') + '</div>' : '';
  $('#todolist').innerHTML = (items.length ? '' : '<p class="hint">Nothing flagged yet. Use "Follow up…" on a case, vector, surface or fact.</p>') +
    group('Next', items.filter(t => t.next && !t.done)) + group('Later', items.filter(t => !t.next && !t.done)) +
    group('Done', items.filter(t => t.done));
  const box = $('#todolist');
  box.querySelectorAll('[data-fu]').forEach(b => b.onclick = () => followupAction(b.dataset));
  box.querySelectorAll('[data-jump]').forEach(a => a.onclick = () => { $('#tododlg').close(); focus(a.dataset.jump); });
  box.querySelectorAll('[data-fact]').forEach(a => a.onclick = () => { $('#tododlg').close(); factPanel(a.dataset.fact); });
  box.querySelectorAll('[data-vecjump]').forEach(a => a.onclick = () => {
    $('#tododlg').close();
    const v = D.vectors[a.dataset.vecjump];
    focus(`R:${v.surface}:${v.primitive}@${v.attacker}:${v.vector}`);
  });
}
$('#todobtn').onclick = () => { drawTodo(); $('#tododlg').showModal(); };
$('#todoclose').onclick = () => $('#tododlg').close();
$('#todocopy').onclick = async () => {
  const t = await (await fetch('/api/todo.md')).text();
  await navigator.clipboard.writeText(t);
  toast('To-do copied as Markdown');
};
// keep the open to-do list in step with edits made from it
const _refresh = refresh;
refresh = data => { _refresh(data); if ($('#tododlg').open) drawTodo(); };

// ---------------------------------------------------------------- evidence documents
let docMarks = [], docCur = -1, docRel = '';
const slug = t => String(t).toLowerCase().trim().replace(/[^\w\s-]/g, '').replace(/\s+/g, '-');
const norm = t => String(t).toLowerCase().replace(/[`*_]/g, '').replace(/\s+/g, ' ').trim();

async function openDoc(ref, vecId) {
  const r = await fetch(`/api/doc?ref=${encodeURIComponent(ref)}`);
  if (!r.ok) return toast(await r.text(), true);
  const d = await r.json();
  docRel = d.rel;
  const art = $('#doc');
  if (/\.(md|markdown)$/i.test(d.rel)) {
    art.innerHTML = md(d.text);
  } else {
    const ext = d.rel.split('.').pop();
    art.innerHTML = `<pre><code class="language-${esc(ext === 'sh' ? 'bash' : ext)}">${esc(d.text)}</code></pre>`;
  }
  art.querySelectorAll('pre code').forEach(c => { try { hljs.highlightElement(c); } catch { /* unknown language */ } });
  art.querySelectorAll('h1,h2,h3,h4,h5,h6').forEach(h => { if (!h.id) h.id = slug(h.textContent); });
  $('#docpath').textContent = d.rel;
  $('#docnote').textContent = d.guessed ? '(found by file name; the cited path differs)' : '';
  $('#docdlg').showModal();
  art.scrollTop = 0;
  jumpInDoc(d.find, vecId);
}
function jumpInDoc(find, vecId) {
  const art = $('#doc');
  docMarks = []; docCur = -1;
  let note = '';
  if (find) {
    const want = norm(find);
    const heads = [...art.querySelectorAll('h1,h2,h3,h4,h5,h6')];
    const h = heads.find(x => norm(x.textContent) === want) || heads.find(x => norm(x.textContent).startsWith(want))
      || heads.find(x => norm(x.textContent).includes(want));
    if (h) {
      h.classList.add('target');
      h.scrollIntoView({ block: 'start' });
      note = `section “${find}”`;
      markText(art, [find]);
    } else {
      markText(art, [find]);
      note = docMarks.length ? `“${find}”` : `“${find}” not found`;
    }
  } else if (vecId) {
    // no anchor in the citation: look for the functions this vector cites
    const v = D.vectors[vecId];
    const fns = [...(v.evidence?.functions || []), ...v.candidates.map(c => c.where).filter(Boolean)]
      .map(f => String(f).split(':').pop()).filter(Boolean);
    const terms = [...new Set([...fns.flatMap(f => [f, f.replace(/^FUN_0*/, '0x')]), v.id])];
    markText(art, terms);
    note = docMarks.length ? `mentions of ${terms.slice(0, 3).join(', ')}${terms.length > 3 ? '…' : ''}` : 'no mention of the cited functions or record ids';
  }
  if (docMarks.length && !art.querySelector('.target')) step(1);
  $('#dochits').textContent = note + (docMarks.length ? ` · ${docMarks.length} match${docMarks.length > 1 ? 'es' : ''}` : '');
}
function markText(root, terms) {
  terms = terms.filter(t => t && t.length > 1);
  if (!terms.length) return;
  const re = new RegExp(terms.map(t => t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'), 'gi');
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const hits = [];
  for (let n; (n = walker.nextNode());) { re.lastIndex = 0; if (re.test(n.nodeValue)) hits.push(n); }
  for (const n of hits) {
    re.lastIndex = 0;
    const frag = document.createDocumentFragment();
    let last = 0, m;
    const s = n.nodeValue;
    while ((m = re.exec(s))) {
      frag.append(s.slice(last, m.index));
      const mk = document.createElement('mark');
      mk.textContent = m[0];
      frag.append(mk); docMarks.push(mk);
      last = m.index + m[0].length;
    }
    frag.append(s.slice(last));
    n.replaceWith(frag);
  }
}
function step(dir) {
  if (!docMarks.length) return;
  if (docCur >= 0) docMarks[docCur].classList.remove('cur');
  docCur = (docCur + dir + docMarks.length) % docMarks.length;
  docMarks[docCur].classList.add('cur');
  docMarks[docCur].scrollIntoView({ block: 'center' });
}
$('#docnext').onclick = () => step(1);
$('#docprev').onclick = () => step(-1);
$('#docclose').onclick = () => $('#docdlg').close();
$('#doc').addEventListener('click', e => {
  const a = e.target.closest('a[href]');
  if (!a) return;
  const href = a.getAttribute('href');
  if (/^https?:/.test(href)) { a.target = '_blank'; a.rel = 'noopener'; return; }
  e.preventDefault();
  if (href.startsWith('#')) {
    const t = document.getElementById(decodeURIComponent(href.slice(1))) || document.getElementById(slug(decodeURIComponent(href.slice(1))));
    if (t) t.scrollIntoView({ block: 'start' });
    return;
  }
  const base = docRel.split('/').slice(0, -1);
  for (const part of href.split('#')[0].split('/')) { if (part === '..') base.pop(); else if (part && part !== '.') base.push(part); }
  openDoc(base.join('/') + (href.includes('#') ? '#' + decodeURIComponent(href.split('#')[1]) : ''));
});

// ---------------------------------------------------------------- starting positions × what they get
function drawPositions() {
  const gains = D.enums.gain.values, notes = D.enums.foothold.notes;
  let gaps = 0;
  const cell = (f, g) => {
    const xs = D.goals.filter(x => x.foothold === f && x.gain === g);
    if (!xs.length) return '<td class="zero">·</td>';
    const st = best(xs.map(x => x.status)), tried = xs.filter(x => x.tried).length;
    const found = xs.filter(x => ['found', 'found-if'].includes(x.status)).length;
    const text = !tried ? `${xs.length} listed, none tried` : `${found ? `${found} found, ` : ''}${tried} of ${xs.length} tried`;
    return `<td><button data-pos="${esc(f)}" data-gain="${esc(g)}" class="${tried ? '' : 'untried'}" style="--c:${color(st)}">${esc(text)}</button></td>`;
  };
  const rows = Object.entries(D.sides).map(([side, feet]) => `<tr class="side"><th colspan="${gains.length + 1}">${esc(SIDE_TEXT[side])}</th></tr>` +
    feet.map(f => {
      const out = D.positions_out[f], any = D.goals.some(x => x.foothold === f), tried = D.goals.some(x => x.foothold === f && x.tried);
      if (!out && !tried) gaps++;
      const head = `<th><b>${esc(LABELS.foothold[f])}</b><div class="hint">${esc(notes[f])}</div></th>`;
      if (out) return `<tr>${head}<td colspan="${gains.length}" class="hint">Out: ${esc(out)}</td></tr>`;
      if (!any) return `<tr>${head}<td colspan="${gains.length}" class="notasked">Nobody has asked</td></tr>`;
      return `<tr>${head}${gains.map(g => cell(f, g)).join('')}</tr>`;
    }).join('')).join('');
  $('#possum').textContent = gaps ? `${gaps} with nothing tried yet` : 'every one has been tried or ruled out';
  $('#poslist').innerHTML = `<p class="hint">Each row is a place an attacker can start; each column is what they get. Click a cell to see it on the map.
    "Tried" means at least one case has a result, not that the position is finished.</p>
    <table><tr><th></th>${gains.map(g => `<th>${esc(LABELS.gain[g])}</th>`).join('')}</tr>${rows}</table>`;
  $('#poslist').querySelectorAll('[data-pos]').forEach(b => b.onclick = () => {
    Object.values(filt).forEach(x => x.clear());
    filt.foothold.add(b.dataset.pos); filt.gain.add(b.dataset.gain);
    $('#posdlg').close(); refilter(); if (!isExpanded()) expandInteresting();
  });
}
$('#posbtn').onclick = () => { drawPositions(); $('#posdlg').showModal(); };
$('#posclose').onclick = () => $('#posdlg').close();
