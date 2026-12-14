/* Knowledge Base Manager — dashboard admin. Tanpa framework, tanpa CDN (CSP: script nonce + self). */
'use strict';

const PAGE = 10;
const COLORS = ['#4f6fe0', '#1f9d6b', '#d9851a', '#c2413a', '#8a4fc4', '#1396ad', '#cc3f7d', '#6b7280'];
const VIEWS = {
  entries: ['Knowledge Base Manager', 'Kelola pertanyaan dan jawaban chatbot SMK Taruna Warmadewa.'],
  test: ['Uji chatbot', 'Ketik pertanyaan dan lihat entri mana yang diambil bot, lengkap dengan skornya.'],
  inbox: ['Belum terjawab', 'Pertanyaan siswa yang tidak ditemukan jawabannya. Tambahkan ke knowledge base agar bot bisa menjawabnya.'],
};
const S = { view: 'entries', f: 'all', q: '', cat: '', sub: '', sort: 'id', page: 1, rows: [], sel: null, edit: null,
            sync: null, loaded: false, fresh: null, hist: null, tab: 'tl', cmp: null, onSaved: null, importFile: null };

const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];

/* ── util DOM ── */
function h(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class') e.className = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (v != null && v !== false) e.setAttribute(k, v === true ? '' : v);
  }
  for (const x of kids.flat()) if (x != null && x !== false) e.append(x);
  return e;
}
function svg(name, cls = '') {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', 'i ' + cls); s.setAttribute('aria-hidden', 'true');
  s.innerHTML = ICONS[name] || ''; return s;
}
const btn = (label, cls, icon, fn, attrs = {}) => h('button', { class: 'btn ' + cls, type: 'button', onclick: fn, ...attrs }, icon ? svg(icon) : null, label);
const iconBtn = (name, title, fn, cls = '') => h('button', { class: 'ic ' + cls, type: 'button', title, 'aria-label': title, onclick: fn }, svg(name));
const hydrate = root => root.querySelectorAll('[data-i]').forEach(s => { s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); s.innerHTML = ICONS[s.dataset.i] || ''; });

/* ── util data ── */
const color = k => COLORS[[...k].reduce((a, c) => a + c.charCodeAt(0), 0) % COLORS.length];
const parseT = t => new Date(String(t).replace(' ', 'T'));
const ago = iso => {
  const m = Math.max(0, Math.round((Date.now() - new Date(iso)) / 60000));
  return m < 1 ? 'baru saja' : m < 60 ? m + ' menit lalu' : m < 1440 ? Math.round(m / 60) + ' jam lalu' : Math.round(m / 1440) + ' hari lalu';
};
const dateOnly = t => { const d = parseT(t); return isNaN(d) ? t : d.toLocaleDateString('id-ID', { day: 'numeric', month: 'short', year: 'numeric' }); };
const dateTime = t => {
  const d = parseT(t); if (isNaN(d)) return t;
  const hasTime = /\d:\d/.test(t);
  return dateOnly(t) + (hasTime ? ', ' + d.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' }).replace('.', ':') : '');
};

function toast(msg, bad) {
  const t = h('div', { class: 'toast' + (bad ? ' bad' : '') }, svg(bad ? 'circle-alert' : 'circle-check'), msg);
  $('#toasts').append(t); setTimeout(() => t.remove(), bad ? 5200 : 3200);
}
async function api(path, opt = {}) {
  const isForm = opt.body instanceof FormData;
  const r = await fetch('/admin/api/kb' + path, { ...opt, headers: { 'X-CSRF-Token': CSRF, ...(opt.body && !isForm ? { 'Content-Type': 'application/json' } : {}), ...opt.headers } });
  if (r.status === 401) { location.href = '/admin/login'; throw new Error('Sesi berakhir'); }
  let d = {}; try { d = await r.json(); } catch { /* bukan JSON */ }
  if (!r.ok) { const e = new Error(d.error || 'Permintaan gagal (' + r.status + ')'); e.status = r.status; throw e; }
  return d;
}
const post = (path, data) => api(path, { method: 'POST', body: JSON.stringify(data || {}) });
async function busy(button, fn) {
  button.disabled = true; button.classList.add('busy');
  try { return await fn(); } finally { button.disabled = false; button.classList.remove('busy'); }
}

/* ── diff kata-per-kata (LCS) ── */
function diffWords(a, b) {
  const A = a.split(/(\s+)/).filter(Boolean), B = b.split(/(\s+)/).filter(Boolean);
  const n = A.length, m = B.length, L = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) L[i][j] = A[i] === B[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
  const oldN = [], newN = []; let i = 0, j = 0;
  while (i < n && j < m) {
    if (A[i] === B[j]) { oldN.push(A[i]); newN.push(B[j]); i++; j++; }
    else if (L[i + 1][j] >= L[i][j + 1]) oldN.push(h('del', {}, A[i++]));
    else newN.push(h('ins', {}, B[j++]));
  }
  while (i < n) oldN.push(h('del', {}, A[i++]));
  while (j < m) newN.push(h('ins', {}, B[j++]));
  return [oldN, newN];
}

/* ── dialog konfirmasi serbaguna ── */
function ask({ title, body, confirm = 'Ya', danger = false, reason = false, reasonDefault = '', warn = '' }) {
  return new Promise(res => {
    const d = $('#cfm'); $('#cft').textContent = title; $('#cfb').textContent = body || '';
    $('#cfw').hidden = !warn; $('#cfwt').textContent = warn;
    $('#cfr').hidden = !reason; $('#cfri').value = reasonDefault;
    const y = $('#cfy'); y.textContent = confirm; y.className = 'btn ' + (danger ? 'danger' : 'primary');
    let out = { ok: false, reason: '' };
    d.onclose = () => res(out);
    $('#cfn').onclick = () => d.close();
    $('#cf').onsubmit = () => { out = { ok: true, reason: $('#cfri').value.trim() }; };
    d.showModal();
  });
}

/* ── navigasi ── */
function setView(v) {
  S.view = v; document.body.classList.remove('menu');
  for (const k of Object.keys(VIEWS)) $('#v-' + k).hidden = k !== v;
  $('#ttl').textContent = VIEWS[v][0]; $('#sub').textContent = VIEWS[v][1];
  $$('.nav[data-view]').forEach(b => b.classList.toggle('on', b.dataset.view === v));
  $$('.nav[data-f]').forEach(b => b.classList.toggle('on', v === 'entries' && b.dataset.f === S.f));
  if (v === 'inbox') loadInbox();
  if (v === 'test') { renderChips(); $('#tq').focus(); }
}
$$('.nav[data-f]').forEach(b => b.onclick = () => { S.f = b.dataset.f; S.page = 1; setView('entries'); load(); });
$$('.nav[data-view]').forEach(b => b.onclick = () => setView(b.dataset.view));
$('#burger').onclick = () => document.body.classList.toggle('menu');
document.addEventListener('click', e => { if (document.body.classList.contains('menu') && !e.target.closest('.side,#burger')) document.body.classList.remove('menu'); });

/* ═══ ENTRI ═══ */
async function load() {
  const p = new URLSearchParams();
  if (S.q) p.set('q', S.q); if (S.cat) p.set('kategori', S.cat);
  if (S.f === 'AKTIF' || S.f === 'NONAKTIF') p.set('status', S.f);
  if (S.f === 'edited') p.set('edited', '1');
  const d = await api('/entries?' + p);
  S.rows = d.entries; S.sync = d.sync; S.loaded = true;
  if (!S.q && !S.cat && S.f === 'all') S.pool = d.entries;
  const maxp = Math.max(1, Math.ceil(S.rows.length / PAGE)); S.page = Math.min(S.page, maxp);
  renderStats(d); renderCats(d.categories); renderSubFilter(); renderTable();
}

function renderStats(d) {
  const s = d.stats, c = d.sync, ok = c.synced && !c.error;
  const card = (l, v, sub, extra = {}) => h('div', { class: 'card stat ' + (extra.cls || '') }, h('div', { class: 'l' }, extra.icon ? svg(extra.icon) : null, l), h('div', { class: 'v', style: extra.vs }, v), h('div', { class: 's' }, sub));
  const cache = h('div', { class: 'card stat cache' }, h('div', { class: 'l' }, svg('database'), 'Cache embedding'),
    h('div', { class: 'v' }, h('span', { class: 'pulse' + (ok ? '' : ' stale') }), ok ? 'Sinkron' : 'Perlu sinkron'),
    h('div', { class: 's' }, c.error ? 'Gagal: ' + c.error.slice(0, 70) : (ok ? 'Diperbarui ' : 'Terakhir sinkron ') + ago(c.built_at)),
    h('div', { class: 'cache-actions' },
      btn('Sinkronkan', 'ghost sm', 'refresh-cw', e => rebuild(e.currentTarget, false), { title: 'Embed hanya entri yang berubah. Cepat dan hemat kuota API.' }),
      btn('Rebuild penuh', 'ghost sm', 'zap', e => rebuild(e.currentTarget, true), { title: 'Embed ulang semua entri dari nol.' })));
  $('#stats').replaceChildren(
    card('Total entri', s.total, s.kategori + ' kategori', { icon: 'layers' }),
    card('Aktif', s.aktif, 'Siap dipakai chatbot', { icon: 'circle-check' }),
    card('Nonaktif', s.nonaktif, s.versi_lama + ' versi lama tersimpan', { icon: 'archive' }),
    cache);
}

async function rebuild(button, full) {
  if (full) {
    const r = await ask({ title: 'Rebuild penuh?', confirm: 'Rebuild penuh', danger: true,
      body: 'Semua entri aktif akan di-embed ulang dari nol.',
      warn: 'Memakai kuota API sebanyak jumlah entri. Untuk perubahan biasa, "Sinkronkan" sudah cukup.' });
    if (!r.ok) return;
  }
  await busy(button, async () => {
    try {
      const d = await post('/rebuild', { force: full });
      if (d.result.ok) toast(d.result.embedded ? `Cache sinkron. ${d.result.embedded} teks di-embed.` : 'Cache sudah sinkron. Tidak ada yang perlu di-embed.');
      else toast(d.result.error, true);
    } catch (e) { toast(e.message, true); }
    await load();
  });
}

function renderCats(list) {
  const sel = $('#cat'), v = S.cat;
  sel.replaceChildren(h('option', { value: '' }, 'Semua kategori'), ...list.map(k => h('option', { value: k, selected: k === v }, k)));
  $('#cats').replaceChildren(...list.map(k => h('option', { value: k })));
}

function renderSubFilter() {
  const list = [...new Set(S.rows.map(r => r.Sub_Kategori).filter(Boolean))].sort((a, b) => a.localeCompare(b));
  if (!list.includes(S.sub)) S.sub = '';
  $('#subf').replaceChildren(h('option', { value: '' }, 'Semua sub kategori'), ...list.map(k => h('option', { value: k, selected: k === S.sub }, k)));
}
$('#subf').onchange = e => { S.sub = e.target.value; S.page = 1; renderTable(); };

function renderTable() {
  let rows = S.rows.filter(r => !S.sub || r.Sub_Kategori === S.sub);
  if (S.sort === 'new') rows.sort((a, b) => String(b.Tanggal).localeCompare(String(a.Tanggal)));
  const n = rows.length, mp = Math.max(1, Math.ceil(n / PAGE)); rows = rows.slice((S.page - 1) * PAGE, S.page * PAGE);
  const tb = $('#tb');
  if (!n) {
    const filtered = S.q || S.cat || S.sub || S.f !== 'all';
    tb.replaceChildren(h('tr', {}, h('td', { colspan: 8, style: 'display:table-cell;grid-column:1/-1' }, h('div', { class: 'empty' }, svg('search'),
      h('b', {}, filtered ? 'Tidak ada entri yang cocok' : 'Knowledge base masih kosong'),
      filtered ? 'Ubah kata kunci atau filter.' : 'Tambahkan entri pertama atau import dari CSV.',
      filtered ? btn('Hapus filter', 'ghost sm', 'x', resetFilters) : btn('Tambah entri', 'primary', 'plus', () => openForm(null))))));
  } else {
    tb.replaceChildren(...rows.map(r => {
      const act = r.Status === 'AKTIF';
      const tr = h('tr', { class: (S.sel === r.ID ? 'sel ' : '') + (S.fresh === r.ID ? 'fresh' : '') },
        h('td', { class: 'id' }, '#' + r.ID),
        h('td', { class: 'cat' }, h('span', { class: 'dot', style: 'background:' + color(r.Kategori) }), r.Kategori),
        h('td', { class: 'subk' }, r.Sub_Kategori || '-'),
        h('td', { class: 'qa' }, h('div', { class: 'q' }, r.Pertanyaan), h('div', { class: 'a', title: r.Jawaban }, r.Jawaban)),
        h('td', { class: 'vr' }, h('span', { class: 'pill ver' }, 'v' + r.Versi)),
        h('td', { class: 'st' }, h('span', { class: 'pill ' + r.Status }, act ? 'Aktif' : 'Nonaktif')),
        h('td', { class: 'when', title: dateTime(r.Tanggal) }, dateOnly(r.Tanggal)),
        h('td', { class: 'act' },
          act ? iconBtn('pencil', `Edit entri ${r.ID} (membuat versi baru)`, () => openForm(r)) : null,
          iconBtn('history', `Riwayat dan bandingkan versi entri ${r.ID}`, () => showHist(r.ID)),
          act ? iconBtn('flask-conical', `Uji entri ${r.ID} di chatbot`, () => testEntry(r)) : null,
          act ? iconBtn('ban', `Nonaktifkan entri ${r.ID}`, () => deactivate(r), 'bad') : iconBtn('rotate-ccw', `Aktifkan kembali entri ${r.ID}`, () => reactivate(r))));
      return tr;
    }));
  }
  S.fresh = null;
  $('#info').textContent = n ? `${n} entri · halaman ${S.page} dari ${mp}` : '0 entri';
  $('#prev').disabled = S.page <= 1; $('#next').disabled = S.page >= mp;
}
function resetFilters() { S.q = ''; S.cat = ''; S.sub = ''; S.f = 'all'; $('#q').value = ''; setView('entries'); load(); }

async function deactivate(r) {
  const c = await ask({ title: `Nonaktifkan entri #${r.ID}?`, body: 'Chatbot berhenti memakai entri ini. Datanya tidak dihapus dan bisa diaktifkan kembali.',
    confirm: 'Nonaktifkan', danger: true, reason: true });
  if (!c.ok) return;
  try { await post(`/entries/${r.ID}/deactivate`, { alasan: c.reason, base_version: r.Versi }); toast(`Entri #${r.ID} dinonaktifkan`); S.fresh = r.ID; await afterChange(r.ID); }
  catch (e) { toast(e.message, true); if (e.status === 409) load(); }
}
async function reactivate(r) {
  const c = await ask({ title: `Aktifkan kembali entri #${r.ID}?`, body: 'Versi terakhir entri ini akan dipakai chatbot lagi.', confirm: 'Aktifkan kembali', reason: true });
  if (!c.ok) return;
  try { await post(`/entries/${r.ID}/reactivate`, { alasan: c.reason }); toast(`Entri #${r.ID} aktif kembali`); S.fresh = r.ID; await afterChange(r.ID); }
  catch (e) { toast(e.message, true); }
}
async function afterChange(id) { await load(); if (S.hist === id && $('#sheet').open) showHist(id, true); if (S.view === 'inbox') loadInbox(); }

/* >>> textnorm: salinan textnorm.py (match_key). Ubah bersamaan dengan file Python-nya. */
const TN_SLANG = new Map([["dmn", "di mana"], ["dimana", "di mana"], ["dmna", "di mana"], ["dimn", "di mana"], ["dimna", "di mana"], ["mn", "mana"], ["brp", "berapa"], ["brapa", "berapa"], ["brpa", "berapa"], ["gmn", "bagaimana"], ["gmna", "bagaimana"], ["gimana", "bagaimana"], ["gmana", "bagaimana"], ["bgmn", "bagaimana"], ["kpn", "kapan"], ["sklh", "sekolah"], ["skolah", "sekolah"], ["sekolahan", "sekolah"], ["skul", "sekolah"], ["kls", "kelas"], ["jrsn", "jurusan"], ["jurusn", "jurusan"], ["pljrn", "pelajaran"], ["dftr", "daftar"], ["pendaftran", "pendaftaran"], ["almt", "alamat"], ["alamt", "alamat"], ["nmr", "nomor"], ["no", "nomor"], ["nomer", "nomor"], ["tlp", "telepon"], ["telp", "telepon"], ["tlpn", "telepon"], ["telpon", "telepon"], ["hp", "telepon"], ["bayarnya", "bayar"], ["byr", "bayar"], ["bln", "bulan"], ["thn", "tahun"], ["jm", "jam"], ["ga", "tidak"], ["gak", "tidak"], ["gk", "tidak"], ["nggak", "tidak"], ["enggak", "tidak"], ["engga", "tidak"], ["ngga", "tidak"], ["yg", "yang"], ["dgn", "dengan"], ["utk", "untuk"], ["bs", "bisa"], ["sy", "saya"], ["aja", "saja"], ["ajah", "saja"], ["udah", "sudah"], ["udh", "sudah"], ["blm", "belum"], ["fnb", "f&b"], ["praktek", "praktik"], ["perbulan", "per bulan"], ["pertahun", "per tahun"]]);
const TN_KELAS = new Map([["10", "x"], ["11", "xi"], ["12", "xii"]]);
const TN_FILLER = new Set(["admin", "apa", "apakah", "deh", "di", "dong", "donk", "hai", "halo", "ingin", "ini", "itu", "kah", "kak", "kakak", "lho", "loh", "maaf", "mau", "mimin", "min", "nanya", "nih", "nya", "pengen", "permisi", "saja", "sekolah", "sih", "sini", "smk", "tahu", "tanya", "taruna", "tarunawarmadewa", "tau", "tolong", "tuh", "warmadewa", "ya", "yah", "yang"]);
function tnNormalize(text) {
  const t = String(text || '').toLowerCase().replace(/\bf\s*(?:&|n|and)\s*b\b/g, 'fnb');
  const out = [];
  for (let w of t.match(/[a-z0-9]+/g) || []) {
    if (w.length > 5 && w.endsWith('nya') && !['hanya', 'punya', 'tanya', 'bertanya'].includes(w)) w = w.slice(0, -3);
    out.push(...(TN_SLANG.has(w) ? TN_SLANG.get(w) : w).split(/\s+/).filter(Boolean));
  }
  for (let i = 1; i < out.length; i++) if (out[i - 1] === 'kelas' && TN_KELAS.has(out[i])) out[i] = TN_KELAS.get(out[i]);
  return out.join(' ').replaceAll('f&b', 'fnb');
}
function matchKey(text) {
  const words = new Set(tnNormalize(text).split(/\s+/).filter(Boolean));
  const rest = [...words].filter(w => !TN_FILLER.has(w));
  return (rest.length ? rest : [...words]).sort().join(' ');
}
/* <<< textnorm */

/* ── bentrok pertanyaan/variasi dengan entri aktif lain (server tetap penentu akhir) ── */
function varConflicts() {
  const f = $('#f'), eid = S.edit && S.edit.id;
  if (S.thRef !== S.active || S.thId !== eid) {
    S.thRef = S.active; S.thId = eid; S.th = new Map();
    (S.active || []).forEach(r => {
      if (r.ID === eid) return;
      [r.Pertanyaan, ...(r.Variasi || '').split('|')].map(t => (t || '').trim()).filter(Boolean).forEach(t => {
        const k = matchKey(t); if (k && !S.th.has(k)) S.th.set(k, { t, r });
      });
    });
  }
  const seen = new Set(), out = [];
  [f.pertanyaan.value, ...f.variasi.value.split(/\n|\|/)].map(t => t.trim()).filter(Boolean).forEach(t => {
    const k = matchKey(t), hit = k && S.th.get(k);
    if (hit && !seen.has(k)) { seen.add(k); out.push({ mine: t, theirs: hit.t, r: hit.r }); }
  });
  return out;
}
function varCheck() {
  const c = S.varConf = varConflicts(), box = $('#varDup');
  box.hidden = !c.length;
  if (c.length) $('#varDupB').replaceChildren(...c.slice(0, 5).map(x => h('div', {}, `“${x.mine}” sama dengan “${x.theirs}” di #${x.r.ID} (${x.r.Sub_Kategori || x.r.Kategori})`)),
    ...(c.length > 5 ? [h('div', {}, `dan ${c.length - 5} lainnya`)] : []));
  syncSave();
}

/* ── form tambah / edit ── */
const MAX_VAR = 30;
const varN = () => new Set($('#f').variasi.value.split(/\n|\|/).map(l => l.trim().replace(/\s+/g, ' ').toLowerCase()).filter(Boolean)).size;
function updateCounts() {
  $$('[data-for]').forEach(c => {
    const el = $('#f')[c.dataset.for];
    if (c.dataset.for === 'variasi') {
      const n = varN(); c.textContent = n > MAX_VAR ? `${n}/${MAX_VAR} variasi · hapus ${n - MAX_VAR}` : `${n}/${MAX_VAR} variasi`;
      c.classList.toggle('over', n > MAX_VAR); c.classList.toggle('near', n >= MAX_VAR - 3 && n <= MAX_VAR);
    } else { c.textContent = `${el.value.length}/${el.maxLength}`; c.classList.toggle('near', el.value.length >= el.maxLength * .9); }
  });
  varCheck();
}
/* tombol Simpan: mati hanya dengan alasan yang terlihat */
function syncSave() {
  const b = $('#ds'), why = S.dup ? `Sub kategori sudah dipakai entri #${S.dup.ID}. Edit entri itu.` : (S.varConf || []).length ? `Variasi bentrok dengan entri #${S.varConf[0].r.ID}. Ubah atau hapus baris itu.` : varN() > MAX_VAR ? `Variasi maksimal ${MAX_VAR}. Hapus ${varN() - MAX_VAR}.` : '';
  b.disabled = !!why; b.title = why;
}
/* textarea tumbuh mengikuti isi (batas tinggi di CSS) */
function grow(el) { if (!el.offsetParent) return; el.style.height = 'auto'; el.style.height = el.scrollHeight + 2 + 'px'; }
const growAll = () => $$('#f textarea.auto').forEach(grow);
function openForm(r, prefill = {}) {
  S.edit = r ? { id: r.ID, base: r.Versi } : null; S.onSaved = prefill.onSaved || null;
  const f = $('#f'); f.reset(); $('#de').textContent = ''; $('#conf').hidden = true;
  $('#dt').textContent = r ? `Edit entri #${r.ID}` : 'Tambah entri baru';
  $('#dsub').textContent = r ? `Menyimpan akan membuat v${+r.Versi + 1}. v${r.Versi} tetap tersimpan di riwayat.` : 'Entri baru langsung dipakai chatbot setelah disimpan.';
  if (r) { f.kategori.value = r.Kategori; f.sub_kategori.value = r.Sub_Kategori || ''; f.pertanyaan.value = r.Pertanyaan; f.jawaban.value = r.Jawaban; f.variasi.value = (r.Variasi || '').split('|').map(s => s.trim()).filter(Boolean).join('\n'); }
  else { f.kategori.value = prefill.kategori || ''; f.pertanyaan.value = prefill.pertanyaan || ''; f.alasan.value = prefill.alasan || ''; }
  if (!$('#dlg').open) S.opener = document.activeElement;
  updateCounts(); loadSubs(); S.snap = snap(); $('#dlg').showModal(); growAll();
  (r || prefill.pertanyaan ? f.jawaban : f.kategori).focus();
}
$('#f').addEventListener('input', e => { updateCounts(); if (e.target.matches('textarea.auto')) grow(e.target); });

/* ── sub kategori: tampilkan yang sudah ada supaya data bertopik sama di-update, bukan ditambah ── */
async function loadSubs() {
  S.active = [];
  checkSub();
  try { S.active = (await api('/entries?status=AKTIF')).entries; } catch (e) { toast(e.message, true); }
  checkSub();
}
function checkSub() {
  const f = $('#f'), norm = s => (s || '').trim().replace(/\s+/g, ' ').toLowerCase();
  const inCat = (S.active || []).filter(r => norm(r.Kategori) === norm(f.kategori.value) && r.Sub_Kategori);
  $('#subs').replaceChildren(...inCat.map(r => h('option', { value: r.Sub_Kategori })));
  const hit = inCat.find(r => norm(r.Sub_Kategori) === norm(f.sub_kategori.value) && r.ID !== (S.edit && S.edit.id));
  S.dup = hit || null;
  $('#subHint').textContent = hit ? '' : inCat.length ? 'Sudah ada: ' + inCat.map(r => r.Sub_Kategori).join(', ') : 'Belum ada sub kategori di kategori ini.';
  $('#subDup').hidden = !hit;
  const sv = norm(f.sub_kategori.value);
  const other = hit || !sv ? [] : (S.active || []).filter(r => r.ID !== (S.edit && S.edit.id) && norm(r.Sub_Kategori) === sv && norm(r.Kategori) !== norm(f.kategori.value));
  $('#subSame').hidden = !other.length;
  if (other.length) {
    $('#subSameT').textContent = 'Nama sub kategori ini juga dipakai di kategori lain';
    $('#subSameB').textContent = other.map(r => `${r.Kategori} (#${r.ID})`).join(', ') + '. Tetap bisa disimpan. Pastikan ini topik yang berbeda, bukan duplikat.';
  }
  if (hit) {
    const a = hit.Jawaban || '';
    $('#subDupT').textContent = `Sub kategori ini sudah dipakai entri #${hit.ID}`;
    $('#subDupB').textContent = `Satu topik cukup satu entri, supaya chatbot tidak punya jawaban ganda. Jawaban saat ini: ${a.length > 110 ? a.slice(0, 110) + '…' : a}`;
    $('#subEdit').textContent = `Edit entri #${hit.ID}`;
    $('#subEdit').onclick = () => { $('#dlg').close(); openForm(hit); };
  }
  varCheck();
}
['kategori', 'sub_kategori'].forEach(n => $('#f')[n].addEventListener('input', checkSub));
/* tutup form: X, Batal, Esc, klik latar. Jika ada perubahan, minta konfirmasi dulu. */
const snap = () => JSON.stringify([...new FormData($('#f'))]);
async function closeForm() {
  if (snap() !== S.snap && !(await ask({ title: 'Buang perubahan?', body: 'Isian yang belum disimpan akan hilang.', confirm: 'Buang', danger: true })).ok) return;
  $('#dlg').close();
}
function restoreFocus(id) {
  let o = S.opener;
  if (!o || !o.isConnected) o = [...$$('[aria-label^="Edit entri "]')].find(b => ((b.getAttribute('aria-label').match(/^Edit entri (\d+)/) || [])[1]) == id) || (id == null ? $('#new') : null);
  if (o && o.focus) o.focus();
}
$('#dlg').addEventListener('close', () => { if (!$('#dlg').open) restoreFocus(S.edit && S.edit.id); });
$('#dc').onclick = $('#dx').onclick = closeForm;
$('#dlg').addEventListener('cancel', e => { e.preventDefault(); closeForm(); });
function backdropClose(d, fn) {
  let down; d.addEventListener('mousedown', e => { down = e.target; });
  d.addEventListener('click', e => { if (e.target === d && down === d) fn(); });
}
backdropClose($('#dlg'), closeForm);
backdropClose($('#cfm'), () => $('#cfm').close());
backdropClose($('#ipd'), () => $('#ipd').close());
$('#cfx').onclick = () => $('#cfm').close();
$('#ipx').onclick = () => $('#ipd').close();
$('#new').onclick = () => openForm(null);

async function submitForm(force = false) {
  const f = $('#f'), b = $('#ds'); $('#de').textContent = '';
  await busy(b, async () => {
    try {
      const body = { kategori: f.kategori.value, sub_kategori: f.sub_kategori.value, pertanyaan: f.pertanyaan.value, jawaban: f.jawaban.value, variasi: f.variasi.value, alasan: f.alasan.value };
      const ed = S.edit;
      if (ed && !force) body.base_version = ed.base;
      const d = ed ? await api('/entries/' + ed.id, { method: 'PUT', body: JSON.stringify(body) }) : await post('/entries', body);
      $('#dlg').close();
      const id = ed ? ed.id : d.entry.ID; S.fresh = id;
      toast(ed && !d.changed ? 'Tidak ada perubahan untuk disimpan' : ed ? `Tersimpan sebagai v${d.entry.Versi}` : `Entri #${d.entry.ID} ditambahkan`);
      if (S.onSaved) { const cb = S.onSaved; S.onSaved = null; await cb(d.entry); }
      await afterChange(id); restoreFocus(ed ? id : null);
      if (S.view === 'test' && $('#tq').value) runTest();
    } catch (x) {
      if (x.status === 409 && S.edit) {
        $('#confm').textContent = x.message; $('#conf').hidden = false; $('#de').textContent = '';
      } else $('#de').textContent = x.message;
    }
  });
}
$('#f').onsubmit = e => { e.preventDefault(); submitForm(false); };
$('#cfForce').onclick = () => { $('#conf').hidden = true; submitForm(true); };
$('#cfLoad').onclick = async () => {
  try {
    const e = (await api('/entries?q=' + encodeURIComponent(S.edit.id))).entries.find(x => x.ID === S.edit.id);
    if (!e || e.Status !== 'AKTIF') throw new Error('Entri sudah nonaktif. Tutup form ini.');
    openForm(e);
  } catch (x) { $('#de').textContent = x.message; }
};

/* ═══ RIWAYAT + BANDINGKAN + PULIHKAN ═══ */
async function showHist(id, keepTab = false) {
  S.sel = id; S.hist = id; if (!keepTab) { S.tab = 'tl'; S.cmp = null; }
  try { S.histData = (await api(`/entries/${id}/history`)).history; } catch (e) { toast(e.message, true); return; }
  renderTable(); renderSheet(); if (!$('#sheet').open) $('#sheet').showModal();
}
function renderSheet() {
  const hs = S.histData, last = hs[hs.length - 1], active = hs.find(v => v.Status === 'AKTIF');
  const cur = active || last;
  $('#shm').replaceChildren(h('span', { class: 'pill mut' }, '#' + cur.ID), h('span', { class: 'pill ' + cur.Status }, active ? 'Aktif' : 'Nonaktif'),
    h('span', { class: 'pill ver' }, hs.length + (hs.length === 1 ? ' versi' : ' versi')),
    h('span', { class: 'dot', style: 'background:' + color(cur.Kategori) + ';margin:0 -2px 0 4px' }), h('span', { style: 'color:var(--mut)' }, cur.Kategori));
  $('#sht').textContent = cur.Pertanyaan;
  $$('#sheet [data-tab]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.tab === S.tab)));
  $('#shb').replaceChildren(S.tab === 'tl' ? timeline(hs, active) : compare(hs));
}
$$('#sheet [data-tab]').forEach(b => b.onclick = () => { S.tab = b.dataset.tab; renderSheet(); });
$('#shx').onclick = () => $('#sheet').close();
$('#sheet').onclose = () => { S.sel = null; renderTable(); };
$('#sheet').addEventListener('click', e => { if (e.target === $('#sheet')) $('#sheet').close(); });

function timeline(hs, active) {
  return h('ol', { class: 'tl' }, ...[...hs].reverse().map(v => {
    const i = hs.indexOf(v), prev = hs[i - 1], isCur = v.Status === 'AKTIF';
    const state = isCur ? 'Aktif sekarang' : v.superseded_by ? `Digantikan oleh v${v.superseded_by}` : 'Dinonaktifkan';
    return h('li', { class: isCur ? 'cur' : '' }, h('div', { class: 'vc' },
      h('div', { class: 'vc-h' }, h('span', { class: 'pill ver' }, 'v' + v.Versi), h('span', { class: 'pill ' + (isCur ? 'AKTIF' : 'mut') }, state),
        h('time', { datetime: v.Tanggal }, dateTime(v.Tanggal))),
      prev && prev.Pertanyaan !== v.Pertanyaan ? h('div', { class: 'qchg' }, 'Pertanyaan diubah menjadi: ' + v.Pertanyaan) : null,
      h('div', { class: 'ans' }, v.Jawaban),
      v.Alasan ? h('div', { class: 'why' }, svg('message-square-plus'), h('span', {}, h('b', {}, 'Alasan: '), v.Alasan))
               : h('div', { class: 'why none' }, svg('message-square-plus'), 'Tanpa catatan alasan'),
      h('div', { class: 'vc-act' },
        prev ? btn('Lihat perubahan', 'ghost sm', 'git-compare', () => { S.tab = 'cmp'; S.cmp = { from: prev.Versi, to: v.Versi }; renderSheet(); }) : null,
        !isCur && active ? btn('Pulihkan versi ini', 'ghost sm', 'rotate-ccw', () => restore(v, active)) : null)));
  }));
}

function compare(hs) {
  if (hs.length < 2) return h('div', { class: 'empty' }, svg('git-compare'), h('b', {}, 'Belum ada versi lain'), 'Entri ini belum pernah diedit, jadi belum ada yang bisa dibandingkan.');
  if (!S.cmp) S.cmp = { from: hs[hs.length - 2].Versi, to: hs[hs.length - 1].Versi };
  const opts = sel => hs.map(v => h('option', { value: v.Versi, selected: v.Versi === sel }, `v${v.Versi}` + (v.Status === 'AKTIF' ? ' (aktif)' : '') + ' · ' + dateOnly(v.Tanggal)));
  const A = hs.find(v => v.Versi === S.cmp.from), B = hs.find(v => v.Versi === S.cmp.to);
  const pick = h('div', { class: 'cmp-pick' }, h('span', { style: 'color:var(--mut)' }, 'Dari'),
    h('select', { 'aria-label': 'Versi awal', onchange: e => { S.cmp.from = e.target.value; renderSheet(); } }, opts(S.cmp.from)), svg('arrow-right'),
    h('select', { 'aria-label': 'Versi akhir', onchange: e => { S.cmp.to = e.target.value; renderSheet(); } }, opts(S.cmp.to)));
  const field = (label, a, b) => {
    if (a === b) return h('div', { class: 'dfield' }, h('h4', {}, label, h('span', { class: 'pill mut' }, 'Tidak berubah')), h('div', { class: 'dbox same' }, a));
    const [o, n] = diffWords(a, b);
    return h('div', { class: 'dfield' }, h('h4', {}, label, h('span', { class: 'pill warn' }, 'Berubah')),
      h('div', { class: 'dcols' }, h('div', { class: 'dbox old' }, h('small', {}, 'Sebelum · v' + A.Versi), o), h('div', { class: 'dbox new' }, h('small', {}, 'Sesudah · v' + B.Versi), n)));
  };
  const why = B.Alasan ? h('div', { class: 'banner info', style: 'margin-bottom:16px' }, svg('message-square-plus'), h('div', {}, h('b', {}, `Alasan v${B.Versi}: `), B.Alasan)) : null;
  return h('div', {}, pick, A === B ? h('p', { class: 'hint' }, 'Pilih dua versi yang berbeda.') : [why, field('Pertanyaan', A.Pertanyaan, B.Pertanyaan), field('Jawaban', A.Jawaban, B.Jawaban), field('Kategori', A.Kategori, B.Kategori), field('Sub kategori', A.Sub_Kategori || '', B.Sub_Kategori || '')]);
}

async function restore(v, active) {
  const c = await ask({ title: `Pulihkan v${v.Versi}?`, confirm: 'Pulihkan', reason: true, reasonDefault: `Dipulihkan dari v${v.Versi}`,
    body: `Isi v${v.Versi} akan disalin menjadi versi baru (v${Math.max(...S.histData.map(x => +x.Versi)) + 1}) dan langsung dipakai chatbot. Riwayat tidak berubah.` });
  if (!c.ok) return;
  try { const d = await post(`/entries/${v.ID}/restore`, { version: v.Versi, alasan: c.reason, base_version: active.Versi }); toast(`v${v.Versi} dipulihkan sebagai v${d.entry.Versi}`); S.fresh = v.ID; S.tab = 'tl'; await afterChange(v.ID); }
  catch (e) { toast(e.message, true); if (e.status === 409) showHist(v.ID, true); }
}

/* ═══ UJI CHATBOT ═══ */
function renderChips() {
  const pool = (S.pool || S.rows).filter(r => r.Status === 'AKTIF');
  const picks = pool.length ? [...pool].sort(() => Math.random() - .5).slice(0, 3).map(r => r.Pertanyaan) : [];
  $('#tchips').replaceChildren(...picks.map(q => h('button', { class: 'chip', type: 'button', onclick: () => { $('#tq').value = q; runTest(); } }, q.length > 56 ? q.slice(0, 55) + '…' : q)));
}
function testEntry(r) { setView('test'); $('#tq').value = r.Pertanyaan; runTest(); }
$('#tf').onsubmit = e => { e.preventDefault(); runTest(); };

async function runTest() {
  const q = $('#tq').value.trim(); if (!q) { $('#tq').focus(); return; }
  const out = $('#tout'), b = $('#tgo');
  out.replaceChildren(h('div', { class: 'card hit' }, h('div', { class: 'skel', style: 'height:16px;width:40%' }), h('div', { class: 'skel', style: 'height:12px' }), h('div', { class: 'skel', style: 'height:8px' })));
  await busy(b, async () => {
    try { renderTest(await post('/test', { query: q, answer: $('#tans').checked })); }
    catch (e) { out.replaceChildren(h('div', { class: 'banner bad' }, svg('circle-alert'), e.message)); }
  });
}
function renderTest(d) {
  const used = d.results.filter(r => r.used), top = d.results[0];
  const verdict = d.matched
    ? h('div', { class: 'verdict ok' }, svg('circle-check'), h('div', {}, `Bot akan menjawab dari ${used.length} entri`, h('small', {}, `Skor tertinggi ${top.similarity.toFixed(2)} (ambang ${d.threshold})`)))
    : h('div', { class: 'verdict no' }, svg('triangle-alert'), h('div', {}, 'Tidak ada entri yang lolos ambang. Bot akan menjawab "belum menemukan informasi".',
        h('small', {}, `Skor tertinggi ${top ? top.similarity.toFixed(2) : '0'} (ambang ${d.threshold})`)),
        btn('Tambah ke KB', 'ghost sm', 'plus', () => openForm(null, { pertanyaan: d.query, alasan: 'Dari panel uji chatbot' }), { style: 'margin-left:auto' }));
  const ans = d.answer ? h('div', { class: 'botans' }, h('small', {}, 'Jawaban bot'), d.answer) : null;
  const hits = h('div', { class: 'hits' }, ...d.results.map(r => {
    const state = r.used ? ['AKTIF', 'Dipakai bot'] : r.passed ? ['mut', 'Lolos ambang, di luar batas top-' + d.top_k] : ['warn', 'Di bawah ambang'];
    return h('article', { class: 'card hit ' + (r.used ? 'used' : r.passed ? '' : 'low') },
      h('div', { class: 'hit-h' }, h('span', { class: 'rk' }, '#' + r.rank), h('span', { class: 'pill ' + (state[0] === 'AKTIF' ? 'AKTIF' : state[0]) }, state[1]),
        h('span', { class: 'pill mut' }, 'ID ' + r.id), h('span', { style: 'color:var(--mut)' }, r.kategori),
        h('span', { style: 'margin-left:auto' }, iconBtn('pencil', 'Edit entri ' + r.id, () => editById(r.id)))),
      h('div', {}, h('div', { class: 'q' }, r.pertanyaan), h('div', { class: 'a' }, r.jawaban)),
      h('div', { class: 'bar', role: 'img', 'aria-label': `Skor ${r.similarity}, ambang ${d.threshold}` }, h('i', { style: `width:${Math.min(100, r.similarity * 100)}%` }), h('b', { style: `left:${d.threshold * 100}%` })),
      h('div', { class: 'scores' }, h('span', {}, 'Skor akhir ', h('strong', {}, r.similarity.toFixed(2))), h('span', {}, 'Semantik ', h('strong', {}, r.semantic_score.toFixed(2))),
        h('span', {}, 'Cocok di ' + r.matched_field), r.lexical ? h('span', {}, 'Kata kunci cocok') : null, r.num_factor < 1 ? h('span', { style: 'color:var(--warn)' }, 'Angka tidak cocok (×' + r.num_factor + ')') : null));
  }));
  $('#tout').replaceChildren(...[verdict, ans, hits].filter(Boolean));
}
async function editById(id) {
  try { const e = (await api('/entries?q=' + encodeURIComponent(id))).entries.find(x => x.ID === id); if (e && e.Status === 'AKTIF') openForm(e); else toast('Entri tidak aktif.', true); }
  catch (e) { toast(e.message, true); }
}

/* ═══ BELUM TERJAWAB ═══ */
async function loadInbox() {
  const d = await api('/unanswered'); badge(d.count);
  const ib = $('#ib');
  if (!d.items.length) { ib.replaceChildren(h('div', { class: 'empty' }, svg('inbox'), h('b', {}, 'Tidak ada pertanyaan yang tertunda'), 'Pertanyaan yang tidak bisa dijawab bot akan muncul di sini.')); return; }
  ib.replaceChildren(...d.items.map(it => h('div', { class: 'item' },
    h('div', { class: 'cnt' }, it.count + '×', h('small', {}, 'ditanya')),
    h('div', { class: 'body' }, h('div', { class: 'q' }, it.question),
      h('div', { class: 'm' }, 'Terakhir ' + (it.last_seen ? dateTime(it.last_seen.replace('T', ' ')) : '-') + (it.original ? ' · ditulis siswa: "' + it.original + '"' : ''))),
    h('div', { class: 'btns' },
      btn('Tambah ke KB', 'primary sm', 'plus', () => openForm(null, { pertanyaan: it.question, alasan: 'Dari pertanyaan siswa yang belum terjawab', onSaved: () => post('/unanswered/resolve', { question: it.question, status: 'ditambahkan' }) })),
      btn('Abaikan', 'ghost sm', 'x', async () => { await post('/unanswered/resolve', { question: it.question, status: 'diabaikan' }); toast('Pertanyaan diabaikan'); loadInbox(); })))));
}
function badge(n) { const el = $('#inboxN'); el.hidden = !n; el.textContent = n > 99 ? '99+' : n; }

/* ═══ IMPORT (pratinjau dulu) ═══ */
$('#imp').onclick = () => $('#file').click();
$('#file').onchange = async e => {
  const file = e.target.files[0]; e.target.value = ''; if (!file) return;
  S.importFile = file;
  try {
    const fd = new FormData(); fd.append('file', file); fd.append('dry_run', '1');
    const d = await api('/import', { method: 'POST', body: fd }); showImportPreview(file, d.summary);
  } catch (x) { toast(x.message, true); }
};
function showImportPreview(file, s) {
  $('#ipf').textContent = file.name + ' · belum ada yang disimpan';
  const changes = s.detail.filter(x => x.aksi !== 'tidak_berubah'), lbl = { ditambah: 'Baru', diperbarui: 'Diperbarui' };
  const body = [h('div', { class: 'sum' },
    h('div', { class: 'add' }, h('b', {}, s.ditambah), h('span', {}, 'Entri baru')), h('div', { class: 'upd' }, h('b', {}, s.diperbarui), h('span', {}, 'Diperbarui (versi baru)')), h('div', {}, h('b', {}, s.tidak_berubah), h('span', {}, 'Tidak berubah')))];
  if (s.errors.length) body.push(h('div', { class: 'banner bad' }, svg('circle-alert'), h('div', {}, h('b', {}, 'Tidak ada yang akan disimpan. Perbaiki baris ini di file:'),
    h('ul', { class: 'errs' }, ...s.errors.slice(0, 20).map(x => h('li', {}, `Baris ${x.baris}: ${x.pesan}`))))));
  else if (changes.length) body.push(h('div', { class: 'dl' }, ...changes.slice(0, 100).map(x => h('div', { class: 'r' }, h('span', { class: 'ln' }, 'Baris ' + x.baris),
    h('span', { class: 'pill ' + (x.aksi === 'ditambah' ? 'AKTIF' : 'ver') }, lbl[x.aksi] + (x.versi ? ' v' + x.versi : '')), h('span', { class: 't', title: x.pertanyaan }, x.pertanyaan,
      x.berubah ? h('span', { style: 'color:var(--mut)' }, ' · berubah: ' + x.berubah.join(', ').toLowerCase()) : null)))));
  else body.push(h('div', { class: 'banner info' }, svg('info'), 'Semua baris sudah sama dengan knowledge base. Tidak ada yang perlu diimport.'));
  $('#ipb').replaceChildren(...body);
  const ok = !s.errors.length && changes.length > 0, a = $('#ipa'); a.disabled = !ok; a.textContent = ok ? `Terapkan ${changes.length} perubahan` : 'Terapkan perubahan';
  $('#ipd').showModal();
}
$('#ipc').onclick = () => $('#ipd').close();
$('#ipa').onclick = e => busy(e.currentTarget, async () => {
  try {
    const fd = new FormData(); fd.append('file', S.importFile);
    const d = await api('/import', { method: 'POST', body: fd }), s = d.summary;
    $('#ipd').close(); toast(`Import selesai: ${s.ditambah} baru, ${s.diperbarui} diperbarui`); await load();
  } catch (x) { toast(x.message, true); }
});

/* ═══ umum ═══ */
$('#prev').onclick = () => { S.page--; renderTable(); };
$('#next').onclick = () => { S.page++; renderTable(); };
let tm; $('#q').oninput = e => { clearTimeout(tm); tm = setTimeout(() => { S.q = e.target.value.trim(); S.page = 1; load().catch(x => toast(x.message, true)); }, 250); };
$('#cat').onchange = e => { S.cat = e.target.value; S.page = 1; load(); };
$('#sort').onchange = e => { S.sort = e.target.value; S.page = 1; renderTable(); };
$('#out').onclick = async () => { await fetch('/admin/logout', { method: 'POST', headers: { 'X-CSRF-Token': CSRF } }).catch(() => {}); location.href = '/admin/login'; };
document.addEventListener('keydown', e => {
  if (e.metaKey || e.ctrlKey || e.altKey || document.querySelector('dialog[open]')) return;
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName);
  if (typing) return;
  if (e.key === '/') { e.preventDefault(); setView('entries'); $('#q').focus(); }
  else if (e.key === 'n') { e.preventDefault(); openForm(null); }
});

hydrate(document);
load().then(() => api('/unanswered').then(d => badge(d.count)).catch(() => {})).catch(e => toast(e.message, true));
