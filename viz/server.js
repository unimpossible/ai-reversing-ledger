#!/usr/bin/env node
// Ledger map server. Serves the viewer, the ledger's build/ledger.json, the evidence documents
// the ledger cites, and a small edit API that writes back into the ledger's markdown records.
// Listens on 127.0.0.1 only: everything here is undisclosed engagement detail.
//
//   npm start                                        # fictional acme example, editable
//   npm start -- E:\Projects\hackerone\x\ledger       # a ledger folder: editable, rebuilt after edits
//   npm start -- path\to\ledger\build\ledger.json    # just a build: read-only
//   options: --user <name> (stamped on edits; default $LEDGER_AUTHOR or your login)
//            --rebuild (also rebuild on every page load, to pick up edits made in an editor or by agents)
//   env:     PORT (default 8077), PYTHON (default python on Windows, python3 elsewhere)
'use strict';
const http = require('http');
const fs = require('fs');
const crypto = require('crypto');
const os = require('os');
const path = require('path');
const { execFileSync } = require('child_process');
const YAML = require('yaml');

// ---------------------------------------------------------------- arguments
const argv = process.argv.slice(2);
const flag = n => argv.includes(n);
const opt = n => { const i = argv.indexOf(n); return i >= 0 ? argv[i + 1] : undefined; };
const positional = argv.filter((a, i) => !a.startsWith('--') && argv[i - 1] !== '--user');
let target = path.resolve(positional[0] || path.join(__dirname, '..', 'examples', 'acme-agent', 'ledger'));
let ledgerRoot = null;
if (fs.existsSync(target) && fs.statSync(target).isDirectory()) {
  ledgerRoot = target;
  target = path.join(target, 'build', 'ledger.json');
}
const editable = !!ledgerRoot;
const user = opt('--user') || process.env.LEDGER_AUTHOR || os.userInfo().username;
const alwaysRebuild = flag('--rebuild');
const port = Number(process.env.PORT || 8077);
const TOOL = path.join(__dirname, '..');
const PY = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
let dirty = editable;           // build once at start when we own the ledger

// ---------------------------------------------------------------- build + load
const mtimeOf = f => (fs.statSync(f, { throwIfNoEntry: false }) || {}).mtimeMs || 0;
function build() {
  const before = mtimeOf(target);
  try {
    execFileSync(PY, [path.join(TOOL, 'ledger.py'), 'build', '--root', ledgerRoot], { stdio: 'pipe' });
  } catch (e) {
    // Exit 1 with a fresh ledger.json means schema errors, which the page lists. No fresh file means the
    // build itself failed; showing the old one would hide that.
    if (mtimeOf(target) === before) {
      throw new Error(`Building ${ledgerRoot} failed, so there is nothing current to show.\n\n${String(e.stderr || e.message).trim()}`);
    }
  }
  dirty = false;
}
function schemaId() {
  const text = fs.readFileSync(path.join(TOOL, 'schema.yaml'), 'utf8').replace(/\r\n/g, '\n');
  return crypto.createHash('sha256').update(text).digest('hex').slice(0, 12);
}
function loadLedger() {
  if (editable && (dirty || alwaysRebuild)) build();
  const data = JSON.parse(fs.readFileSync(target, 'utf8'));
  if (data.schema !== schemaId()) {
    throw new Error(`${target} was built with a different version of the ledger tool.\n\nRebuild it:  python ledger.py build --root "${ledgerRoot || path.dirname(path.dirname(target))}"\nthen reload this page. If the build reports errors, the records are in an older format.`);
  }
  data.editable = editable;
  data.user = user;
  data.mtimes = {};
  // read-only too, when the records sit next to the build: the map sorts by them
  const recordRoot = ledgerRoot || path.dirname(path.dirname(target));
  for (const rec of [...Object.values(data.vectors), ...Object.values(data.facts), ...Object.values(data.surfaces)]) {
    const st = rec.file && fs.statSync(path.join(recordRoot, rec.file), { throwIfNoEntry: false });
    if (st) data.mtimes[rec.id] = st.mtimeMs;
  }
  return data;
}

// ---------------------------------------------------------------- records on disk
// Find a record by id on disk (not via ledger.json, which may predate a record just created).
const FOLDERS = { vectors: 'vector', facts: 'fact', surfaces: 'surface' };
function recordFile(id) {
  if (!/^(V|F|S|SW)-[LWMAIX]\d{3}$/.test(String(id))) throw httpError(400, `bad record id ${id}`);
  for (const [folder, type] of Object.entries(FOLDERS)) {
    const dir = path.join(ledgerRoot, folder);
    if (!fs.existsSync(dir)) continue;
    const f = fs.readdirSync(dir).find(n => n.startsWith(id + '-') && n.endsWith('.md'));
    if (f) return { file: path.join(dir, f), type };
  }
  throw httpError(404, `no record ${id}`);
}
function splitRecord(text) {
  const nl = text.includes('\r\n') ? '\r\n' : '\n';
  if (!text.startsWith('---')) throw httpError(422, 'record has no frontmatter');
  const end = text.indexOf(`${nl}---`, 3);
  return { nl, fm: text.slice(3 + nl.length, end + nl.length), body: text.slice(end + nl.length + 3).replace(/^\r?\n/, '') };
}
function joinRecord({ nl, fm, body }) {
  return `---${nl}${fm.endsWith(nl) ? fm : fm + nl}---${nl}${nl}${body.replace(/^\s+/, '')}`;
}

// Which frontmatter keys the viewer may change, per record type. Everything else stays read-only
// so an edit in the browser can't silently rewrite ids, surfaces or evidence lists.
const ALLOWED = {
  vector: [['applicable'], ['reason'], ['enumeration'], ['followups'], ['candidates', '*', 'checks'],
    ['candidates', '*', 'followups'], ['candidates', '*', 'title'], ['candidates', '*', 'where']],
  fact: [['evidence_level'], ['controlled_by'], ['currently'], ['on_default_install'], ['applies_when'], ['followups']],
  surface: [['followups']],
};
function allowed(type, p) {
  return (ALLOWED[type] || []).some(a => a.every((k, i) => k === '*' || k === p[i]));
}

// ops: {op:'set'|'push'|'delete'|'body', path:[...], cand:'c1', value}
function applyOps(id, expectedMtime, ops) {
  const { file, type } = recordFile(id);
  const st = fs.statSync(file);
  if (expectedMtime && Math.abs(st.mtimeMs - expectedMtime) > 1) {
    throw httpError(409, `${id} changed on disk since you loaded it (an agent or editor wrote it). Reload and redo the edit.`);
  }
  const parts = splitRecord(fs.readFileSync(file, 'utf8'));
  const doc = YAML.parseDocument(parts.fm);
  for (const o of ops) {
    if (o.op === 'body') { parts.body = String(o.value || '') + parts.nl; continue; }
    let p = o.path || [];
    if (o.cand) {
      const cands = doc.get('candidates', true);
      const idx = cands ? cands.items.findIndex(c => YAML.isMap(c) && String(c.get('id')) === o.cand) : -1;
      if (idx < 0) throw httpError(404, `${id} has no candidate ${o.cand}`);
      p = ['candidates', idx, ...p];
    }
    if (!allowed(type, p)) throw httpError(403, `${type} field ${p.join('.')} is not editable here`);
    if (o.op === 'set') doc.setIn(p, o.value);
    else if (o.op === 'delete') doc.deleteIn(p);
    else if (o.op === 'push') {
      const seq = doc.getIn(p, true);
      if (seq && YAML.isSeq(seq)) seq.add(doc.createNode(o.value));
      else doc.setIn(p, [o.value]);
    } else throw httpError(400, `unknown op ${o.op}`);
  }
  parts.fm = doc.toString({ lineWidth: 110 });
  const before = fs.readFileSync(file, 'utf8');
  fs.writeFileSync(file, joinRecord(parts), 'utf8');
  // the record must still match schema.yaml; if not, put the old file back and say why
  try {
    execFileSync(PY, [path.join(TOOL, 'ledger.py'), 'check', file, '--root', ledgerRoot], { stdio: 'pipe' });
  } catch (e) {
    fs.writeFileSync(file, before, 'utf8');
    const out = String(e.stdout || e.stderr || e.message).split(/\r?\n/).filter(l => l.startsWith('ERROR')).join('\n');
    throw httpError(422, `Not saved: the edit doesn't match schema.yaml.\n${out || e.message}`);
  }
  dirty = true;
}

function newVector(b) {
  const args = [path.join(TOOL, 'ledger.py'), 'new', 'vector', '--root', ledgerRoot, '--platform', b.platform,
    '--surface', b.surface, '--primitive', b.primitive, '--vector', b.vector, '--attacker', b.attacker,
    '--title', b.title, '--author', user];
  const out = execFileSync(PY, args, { encoding: 'utf8' }).trim().split(/\r?\n/);
  dirty = true;
  return out[0];
}

// ---------------------------------------------------------------- evidence documents
// Only files the ledger cites (plus .md files under the notes folder, for links between notes)
// are served, and only from inside the engagement folder.
function engagementRoot() { return ledgerRoot ? path.dirname(ledgerRoot) : path.resolve(path.dirname(target), '..', '..'); }
function cfgPaths() {
  try {
    const cfg = YAML.parse(fs.readFileSync(path.join(ledgerRoot || path.dirname(path.dirname(target)), 'ledger.yaml'), 'utf8')) || {};
    const base = ledgerRoot || path.dirname(path.dirname(target));
    const p = cfg.paths || {};
    return [p.docs, p.staging].flat().filter(Boolean).map(x => path.resolve(base, x));
  } catch { return []; }
}
function parseRef(ref) {
  // "dir/file.md#Heading", "dir/file.md: 'quoted text'", "staging/x.sh"
  let m = /^(.*?\.[A-Za-z0-9]+)(?:#(.*)|:\s*['"]?(.*?)['"]?)?$/.exec(String(ref).trim());
  if (!m) return { file: String(ref), find: null };
  return { file: m[1], find: m[2] || m[3] || null };
}
let fileIndex = null;
function indexFiles() {
  if (fileIndex) return fileIndex;
  fileIndex = new Map();
  const skip = new Set(['.git', '.venv', 'node_modules', '.claude', '.codex', 'build']);
  const walk = (dir, depth) => {
    if (depth > 5) return;
    let ents = [];
    try { ents = fs.readdirSync(dir, { withFileTypes: true }); } catch { return; }
    for (const e of ents) {
      if (e.name.startsWith('.') || skip.has(e.name)) continue;
      const full = path.join(dir, e.name);
      if (e.isDirectory()) walk(full, depth + 1);
      else if (!fileIndex.has(e.name)) fileIndex.set(e.name, full);
    }
  };
  for (const r of [...cfgPaths(), engagementRoot()]) walk(r, 0);
  return fileIndex;
}
function inside(root, p) { const r = path.relative(root, p); return r && !r.startsWith('..') && !path.isAbsolute(r); }
function resolveDoc(ref) {
  const { file, find } = parseRef(ref);
  const root = engagementRoot();
  const tries = [path.resolve(root, file), ...cfgPaths().map(d => path.resolve(d, file.split(/[\\/]/).slice(1).join('/'))),
    ...cfgPaths().map(d => path.resolve(d, path.basename(file)))];
  let hit = tries.find(p => inside(root, p) && fs.existsSync(p) && fs.statSync(p).isFile());
  let guessed = false;
  if (!hit) { hit = indexFiles().get(path.basename(file)); guessed = !!hit; }
  if (!hit || !inside(root, hit)) throw httpError(404, `can't find ${file} under ${root}`);
  return { path: hit, rel: path.relative(root, hit).replace(/\\/g, '/'), find, guessed };
}
function citedRefs(data) {
  const refs = new Set();
  const add = ev => { for (const k of ['docs', 'scripts', 'outputs']) for (const x of (ev && ev[k]) || []) refs.add(String(x)); };
  for (const v of Object.values(data.vectors)) add(v.evidence);
  return refs;
}

// ---------------------------------------------------------------- to-do export
function todoExport(data, fmt) {
  const items = data.todo || [];
  if (fmt === 'json') return { type: 'application/json', body: JSON.stringify(items, null, 2) };
  if (fmt === 'csv') {
    const q = v => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const head = ['done', 'next', 'target', 'status', 'label', 'text', 'by', 'added', 'file'];
    return { type: 'text/csv', body: [head.join(','), ...items.map(x => head.map(h => q(x[h])).join(','))].join('\r\n') + '\r\n' };
  }
  const md = fs.existsSync(path.join(path.dirname(target), 'TODO.md')) ? fs.readFileSync(path.join(path.dirname(target), 'TODO.md'), 'utf8') : '';
  return { type: 'text/markdown', body: md };
}

// ---------------------------------------------------------------- http
function httpError(code, msg) { const e = new Error(msg); e.code = code; return e; }
const pub = path.join(__dirname, 'public');
const VENDOR = {
  'marked.js': 'marked/lib/marked.umd.js',
  'purify.js': 'dompurify/dist/purify.min.js',
  'easymde.js': 'easymde/dist/easymde.min.js',
  'easymde.css': 'easymde/dist/easymde.min.css',
  'highlight.js': '@highlightjs/cdn-assets/highlight.min.js',
  'hljs-light.css': '@highlightjs/cdn-assets/styles/github.min.css',
  'hljs-dark.css': '@highlightjs/cdn-assets/styles/github-dark.min.css',
};
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json',
  '.woff2': 'font/woff2', '.woff': 'font/woff', '.ttf': 'font/ttf', '.svg': 'image/svg+xml', '.eot': 'application/vnd.ms-fontobject' };

function send(res, code, type, body) {
  res.writeHead(code, { 'content-type': type + (type.startsWith('text') || type.endsWith('json') ? '; charset=utf-8' : ''), 'cache-control': 'no-store' });
  res.end(body);
}
function sendFile(res, file) {
  if (!fs.existsSync(file) || fs.statSync(file).isDirectory()) return send(res, 404, 'text/plain', 'not found');
  res.writeHead(200, { 'content-type': TYPES[path.extname(file)] || 'application/octet-stream' });
  fs.createReadStream(file).pipe(res);
}
function readBody(req) {
  return new Promise((ok, bad) => {
    let s = '';
    req.on('data', d => { s += d; if (s.length > 2e6) bad(httpError(413, 'too large')); });
    req.on('end', () => { try { ok(s ? JSON.parse(s) : {}); } catch (e) { bad(httpError(400, 'bad JSON')); } });
  });
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, 'http://localhost');
  try {
    // refuse cross-site writes: a page on another origin can't drive the edit API
    if (req.method === 'POST' && req.headers.origin && new URL(req.headers.origin).host !== req.headers.host) {
      throw httpError(403, 'cross-origin request refused');
    }
    if (url.pathname === '/api/ledger') return send(res, 200, 'application/json', JSON.stringify(loadLedger()));
    if (url.pathname === '/api/record') {
      const { file } = recordFile(url.searchParams.get('id'));
      const parts = splitRecord(fs.readFileSync(file, 'utf8'));
      return send(res, 200, 'application/json', JSON.stringify({ body: parts.body, mtime: fs.statSync(file).mtimeMs }));
    }
    if (url.pathname === '/api/doc') {
      const ref = url.searchParams.get('ref') || '';
      const data = JSON.parse(fs.readFileSync(target, 'utf8'));
      const r = resolveDoc(ref);
      const notes = cfgPaths()[0];
      const cited = [...citedRefs(data)].some(x => { try { return resolveDoc(x).path === r.path; } catch { return false; } });
      if (!cited && !(notes && inside(notes, r.path) && r.path.endsWith('.md'))) throw httpError(403, `${r.rel} isn't cited by the ledger`);
      return send(res, 200, 'application/json', JSON.stringify({ ...r, path: undefined, text: fs.readFileSync(r.path, 'utf8') }));
    }
    if (url.pathname.startsWith('/api/todo.')) {
      const fmt = url.pathname.split('.').pop();
      const t = todoExport(loadLedger(), fmt);
      res.setHeader('content-disposition', `attachment; filename="TODO.${fmt}"`);
      return send(res, 200, t.type, t.body);
    }
    if (req.method === 'POST' && url.pathname === '/api/edit') {
      if (!editable) throw httpError(403, 'read-only: start the server with a ledger folder to edit');
      const b = await readBody(req);
      applyOps(b.id, b.mtime, b.ops || []);
      return send(res, 200, 'application/json', JSON.stringify(loadLedger()));
    }
    if (req.method === 'POST' && url.pathname === '/api/new-vector') {
      if (!editable) throw httpError(403, 'read-only');
      const b = await readBody(req);
      const id = newVector(b);
      if (b.ops && b.ops.length) applyOps(id, null, b.ops);
      const data = loadLedger();
      data.created = id;
      return send(res, 200, 'application/json', JSON.stringify(data));
    }
    if (url.pathname.startsWith('/vendor/')) {
      const name = url.pathname.slice(8);
      if (VENDOR[name]) return sendFile(res, path.join(__dirname, 'node_modules', VENDOR[name]));
      const fa = /^fa\/(css|fonts)\/([\w.-]+)$/.exec(name);   // EasyMDE's toolbar icons (Font Awesome 4)
      if (fa) return sendFile(res, path.join(__dirname, 'node_modules', 'font-awesome', fa[1], fa[2]));
      return send(res, 404, 'text/plain', 'not found');
    }
    const file = path.normalize(path.join(pub, url.pathname === '/' ? 'index.html' : url.pathname));
    if (!file.startsWith(pub)) return send(res, 404, 'text/plain', 'not found');
    return sendFile(res, file);
  } catch (e) {
    return send(res, e.code && e.code < 600 ? e.code : 500, 'text/plain', e.message);
  }
});

if (!fs.existsSync(path.join(__dirname, 'node_modules', 'yaml'))) {
  console.error('Run `npm install` in viz/ first.');
  process.exit(1);
}
server.listen(port, '127.0.0.1', () => {
  console.log(`ledger map: http://127.0.0.1:${port}`);
  console.log(editable ? `ledger: ${ledgerRoot} (editable as ${user})` : `build: ${target} (read-only)`);
});
