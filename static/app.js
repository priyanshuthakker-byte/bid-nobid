/* TenderIQ v8 front end — plain JavaScript, no build step.
   Screens: Today · Tenders · Tender workspace · Tracker · Results · Company · Settings */
'use strict';

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const h = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const PAGE = () => $('#page');
const STAGES = ['Identified', 'Analysed', 'Pre-bid Sent', 'Documents Ready', 'Submitted', 'Under Evaluation', 'Won', 'Lost', 'No-Bid', 'Not Interested'];
const VERDICTS = ['BID', 'CONDITIONAL', 'NO-BID', 'REVIEW'];
const SKILLS = {bnb: 'Bid/No-Bid form', prebid: 'Pre-bid query letter', forms: 'Forms & annexures', proposal: 'Technical proposal'};

// ── API ───────────────────────────────────────────────────────────────────────
async function api(path, opts = {}) {
  const o = {...opts, headers: {...(opts.headers || {})}};
  if (o.json !== undefined) { o.body = JSON.stringify(o.json); o.headers['Content-Type'] = 'application/json'; delete o.json; }
  const r = await fetch(path, o);
  if (r.status === 401) { location.href = '/login?next=' + encodeURIComponent('/' + location.hash); throw new Error('Please sign in'); }
  const ct = r.headers.get('content-type') || '';
  const data = ct.includes('json') ? await r.json() : await r.text();
  if (!r.ok) throw new Error((data && data.detail) || (typeof data === 'string' ? data.slice(0, 200) : 'Request failed'));
  return data;
}

function toast(msg, bad = false) {
  const t = document.createElement('div');
  t.className = 'toast' + (bad ? ' bad' : '');
  t.textContent = msg;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), bad ? 6000 : 3000);
}

function modal(html) {
  const root = $('#modal-root');
  root.innerHTML = `<div class="modal-bg"><div class="modal" role="dialog" aria-modal="true">${html}</div></div>`;
  const bg = $('.modal-bg', root);
  bg.addEventListener('click', (e) => { if (e.target === bg) close(); });
  function close() { root.innerHTML = ''; }
  $$('[data-close]', root).forEach((b) => b.addEventListener('click', close));
  return {el: $('.modal', root), close};
}

// ── small renderers ───────────────────────────────────────────────────────────
const vchip = (v) => `<span class="chip v-${h(v || 'REVIEW')}">${h(v || 'REVIEW')}</span>`;
const schip = (s) => `<span class="chip st">${h(s || 'Identified')}</span>`;
function due(d) {
  if (d === null || d === undefined) return '<span class="muted">—</span>';
  if (d < 0) return `<span class="due muted">closed ${-d}d ago</span>`;
  if (d === 0) return '<span class="due red">today</span>';
  return `<span class="due ${d <= 3 ? 'red' : d <= 7 ? 'amber' : ''}">${d} day${d === 1 ? '' : 's'}</span>`;
}
const cr = (v) => (v ? `₹ ${Number(v).toLocaleString('en-IN', {maximumFractionDigits: 2})} Cr` : '—');
const when = (iso) => { if (!iso) return ''; const d = new Date(iso); return isNaN(d) ? h(iso) : d.toLocaleString('en-IN', {day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit'}); };
const go = (hash) => { location.hash = hash; };

function tenderRows(items, cols = 'full') {
  if (!items.length) return '<div class="empty">Nothing here.</div>';
  return `<table><thead><tr><th>Tender</th><th>Authority</th>${cols === 'full' ? '<th>Value</th>' : ''}<th>Due</th><th>Verdict</th><th>Stage</th></tr></thead><tbody>${items.map((r) => `
    <tr class="click" data-id="${h(r.id)}">
      <td><div class="tname">${h(r.name)}</div><div class="tsub">${h(r.tender_no)}${r.tender_no ? ' · ' : ''}T247 ${h(r.id)}${r.gem ? ' · GeM' : ''}</div></td>
      <td>${h(r.org)}<div class="tsub">${h(r.state)}</div></td>
      ${cols === 'full' ? `<td class="nowrap">${cr(r.value_cr)}</td>` : ''}
      <td class="nowrap">${due(r.days_left)}<div class="tsub">${h(r.deadline)}</div></td>
      <td>${vchip(r.verdict)}</td><td>${schip(r.status)}</td></tr>`).join('')}</tbody></table>`;
}
function wireRows(el) { $$('tr.click[data-id], .click[data-id]', el).forEach((tr) => tr.addEventListener('click', () => go('#/t/' + encodeURIComponent(tr.dataset.id)))); }

// ── every list: click a column to sort (again to reverse) + a filter box ───────
function cellKey(td) {
  const raw = (td.dataset.sort ?? td.innerText ?? '').trim();
  const t = raw.toLowerCase();
  if (t === 'today') return 0;
  let m = t.match(/^closed (\d+)d/); if (m) return -Number(m[1]);
  m = t.match(/^(-?\d+) days?/); if (m) return Number(m[1]);
  m = raw.match(/(\d{1,2})[-/](\d{1,2})[-/](\d{4})/); if (m) return Number(m[3] + m[2].padStart(2, '0') + m[1].padStart(2, '0'));
  const n = raw.replace(/[₹,\s]|cr\b|lakh/gi, '');
  if (n !== '' && !isNaN(Number(n))) return Number(n);
  return t;
}
function enhanceTables(root) {
  $$('table', root).forEach((tb) => {
    if (tb.dataset.enh || tb.classList.contains('tt') || !tb.tBodies[0] || tb.tBodies[0].rows.length < 2) return;
    tb.dataset.enh = '1';
    const body = tb.tBodies[0];
    $$('thead th', tb).forEach((th, ci) => {
      if (!th.textContent.trim() || th.querySelector('input')) return;
      th.classList.add('sortable');
      th.title = 'Click to sort · click again to reverse';
      th.addEventListener('click', () => {
        const dir = th.dataset.dir === 'asc' ? 'desc' : 'asc';
        $$('thead th', tb).forEach((x) => { x.dataset.dir = ''; x.classList.remove('on'); x.textContent = x.textContent.replace(/ [▲▼]$/, ''); });
        th.dataset.dir = dir; th.classList.add('on'); th.textContent += dir === 'asc' ? ' ▲' : ' ▼';
        const rows = [...body.rows].sort((a, b) => {
          const x = cellKey(a.cells[ci] || {}), y = cellKey(b.cells[ci] || {});
          const r = typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), 'en', {numeric: true});
          return dir === 'asc' ? r : -r;
        });
        rows.forEach((r) => body.appendChild(r));
      });
    });
    if (body.rows.length >= 6) {
      const box = document.createElement('div');
      box.className = 'tfilter';
      box.innerHTML = `<input type="search" placeholder="Filter this list…" aria-label="Filter this list"> <span class="muted small"></span>`;
      const inp = $('input', box), cnt = $('span', box);
      inp.addEventListener('input', () => {
        const words = inp.value.toLowerCase().split(/\s+/).filter(Boolean); let n = 0;
        [...body.rows].forEach((r) => { const show = words.every((w) => r.innerText.toLowerCase().includes(w)); r.style.display = show ? '' : 'none'; n += show; });
        cnt.textContent = words.length ? `${n} of ${body.rows.length}` : '';
      });
      tb.parentNode.insertBefore(box, tb);
    }
  });
}

// ── jobs (analysis + skills) ──────────────────────────────────────────────────
async function poll(url, onTick) {
  for (let i = 0; i < 400; i++) {
    const j = await api(url);
    onTick && onTick(j);
    if (j.status === 'done' || j.status === 'error') return j;
    await new Promise((r) => setTimeout(r, i < 10 ? 2000 : 4000));
  }
  throw new Error('Still running after a long time — check again later');
}

function jobBox(el, title) {
  el.innerHTML = `<div class="job"><div class="row"><b>${h(title)}</b><span class="muted small" data-p>Starting…</span></div><div class="bar" style="margin-top:8px"><i style="width:8%"></i></div><div class="files"></div></div>`;
  let w = 8;
  return {
    tick(msg) { $('[data-p]', el).textContent = msg || 'Working…'; w = Math.min(92, w + 6); $('.bar i', el).style.width = w + '%'; },
    done(files) {
      $('.bar i', el).style.width = '100%'; $('[data-p]', el).textContent = 'Done';
      $('.files', el).innerHTML = files.map((f) => `<a class="btn sm" href="${h(f.href)}">⬇ ${h(f.name)}</a>`).join('');
    },
    fail(msg) { $('.job', el).innerHTML = `<div class="alert bad">${h(msg)}</div>`; },
  };
}

async function runSkill(name, tid, el, files) {
  const box = jobBox(el, SKILLS[name] || 'Final check');
  try {
    let start;
    if (files) {
      const fd = new FormData(); [...files].forEach((f) => fd.append('files', f));
      start = await api(`/skills/final-check/${encodeURIComponent(tid)}`, {method: 'POST', body: fd});
    } else {
      start = await api(`/skills/${name}/${encodeURIComponent(tid)}`, {method: 'POST'});
    }
    const j = await poll(`/skills/status/${start.job_id}`, (x) => box.tick(x.progress));
    if (j.status === 'error') return box.fail(j.error || 'Failed');
    const fl = ((j.result || {}).files || []).map((f, i) => ({name: f.filename, href: `/skills/file/${j.job_id || start.job_id}/${i}`}));
    box.done(fl);
    const s = (j.result || {}).summary || {};
    if (s.lint_issues && s.lint_issues.length) el.insertAdjacentHTML('beforeend', `<div class="alert">Quality check flagged ${s.lint_issues.length} item(s): ${h(s.lint_issues.slice(0, 4).join(' · '))}</div>`);
    toast(`${SKILLS[name] || 'Final check'} ready`);
  } catch (e) { box.fail(e.message); }
}

// ── Analyse RFP modal ─────────────────────────────────────────────────────────
function openAnalyse(tid = '') {
  const m = modal(`
    <h2>Analyse tender documents</h2>
    <p class="muted small">Upload the RFP / NIT / corrigendum (PDF, DOCX, XLSX or ZIP). The documents are kept with the tender and the full text is saved for the bid skills.</p>
    <div class="drop" id="drop">Drop files here or click to choose<input type="file" id="af" multiple hidden accept=".pdf,.zip,.docx,.doc,.xlsx,.xls"></div>
    <div id="flist" class="small muted" style="margin:8px 0"></div>
    <div class="grid g2">
      <label>Tender247 ID (if known)<input id="atid" value="${h(tid)}" placeholder="e.g. 98886733"></label>
      <label>Mode<select id="amode"><option value="0">AI analysis (Gemini)</option><option value="1">Quick rule-based (no AI)</option></select></label>
    </div>
    <div id="ajob"></div>
    <div class="row" style="justify-content:flex-end;margin-top:14px"><button class="btn" data-close>Close</button><button class="btn primary" id="ago">Analyse</button></div>`);
  const input = $('#af', m.el), drop = $('#drop', m.el);
  let files = [];
  const show = () => { $('#flist', m.el).textContent = files.map((f) => `${f.name} (${(f.size / 1048576).toFixed(1)} MB)`).join(' · '); };
  drop.addEventListener('click', () => input.click());
  input.addEventListener('change', () => { files = [...input.files]; show(); });
  drop.addEventListener('dragover', (e) => { e.preventDefault(); drop.classList.add('over'); });
  drop.addEventListener('dragleave', () => drop.classList.remove('over'));
  drop.addEventListener('drop', (e) => { e.preventDefault(); drop.classList.remove('over'); files = [...e.dataTransfer.files]; show(); });
  $('#ago', m.el).addEventListener('click', async () => {
    if (!files.length) return toast('Choose the tender documents first', true);
    const b = $('#ago', m.el); b.disabled = true;
    const box = jobBox($('#ajob', m.el), 'Analysing');
    try {
      const fd = new FormData(); files.forEach((f) => fd.append('files', f));
      fd.append('no_ai', $('#amode', m.el).value === '1' ? 'true' : 'false');
      const id = $('#atid', m.el).value.trim();
      const s = await api('/process-files' + (id ? '?t247_id=' + encodeURIComponent(id) : ''), {method: 'POST', body: fd});
      const j = await poll('/analyse-status/' + s.job_id, (x) => box.tick(x.progress));
      if (j.status === 'error') { b.disabled = false; return box.fail(j.error || 'Analysis failed'); }
      const r = j.result || {};
      box.done([]);
      toast('Analysis complete' + (r.ai_used ? '' : ' (rule-based)'));
      m.close();
      go('#/t/' + encodeURIComponent(r.t247_id) + '/bnb');
    } catch (e) { b.disabled = false; box.fail(e.message); }
  });
}

function openImport() {
  const m = modal(`
    <h2>Import Tender247 list (Excel)</h2>
    <p class="muted small">Use the Excel you download from Tender247 (GeM + Non-GeM sheets). Tenders already in the app are updated, new ones are added — nothing is duplicated, and verdicts you set by hand or by analysis are kept. Every tender is screened on import (no AI tokens).</p>
    <div class="drop" id="xdrop">Drop the Excel here or click to choose<input type="file" id="xf" accept=".xlsx,.xls,.xlsm" hidden></div>
    <div id="xname" class="small muted" style="margin:6px 0"></div>
    <div id="xres" style="margin-top:10px"></div>
    <div class="row" style="justify-content:flex-end;margin-top:14px"><button class="btn" data-close>Close</button><button class="btn primary" id="xgo">Import</button></div>`);
  let file = null;
  const drop = $('#xdrop', m.el), inp = $('#xf', m.el);
  const pick = (f) => { file = f; $('#xname', m.el).textContent = f ? `${f.name} · ${(f.size / 1048576).toFixed(1)} MB` : ''; };
  drop.addEventListener('click', () => inp.click());
  inp.addEventListener('change', () => pick(inp.files[0]));
  drop.addEventListener('dragover', (e) => { e.preventDefault(); drop.classList.add('over'); });
  drop.addEventListener('dragleave', () => drop.classList.remove('over'));
  drop.addEventListener('drop', (e) => { e.preventDefault(); drop.classList.remove('over'); pick(e.dataTransfer.files[0]); });
  $('#xgo', m.el).addEventListener('click', async () => {
    if (!file) return toast('Choose the Tender247 Excel first', true);
    const b = $('#xgo', m.el); b.disabled = true;
    const box = jobBox($('#xres', m.el), 'Importing ' + file.name);
    try {
      const fd = new FormData(); fd.append('file', file);
      const s = await api('/api/v2/import', {method: 'POST', body: fd});
      const j = await poll('/analyse-status/' + s.job_id, (x) => { box.tick(x.progress); if (x.pct) $('.bar i', m.el).style.width = x.pct + '%'; });
      if (j.status === 'error') { b.disabled = false; return box.fail(j.error || 'Import failed'); }
      const r = j.result, T = r.tiers || {};
      $('#xres', m.el).innerHTML = `<div class="alert info"><b>${r.total} tenders read</b> — ${r.added} new, ${r.updated} updated.<br>
        Screening: <b>${T.Solo || 0} Solo</b> · ${T.JV || 0} JV / Conditional · ${T.Review || 0} to review · ${T.Exclude || 0} excluded.</div>
        <div class="row"><button class="btn primary" id="x-sl">Open short list</button><button class="btn" id="x-all">All tenders</button></div>`;
      $('#x-sl', m.el).addEventListener('click', () => { m.close(); location.hash === '#/today' ? route() : go('#/today'); });
      $('#x-all', m.el).addEventListener('click', () => { m.close(); go('#/tenders'); });
      route();
      b.textContent = 'Done';
    } catch (e) { box.fail(e.message); b.disabled = false; }
  });
}

// ── Today ─────────────────────────────────────────────────────────────────────
async function viewToday() {
  const [d, sl, mn] = await Promise.all([api('/api/v2/today'), api('/api/v2/shortlist').catch(() => ({items: [], total: 0, new: 0})),
    api('/api/v2/money').catch(() => ({totals: {}, items: []}))]);
  const tierChip = (t) => `<span class="chip ${t === 'Solo' ? 'v-BID' : 'v-CONDITIONAL'}">${t === 'Solo' ? 'SOLO' : 'JV / COND.'}</span>`;
  const slHtml = `<div class="card flush" style="margin-bottom:16px"><div class="card-head" style="padding:14px 16px 0"><h2>Short list — ${sl.total} worth bidding${sl.new ? ` · <span style="color:var(--bid)">${sl.new} new</span>` : ''}</h2>
      <div class="row"><a class="btn sm" href="/api/v2/shortlist.xlsx">⬇ Excel</a><a class="btn sm" href="#/tenders?verdict=BID,CONDITIONAL">Open all</a></div></div>
    ${sl.items.length ? `<table><thead><tr><th>Tender</th><th>Authority</th><th>Value</th><th>Due</th><th>Screening</th></tr></thead><tbody>${sl.items.slice(0, 40).map((r) => `
      <tr class="click" data-id="${h(r.id)}"><td><div class="tname">${r.new ? '<span class="chip v-BID">NEW</span> ' : ''}${h(r.name)}</div><div class="tsub">${h(r.tender_no)} · T247 ${h(r.id)}</div></td>
      <td>${h(r.org)}<div class="tsub">${h(r.state)}</div></td><td class="nowrap">${cr(r.value_cr)}</td><td class="nowrap">${due(r.days_left)}</td>
      <td>${tierChip(r.tier)}<div class="tsub" style="max-width:360px">${h(r.why.slice(0, 160))}</div></td></tr>`).join('')}</tbody></table>`
      : '<div class="empty">No live tender passes screening yet — import a fresh tender list.</div>'}</div>`;
  const mAlerts = (mn.items || []).filter((e) => e.alerts.length).slice(0, 6);
  const c = d.counts;
  const card = (title, items, empty, extra = '') => `<div class="card flush"><div class="card-head" style="padding:14px 16px 0"><h2>${title}</h2>${extra}</div>${items.length ? tenderRows(items, 'short') : `<div class="empty">${empty}</div>`}</div>`;
  PAGE().innerHTML = `
    <div class="page-head"><div><h1>Today</h1><div class="muted">${new Date().toLocaleDateString('en-IN', {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'})}</div></div></div>
    ${d.ai_keys ? '' : '<div class="alert bad">No Gemini API key is set — analysis falls back to rules. Add a key in Settings.</div>'}
    ${c.live === 0 && c.archived ? `<div class="alert">All ${c.archived} tenders in the list have closed. Import a fresh tender list or analyse a new RFP.${d.last_import ? ' Last import: ' + when(d.last_import) + '.' : ''}</div>` : ''}
    ${(d.alerts || []).map((a) => `<div class="alert">${h(a)}</div>`).join('')}
    <div class="grid g4" style="margin-bottom:16px">
      <div class="card stat" data-go="#/tenders"><span class="n">${c.live}</span><span class="l">Live tenders</span></div>
      <div class="card stat" data-go="#/tenders?due=7"><span class="n">${c.due_7}</span><span class="l">Due in 7 days</span></div>
      <div class="card stat" data-go="#/tenders?verdict=BID,CONDITIONAL&status=Identified"><span class="n">${c.to_decide}</span><span class="l">Awaiting decision</span></div>
      <div class="card stat" data-go="#/tracker"><span class="n">${c.in_work}</span><span class="l">In preparation</span></div>
    </div>
    ${slHtml}
    ${mAlerts.length ? `<div class="card" style="margin-bottom:16px"><div class="card-head"><h2>Money alerts</h2><a class="btn sm" href="#/money">Open Money</a></div>
      <ul class="list">${mAlerts.map((e) => `<li class="click" data-id="${h(e.tid)}"><span><b>${h(e.type)} ₹${Number(e.amount).toLocaleString('en-IN')}</b> — ${h(e.alerts.join('; '))}<div class="tsub">${h(e.tender.slice(0, 90))}</div></span><span class="chip gray">${h(e.status)}</span></li>`).join('')}</ul></div>` : ''}
    <div class="grid g2">
      ${card('Due soon', d.due_soon, 'No live tender closes in the next 7 days.')}
      ${card('Pre-bid windows', d.prebid_soon, 'No pre-bid date in the next 7 days.')}
      ${card('Worth a decision', d.to_decide, 'Nothing marked BID / CONDITIONAL is waiting.')}
      <div class="card"><div class="card-head"><h2>Team activity</h2></div>
        ${d.activity.length ? `<ul class="list">${d.activity.map((a) => `<li class="${a.tid ? 'click' : ''}" ${a.tid ? `data-id="${h(a.tid)}"` : ''}><span><b>${h(a.user)}</b> ${h(a.text)}${a.tid ? ` <span class="muted small">· ${h(a.tid)}</span>` : ''}</span><span class="muted small nowrap">${when(a.ts)}</span></li>`).join('')}</ul>` : '<div class="empty">No activity yet.</div>'}
      </div>
    </div>`;
  $$('[data-go]').forEach((x) => x.addEventListener('click', () => go(x.dataset.go)));
  wireRows(PAGE());
}

// ── Tenders ───────────────────────────────────────────────────────────────────
const DOMAINS = [['gis', 'GIS'], ['erp', 'ERP / DMS'], ['portal', 'Web portal'], ['mobile', 'Mobile app'], ['egov', 'eGov / software'],
  ['survey', 'Survey'], ['property_tax', 'Property tax'], ['smart_city', 'Smart city'], ['master_plan', 'Master plan'],
  ['social_media', 'Social media'], ['datacenter', 'Data centre / cloud'], ['drone', 'Drone / aerial']];
const TDEF = {q: '', verdict: '', status: '', archived: 0, sort: 'deadline', dir: 'asc', page: 1, due: '', state: '', domain: '', min_value: '', max_value: '', owner: '', analysed: '', size: 50};
let tstate = (() => { try { return {...TDEF, ...JSON.parse(localStorage.getItem('tiq_tfilter') || '{}'), page: 1}; } catch (e) { return {...TDEF}; } })();
const tsel = new Set();

function sortHead(key, label) {
  const on = tstate.sort === key;
  return `<th class="sortable${on ? ' on' : ''}" data-sort="${key}">${label}${on ? (tstate.dir === 'desc' ? ' ▼' : ' ▲') : ''}</th>`;
}

async function viewTenders(params) {
  Object.assign(tstate, {page: 1}, params);
  try { localStorage.setItem('tiq_tfilter', JSON.stringify({...tstate, q: '', due: ''})); } catch (e) {}
  const qs = new URLSearchParams();
  Object.entries(tstate).forEach(([k, v]) => { if (v !== '' && v !== null && v !== undefined) qs.set(k, v); });
  if (tstate.due === '') qs.set('due', -1);
  const d = await api('/api/v2/tenders?' + qs);
  const seg = (key, opts) => `<div class="seg" data-key="${key}">${opts.map(([v, l]) => `<button data-v="${h(v)}" class="${String(tstate[key]) === String(v) ? 'on' : ''}">${h(l)}</button>`).join('')}</div>`;
  const active = ['verdict', 'status', 'state', 'domain', 'min_value', 'max_value', 'owner', 'analysed', 'due', 'q'].filter((k) => tstate[k] !== '' && tstate[k] !== TDEF[k]).length;
  PAGE().innerHTML = `
    <div class="page-head"><div><h1>Tenders</h1><div class="muted">${d.total} ${tstate.archived === 2 ? 'archived' : tstate.archived ? 'in total' : 'live'} · ${cr(d.value_cr)} total value · closed tenders are archived automatically</div></div>
      <div class="row"><button class="btn" id="rescreen" title="Run the screening rules again on live tenders (analysed and hand-set verdicts stay)">↻ Re-screen</button><a class="btn" href="/skills/excel/register">⬇ Tender register (Excel)</a></div></div>
    <div class="card" style="margin-bottom:12px;padding:12px">
      <div class="filters">
        ${seg('verdict', [['', 'All verdicts'], ['BID', 'BID'], ['CONDITIONAL', 'Conditional'], ['REVIEW', 'Review'], ['NO-BID', 'No-bid'], ['BID,CONDITIONAL', 'BID + Cond.']])}
        ${seg('archived', [[0, 'Live'], [2, 'Archived'], [1, 'All']])}
        <select data-f="status"><option value="">Any stage</option>${STAGES.map((x) => `<option ${tstate.status === x ? 'selected' : ''}>${x}</option>`).join('')}</select>
        <select data-f="state"><option value="">Any state</option>${d.states.map(([x, n]) => `<option value="${h(x)}" ${tstate.state === x ? 'selected' : ''}>${h(x)} (${n})</option>`).join('')}${tstate.state && !d.states.some(([x]) => x === tstate.state) ? `<option selected>${h(tstate.state)}</option>` : ''}</select>
        <select data-f="domain"><option value="">Any kind of work</option>${DOMAINS.map(([v, l]) => `<option value="${v}" ${tstate.domain === v ? 'selected' : ''}>${l}</option>`).join('')}</select>
      </div>
      <div class="filters" style="margin-top:8px">
        <label class="inline">Value ₹ Cr <input data-f="min_value" type="number" step="0.1" min="0" placeholder="min" value="${h(tstate.min_value)}" style="width:80px"> – <input data-f="max_value" type="number" step="0.1" min="0" placeholder="max" value="${h(tstate.max_value)}" style="width:80px"></label>
        <label class="inline">Due within <select data-f="due"><option value="">any</option>${[3, 7, 15, 30, 60].map((n) => `<option value="${n}" ${String(tstate.due) === String(n) ? 'selected' : ''}>${n} days</option>`).join('')}</select></label>
        <label class="inline">Owner <input data-f="owner" value="${h(tstate.owner)}" placeholder="name" style="width:110px"></label>
        <label class="inline">Analysed <select data-f="analysed"><option value="">either</option><option value="1" ${tstate.analysed === '1' ? 'selected' : ''}>yes</option><option value="0" ${tstate.analysed === '0' ? 'selected' : ''}>not yet</option></select></label>
        <label class="inline">Rows <select data-f="size">${[25, 50, 100, 200].map((n) => `<option ${Number(tstate.size) === n ? 'selected' : ''}>${n}</option>`).join('')}</select></label>
        ${tstate.q ? `<span class="chip gray">“${h(tstate.q)}” <button class="btn link" id="clearq">✕</button></span>` : ''}
        ${active ? `<button class="btn sm" id="tclear">Clear filters (${active})</button>` : ''}
      </div>
    </div>
    <div class="bulk card" id="bulk" hidden><b id="bulkn"></b>
      <select id="b-status"><option value="">Set stage…</option>${STAGES.map((x) => `<option>${x}</option>`).join('')}</select>
      <select id="b-verdict"><option value="">Set verdict…</option>${VERDICTS.map((x) => `<option>${x}</option>`).join('')}</select>
      <input id="b-owner" placeholder="Set owner…" style="width:120px">
      <button class="btn sm primary" id="b-apply">Apply</button><button class="btn sm" id="b-arch">Archive</button><button class="btn sm" id="b-none">Clear selection</button>
    </div>
    <div class="card flush">${d.items.length ? `<table class="tt"><thead><tr><th style="width:28px"><input type="checkbox" id="selall" aria-label="Select all"></th>
        ${sortHead('name', 'Tender')}${sortHead('org', 'Authority')}${sortHead('value', 'Value')}${sortHead('deadline', 'Due')}${sortHead('prebid', 'Pre-bid')}${sortHead('verdict', 'Verdict')}${sortHead('status', 'Stage')}</tr></thead><tbody>${d.items.map((r) => `
      <tr class="click" data-id="${h(r.id)}"><td><input type="checkbox" class="sel" value="${h(r.id)}" ${tsel.has(r.id) ? 'checked' : ''}></td>
        <td><div class="tname">${h(r.name)}</div><div class="tsub">${h(r.tender_no)}${r.tender_no ? ' · ' : ''}T247 ${h(r.id)}${r.gem ? ' · GeM' : ''}${r.assigned_to ? ' · 👤 ' + h(r.assigned_to) : ''}${r.analysed ? ' · analysed' : ''}</div></td>
        <td>${h(r.org)}<div class="tsub">${h(r.state)}</div></td><td class="nowrap">${cr(r.value_cr)}</td>
        <td class="nowrap">${due(r.days_left)}<div class="tsub">${h(r.deadline)}</div></td>
        <td class="nowrap">${r.prebid_date ? `${due(r.prebid_days)}<div class="tsub">${h(r.prebid_date)}</div>` : '<span class="muted">—</span>'}</td><td>${vchip(r.verdict)}</td><td>${schip(r.status)}</td></tr>`).join('')}</tbody></table>` : '<div class="empty">No tender matches these filters.</div>'}
      <div class="pager"><span class="muted small">Page ${d.page} of ${d.pages}</span>
        <button class="btn sm" id="prev" ${d.page <= 1 ? 'disabled' : ''}>‹ Prev</button><button class="btn sm" id="next" ${d.page >= d.pages ? 'disabled' : ''}>Next ›</button></div></div>`;
  $$('.seg').forEach((sg) => $$('button', sg).forEach((b) => b.addEventListener('click', () => viewTenders({[sg.dataset.key]: sg.dataset.key === 'archived' ? Number(b.dataset.v) : b.dataset.v}))));
  $('#rescreen').addEventListener('click', async (e) => {
    e.target.disabled = true; e.target.textContent = 'Screening…';
    try { const r = await api('/api/v2/screen', {method: 'POST', json: {scope: tstate.archived ? 'all' : 'live'}}); toast(`Screened ${r.screened}: ${Object.entries(r.tiers).map(([k, v]) => `${k} ${v}`).join(' · ')}`); viewTenders({}); }
    catch (x) { toast(x.message, true); e.target.disabled = false; }
  });
  $$('[data-f]').forEach((el) => el.addEventListener('change', () => viewTenders({[el.dataset.f]: el.value})));
  $$('th[data-sort]').forEach((th) => th.addEventListener('click', () => {
    const k = th.dataset.sort; viewTenders({sort: k, dir: tstate.sort === k ? (tstate.dir === 'asc' ? 'desc' : 'asc') : (k === 'value' ? 'desc' : 'asc')});
  }));
  $('#clearq') && $('#clearq').addEventListener('click', () => { $('#q').value = ''; viewTenders({q: ''}); });
  $('#tclear') && $('#tclear').addEventListener('click', () => { $('#q').value = ''; tstate = {...TDEF, archived: tstate.archived}; viewTenders({}); });
  $('#prev').addEventListener('click', () => { const p = tstate.page - 1; viewTenders({page: p}); });
  $('#next').addEventListener('click', () => { const p = tstate.page + 1; viewTenders({page: p}); });
  const bulkUi = () => { $('#bulk').hidden = !tsel.size; $('#bulkn').textContent = `${tsel.size} selected`; };
  $$('input.sel').forEach((c) => { c.addEventListener('click', (e) => e.stopPropagation()); c.addEventListener('change', () => { c.checked ? tsel.add(c.value) : tsel.delete(c.value); bulkUi(); }); });
  $('#selall') && $('#selall').addEventListener('change', (e) => { $$('input.sel').forEach((c) => { c.checked = e.target.checked; e.target.checked ? tsel.add(c.value) : tsel.delete(c.value); }); bulkUi(); });
  const bulk = async (set) => {
    if (!Object.keys(set).length) return toast('Choose a change first', true);
    const r = await api('/api/v2/tenders/bulk', {method: 'POST', json: {ids: [...tsel], set}});
    toast(`${r.changed} tender(s) updated`); tsel.clear(); viewTenders({page: tstate.page});
  };
  $('#b-apply').addEventListener('click', () => { const set = {}; if ($('#b-status').value) set.status = $('#b-status').value; if ($('#b-verdict').value) set.verdict = $('#b-verdict').value; if ($('#b-owner').value.trim()) set.assigned_to = $('#b-owner').value.trim(); bulk(set); });
  $('#b-arch').addEventListener('click', () => bulk({archived: true}));
  $('#b-none').addEventListener('click', () => { tsel.clear(); $$('input.sel').forEach((c) => { c.checked = false; }); bulkUi(); });
  bulkUi();
  $$('tr.click[data-id]').forEach((tr) => tr.addEventListener('click', (e) => { if (!e.target.closest('input')) go('#/t/' + encodeURIComponent(tr.dataset.id)); }));
}

// ── Dashboard ─────────────────────────────────────────────────────────────────
function bars(items, opts = {}) {
  if (!items.length) return '<div class="empty">No data.</div>';
  const max = Math.max(1, ...items.map(([, v]) => Number(v) || 0));
  return `<div class="bars">${items.map(([k, v]) => `<div class="bar-row${opts.link ? ' click' : ''}" ${opts.link ? `data-go="${h(opts.link(k))}"` : ''}><span class="bk" title="${h(k)}">${h(k)}</span><span class="bt"><i style="width:${(100 * (Number(v) || 0) / max).toFixed(1)}%;${opts.color ? 'background:' + opts.color(k) : ''}"></i></span><span class="bv">${opts.fmt ? opts.fmt(v) : h(v)}</span></div>`).join('')}</div>`;
}
const VCOL = {BID: 'var(--bid)', CONDITIONAL: 'var(--cond)', 'NO-BID': 'var(--nobid)', REVIEW: 'var(--rev)'};

async function viewDashboard(params = {}) {
  const all = params.all === '1';
  const d = await api('/api/v2/dashboard' + (all ? '?archived=1' : ''));
  const c = d.counts;
  const dn = Object.fromEntries(DOMAINS);
  PAGE().innerHTML = `
    <div class="page-head"><div><h1>Dashboard</h1><div class="muted">${all ? 'All tenders incl. closed' : 'Live tenders'} · click any bar to open the list</div></div>
      <div class="seg"><button class="${all ? '' : 'on'}" data-all="0">Live</button><button class="${all ? 'on' : ''}" data-all="1">All incl. closed</button></div></div>
    <div class="grid g4" style="margin-bottom:14px">
      <div class="card stat" data-go="#/tenders"><span class="n">${c.tenders}</span><span class="l">Tenders · ${cr(c.value_cr)}</span></div>
      <div class="card stat" data-go="#/tenders?verdict=BID,CONDITIONAL"><span class="n">${c.bid + c.conditional}</span><span class="l">BID + Conditional</span></div>
      <div class="card stat" data-go="#/results"><span class="n">${c.submitted}</span><span class="l">Submitted · ${c.won} won</span></div>
      <div class="card stat" data-go="#/results"><span class="n">${c.win_rate === null ? '—' : c.win_rate + '%'}</span><span class="l">Win rate · EMD blocked ₹${Number(d.emd_blocked || 0).toLocaleString('en-IN')}</span></div>
    </div>
    <div class="grid g2">
      <div class="card"><h2>Verdict mix</h2>${bars(Object.entries(d.verdict), {color: (k) => VCOL[k] || 'var(--navy)', link: (k) => '#/tenders?verdict=' + k})}</div>
      <div class="card"><h2>Due dates — next 8 weeks</h2>${bars(d.weeks.map((w) => [`${w.label} – ${w.to}`, w.count]), {fmt: (v) => v})}<p class="muted small">Includes BID / Conditional: ${d.weeks.reduce((a, w) => a + w.bid, 0)}</p></div>
      <div class="card"><h2>Pipeline by stage</h2>${bars(d.stage.filter(([, v]) => v), {link: (k) => '#/tenders?status=' + encodeURIComponent(k) + '&archived=1'})}</div>
      <div class="card"><h2>Kind of work</h2>${bars(d.domains.slice(0, 10).map(([k, v]) => [dn[k] || k, v]), {})}</div>
      <div class="card"><h2>Top states (count)</h2>${bars(d.states, {link: (k) => '#/tenders?state=' + encodeURIComponent(k)})}</div>
      <div class="card"><h2>Value by state (₹ Cr)</h2>${bars(d.value_by_state, {fmt: (v) => Number(v).toLocaleString('en-IN')})}</div>
      <div class="card"><h2>Top authorities</h2>${bars(d.orgs.map(([k, v]) => [k.slice(0, 48), v]), {})}</div>
      <div class="card"><h2>Tender size</h2>${bars(d.value_buckets, {})}</div>
    </div>`;
  $$('[data-all]').forEach((b) => b.addEventListener('click', () => go('#/dashboard' + (b.dataset.all === '1' ? '?all=1' : ''))));
  $$('[data-go]').forEach((x) => x.addEventListener('click', () => go(x.dataset.go)));
}

// ── Calendar ──────────────────────────────────────────────────────────────────
async function viewCalendar(params = {}) {
  const month = params.m || new Date().toISOString().slice(0, 7);
  const scope = params.s || 'short';
  const d = await api('/api/v2/calendar?month=' + month + '&scope=' + scope);
  const [y, m] = month.split('-').map(Number);
  const first = new Date(y, m - 1, 1), days = new Date(y, m, 0).getDate(), lead = (first.getDay() + 6) % 7;
  const shift = (n) => { const x = new Date(y, m - 1 + n, 1); return `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, '0')}`; };
  const byDay = {}; d.events.forEach((e) => { (byDay[e.day] = byDay[e.day] || []).push(e); });
  const todayKey = new Date().toISOString().slice(0, 7) === month ? new Date().getDate() : 0;
  let cells = '';
  for (let i = 0; i < lead; i++) cells += '<div class="cal-c empty"></div>';
  for (let dd = 1; dd <= days; dd++) {
    const ev = byDay[dd] || [];
    cells += `<div class="cal-c${dd === todayKey ? ' today' : ''}"><div class="cal-d">${dd}</div>${ev.slice(0, 4).map((e) => `<a href="#/t/${encodeURIComponent(e.id)}" class="cal-e ${e.kind}" title="${h(e.name)}">${e.kind === 'prebid' ? 'Pre-bid · ' : ''}${h(e.name.slice(0, 34))}</a>`).join('')}${ev.length > 4 ? `<div class="muted small">+${ev.length - 4} more</div>` : ''}</div>`;
  }
  PAGE().innerHTML = `
    <div class="page-head"><div><h1>Calendar</h1><div class="muted">Bid due dates and pre-bid dates · <span class="cal-e due" style="display:inline">due</span> <span class="cal-e prebid" style="display:inline">pre-bid</span></div></div>
      <div class="row"><div class="seg">${[['short', 'Short list + working'], ['prebid', 'Pre-bid only'], ['all', 'All tenders']].map(([v, l]) => `<button data-sc="${v}" class="${scope === v ? 'on' : ''}">${l}</button>`).join('')}</div>
        <button class="btn" data-m="${shift(-1)}">‹</button><b>${first.toLocaleDateString('en-IN', {month: 'long', year: 'numeric'})}</b><button class="btn" data-m="${shift(1)}">›</button></div></div>
    <div class="cal">${['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((x) => `<div class="cal-h">${x}</div>`).join('')}${cells}</div>`;
  $$('[data-m]').forEach((b) => b.addEventListener('click', () => go(`#/calendar?m=${b.dataset.m}&s=${scope}`)));
  $$('[data-sc]').forEach((b) => b.addEventListener('click', () => go(`#/calendar?m=${month}&s=${b.dataset.sc}`)));
}

// ── Tender workspace ──────────────────────────────────────────────────────────
const WTABS = [['overview', 'Overview'], ['docs', 'Documents'], ['bnb', 'Bid/No-Bid'], ['prebid', 'Pre-bid'], ['forms', 'Forms & Proposal'], ['check', 'Final Check'], ['money', 'Money'], ['activity', 'Activity']];

async function viewTender(tid, tab = 'overview') {
  const d = await api('/api/v2/tender/' + encodeURIComponent(tid));
  const s = d.summary, t = d.tender;
  PAGE().innerHTML = `
    <div><a href="#/tenders" class="small">‹ Tenders</a></div>
    <div class="ws-title" style="margin-top:6px">${h(s.name || 'Untitled tender')}</div>
    <div class="muted">${h(s.org)}${s.state ? ' · ' + h(s.state) : ''} · ${h(s.tender_no)} · T247 ${h(s.id)}</div>
    <div class="status-line">${vchip(s.verdict)} ${schip(s.status)} <span class="muted small">Due</span> ${due(s.days_left)} ${s.archived ? '<span class="chip gray">ARCHIVED</span>' : ''}
      ${s.assigned_to ? `<span class="chip gray">👤 ${h(s.assigned_to)}</span>` : ''}</div>
    <nav class="tabs">${WTABS.map(([k, l]) => `<a href="#/t/${encodeURIComponent(tid)}/${k}" class="${k === tab ? 'on' : ''}">${l}</a>`).join('')}</nav>
    <div id="wbody"></div>`;
  const body = $('#wbody');
  const fn = {overview: wsOverview, docs: wsDocs, bnb: wsBnb, prebid: wsPrebid, forms: wsForms, check: wsCheck, money: wsMoney, activity: wsActivity}[tab] || wsOverview;
  fn(body, tid, s, t, d);
}

const needText = (d, tid) => d.has_text ? '' : `<div class="alert">The full RFP text is not saved for this tender yet, so documents are built from the summary only. <button class="btn sm" data-analyse="${h(tid)}">Upload & analyse RFP</button></div>`;
function wireAnalyse(el) { $$('[data-analyse]', el).forEach((b) => b.addEventListener('click', () => openAnalyse(b.dataset.analyse))); }

function wsOverview(el, tid, s, t, d) {
  const kv = [['Tender no.', s.tender_no], ['Authority', s.org], ['Location', t.location || s.state], ['Estimated value', cr(s.value_cr)],
    ['EMD', t.emd], ['Tender fee', t.tender_fee || t.doc_fee], ['MSME exemption', t.msme_exemption || t.msme_exempt],
    ['Bid due', s.deadline], ['Pre-bid', s.prebid_date || t.prebid_meeting], ['Contract period', t.contract_period],
    ['Turnover asked', t.turnover_required], ['Experience asked', t.past_exp_required || t.experience_years], ['Evaluation', t.evaluation_method],
    ['Pre-bid meeting', t.prebid_meeting], ['Bid opening', t.bid_opening_date], ['Bid validity', t.bid_validity], ['PBG %', t.pbg_percentage],
    ['MSE / MII preference', [t.mse_preference, t.mii_preference].filter(Boolean).join(' / ')], ['Ministry / dept.', [t.ministry, t.department].filter(Boolean).join(' · ')],
    ['Source', t.source]].filter(([, v]) => v && v !== '-' && v !== '—');
  const ov = t.overall_verdict || {};
  el.innerHTML = `
    ${needText(d, tid)}
    <div class="grid g2">
      <div class="card"><h2>Key facts</h2><dl class="kv">${kv.map(([k, v]) => `<dt>${h(k)}</dt><dd>${h(v)}</dd>`).join('')}</dl>
        ${t.eligibility || t.checklist || t.doc_required ? `<h3 style="margin-top:14px">As listed by Tender247 <span class="muted small">(${h(t.source || '')} · T247 ${h(s.id)})</span></h3>
          ${t.eligibility ? `<details open><summary><b>Eligibility</b></summary><div class="srcbox">${h(t.eligibility)}</div></details>` : ''}
          ${t.doc_required ? `<details><summary><b>Documents required from bidder</b></summary><div class="srcbox">${h(t.doc_required)}</div></details>` : ''}
          ${t.checklist ? `<details><summary><b>Checklist</b></summary><div class="srcbox">${h(t.checklist)}</div></details>` : ''}` : ''}</div>
      <div class="card"><h2>Decision & stage</h2>
        <div class="grid g2">
          <label>Verdict<select id="ov-verdict">${VERDICTS.map((v) => `<option ${s.verdict === v ? 'selected' : ''}>${v}</option>`).join('')}</select></label>
          <label>Stage<select id="ov-status">${STAGES.map((v) => `<option ${s.status === v ? 'selected' : ''}>${v}</option>`).join('')}</select></label>
          <label>Owner<input id="ov-owner" value="${h(s.assigned_to)}" placeholder="who is handling it"></label>
          <label>Pre-bid query date<input id="ov-pb" value="${h(t.prebid_date || '')}" placeholder="dd-mm-yyyy"></label>
        </div>
        <label style="margin-top:10px">Internal notes<textarea id="ov-notes">${h(t.notes_internal || '')}</textarea></label>
        <div class="row" style="margin-top:10px;justify-content:space-between">
          <button class="btn" id="ov-arch">${s.archived && t.archived ? 'Un-archive' : 'Archive'}</button>
          <button class="btn primary" id="ov-save">Save</button></div>
        ${t.screen ? `<h3 style="margin-top:16px">Screening ${t.screen.tier === 'Solo' ? '<span class="chip v-BID">SOLO</span>' : t.screen.tier === 'JV' ? '<span class="chip v-CONDITIONAL">JV / CONDITIONAL</span>' : t.screen.tier === 'Exclude' ? '<span class="chip v-NO-BID">EXCLUDE</span>' : '<span class="chip v-REVIEW">REVIEW</span>'}</h3>
          <ul style="margin:4px 0 0 18px;padding:0">${(t.screen.reasons || []).map((x) => `<li>${h(x)}</li>`).join('')}</ul>
          <div class="tsub">Value ${cr(t.screen.value_cr)} (${h(t.screen.value_basis)}) · rules only, no AI</div>` : ''}
        <h3 style="margin-top:16px">Why this verdict</h3>
        <div style="white-space:pre-line">${h(ov.reason || s.reason || 'Not analysed yet.')}</div>
        ${(ov.conditions || []).length ? `<h3 style="margin-top:12px">Conditions</h3><ul>${ov.conditions.map((x) => `<li>${h(x)}</li>`).join('')}</ul>` : ''}
      </div>
    </div>`;
  wireAnalyse(el);
  $('#ov-save').addEventListener('click', async () => {
    try {
      await api('/api/v2/tender/' + encodeURIComponent(tid), {method: 'POST', json: {
        verdict: $('#ov-verdict').value, status: $('#ov-status').value, assigned_to: $('#ov-owner').value.trim(),
        notes_internal: $('#ov-notes').value, prebid_date: $('#ov-pb').value.trim()}});
      toast('Saved'); viewTender(tid, 'overview');
    } catch (e) { toast(e.message, true); }
  });
  $('#ov-arch').addEventListener('click', async () => {
    await api('/api/v2/tender/' + encodeURIComponent(tid), {method: 'POST', json: {archived: !(t.archived === true)}});
    toast('Updated'); viewTender(tid, 'overview');
  });
}

function wsDocs(el, tid, s, t, d) {
  const rfp = d.files.filter((f) => f.category === 'tender-rfp'), out = d.files.filter((f) => f.category !== 'tender-rfp');
  const list = (fs, empty) => fs.length ? `<ul class="list">${fs.slice().reverse().map((f) => `<li><span>📄 <a href="/vault/download/${h(f.id)}">${h(f.name)}</a><div class="tsub">${(f.size / 1024).toFixed(0)} KB · ${when(f.uploaded_at)}${f.skill ? ' · ' + h(SKILLS[f.skill] || f.skill) : ''}</div></span><button class="btn sm" data-del="${h(f.id)}">Delete</button></li>`).join('')}</ul>` : `<div class="empty">${empty}</div>`;
  el.innerHTML = `
    <div class="grid g2">
      <div class="card"><div class="card-head"><h2>Tender documents</h2><button class="btn sm" data-analyse="${h(tid)}">Upload & re-analyse</button></div>
        ${list(rfp, 'No RFP files stored yet.')}
        <div class="row" style="margin-top:10px"><input type="file" id="dup" multiple><button class="btn sm" id="dupgo">Add without analysing</button></div></div>
      <div class="card"><h2>Documents we built</h2>${list(out, 'Nothing built yet — use the Bid/No-Bid, Pre-bid and Forms tabs.')}</div>
    </div>
    <p class="muted small">All files are kept in the company Google Drive folder, so they stay after the server restarts.</p>`;
  wireAnalyse(el);
  $('#dupgo').addEventListener('click', async () => {
    const fs = $('#dup').files; if (!fs.length) return toast('Choose files', true);
    for (const f of fs) { const fd = new FormData(); fd.append('file', f); await api(`/vault/upload?category=tender-rfp&t247_id=${encodeURIComponent(tid)}`, {method: 'POST', body: fd}); }
    toast('Stored'); viewTender(tid, 'docs');
  });
  $$('[data-del]', el).forEach((b) => b.addEventListener('click', async () => {
    if (!confirm('Delete this file from the tender? This cannot be undone.')) return;
    await api('/vault/delete/' + b.dataset.del, {method: 'DELETE'}); viewTender(tid, 'docs');
  }));
}

function critTable(rows, kind) {
  if (!rows || !rows.length) return `<div class="empty">No ${kind} criteria extracted yet.</div>`;
  return `<table class="crit"><thead><tr><th>#</th><th>Criterion</th><th>Required / marks</th><th>Nascent</th><th>Remark</th></tr></thead><tbody>${rows.map((r, i) => `
    <tr><td>${h(r.sl_no || i + 1)}</td><td style="white-space:pre-line">${h(r.criteria || r.criterion || '')}${r.clause_ref ? `<div class="tsub">${h(r.clause_ref)}</div>` : ''}</td>
    <td style="white-space:pre-line">${h(r.details || r.documents_required || r.marks || '')}</td>
    <td class="st-${h(String(r.nascent_status || r.status || 'Review').replace(/\s+/g, '-'))} nowrap">${h(r.nascent_status || r.status || 'Review')}</td>
    <td style="white-space:pre-line">${h(r.nascent_remark || r.remark || '')}</td></tr>`).join('')}</tbody></table>`;
}

function wsBnb(el, tid, s, t, d) {
  const tq = t.tq_criteria || [];
  el.innerHTML = `
    ${needText(d, tid)}
    <div class="card" style="margin-bottom:14px"><div class="card-head"><h2>Bid/No-Bid form</h2><button class="btn primary" id="b-run">Build Bid/No-Bid form (.docx)</button></div>
      <div class="muted small">House-style form with the RFP's own PQ / TQ tables, Nascent's position on each line and the tracker row. Saved under Documents.</div><div id="b-job"></div></div>
    <div class="card flush" style="margin-bottom:14px"><div class="card-head" style="padding:14px 16px 0"><h2>Pre-qualification</h2></div>${critTable(t.pq_criteria, 'PQ')}</div>
    <div class="card flush"><div class="card-head" style="padding:14px 16px 0"><h2>Technical evaluation</h2>${t.tq_total_marks ? `<span class="muted">Estimated ${h(t.tq_nascent_estimated_total ?? '—')} / ${h(t.tq_total_marks)}</span>` : ''}</div>${critTable(tq, 'TQ')}</div>`;
  wireAnalyse(el);
  $('#b-run').addEventListener('click', (e) => { e.target.disabled = true; runSkill('bnb', tid, $('#b-job')).finally(() => { e.target.disabled = false; }); });
}

function wsPrebid(el, tid, s, t, d) {
  const q = t.prebid_queries || [];
  const open = s.prebid_days === null || s.prebid_days >= 0;
  el.innerHTML = `
    ${needText(d, tid)}
    ${s.prebid_date ? `<div class="alert ${open ? 'info' : ''}">Pre-bid date: ${h(s.prebid_date)} — ${open ? 'window open' : 'window closed'}</div>` : ''}
    <div class="card" style="margin-bottom:14px"><div class="card-head"><h2>Pre-bid query letter</h2><button class="btn primary" id="p-run">Build final letter (.docx)</button></div>
      <div class="muted small">One final letter on the Nascent letterhead in the RFP's query format — no signature line. Saved under Documents.</div><div id="p-job"></div></div>
    <div class="card flush"><div class="card-head" style="padding:14px 16px 0"><h2>Queries found by the analysis (${q.length})</h2></div>
      ${q.length ? `<table><thead><tr><th>#</th><th>Clause</th><th>RFP text</th><th>Query</th><th>Priority</th></tr></thead><tbody>${q.map((x, i) => `
        <tr><td>${h(x.query_no || 'Q' + (i + 1))}</td><td>${h(x.clause_ref || x.clause || '')}${x.page_no ? `<div class="tsub">p. ${h(x.page_no)}</div>` : ''}</td>
        <td style="white-space:pre-line">${h(x.rfp_text || '')}</td><td style="white-space:pre-line">${h(x.query || x.text || '')}${x.suggested_change ? `<div class="tsub"><b>Suggested:</b> ${h(x.suggested_change)}</div>` : ''}</td>
        <td>${h(x.priority || '')}</td></tr>`).join('')}</tbody></table>` : '<div class="empty">No queries yet — analyse the RFP, then build the letter.</div>'}</div>`;
  wireAnalyse(el);
  $('#p-run').addEventListener('click', (e) => { e.target.disabled = true; runSkill('prebid', tid, $('#p-job')).finally(() => { e.target.disabled = false; }); });
}

function wsForms(el, tid, s, t, d) {
  el.innerHTML = `
    ${needText(d, tid)}
    <div class="grid g2">
      <div class="card"><h2>Forms & annexures</h2><p class="muted small">Cover letter, bidder details, declarations, turnover / experience formats — filled with Nascent's verified data, in the RFP's own wording. Signature, stamp and notary blanks are highlighted.</p>
        <button class="btn primary" id="f-run">Build forms package</button><div id="f-job"></div></div>
      <div class="card"><h2>Technical proposal</h2><p class="muted small">Understanding of scope, approach & methodology, work plan, team, experience and the compliance matrix, written to the RFP's marking scheme, plus a self-score.</p>
        <button class="btn primary" id="tp-run">Build technical proposal</button><div id="tp-job"></div></div>
    </div>`;
  wireAnalyse(el);
  $('#f-run').addEventListener('click', (e) => { e.target.disabled = true; runSkill('forms', tid, $('#f-job')).finally(() => { e.target.disabled = false; }); });
  $('#tp-run').addEventListener('click', (e) => { e.target.disabled = true; runSkill('proposal', tid, $('#tp-job')).finally(() => { e.target.disabled = false; }); });
}

function wsCheck(el, tid) {
  el.innerHTML = `
    <div class="card"><h2>Final check before upload</h2>
      <p class="muted small">Upload the finished bid package (PDF / DOCX / XLSX / ZIP, up to 200 MB in total). It is checked against the RFP — missing documents, wrong names or numbers, expired certificates, unsigned pages. Read-only: your files are not changed.</p>
      <input type="file" id="c-files" multiple accept=".pdf,.docx,.xlsx,.zip">
      <div class="row" style="margin-top:10px"><button class="btn primary" id="c-run">Run final check</button></div><div id="c-job"></div></div>`;
  $('#c-run').addEventListener('click', (e) => {
    const fs = $('#c-files').files; if (!fs.length) return toast('Choose the bid package files', true);
    e.target.disabled = true; runSkill('final-check', tid, $('#c-job'), fs).finally(() => { e.target.disabled = false; });
  });
}

function wsActivity(el, tid, s, t, d) {
  el.innerHTML = `
    <div class="card"><h2>Activity</h2>
      <div class="row" style="margin-bottom:10px"><input id="a-note" style="flex:1" placeholder="Add a note for the team (e.g. called the authority, EMD requested)"><button class="btn primary" id="a-add">Add note</button></div>
      ${d.activity.length ? `<ul class="list">${d.activity.map((a) => `<li><span><b>${h(a.user)}</b> ${h(a.text)}</span><span class="muted small nowrap">${when(a.ts)}</span></li>`).join('')}</ul>` : '<div class="empty">Nothing logged yet.</div>'}</div>`;
  const add = async () => {
    const v = $('#a-note').value.trim(); if (!v) return;
    await api(`/api/v2/tender/${encodeURIComponent(tid)}/note`, {method: 'POST', json: {text: v}});
    viewTender(tid, 'activity');
  };
  $('#a-add').addEventListener('click', add);
  $('#a-note').addEventListener('keydown', (e) => { if (e.key === 'Enter') add(); });
}

// ── Money ────────────────────────────────────────────────────────────────────
const MTYPES = ['EMD', 'Tender fee', 'Processing fee', 'Performance BG', 'Security deposit', 'Other'];
const MSTAT = ['To pay', 'Paid', 'Exempted', 'Refund due', 'Refunded', 'Forfeited', 'Released', 'Adjusted'];
const MFILL = {Paid: 'v-CONDITIONAL', 'Refund due': 'v-NO-BID', 'To pay': 'v-CONDITIONAL', Refunded: 'v-BID', Released: 'v-BID', Exempted: 'v-REVIEW', Forfeited: 'v-NO-BID', Adjusted: 'v-REVIEW'};
const rs = (v) => '₹' + Number(v || 0).toLocaleString('en-IN');

function moneyForm(tid, e, done) {
  e = e || {type: 'EMD', status: 'Paid'};
  const m = modal(`<h2>${e.id ? 'Edit' : 'Add'} payment</h2><div class="grid g2">
    <label>Type<select id="mf-type">${MTYPES.map((x) => `<option ${e.type === x ? 'selected' : ''}>${x}</option>`).join('')}</select></label>
    <label>Status<select id="mf-status">${MSTAT.map((x) => `<option ${e.status === x ? 'selected' : ''}>${x}</option>`).join('')}</select></label>
    <label>Amount (₹)<input id="mf-amount" type="number" step="1" value="${h(e.amount || '')}"></label>
    <label>Mode<select id="mf-mode">${['', 'Online', 'DD', 'BG', 'NEFT/RTGS', 'FDR', 'Surety bond', 'Exempted'].map((x) => `<option ${e.mode === x ? 'selected' : ''}>${x}</option>`).join('')}</select></label>
    <label>DD / BG / UTR no.<input id="mf-ref" value="${h(e.ref_no || '')}"></label>
    <label>Bank<input id="mf-bank" value="${h(e.bank || '')}"></label>
    <label>Paid on<input id="mf-paid" value="${h(e.paid_on || '')}" placeholder="dd-mm-yyyy"></label>
    <label>Valid till (BG / EMD validity)<input id="mf-valid" value="${h(e.valid_till || '')}" placeholder="dd-mm-yyyy"></label>
    <label>Refunded / released on<input id="mf-refund" value="${h(e.refund_on || '')}" placeholder="dd-mm-yyyy"></label>
    <label>Notes<input id="mf-notes" value="${h(e.notes || '')}"></label></div>
    <div class="row" style="justify-content:space-between;margin-top:14px">${e.id ? '<button class="btn" id="mf-del">Delete</button>' : '<span></span>'}<span class="row"><button class="btn" data-close>Cancel</button><button class="btn primary" id="mf-save">Save</button></span></div>`);
  $('#mf-save', m.el).addEventListener('click', async () => {
    const body = {id: e.id, type: $('#mf-type', m.el).value, status: $('#mf-status', m.el).value, amount: $('#mf-amount', m.el).value, mode: $('#mf-mode', m.el).value,
      ref_no: $('#mf-ref', m.el).value.trim(), bank: $('#mf-bank', m.el).value.trim(), paid_on: $('#mf-paid', m.el).value.trim(), valid_till: $('#mf-valid', m.el).value.trim(),
      refund_on: $('#mf-refund', m.el).value.trim(), notes: $('#mf-notes', m.el).value.trim()};
    try { await api(`/api/v2/tender/${encodeURIComponent(tid)}/money`, {method: 'POST', json: body}); toast('Saved'); m.close(); done(); } catch (x) { toast(x.message, true); }
  });
  $('#mf-del', m.el) && $('#mf-del', m.el).addEventListener('click', async () => {
    if (!confirm('Delete this payment entry?')) return;
    await api(`/api/v2/tender/${encodeURIComponent(tid)}/money/${e.id}`, {method: 'DELETE'}); m.close(); done();
  });
}

function moneyTable(items, withTender) {
  if (!items.length) return '<div class="empty">No payments recorded.</div>';
  return `<table><thead><tr>${withTender ? '<th>Tender</th>' : ''}<th>Type</th><th class="right">Amount</th><th>Mode / ref.</th><th>Paid on</th><th>Valid till</th><th>Status</th><th>Alert</th></tr></thead><tbody>${items.map((e, i) => `
    <tr class="click" data-mi="${i}">${withTender ? `<td><div class="tname">${h(e.tender.slice(0, 90))}</div><div class="tsub">${h(e.tender_no)} · T247 ${h(e.tid)} · ${h(e.stage)}</div></td>` : ''}
    <td><b>${h(e.type)}</b>${e.notes ? `<div class="tsub">${h(e.notes)}</div>` : ''}</td><td class="right nowrap"><b>${rs(e.amount)}</b></td>
    <td>${h(e.mode || '')}<div class="tsub">${h(e.ref_no || '')}${e.bank ? ' · ' + h(e.bank) : ''}</div></td><td class="nowrap">${h(e.paid_on || '')}</td><td class="nowrap">${h(e.valid_till || '')}</td>
    <td><span class="chip ${MFILL[e.status] || 'gray'}">${h(e.status)}</span>${e.refund_on ? `<div class="tsub">${h(e.refund_on)}</div>` : ''}</td>
    <td style="color:var(--nobid);font-weight:600">${h((e.alerts || []).join('; '))}</td></tr>`).join('')}</tbody></table>`;
}

function wsMoney(el, tid, s, t) {
  const items = (t.money || []).map((e) => ({...e, alerts: []}));
  el.innerHTML = `<div class="card flush"><div class="card-head" style="padding:14px 16px 0"><h2>EMD, fees and guarantees</h2><button class="btn primary sm" id="m-add">＋ Add payment</button></div>
    <p class="muted small" style="padding:0 16px">From the tender: EMD ${rs(t.emd)} · tender fee ${rs(t.doc_fee || t.tender_fee)}${t.msme_exemption && t.msme_exemption !== '-' ? ' · MSE exemption: ' + h(t.msme_exemption) : ''}. Entries are created automatically when the stage moves to Submitted, Won or Lost.</p>
    ${moneyTable(items, false)}</div>`;
  const reload = () => viewTender(tid, 'money');
  $('#m-add').addEventListener('click', () => moneyForm(tid, {type: 'EMD', status: 'Paid', amount: t.emd || ''}, reload));
  $$('tr[data-mi]', el).forEach((tr) => tr.addEventListener('click', () => moneyForm(tid, items[Number(tr.dataset.mi)], reload)));
}

async function viewMoney(params = {}) {
  const d = await api('/api/v2/money?' + new URLSearchParams({status: params.status || '', type: params.type || ''}));
  const T = d.totals;
  PAGE().innerHTML = `
    <div class="page-head"><div><h1>Money</h1><div class="muted">EMD, tender fees, bank guarantees and security deposits across all tenders</div></div>
      <a class="btn" href="/api/v2/money.xlsx">⬇ Tracker (Excel)</a></div>
    <div class="grid g4" style="margin-bottom:14px">
      <div class="card stat" data-st="Paid"><span class="n">${rs(T.blocked)}</span><span class="l">Blocked with clients</span></div>
      <div class="card stat" data-st="Refund due"><span class="n" style="color:var(--nobid)">${rs(T.refund_due)}</span><span class="l">Refund due</span></div>
      <div class="card stat" data-st="To pay"><span class="n">${rs(T.to_pay)}</span><span class="l">To pay</span></div>
      <div class="card stat" data-st=""><span class="n">${rs(T.fees_fy)}</span><span class="l">Fees paid this FY · ${T.alerts} alerts</span></div>
    </div>
    <div class="filters" style="margin-bottom:10px">
      <select id="mo-st"><option value="">Any status</option>${d.statuses.map((x) => `<option ${params.status === x ? 'selected' : ''}>${x}</option>`).join('')}</select>
      <select id="mo-ty"><option value="">Any type</option>${d.types.map((x) => `<option ${params.type === x ? 'selected' : ''}>${x}</option>`).join('')}</select></div>
    <div class="card flush">${moneyTable(d.items, true)}</div>
    ${!d.items.length ? '<div class="alert info" style="margin-top:12px">Nothing recorded yet. Payments are added on each tender\'s Money tab, and automatically when a tender moves to Submitted, Won or Lost.</div>' : ''}`;
  const q = (k, v) => go('#/money?' + new URLSearchParams({...params, [k]: v}));
  $$('[data-st]').forEach((c) => c.addEventListener('click', () => go('#/money' + (c.dataset.st ? '?status=' + encodeURIComponent(c.dataset.st) : ''))));
  $('#mo-st').addEventListener('change', (e) => q('status', e.target.value));
  $('#mo-ty').addEventListener('change', (e) => q('type', e.target.value));
  $$('tr[data-mi]').forEach((tr) => tr.addEventListener('click', () => { const e = d.items[Number(tr.dataset.mi)]; moneyForm(e.tid, e, () => viewMoney(params)); }));
}

// ── Tracker ───────────────────────────────────────────────────────────────────
let trSort = 'due';
async function viewTracker() {
  const d = await api('/api/v2/tracker');
  const key = {due: (r) => (r.days_left ?? 9999), due_desc: (r) => -(r.days_left ?? -9999), value: (r) => -r.value_cr, name: (r) => r.name.toLowerCase(), org: (r) => r.org.toLowerCase()}[trSort];
  d.columns.forEach((c) => c.items.sort((a, b) => (key(a) > key(b) ? 1 : key(a) < key(b) ? -1 : 0)));
  PAGE().innerHTML = `
    <div class="page-head"><div><h1>Tracker</h1><div class="muted">Tenders we are working on, by stage. Change a stage on the card or in the tender's Overview.</div></div>
      <div class="row"><label class="inline">Sort cards <select id="tr-sort">${[['due', 'Due date — soonest'], ['due_desc', 'Due date — latest'], ['value', 'Value — highest'], ['name', 'Name A–Z'], ['org', 'Authority A–Z']].map(([v, l]) => `<option value="${v}" ${trSort === v ? 'selected' : ''}>${l}</option>`).join('')}</select></label>
      <input id="tr-q" type="search" placeholder="Filter cards…" style="width:180px"><a class="btn" href="/skills/excel/bnb-tracker">⬇ BNB tracker (Excel)</a></div></div>
    <div class="board">${d.columns.map((c) => `<div class="col"><h3><span>${h(c.stage)}</span><span>${c.items.length}</span></h3>
      ${c.items.map((r) => `<div class="tcard" data-id="${h(r.id)}"><div class="tname">${h(r.name.slice(0, 110))}</div><div class="tsub">${h(r.org)}</div>
        <div class="row" style="margin-top:6px;justify-content:space-between">${vchip(r.verdict)}${due(r.days_left)}</div>
        <select class="mv" data-id="${h(r.id)}" style="margin-top:8px;width:100%;font-size:12px;padding:4px">${STAGES.map((s) => `<option ${s === r.status ? 'selected' : ''}>${s}</option>`).join('')}</select></div>`).join('') || '<div class="muted small">—</div>'}
    </div>`).join('')}</div>
    ${d.columns.every((c) => !c.items.length) ? '<div class="alert info" style="margin-top:14px">No tender is in progress. Open a tender and set its stage to “Analysed” to start tracking it here.</div>' : ''}`;
  $$('.tcard').forEach((c) => c.addEventListener('click', (e) => { if (!e.target.closest('select')) go('#/t/' + encodeURIComponent(c.dataset.id)); }));
  $('#tr-sort').addEventListener('change', (e) => { trSort = e.target.value; viewTracker(); });
  $('#tr-q').addEventListener('input', (e) => { const w = e.target.value.toLowerCase(); $$('.tcard').forEach((c) => { c.style.display = c.innerText.toLowerCase().includes(w) ? '' : 'none'; }); });
  $$('select.mv').forEach((s) => s.addEventListener('change', async () => {
    await api('/api/v2/tender/' + encodeURIComponent(s.dataset.id), {method: 'POST', json: {status: s.value}});
    toast('Moved to ' + s.value); viewTracker();
  }));
}

// ── Results ───────────────────────────────────────────────────────────────────
async function viewResults() {
  const d = await api('/api/v2/results');
  PAGE().innerHTML = `
    <div class="page-head"><div><h1>Results</h1><div class="muted">Submitted bids and their outcome</div></div></div>
    <div class="grid g4" style="margin-bottom:16px">
      <div class="card stat"><span class="n">${d.submitted}</span><span class="l">Submitted</span></div>
      <div class="card stat"><span class="n">${d.won}</span><span class="l">Won · ${cr(d.won_value_cr)}</span></div>
      <div class="card stat"><span class="n">${d.lost}</span><span class="l">Lost</span></div>
      <div class="card stat"><span class="n">${d.win_rate === null ? '—' : d.win_rate + '%'}</span><span class="l">Win rate (decided)</span></div>
    </div>
    <div class="card flush">${d.items.length ? `<table><thead><tr><th>Tender</th><th>Authority</th><th>Value</th><th>Due</th><th>Outcome</th></tr></thead><tbody>${d.items.map((r) => `
      <tr><td><a href="#/t/${encodeURIComponent(r.id)}" class="tname">${h(r.name)}</a><div class="tsub">${h(r.tender_no)} · T247 ${h(r.id)}</div></td><td>${h(r.org)}</td><td class="nowrap">${cr(r.value_cr)}</td><td class="nowrap">${h(r.deadline)}</td>
      <td><select class="oc" data-id="${h(r.id)}">${['Submitted', 'Under Evaluation', 'Won', 'Lost'].map((s) => `<option ${(r.outcome || r.status) === s ? 'selected' : ''}>${s}</option>`).join('')}</select></td></tr>`).join('')}</tbody></table>`
      : '<div class="empty">No bid has been marked Submitted yet. When you upload a bid, set the tender\'s stage to “Submitted” and record the result here.</div>'}</div>`;
  $$('select.oc').forEach((s) => s.addEventListener('change', async () => {
    const v = s.value, body = {status: v};
    if (v === 'Won' || v === 'Lost') { body.outcome = v; const c = prompt(v === 'Lost' ? 'Who won it? (optional)' : 'Order value in ₹ Cr (optional)'); if (c) body[v === 'Lost' ? 'outcome_competitor' : 'outcome_value'] = c; }
    await api('/api/v2/tender/' + encodeURIComponent(s.dataset.id), {method: 'POST', json: body});
    toast('Saved'); viewResults();
  }));
}

// ── Company ───────────────────────────────────────────────────────────────────
async function viewCompany() {
  const [p, vault, lh] = await Promise.all([api('/profile'), api('/vault/list').catch(() => ({files: []})), api('/letterhead/status').catch(() => ({}))]);
  const co = p.company || {}, fin = p.finance || {}, certs = p.certifications || {}, emp = p.employees || {};
  const sig = co.signatory || p.authorised_signatory || {};
  const coDocs = (vault.files || []).filter((f) => !String(f.category || '').startsWith('tender-'));
  const tby = fin.turnover_by_year || {};
  PAGE().innerHTML = `
    <div class="page-head"><div><h1>${h(co.name || 'Company')}</h1><div class="muted">One source of company facts used in every form, letter and check</div></div>
      <span class="muted small">Use ✎ Edit on any section · saved to Google Drive</span></div>
    ${(p.data_conflicts || []).length ? `<div class="card" style="margin-bottom:14px"><h2>Values to confirm</h2><p class="muted small">Fix the value in its section, then mark the line resolved.</p>${p.data_conflicts.map((x, i) => `<div class="alert row" style="justify-content:space-between"><span>${h(x)}</span><button class="btn sm" data-resolve="${i}">Resolved ✓</button></div>`).join('')}</div>` : ''}
    <div class="grid g2">
      <div class="card"><div class="card-head"><h2>Registration</h2><button class="btn sm" data-edit="reg">✎ Edit</button></div><dl class="kv">${[['Legal name', co.legal_name || co.name], ['Status', co.legal_status], ['Incorporated', co.incorporated], ['Years in operation', co.years_in_operation], ['CIN', co.cin], ['PAN', co.pan], ['GSTIN', co.gstin], ['Udyam', co.udyam], ['Address', co.address || co.registered_address], ['Phone', co.phone], ['Website', co.website], ['Signatory', [sig.name, sig.designation].filter(Boolean).join(', ')]].filter(([, v]) => v).map(([k, v]) => `<dt>${h(k)}</dt><dd>${h(typeof v === 'object' ? JSON.stringify(v) : v)}</dd>`).join('')}</dl></div>
      <div class="card"><div class="card-head"><h2>Finance</h2><button class="btn sm" data-edit="fin">✎ Edit</button></div>
        <table><thead><tr><th>Financial year</th><th class="right">Turnover (₹ Cr)</th></tr></thead><tbody>${Object.entries(tby).map(([y, v]) => `<tr><td>${h(y)}</td><td class="right">${h(v)}</td></tr>`).join('')}</tbody></table>
        <dl class="kv" style="margin-top:12px">${[['Average 2 yrs', fin.avg_turnover_last_2_fy], ['Average 3 yrs', fin.avg_turnover_last_3_fy], ['Average 5 yrs', fin.avg_turnover_last_5_fy], ['Net worth', fin.net_worth_cr ? fin.net_worth_cr + ' Cr' : ''], ['Note', fin.net_worth_confirm || fin.turnover_note]].filter(([, v]) => v).map(([k, v]) => `<dt>${h(k)}</dt><dd>${h(v)}</dd>`).join('')}</dl></div>
      <div class="card flush"><div class="card-head" style="padding:14px 16px 0"><h2>Certifications</h2><button class="btn sm" data-edit="cert">✎ Edit</button></div>
        <table><thead><tr><th>Certificate</th><th>Number</th><th>Valid to</th><th>Status</th></tr></thead><tbody>${Object.entries(certs).filter(([, c]) => c && typeof c === 'object').map(([k, c]) => `
          <tr><td>${h(c.standard || k.replace(/_/g, ' ').toUpperCase())}${c.level ? ' L' + h(c.level) : ''}</td><td>${h(c.cert_no || c.benchmark_id || c.number || '')}</td><td class="nowrap">${h(c.valid_to || '')}</td><td>${h(c.status || '')}${c.alert ? `<div class="tsub">${h(c.alert)}</div>` : ''}</td></tr>`).join('')}</tbody></table></div>
      <div class="card"><div class="card-head"><h2>People</h2><button class="btn sm" data-edit="emp">✎ Edit</button></div><dl class="kv">${[['On rolls', emp.total_confirmed], ['As on', emp.as_on], ['GIS staff', emp.gis_staff], ['IT / development', emp.it_dev_staff], ['Degree (category 1)', emp.category_1_degree], ['Technical (category 1)', emp.category_1_technical]].filter(([, v]) => v !== undefined && v !== '').map(([k, v]) => `<dt>${h(k)}</dt><dd>${h(v)}</dd>`).join('')}</dl></div>
    </div>
    <div class="card" style="margin-top:14px" id="exp-card"></div>
    ${(emp.roster || []).length ? `<div class="card flush" style="margin-top:14px"><div class="card-head" style="padding:14px 16px 0"><h2>Staff (${emp.roster.length}) <span class="muted small">— ${h(emp.roster_as_on || '')}</span></h2></div>
      <table><thead><tr><th>Name</th><th>Designation</th><th>Group</th><th>Qualification</th><th>Joined</th></tr></thead><tbody>${emp.roster.map((x) => `<tr><td><b>${h(x.name)}</b></td><td>${h(x.designation)}</td><td>${h(x.group || '')}</td><td>${h(x.qualification)}</td><td data-sort="${h((x.doj || '').replace(/^(\w{3})-(\d{4})$/, (a, mo, y) => y + String(['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'].indexOf(mo.toLowerCase()) + 1).padStart(2, '0')))}">${h(x.doj)}</td></tr>`).join('')}</tbody></table>
      ${(emp.left_nascent || []).length ? `<p class="muted small" style="padding:8px 16px">Left Nascent — never named or counted in bids: ${h(emp.left_nascent.join(', '))}</p>` : ''}</div>` : ''}
    <div class="card" style="margin-top:14px"><h2>Check an experience clause</h2>
      <p class="muted small">Paste the past-experience clause from any RFP — see at once which of our projects meet it and whether it is Met, Conditional or Not met.</p>
      <textarea id="xc-text" placeholder="e.g. The bidder should have completed at least 2 GIS projects of Rs 5 Cr each for Govt / ULB in the last 7 years"></textarea>
      <div class="row" style="margin-top:8px"><label class="inline">Tender value ₹ Cr (for % clauses) <input id="xc-cost" type="number" step="0.1" style="width:90px"></label><button class="btn primary" id="xc-go">Check</button></div>
      <div id="xc-out"></div></div>
    <div class="grid g2" style="margin-top:14px">
      <div class="card"><div class="card-head"><h2>Company documents</h2></div>
        ${coDocs.length ? `<ul class="list">${coDocs.slice().reverse().map((f) => `<li><span>📄 <a href="/vault/download/${h(f.id)}">${h(f.name)}</a><div class="tsub">${h(f.category)} · ${when(f.uploaded_at)}</div></span></li>`).join('')}</ul>` : '<div class="empty">No certificates or statements stored yet.</div>'}
        <div class="row" style="margin-top:10px"><select id="vc"><option value="certificate">Certificate</option><option value="financial">Financial</option><option value="work-order">Work order / completion</option><option value="general">Other</option></select><input type="file" id="vf"><button class="btn sm" id="vgo">Upload</button></div></div>
      <div class="card"><h2>Letterhead</h2><p>${lh.has_letterhead ? '✅ Letterhead on file — letters and the pre-bid letter use it.' : '⚠ No letterhead uploaded — letters use the plain header.'}</p>
        <div class="row"><input type="file" id="lf" accept=".docx"><button class="btn sm" id="lgo">Upload letterhead (.docx)</button></div></div>
    </div>`;
  wireCompanyEdit(p);
  renderExperience(p);
  $('#xc-go').addEventListener('click', async () => {
    try {
      const r = await api('/api/v2/experience/check', {method: 'POST', json: {text: $('#xc-text').value, est_cost_cr: $('#xc-cost').value}});
      const cls = {Met: 'info', Conditional: '', 'Not Met': 'bad'}[r.status] ?? '';
      $('#xc-out').innerHTML = `<div class="alert ${cls}" style="margin-top:10px"><b>${h(r.status)}</b> — ${h(r.remark)}</div>`;
    } catch (e) { toast(e.message, true); }
  });
  $('#vgo').addEventListener('click', async () => {
    const f = $('#vf').files[0]; if (!f) return toast('Choose a file', true);
    const fd = new FormData(); fd.append('file', f);
    await api('/vault/upload?category=' + encodeURIComponent($('#vc').value), {method: 'POST', body: fd}); toast('Stored'); viewCompany();
  });
  $('#lgo').addEventListener('click', async () => {
    const f = $('#lf').files[0]; if (!f) return toast('Choose the letterhead .docx', true);
    const fd = new FormData(); fd.append('file', f);
    await api('/letterhead/upload', {method: 'POST', body: fd}); toast('Letterhead saved'); viewCompany();
  });
}

// ── Past experience table (filter, sort, import) ─────────────────────────────
const xstate = {q: '', dom: '', status: '', min: '', sort: 'value', dir: 'desc'};
function renderExperience(p) {
  const all = (p.projects || []).map((x, i) => ({...x, _i: i}));
  const el = $('#exp-card');
  const domOf = (x) => `${x.name} ${x.domain || ''} ${(x.tags || []).join(' ')}`.toLowerCase();
  const yr = (x) => { const m = String(x.completion || x.go_live || x.fy || x.end || x.start || '').match(/20\d\d/g); return m ? Math.max(...m.map(Number)) : 0; };
  const draw = () => {
    let rows = all.filter((x) => (!xstate.q || `${x.name} ${x.client} ${x.state || ''}`.toLowerCase().includes(xstate.q.toLowerCase()))
      && (!xstate.dom || domOf(x).includes(xstate.dom)) && (!xstate.status || String(x.status || '').toLowerCase().includes(xstate.status))
      && (!xstate.min || Number(x.value_cr || 0) >= Number(xstate.min)));
    const key = {value: (x) => Number(x.value_cr || 0), name: (x) => String(x.name).toLowerCase(), client: (x) => String(x.client || '').toLowerCase(), year: yr, state: (x) => String(x.state || '')}[xstate.sort];
    rows.sort((a, b) => (key(a) > key(b) ? 1 : key(a) < key(b) ? -1 : 0) * (xstate.dir === 'desc' ? -1 : 1));
    const th = (k, l) => `<th class="sortable${xstate.sort === k ? ' on' : ''}" data-xs="${k}">${l}${xstate.sort === k ? (xstate.dir === 'desc' ? ' ▼' : ' ▲') : ''}</th>`;
    const tot = rows.reduce((a, x) => a + Number(x.value_cr || 0), 0);
    const imp = p.project_register_imported;
    el.innerHTML = `<div class="card-head"><h2>Past experience (${rows.length} of ${all.length} · ${cr(tot)})</h2>
        <div class="row"><button class="btn sm" data-edit="proj">✎ Edit</button><label class="btn sm">⬆ Import project register (Excel)<input type="file" id="reg-f" accept=".xlsx,.csv" hidden></label></div></div>
      ${imp ? `<p class="muted small">Register imported ${h(imp.on)} from ${h(imp.file)} — ${h(imp.added)} added, ${h(imp.merged)} matched existing. Imported rows are marked “verify” until their values are checked against the work order.</p>` : '<div class="alert info">Only the detailed projects are on record. Import your project register Excel (e.g. Nascent_Project_Document_Register.xlsx) so every eligibility check can use all past projects.</div>'}
      <div class="filters" style="margin-bottom:8px"><input id="x-q" placeholder="Search project, client, state" value="${h(xstate.q)}" style="width:220px">
        <select id="x-dom"><option value="">Any kind</option>${[['gis', 'GIS'], ['erp', 'ERP'], ['portal', 'Portal / website'], ['web', 'Web app'], ['mobile', 'Mobile'], ['survey', 'Survey'], ['social', 'Social media'], ['data center', 'Data centre'], ['smart city', 'Smart city'], ['development plan', 'Dev. plan']].map(([v, l]) => `<option value="${v}" ${xstate.dom === v ? 'selected' : ''}>${l}</option>`).join('')}</select>
        <select id="x-st"><option value="">Any status</option>${[['complet', 'Completed'], ['go-live', 'Go-live / O&M'], ['going', 'Ongoing']].map(([v, l]) => `<option value="${v}" ${xstate.status === v ? 'selected' : ''}>${l}</option>`).join('')}</select>
        <label class="inline">Min ₹ Cr <input id="x-min" type="number" step="0.1" value="${h(xstate.min)}" style="width:80px"></label></div>
      <div style="overflow-x:auto;max-height:560px;overflow-y:auto"><table><thead><tr>${th('name', 'Project')}${th('client', 'Client')}${th('state', 'State')}<th>Role</th>${th('value', '₹ Cr')}${th('year', 'Year')}<th>Status</th></tr></thead><tbody>${rows.map((x) => `
        <tr><td><div class="tname">${h(x.name)}</div><div class="tsub">${h(x.domain || (x.tags || []).join(', '))}${x.verify || x.value_confirm ? ' · <span style="color:var(--cond)">verify</span>' : ''}${x.work_order ? ' · WO on file' : ''}</div></td>
        <td>${h(x.client && x.client !== x.name ? x.client : '')}</td><td>${h(x.state || '')}</td><td>${h(x.role || 'Solo')}</td>
        <td class="right">${h(x.value_cr ?? '')}</td><td>${yr(x) || h(x.fy || '')}</td><td>${h(x.status || '')}</td></tr>`).join('')}</tbody></table></div>`;
    $('#x-q').addEventListener('change', (e) => { xstate.q = e.target.value; draw(); });
    $('#x-dom').addEventListener('change', (e) => { xstate.dom = e.target.value; draw(); });
    $('#x-st').addEventListener('change', (e) => { xstate.status = e.target.value; draw(); });
    $('#x-min').addEventListener('change', (e) => { xstate.min = e.target.value; draw(); });
    $$('[data-xs]', el).forEach((t) => t.addEventListener('click', () => { const k = t.dataset.xs; xstate.dir = xstate.sort === k ? (xstate.dir === 'asc' ? 'desc' : 'asc') : (k === 'value' || k === 'year' ? 'desc' : 'asc'); xstate.sort = k; draw(); }));
    $('[data-edit=proj]', el).addEventListener('click', () => wireCompanyEdit.editors.proj());
    $('#reg-f').addEventListener('change', async (e) => {
      const f = e.target.files[0]; if (!f) return;
      const fd = new FormData(); fd.append('file', f);
      try { const r = await api('/api/v2/profile/import-projects', {method: 'POST', body: fd}); toast(`${r.added} projects added, ${r.merged} matched existing — ${r.total} on record`); viewCompany(); }
      catch (x) { toast(x.message, true); }
    });
  };
  draw();
}

// ── Company editing ───────────────────────────────────────────────────────────
async function saveProfile(patch, m) {
  try {
    const r = await api('/api/v2/profile', {method: 'POST', json: patch});
    toast(r.drive ? 'Saved (and backed up to Drive)' : 'Saved');
    m && m.close(); viewCompany();
  } catch (e) { toast(e.message, true); }
}

function fieldsForm(title, rows, onSave) {
  const m = modal(`<h2>${h(title)}</h2><div class="grid g2">${rows.map(([k, l, v]) => `<label>${h(l)}<input data-k="${h(k)}" value="${h(v ?? '')}"></label>`).join('')}</div>
    <div class="row" style="justify-content:flex-end;margin-top:14px"><button class="btn" data-close>Cancel</button><button class="btn primary" id="fsave">Save</button></div>`);
  $('#fsave', m.el).addEventListener('click', () => {
    const out = {}; $$('input[data-k]', m.el).forEach((i) => { out[i.dataset.k] = i.value.trim(); }); onSave(out, m);
  });
}

const numOr = (v) => (v !== '' && !isNaN(Number(v)) ? Number(v) : v);

function wireCompanyEdit(p) {
  const co = p.company || {}, fin = p.finance || {}, certs = p.certifications || {}, emp = p.employees || {};
  $$('[data-resolve]').forEach((b) => b.addEventListener('click', () => {
    const left = (p.data_conflicts || []).filter((_, i) => i !== Number(b.dataset.resolve));
    saveProfile({data_conflicts: left});
  }));
  const ed = {
    reg() {
      const sig = co.signatory || {};
      fieldsForm('Registration', [['legal_name', 'Legal name', co.legal_name], ['legal_status', 'Status', co.legal_status], ['incorporated', 'Incorporated', co.incorporated],
        ['cin', 'CIN', co.cin], ['pan', 'PAN', co.pan], ['gstin', 'GSTIN', co.gstin], ['udyam', 'Udyam', co.udyam], ['address', 'Address', co.address],
        ['phone', 'Phone', co.phone], ['email', 'E-mail', co.email], ['tender_email', 'Tender e-mail', co.tender_email], ['website', 'Website', co.website],
        ['sig_name', 'Signatory name', sig.name], ['sig_desig', 'Signatory designation', sig.designation]],
      (o, m) => { const {sig_name, sig_desig, ...rest} = o; saveProfile({company: {...rest, signatory: {...sig, name: sig_name, designation: sig_desig}}}, m); });
    },
    fin() {
      const tby = fin.turnover_by_year || {};
      const m = modal(`<h2>Finance</h2><p class="muted small">Turnover in ₹ Cr. Averages are worked out again when you save.</p>
        <table><thead><tr><th>Financial year</th><th>Turnover (₹ Cr)</th><th></th></tr></thead><tbody id="ty">${Object.entries(tby).map(([y, v]) => `<tr><td><input value="${h(y)}" data-y></td><td><input value="${h(v)}" data-v></td><td><button class="btn sm" data-rm>✕</button></td></tr>`).join('')}</tbody></table>
        <button class="btn sm" id="addy" style="margin-top:8px">＋ Add year</button>
        <div class="grid g2" style="margin-top:12px"><label>Net worth (₹ Cr)<input id="nw" value="${h(fin.net_worth_cr ?? '')}"></label><label>Note on net worth<input id="nwn" value="${h(fin.net_worth_confirm || '')}"></label></div>
        <div class="row" style="justify-content:flex-end;margin-top:14px"><button class="btn" data-close>Cancel</button><button class="btn primary" id="fsave">Save</button></div>`);
      const wireRm = () => $$('[data-rm]', m.el).forEach((b) => { b.onclick = () => b.closest('tr').remove(); });
      wireRm();
      $('#addy', m.el).addEventListener('click', () => { $('#ty', m.el).insertAdjacentHTML('beforeend', '<tr><td><input data-y placeholder="2025-26"></td><td><input data-v></td><td><button class="btn sm" data-rm>✕</button></td></tr>'); wireRm(); });
      $('#fsave', m.el).addEventListener('click', () => {
        const t = {}; $$('#ty tr', m.el).forEach((tr) => { const y = $('[data-y]', tr).value.trim(), v = $('[data-v]', tr).value.trim(); if (y && v) t[y] = numOr(v); });
        saveProfile({finance: {turnover_by_year: t, net_worth_cr: numOr($('#nw', m.el).value.trim()), net_worth_confirm: $('#nwn', m.el).value.trim()}}, m);
      });
    },
    cert() {
      const keys = Object.keys(certs).filter((k) => certs[k] && typeof certs[k] === 'object');
      const m = modal(`<h2>Certifications</h2><table><thead><tr><th>Certificate</th><th>Number</th><th>Valid from</th><th>Valid to</th><th>Status</th></tr></thead><tbody>${keys.map((k) => { const c = certs[k]; return `
        <tr data-c="${h(k)}"><td>${h(c.standard || k.replace(/_/g, ' ').toUpperCase())}</td><td><input data-f="${c.cert_no !== undefined || !c.benchmark_id ? 'cert_no' : 'benchmark_id'}" value="${h(c.cert_no ?? c.benchmark_id ?? '')}"></td>
        <td><input data-f="valid_from" value="${h(c.valid_from || '')}"></td><td><input data-f="valid_to" value="${h(c.valid_to || '')}"></td>
        <td><select data-f="status">${['ACTIVE', 'EXPIRED', 'APPLIED', 'NOT HELD'].map((x) => `<option ${String(c.status || '').toUpperCase() === x ? 'selected' : ''}>${x}</option>`).join('')}</select></td></tr>`; }).join('')}</tbody></table>
        <div class="row" style="justify-content:flex-end;margin-top:14px"><button class="btn" data-close>Cancel</button><button class="btn primary" id="fsave">Save</button></div>`);
      m.el.style.width = 'min(900px, 96vw)';
      $('#fsave', m.el).addEventListener('click', () => {
        const out = {}; $$('tr[data-c]', m.el).forEach((tr) => { out[tr.dataset.c] = {}; $$('[data-f]', tr).forEach((i) => { out[tr.dataset.c][i.dataset.f] = i.value.trim(); }); });
        saveProfile({certifications: out}, m);
      });
    },
    emp() {
      fieldsForm('People', [['total_confirmed', 'On rolls', emp.total_confirmed], ['as_on', 'As on', emp.as_on], ['gis_staff', 'GIS staff', emp.gis_staff], ['it_dev_staff', 'IT / development', emp.it_dev_staff],
        ['category_1_degree', 'Degree (category 1)', emp.category_1_degree], ['category_1_technical', 'Technical (category 1)', emp.category_1_technical]],
      (o, m) => { Object.keys(o).forEach((k) => { if (k !== 'as_on') o[k] = numOr(o[k]); }); saveProfile({employees: o}, m); });
    },
    proj() {
      const list = (p.projects || []).map((x) => ({...x}));
      const row = (x, i) => `<tr data-i="${i}"><td><input data-f="name" value="${h(x.name || '')}"></td><td><input data-f="client" value="${h(x.client || '')}"></td><td><input data-f="state" value="${h(x.state || '')}" style="width:110px"></td>
        <td><select data-f="role">${['Solo', 'Lead Bidder', 'Consortium Member', 'Sub-contractor'].map((r) => `<option ${x.role === r ? 'selected' : ''}>${r}</option>`).join('')}</select></td>
        <td><input data-f="value_cr" value="${h(x.value_cr ?? '')}" style="width:80px"></td><td><select data-f="status">${['Completed', 'Ongoing'].map((r) => `<option ${x.status === r ? 'selected' : ''}>${r}</option>`).join('')}</select></td>
        <td><input data-f="tags" value="${h((x.tags || []).join(', '))}"></td><td><button class="btn sm" data-rm>✕</button></td></tr>`;
      const m = modal(`<h2>Past experience</h2><p class="muted small">Other details stored with each project (work order, dates, scope) are kept as they are.</p>
        <div style="overflow-x:auto"><table><thead><tr><th>Project</th><th>Client</th><th>State</th><th>Role</th><th>₹ Cr</th><th>Status</th><th>Tags</th><th></th></tr></thead><tbody id="pj">${list.map(row).join('')}</tbody></table></div>
        <button class="btn sm" id="addp" style="margin-top:8px">＋ Add project</button>
        <div class="row" style="justify-content:flex-end;margin-top:14px"><button class="btn" data-close>Cancel</button><button class="btn primary" id="fsave">Save</button></div>`);
      m.el.style.width = 'min(1200px, 97vw)';
      const wireRm = () => $$('[data-rm]', m.el).forEach((b) => { b.onclick = () => b.closest('tr').remove(); });
      wireRm();
      $('#addp', m.el).addEventListener('click', () => { list.push({}); $('#pj', m.el).insertAdjacentHTML('beforeend', row({}, list.length - 1)); wireRm(); });
      $('#fsave', m.el).addEventListener('click', () => {
        const out = $$('#pj tr', m.el).map((tr) => {
          const x = {...list[Number(tr.dataset.i)]};
          $$('[data-f]', tr).forEach((i) => { const v = i.value.trim(); x[i.dataset.f] = i.dataset.f === 'tags' ? v.split(',').map((t) => t.trim()).filter(Boolean) : i.dataset.f === 'value_cr' ? numOr(v) : v; });
          return x;
        }).filter((x) => x.name);
        saveProfile({projects: out}, m);
      });
    },
  };
  wireCompanyEdit.editors = ed;
  $$('[data-edit]').forEach((b) => { if (!b.closest('#exp-card')) b.addEventListener('click', () => ed[b.dataset.edit]()); });
}

// ── Settings ──────────────────────────────────────────────────────────────────
async function viewSettings() {
  const s = await api('/api/v2/settings');
  PAGE().innerHTML = `
    <div class="page-head"><div><h1>Settings</h1></div></div>
    <div class="grid g2">
      <div class="card"><h2>AI (Gemini, free tier)</h2>
        <dl class="kv"><dt>Keys configured</dt><dd>${s.ai.keys.length ? s.ai.keys.map((k) => `${h(k.preview)}${k.cooling ? ' <span class="chip v-CONDITIONAL">resting</span>' : ''}`).join('<br>') : '<b class="err">none</b>'}</dd>
          <dt>Model order</dt><dd>${h(s.ai.models.join(' → '))}</dd>
          <dt>Thinking</dt><dd>${h(s.ai.thinking)} (lower = fewer tokens)</dd>
          <dt>Used today</dt><dd>${(s.ai.usage.today.input + s.ai.usage.today.output + s.ai.usage.today.thinking).toLocaleString('en-IN')} tokens in ${s.ai.usage.today.calls} calls
            <div class="tsub">input ${s.ai.usage.today.input.toLocaleString('en-IN')} · output ${s.ai.usage.today.output.toLocaleString('en-IN')} · thinking ${s.ai.usage.today.thinking.toLocaleString('en-IN')}</div>
            ${Object.keys(s.ai.usage.today.by_task || {}).length ? `<div class="tsub">by task: ${Object.entries(s.ai.usage.today.by_task).map(([k, v]) => `${h(k)} ${Number(v).toLocaleString('en-IN')}`).join(' · ')}</div>` : ''}</dd></dl>
        ${s.ai.usage.days.length ? `<h3 style="margin-top:12px">Last 14 days (tokens)</h3>${bars(s.ai.usage.days.map((x) => [x.day.slice(5), x.input + x.output + x.thinking]), {fmt: (v) => Number(v).toLocaleString('en-IN')})}` : ''}
        <label style="margin-top:12px">Add Gemini keys (one per line — replaces keys saved here; keys set on Render stay)<textarea id="keys" placeholder="AIza…"></textarea></label>
        <div class="row" style="margin-top:10px"><button class="btn primary" id="ksave">Save keys</button><button class="btn" id="ktest">Test AI</button><span id="kres" class="small"></span></div>
        <p class="muted small">Free keys: aistudio.google.com → Get API key. Two or three keys from different Google accounts avoid “busy” errors.</p></div>
      <div class="card"><h2>Storage & access</h2>
        <dl class="kv"><dt>Google Drive backup</dt><dd>${s.drive ? '✅ connected — settings, documents and activity survive restarts' : '⚠ not connected — set GDRIVE_CREDENTIALS and GDRIVE_FOLDER_ID on Render'}</dd>
          <dt>Team password</dt><dd>${s.login ? '✅ on' : 'off — anyone with the link can open the app. To switch it on later, set TEAM_PASSWORD on Render.'}</dd>
          <dt>Your name</dt><dd>${h(s.user)}</dd><dt>Version</dt><dd>${h(s.version)}</dd></dl>
        <div class="row" style="margin-top:12px"><a class="btn" href="/classic">Open old screens</a><a class="btn" href="/diagnose" target="_blank">System check</a></div></div>
    </div>`;
  $('#ksave').addEventListener('click', async () => {
    const keys = $('#keys').value.split(/\s+/).map((k) => k.trim()).filter((k) => k.length > 20);
    if (!keys.length) return toast('Paste at least one key', true);
    try { const r = await api('/api/v2/settings/keys', {method: 'POST', json: {keys}}); toast(`${r.count} key(s) saved`); viewSettings(); }
    catch (x) { toast(x.message, true); }
  });
  $('#ktest').addEventListener('click', async (e) => {
    e.target.disabled = true; $('#kres').textContent = 'Testing…';
    try { const r = await api('/test-ai'); $('#kres').innerHTML = r.status === 'success' ? '<span style="color:var(--bid)">✅ AI is answering</span>' : `<span class="err">${h(r.error || r.message || 'failed')}</span>`; }
    catch (x) { $('#kres').innerHTML = `<span class="err">${h(x.message)}</span>`; }
    e.target.disabled = false;
  });
}

// ── router ────────────────────────────────────────────────────────────────────
async function route() {
  const raw = location.hash.replace(/^#\/?/, '') || 'today';
  const [path, query] = raw.split('?');
  const parts = path.split('/').map(decodeURIComponent);
  const params = Object.fromEntries(new URLSearchParams(query || ''));
  const name = parts[0] === 't' ? 'tenders' : parts[0];
  $$('#nav a').forEach((a) => a.classList.toggle('on', a.dataset.r === name));
  PAGE().innerHTML = '<div class="empty">Loading…</div>';
  try {
    if (parts[0] === 't' && parts[1]) return await viewTender(parts[1], parts[2]);
    const views = {today: viewToday, tracker: viewTracker, results: viewResults, company: viewCompany, settings: viewSettings};
    if (name === 'dashboard') return await viewDashboard(params);
    if (name === 'calendar') return await viewCalendar(params);
    if (name === 'money') return await viewMoney(params);
    if (name === 'tenders') {
      const p = {q: params.q || tstate.q};
      ['verdict', 'status', 'due', 'state'].forEach((k) => { if (params[k] !== undefined) p[k] = params[k]; });
      if (params.archived !== undefined) p.archived = Number(params.archived);
      if (Object.keys(params).length) Object.assign(p, {page: 1});
      return await viewTenders(p);
    }
    await (views[name] || viewToday)();
  } catch (e) {
    PAGE().innerHTML = `<div class="alert bad">${h(e.message)}</div>`;
  }
}

window.addEventListener('hashchange', () => { $('#modal-root').innerHTML = ''; route(); });
new MutationObserver(() => enhanceTables(PAGE())).observe(document.getElementById('page'), {childList: true, subtree: true});
$('#qform').addEventListener('submit', (e) => { e.preventDefault(); tstate.q = $('#q').value.trim(); if (location.hash.startsWith('#/tenders')) viewTenders({q: tstate.q}); else go('#/tenders'); });
$('#btn-analyse').addEventListener('click', () => openAnalyse(''));
$('#btn-import').addEventListener('click', openImport);
$('#logout').addEventListener('click', async (e) => { e.preventDefault(); await fetch('/api/v2/logout', {method: 'POST'}); location.href = '/login'; });
api('/api/v2/me').then((m) => {
  if (!m.name || m.name === 'Team') { $('#who').innerHTML = '<a href="/login">Set your name</a>'; $('#logout').style.display = 'none'; }
  else $('#who').textContent = (m.login_required ? 'Signed in: ' : 'You: ') + m.name;
  if (!m.login_required) $('#logout').textContent = 'Change name';
}).catch(() => {});
// ── Assistant ─────────────────────────────────────────────────────────────────
(function assistant() {
  const box = $('#ask'), fab = $('#ask-fab'), log = $('#ask-log');
  const md = (t) => h(t).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>');
  fab.addEventListener('click', () => {
    box.hidden = false; fab.hidden = true; $('#ask-in').focus();
    api('/api/mode').then((m) => { $('#ask-mode').textContent = m.offline_mode ? '· quick answers (no AI key)' : '· AI'; }).catch(() => {});
  });
  $('#ask-x').addEventListener('click', () => { box.hidden = true; fab.hidden = false; });
  $('#ask-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const q = $('#ask-in').value.trim(); if (!q) return;
    $('#ask-in').value = '';
    log.insertAdjacentHTML('beforeend', `<div class="me">${h(q)}</div><div class="ai muted">…</div>`);
    const out = log.lastElementChild; log.scrollTop = log.scrollHeight;
    try {
      const r = await api('/chat', {method: 'POST', json: {message: q}});
      out.classList.remove('muted');
      out.innerHTML = md(r.response || r.reply || 'No answer.') + (r.action_result ? `<div class="tsub">✓ ${h(r.action_result)}</div>` : '');
    } catch (x) { out.textContent = 'Error: ' + x.message; }
    log.scrollTop = log.scrollHeight;
  });
})();

route();
