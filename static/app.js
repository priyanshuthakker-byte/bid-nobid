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
    <h2>Import tender list (Excel)</h2>
    <p class="muted small">A Tender247 export or any sheet with tender no., name, authority, value and due date. Existing tenders are updated, new ones are added and screened.</p>
    <input type="file" id="xf" accept=".xlsx,.xls">
    <div id="xres" style="margin-top:10px"></div>
    <div class="row" style="justify-content:flex-end;margin-top:14px"><button class="btn" data-close>Close</button><button class="btn primary" id="xgo">Import</button></div>`);
  $('#xgo', m.el).addEventListener('click', async () => {
    const f = $('#xf', m.el).files[0];
    if (!f) return toast('Choose an Excel file', true);
    const b = $('#xgo', m.el); b.disabled = true; b.textContent = 'Importing…';
    try {
      const fd = new FormData(); fd.append('file', f);
      const r = await api('/import-excel', {method: 'POST', body: fd});
      $('#xres', m.el).innerHTML = `<div class="alert info">Imported ${h(r.total)} rows · ${h(r.added)} new · ${h(r.updated)} updated</div>`;
      b.textContent = 'Done';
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
    } catch (e) { $('#xres', m.el).innerHTML = `<div class="alert bad">${h(e.message)}</div>`; b.disabled = false; b.textContent = 'Import'; }
  });
}

// ── Today ─────────────────────────────────────────────────────────────────────
async function viewToday() {
  const d = await api('/api/v2/today');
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
const tstate = {q: '', verdict: '', status: '', archived: 0, sort: 'deadline', page: 1, due: ''};
async function viewTenders(params) {
  Object.assign(tstate, {page: 1}, params);
  const qs = new URLSearchParams({q: tstate.q, verdict: tstate.verdict, status: tstate.status, archived: tstate.archived, sort: tstate.sort, page: tstate.page, size: 50, due: tstate.due === '' ? -1 : tstate.due});
  const d = await api('/api/v2/tenders?' + qs);
  const items = d.items;
  const seg = (key, opts) => `<div class="seg" data-key="${key}">${opts.map(([v, l]) => `<button data-v="${h(v)}" class="${String(tstate[key]) === String(v) ? 'on' : ''}">${h(l)}</button>`).join('')}</div>`;
  PAGE().innerHTML = `
    <div class="page-head"><div><h1>Tenders</h1><div class="muted">${d.total} ${tstate.archived === 2 ? 'archived' : tstate.archived ? 'in total' : 'live'} · closed tenders are archived automatically</div></div>
      <div class="row"><a class="btn" href="/skills/excel/register">⬇ Tender register (Excel)</a></div></div>
    <div class="filters" style="margin-bottom:12px">
      ${seg('verdict', [['', 'All verdicts'], ['BID', 'BID'], ['CONDITIONAL', 'Conditional'], ['REVIEW', 'Review'], ['NO-BID', 'No-bid']])}
      ${seg('archived', [[0, 'Live'], [2, 'Archived'], [1, 'All']])}
      <select id="tstatus"><option value="">Any stage</option>${STAGES.map((s) => `<option ${tstate.status === s ? 'selected' : ''}>${s}</option>`).join('')}</select>
      <select id="tsort">${[['deadline', 'Sort: due date'], ['value', 'Sort: value'], ['verdict', 'Sort: verdict'], ['org', 'Sort: authority']].map(([v, l]) => `<option value="${v}" ${tstate.sort === v ? 'selected' : ''}>${l}</option>`).join('')}</select>
      ${tstate.q ? `<span class="chip gray">“${h(tstate.q)}” <button class="btn link" id="clearq">✕</button></span>` : ''}
      ${tstate.due ? `<span class="chip gray">due ≤ ${h(tstate.due)} days <button class="btn link" id="cleardue">✕</button></span>` : ''}
    </div>
    <div class="card flush">${tenderRows(items)}
      <div class="pager"><span class="muted small">Page ${d.page} of ${d.pages}</span>
        <button class="btn sm" id="prev" ${d.page <= 1 ? 'disabled' : ''}>‹ Prev</button><button class="btn sm" id="next" ${d.page >= d.pages ? 'disabled' : ''}>Next ›</button></div></div>`;
  $$('.seg').forEach((s) => $$('button', s).forEach((b) => b.addEventListener('click', () => viewTenders({[s.dataset.key]: s.dataset.key === 'archived' ? Number(b.dataset.v) : b.dataset.v}))));
  $('#tstatus').addEventListener('change', (e) => viewTenders({status: e.target.value}));
  $('#tsort').addEventListener('change', (e) => viewTenders({sort: e.target.value}));
  $('#clearq') && $('#clearq').addEventListener('click', () => { $('#q').value = ''; viewTenders({q: ''}); });
  $('#cleardue') && $('#cleardue').addEventListener('click', () => viewTenders({due: ''}));
  $('#prev').addEventListener('click', () => { tstate.page--; viewTenders({page: tstate.page}); });
  $('#next').addEventListener('click', () => { tstate.page++; viewTenders({page: tstate.page}); });
  wireRows(PAGE());
}

// ── Tender workspace ──────────────────────────────────────────────────────────
const WTABS = [['overview', 'Overview'], ['docs', 'Documents'], ['bnb', 'Bid/No-Bid'], ['prebid', 'Pre-bid'], ['forms', 'Forms & Proposal'], ['check', 'Final Check'], ['activity', 'Activity']];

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
  const fn = {overview: wsOverview, docs: wsDocs, bnb: wsBnb, prebid: wsPrebid, forms: wsForms, check: wsCheck, activity: wsActivity}[tab] || wsOverview;
  fn(body, tid, s, t, d);
}

const needText = (d, tid) => d.has_text ? '' : `<div class="alert">The full RFP text is not saved for this tender yet, so documents are built from the summary only. <button class="btn sm" data-analyse="${h(tid)}">Upload & analyse RFP</button></div>`;
function wireAnalyse(el) { $$('[data-analyse]', el).forEach((b) => b.addEventListener('click', () => openAnalyse(b.dataset.analyse))); }

function wsOverview(el, tid, s, t, d) {
  const kv = [['Tender no.', s.tender_no], ['Authority', s.org], ['Location', t.location || s.state], ['Estimated value', cr(s.value_cr)],
    ['EMD', t.emd], ['Tender fee', t.tender_fee || t.doc_fee], ['MSME exemption', t.msme_exemption || t.msme_exempt],
    ['Bid due', s.deadline], ['Pre-bid', s.prebid_date || t.prebid_meeting], ['Contract period', t.contract_period],
    ['Turnover asked', t.turnover_required], ['Experience asked', t.past_exp_required || t.experience_years], ['Evaluation', t.evaluation_method],
    ['Source', t.source]].filter(([, v]) => v && v !== '-' && v !== '—');
  const ov = t.overall_verdict || {};
  el.innerHTML = `
    ${needText(d, tid)}
    <div class="grid g2">
      <div class="card"><h2>Key facts</h2><dl class="kv">${kv.map(([k, v]) => `<dt>${h(k)}</dt><dd>${h(v)}</dd>`).join('')}</dl></div>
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

// ── Tracker ───────────────────────────────────────────────────────────────────
async function viewTracker() {
  const d = await api('/api/v2/tracker');
  PAGE().innerHTML = `
    <div class="page-head"><div><h1>Tracker</h1><div class="muted">Tenders we are working on, by stage. Change a stage on the card or in the tender's Overview.</div></div>
      <a class="btn" href="/skills/excel/bnb-tracker">⬇ BNB tracker (Excel)</a></div>
    <div class="board">${d.columns.map((c) => `<div class="col"><h3><span>${h(c.stage)}</span><span>${c.items.length}</span></h3>
      ${c.items.map((r) => `<div class="tcard" data-id="${h(r.id)}"><div class="tname">${h(r.name.slice(0, 110))}</div><div class="tsub">${h(r.org)}</div>
        <div class="row" style="margin-top:6px;justify-content:space-between">${vchip(r.verdict)}${due(r.days_left)}</div>
        <select class="mv" data-id="${h(r.id)}" style="margin-top:8px;width:100%;font-size:12px;padding:4px">${STAGES.map((s) => `<option ${s === r.status ? 'selected' : ''}>${s}</option>`).join('')}</select></div>`).join('') || '<div class="muted small">—</div>'}
    </div>`).join('')}</div>
    ${d.columns.every((c) => !c.items.length) ? '<div class="alert info" style="margin-top:14px">No tender is in progress. Open a tender and set its stage to “Analysed” to start tracking it here.</div>' : ''}`;
  $$('.tcard').forEach((c) => c.addEventListener('click', (e) => { if (!e.target.closest('select')) go('#/t/' + encodeURIComponent(c.dataset.id)); }));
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
    <div class="card flush" style="margin-top:14px"><div class="card-head" style="padding:14px 16px 0"><h2>Past experience (${(p.projects || []).length})</h2><button class="btn sm" data-edit="proj">✎ Edit</button></div>
      <table><thead><tr><th>Project</th><th>Client</th><th>State</th><th>Role</th><th class="right">Value (₹ Cr)</th><th>Status</th></tr></thead><tbody>${(p.projects || []).map((x) => `
        <tr><td><div class="tname">${h(x.name)}</div><div class="tsub">${h((x.tags || []).join(', '))}</div></td><td>${h(x.client)}</td><td>${h(x.state)}</td><td>${h(x.role)}</td><td class="right">${h(x.value_cr ?? '')}${x.value_confirm ? `<div class="tsub">${h(x.value_confirm)}</div>` : ''}</td><td>${h(x.status)}</td></tr>`).join('')}</tbody></table></div>
    <div class="grid g2" style="margin-top:14px">
      <div class="card"><div class="card-head"><h2>Company documents</h2></div>
        ${coDocs.length ? `<ul class="list">${coDocs.slice().reverse().map((f) => `<li><span>📄 <a href="/vault/download/${h(f.id)}">${h(f.name)}</a><div class="tsub">${h(f.category)} · ${when(f.uploaded_at)}</div></span></li>`).join('')}</ul>` : '<div class="empty">No certificates or statements stored yet.</div>'}
        <div class="row" style="margin-top:10px"><select id="vc"><option value="certificate">Certificate</option><option value="financial">Financial</option><option value="work-order">Work order / completion</option><option value="general">Other</option></select><input type="file" id="vf"><button class="btn sm" id="vgo">Upload</button></div></div>
      <div class="card"><h2>Letterhead</h2><p>${lh.has_letterhead ? '✅ Letterhead on file — letters and the pre-bid letter use it.' : '⚠ No letterhead uploaded — letters use the plain header.'}</p>
        <div class="row"><input type="file" id="lf" accept=".docx"><button class="btn sm" id="lgo">Upload letterhead (.docx)</button></div></div>
    </div>`;
  wireCompanyEdit(p);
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
  $$('[data-edit]').forEach((b) => b.addEventListener('click', () => ed[b.dataset.edit]()));
}

// ── Settings ──────────────────────────────────────────────────────────────────
async function viewSettings() {
  const s = await api('/api/v2/settings');
  PAGE().innerHTML = `
    <div class="page-head"><div><h1>Settings</h1></div></div>
    <div class="grid g2">
      <div class="card"><h2>AI (Gemini, free tier)</h2>
        <dl class="kv"><dt>Keys configured</dt><dd>${s.ai.keys.length ? s.ai.keys.map((k) => `${h(k.preview)}${k.cooling ? ' <span class="chip v-CONDITIONAL">resting</span>' : ''}`).join('<br>') : '<b class="err">none</b>'}</dd>
          <dt>Model order</dt><dd>${h(s.ai.models.join(' → '))}</dd></dl>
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
    if (name === 'tenders') return await viewTenders({verdict: params.verdict || '', status: params.status || '', due: params.due || '', q: params.q || tstate.q});
    await (views[name] || viewToday)();
  } catch (e) {
    PAGE().innerHTML = `<div class="alert bad">${h(e.message)}</div>`;
  }
}

window.addEventListener('hashchange', route);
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
