// CraftPath guided planner. All item and plan decisions come from the server.
// Crafts are saved in this browser only (localStorage). The server keeps none.
import {families, familyFor, equipmentIcon, tradeUrl, libraryNav, tierFloorAllows} from './ui-common.js';
const $ = selector => document.querySelector(selector);
const esc = value => String(value ?? '').replace(/[&<>"']/g, char =>
  ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[char]));
const icons = {
  paste: 'M9 5H5v16h14V5h-4M9 3h6v4H9zM8 12h8m-8 4h6',
  build: 'M2 9h20l-3 4h-5l1 4 3 2H6l3-2 1-4H7L2 9zm11-4 3-3m1 4 4-1M9 5 7 3',
  compare: 'M12 3v17M7 21h10M3 7l18-2M5 7l-4 9q4 4 8 0L5 7zm14-2-4 9q4 4 8 0l-4-9z',
  next: 'M4 12h16m-6-6 6 6-6 6', back: 'M20 12H4m6 6-6-6 6-6',
  check: 'M4 12l5 5L20 6', plus:'M5 12h14M12 5v14', close: 'M6 6l12 12M18 6 6 18',
  search: 'M17 17l5 5M18 10A8 8 0 1 1 2 10a8 8 0 1 1 16 0Z',
  history:'M3 4v6h6M3 10a9 9 0 1 1 1 7m8-10v6l4 2',
  money:'M4 7v10a8 3 0 0 0 16 0V7M4 7a8 3 0 0 0 16 0A8 3 0 0 0 4 7m0 5a8 3 0 0 0 16 0',
  export:'M12 3v13m-5-5 5 5 5-5M4 16v5h16v-5',
  help:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM9 9a3 3 0 1 1 5 2l-2 2v1m0 3v.2',
  guard:'M12 2l8 4v6q0 6-8 10-8-4-8-10V6zM8 12l3 3 5-6',
  data:'M12 2l9 5v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10',
  undo:'M4 4v6h6M4 10a9 9 0 1 1 1 7'
};
function icon(name) {
  return `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24"><path d="${icons[name]}"/></svg>`;
}
const btn = (action, label, symbol, style = '') => `<button type="button" data-action="${action}" class="${style}">${symbol ? icon(symbol) : ''}${label}</button>`;
const forward = label => `<button type="submit" class="primary">${label}${icon('next')}</button>`;
const option = (id, label, current) => `<option value="${esc(id)}"${current === id ? ' selected' : ''}>${esc(label)}</option>`;
const bullets = arr => arr?.length ? `<ul>${arr.map(t => `<li>${esc(t)}</li>`).join('')}</ul>` : '';
const warning = arr => arr?.length ? `<div class="warning">${bullets(arr)}</div>` : '';
const checked = condition => condition ? ' checked' : '';
const stages = ['Item', 'Goal', 'Constraints', 'Plan', 'Execute'];
const units = {'Divine Orb': 'Div', 'Exalted Orb': 'Ex', 'Chaos Orb': 'Chaos'};
function fresh() {
  return {
    id: crypto.randomUUID?.() ?? String(Math.random()).slice(2), points: [], at: 0,
    step: 0, mode: 'paste', entry: {text: ''}, base: '', family: '', pool: '', level: 82,
    item: null, mods: [], goals: [], search: '', side: '', protected: [], history: [],
    config: {budget: 100, unit: 'Divine Orb', spent: 0, overrides: {}, priority: 'safest', experimental: false, risk: false},
    plan: null, strategy: '', actionIndex: 0, result: '', paid: ''
  };
}
let state = fresh();
let data;
let library = {templates:[]};
let market = {prices: {}};
let task;
const modal = $('#modal');
const SCALE = 100000000;
const MAX_AMOUNT = 10000000;
// Inputs are decimal strings. Check digits before conversion so even a value
// just beyond the supported precision (or a tiny exponent) cannot round away.
function amount(value) {
  const parts = /^(\d*)(?:\.(\d*))?(?:e([+-]?\d+))?$/i.exec(value);
  if (!parts || !(parts[1] || parts[2])) return null;
  const digits = (parts[1] + (parts[2] || '')).replace(/^0+/, '');
  if (!digits) return 0;
  const significant = digits.replace(/0+$/, '');
  const places = (parts[2] || '').length - Number(parts[3] || 0) - (digits.length - significant.length);
  const n = Number(value);
  return places <= 8 && n > 0 && n <= MAX_AMOUNT ? n : null;
}
const ticks = n => Math.round(n * SCALE);
const remaining = c => c.budget == null ? null : Math.max(0, ticks(c.budget) - ticks(c.spent)) / SCALE;
const amountError = 'Use an amount from 0 to 10,000,000 with at most 8 decimal places.';
const money = (n, unit = state.config.unit) => n == null ? 'Unknown' :
  Number(n).toLocaleString('en-US', {maximumFractionDigits: 8}) + ' ' + units[unit];
const mod = id => state.mods.find(m => m.id === id);
const tradeLink = (base = state.item?.base_name || state.base, level = state.item?.item_level || state.level, rarity = '') =>
  `<a href="${esc(tradeUrl(data.league,base,level,rarity))}" target="_blank" rel="noopener">Search ${base ? esc(base) + ' on ' : ''}trade ↗</a>`;
const TTL = 900000;
const expired = stamp => stamp && !(Date.now() - Date.parse(stamp) < TTL && Date.now() >= Date.parse(stamp));
const staleMarket = () => market.stale || expired(market.retrieved_at);
const sourceTime = () => market.retrieved_at ? new Date(market.retrieved_at).toLocaleString() : 'Unavailable';
const currencies = () => data.methods?.[state.item?.used_base] || data.currencies;
function sourceView(state) {
  return `
    <span>${icon('data')} PoE2 ${esc(data.patch)}</span>
    <span>PoB ${esc(data.revision)}</span>
    <span>Odds · ${state.config.experimental ? 'Assumed uniform · Experimental' : 'Eligibility only'}</span>
    <button data-action="prices" class="link">${icon('money')} Prices · ${Object.keys(state.config.overrides).length ? "Manual · " : ""}${staleMarket() ? 'Stale ' : ''}${esc(sourceTime())}</button>`;
}
function sources() {
  $('#sources').innerHTML = sourceView(state);
}
function notice(message) {
  const box = modal.open ? $('#dialog-error') : $('#error');
  box.textContent = message;
  if (message) box.focus();
}
const recordLike = obj => obj !== null && typeof obj === 'object' && !Array.isArray(obj);
const string = value => typeof value === 'string';
const strings = list => Array.isArray(list) && list.every(string);
const bool = value => typeof value === 'boolean';
const price = n => n === null || (Number.isFinite(n) && n >= 0);
function expectResponse(valid) {
  if (!valid) throw new Error('Incomplete or inconsistent server response. No changes saved. Try again.');
}
function checkItem(it) {
  expectResponse(recordLike(it) && it.ok === true && bool(it.safe) && it.used_base && it.base_name &&
    [it.used_base,it.base_name,it.name,it.rarity,it.item_class,it.sockets].every(string) &&
    Number.isInteger(it.item_level) && Number.isFinite(it.quality) && bool(it.corrupted) &&
    string(it.original_text) && ((!it.safe && it.rare_capacity === null) ||
      [it.rare_capacity?.Prefix,it.rare_capacity?.Suffix].every(Number.isInteger)) &&
    [it.prefix_delta,it.suffix_delta].every(Number.isInteger) &&
    [it.open_prefixes,it.open_suffixes].every(v => (!it.safe && v === null) || Number.isInteger(v)) &&
    strings(it.warnings) && strings(it.unmatched) && strings(it.runes) &&
    Array.isArray(it.implicits) && it.implicits.every(i => string(i?.line)) &&
    Array.isArray(it.matched) && it.n_matched === it.matched.length && it.matched.every(a =>
      a?.mod_id && string(a.mod_id) && string(a.line) && ['Prefix','Suffix'].includes(a.affix_type) &&
      (a.tier === null || Number.isInteger(a.tier)) && Array.isArray(a.values) && a.values.every(Number.isFinite) &&
      [a.crafted,a.fractured,a.desecrated,a.forgemark].every(bool)));
  checkDps(it);
}
function checkDps(it) {
  const d = it.dps;
  expectResponse(it.dps_status === 'unavailable' ? d === null :
    recordLike(d) && Number.isFinite(d.aps) &&
    (it.dps_status === 'complete' ? [d.physical,d.elemental,d.chaos,d.total].every(Number.isFinite) :
      it.dps_status === 'partial' && d.total === null && [d.physical,d.elemental,d.chaos].every(price)));
}
function checkPlan(p, input) {
  expectResponse(recordLike(p) && p.unit === input.unit && p.spent === input.spent &&
    p.budget === input.budget && p.remaining === remaining(input) && p.league === data.league &&
    p.priority === input.priority && p.patch === data.patch && string(p.summary) && strings(p.warnings) && strings(p.blocked) &&
    strings(p.utility) && recordLike(p.unsupported) && recordLike(p.starts) && recordLike(p.quotes) &&
    Array.isArray(p.strategies) && Array.isArray(p.steps) && Array.isArray(p.reference));
  checkDps(p);
  expectResponse(['community','equal'].includes(p.odds?.source) && bool(p.odds.borrowed));
  checkRoute(p,input);
  checkItem(p.starts.scratch);
  expectResponse(Object.keys(p.quotes).length);
  if (input.partial_text) {
    checkItem(p.starts.partial);
    expectResponse(p.starts.partial.original_text === input.partial_text &&
      p.starts.partial.base_name === p.starts.scratch.base_name);
  }
  else expectResponse(p.starts.partial === null);
  for (const [key,q] of Object.entries(p.quotes)) {
    expectResponse(q?.currency === key && q.denomination === input.unit && q.league === data.league &&
      (q.value === null || (q.value > 0 && amount(q.value) === q.value)) &&
      q.available === (q.value !== null) && string(q.source) &&
      (key === input.unit ? q.provenance === 'identity' && q.value === 1 :
        q.available ? ['manual','derived','observed'].includes(q.provenance) : ['stale','unavailable'].includes(q.provenance)) &&
      price(q.ex_per_currency) && price(q.ex_per_unit) && recordLike(q.rate_sources) &&
      [key,input.unit].every(k => string(q.rate_sources[k]) && q.rate_sources[k]) &&
      (q.retrieved_at === null || (string(q.retrieved_at) && Number.isFinite(Date.parse(q.retrieved_at)))));
    if (q.available && key !== input.unit && Object.values(q.rate_sources).some(
      origin => !['manual','denomination'].includes(origin))) expectResponse(q.retrieved_at);
  }
  const ids = new Set(p.strategies.map(a => a?.id));
  expectResponse(ids.size === p.strategies.length && ['modify','buy','partial','scratch'].every(id => ids.has(id)));
  for (const s of p.steps) {
    expectResponse(ids.has(s?.strategy) && (s.strategy === 'modify' || p.starts[s.strategy]) &&
      [s.currency,s.reason,s.success,s.alternative,s.miss].every(string) && strings(s.materials) &&
      s.materials.length && s.materials.every(k => Object.hasOwn(p.quotes,k)) &&
      string(s.certainty) && s.certainty && price(s.estimate) && Array.isArray(s.bench) &&
      s.bench.every(b => string(b?.station) && string(b.how)) &&
      strings(s.risks) && strings(s.pool) && [s.conditional,s.irreversible,s.forced].every(bool) &&
      price(s.cost) && s.conditional === (s.cost === null) && price(s.probability) && s.probability <= 1);
    const components = s.materials.map(k => p.quotes[k].value);
    expectResponse(s.currency === s.materials.join(' + ') &&
      s.cost === (components.includes(null) ? null : components.reduce((sum,n) => sum + ticks(n),0) / SCALE));
  }
  for (const a of p.strategies) {
    expectResponse([a.id,a.title,a.detail,a.status].every(string) && price(a.cost) &&
      (!Object.hasOwn(a,'opening_advice') || string(a.opening_advice)));
    const first = firstStep(p,a);
    const priceField = {scratch:'base_price',partial:'partial_price',buy:'finished_price'}[a.id];
    if (priceField) expectResponse(a.cost === (input[priceField] ?? null));
    if (first) {
      const ask = priceField ? a.cost : 0;
      if (!priceField) expectResponse(first.cost === a.cost);
      expectResponse(first.currency === a.next_currency && a.entry_with_step ===
        (ask === null || first.cost === null ? null : (ticks(ask) + ticks(first.cost)) / SCALE));
    }
    else expectResponse(!a.next_currency);
  }
  expectResponse(p.reference.every(r => string(r?.currency) && Object.hasOwn(p.quotes,r.currency) &&
    string(r.reason) && r.cost === p.quotes[r.currency].value && strings(r.risks) && bool(r.irreversible)));
}
async function api(path, body) {
  const options = {signal: task.signal};
  if (body !== undefined) {
    Object.assign(options, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  }
  const response = await fetch('/api/' + path, options);
  const obj = await response.json().catch(() => null);
  task.signal.throwIfAborted();
  if (!response.ok || !recordLike(obj) || !Object.keys(obj).length) throw new Error(obj?.error || 'No usable response. Check the connection and retry.');
  if (path === 'parse-item') {
    checkItem(obj);
    expectResponse(body.text ? obj.original_text === body.text :
      obj.base_name === body.base_name && obj.item_level === body.item_level);
  }
  if (path === 'plan') checkPlan(obj, body);
  return obj;
}
async function run(message, action) {
  if (task) return;
  notice('');
  task = new AbortController();
  const scope = modal.open ? $('#dialog-body') : $('#stage');
  const busy = modal.open ? $('#dialog-status') : $('#status');
  const cancel = modal.open ? $('#dialog-cancel') : $('#cancel');
  scope.inert = true;
  $('#tools').inert = $('#progress').inert = $('#sources').inert = true;
  busy.textContent = message;
  cancel.hidden = false;
  let timedOut = false;
  const timeout = setTimeout(() => { timedOut = true; task.abort(); }, 30000);
  try {
    await action();
  } catch (err) {
    notice(timedOut ? 'Request timed out. Try again.' : task.signal.aborted ? 'Cancelled. No changes saved.' :
      err instanceof TypeError ? 'Could not load data. Check your connection and try again.' : err.message);
  } finally {
    clearTimeout(timeout);
    task = null;
    scope.inert = $('#tools').inert = $('#progress').inert = $('#sources').inert = false;
    busy.textContent = '';
    cancel.hidden = true;
    if (scope === $('#stage') && !$('#error').textContent) $('h1')?.focus({preventScroll:true});
  }
}
function go(step, next = state) {
  if (step === 3 || step === 4) expireQuotes(next);
  const tools = btn('prices','Prices','money','link') + btn('history','History','history','link') +
    btn('help','Help','help','link') + (next.item ? btn('reset','New craft','plus') : '');
  const progress = stages.map((name, i) => `
    <li><button data-action="go" data-to="${i}" ${i > step ? 'disabled' : ''}
      ${i === step ? 'aria-current="step"' : ''}>
      <span>${i < step ? icon('check') : i + 1}</span>${name}</button></li>`).join('');
  // Render the plan from the candidate session, without installing it. Retain
  // the actual old nodes (including the form controls) until rendering succeeds.
  const view = [startView, goalView, optionsView, planView, executeView][step](next);
  const panels = [['#stage',view],['#tools',tools],['#progress',progress],['#sources',sourceView(next)]]
    .map(([id,html]) => {
      const target = $(id);
      const prepared = target.cloneNode(false);
      prepared.innerHTML = html;
      return {target, prepared, previous:[...target.childNodes]};
    });
  const oldTitle = document.title;
  try {
    for (const {target,prepared} of panels) target.replaceChildren(...prepared.childNodes);
    if (step === 1) { targets(); filterMods(); }
    if (step === 0 && next.mode !== 'paste') previewBase();
    document.title = stages[step] + ' · CraftPath';
    window.scrollTo(0, 0);
    $('h1').focus({preventScroll: true});
  } catch (error) {
    for (const {target,previous} of panels) target.replaceChildren(...previous);
    document.title = oldTitle;
    throw error;
  }
  $('#error').textContent = '';
  next.step = step;
  state = next;
  save();
}
const title = (text, info = '') => `<div class="heading"><h1 tabindex="-1">${text}</h1>${info}</div>`;
function classOptions() {
  const seen = new Map();
  for (const b of data.bases) if (!state.family || familyFor(b.token) === state.family) seen.set(b.token,b.class_name);
  return [...seen].sort((a,b) => a[1].localeCompare(b[1]));
}
function baseChoices() {
  return data.bases.filter(b => (!state.family || familyFor(b.token) === state.family) && (!state.pool || b.token === state.pool));
}
function syncBaseChoice() {
  const base = data.bases.find(b => b.name === state.base);
  if (base) { state.family = familyFor(base.token); state.pool = base.token; }
}
function exampleTemplates() {
  const picks = [
    library.templates.find(t => t.family === 'armour'),
    library.templates.find(t => t.family === 'jewellery'),
    library.templates.find(t => /wand|staff/.test(t.token) && !/quarterstaff/.test(t.token)),
    library.templates.find(t => t.family === 'offhands' && t.token !== 'quiver')
  ];
  return picks.filter(Boolean);
}
function startView() {
  const mode = state.mode;
  const paste = mode === 'paste';
  return title('Start your craft') + `
    <p class="library-note">Plan weapons, armour, jewellery and offhands. Choose a base, improve an item you own, or compare a purchase with crafting.</p>
    ${savedView()}
    <div class="family-grid" aria-label="Equipment families">
      ${families.map(f => `<button type="button" class="family-card" data-action="family" data-id="${f.id}" aria-pressed="${!paste && state.family === f.id}">
        ${equipmentIcon(f.id)}<span><strong>${f.label}</strong><small>${f.description}</small></span></button>`).join('')}
    </div>
    <div class="split">
      <form id="start" class="panel">
        <div class="modes" role="group" aria-label="Starting point">
          ${[['paste','Paste an item'],['build','From scratch'],['compare','Buy vs craft']].map(([id, label]) =>
            `<button type="button" data-action="mode" data-mode="${id}" aria-pressed="${mode === id}">${icon(id)}${label}</button>`).join('')}
        </div>
        <div class="body stack">
          ${paste ? `
          <div><label for="raw" class="label">Item text</label>
            <p>Hover over an item in game and press <span class="key-combo"><kbd>Ctrl</kbd> + <kbd>C</kbd></span>, then paste it here.</p></div>
          <textarea id="raw" required maxlength="12000" spellcheck="false" placeholder="Paste your copied item here…">${esc(state.draft ?? state.entry.text)}</textarea>` : `
          <div><h2>${mode === 'build' ? 'Choose a base' : 'Compare purchase and crafting costs'}</h2>
            <p>${mode === 'build' ? 'Start with a normal item. Its level determines which tiers can roll.' :
              'Pick the base you want. After setting your goal, add asking prices and paste a partial item to compare.'}</p></div>
          <div class="catalogue-filters">
            <label>Equipment family<select id="family" required>${option('','Choose a family',state.family)}${families.map(f => option(f.id,f.label,state.family)).join('')}</select></label>
            <label>Item class<select id="pool" required>${option('','Choose an item class',state.pool)}${classOptions().map(([id,label]) => option(id,label,state.pool)).join('')}</select></label>
          </div>
          <div class="pair">
            <label>Item base<input id="base" list="bases" autocomplete="off" required value="${esc(state.base)}"></label>
            <datalist id="bases">${baseChoices().map(b => option(b.name,b.class_name)).join('')}</datalist>
            <label>Item level<input id="level" type="number" required min="1" max="100" value="${esc(state.level)}"></label>
          </div>
          <p id="implicit" role="status"></p>`}
          <div class="bar">${paste ? btn('clear','Clear',null,'link') : tradeLink(undefined,undefined,'normal')}
            ${forward(paste ? 'Import item' : 'Choose goals')}</div>
        </div>
      </form>
      <aside class="examples compact-examples">
        <h2>Start from a goal template</h2>
        <p>Editable goals for different equipment. Choose your own tiers, budget and methods.</p>
        ${exampleTemplates().map(t => `<button type="button" class="sample" data-action="template" data-id="${esc(t.id)}">
          ${equipmentIcon(t.token)}<span><strong>${esc(t.title)}</strong>${esc(t.base_name)}</span>${icon('next')}</button>`).join('')}
        <p><a href="/guides" target="_blank" rel="noopener">Browse all equipment templates and guides ↗</a></p>
        <h3>Worked item examples</h3>
        ${[['quiver','Ice Shot quiver','Make room for attack speed'],['bow','Physical bow','Balance physical and cold damage']].map(([key, label, sub]) =>
          `<button class="sample" data-action="sample" data-key="${key}">
            <img alt="" src="/static/workspace.${key}.svg" width="100" height="100">
            <span><strong>${label}</strong>${sub}</span>${icon('next')}</button>`).join('')}
        <p class="hint">${icon('guard')} Example amounts are editable inputs, not current prices.</p>
      </aside>
    </div>`;
}
function previewBase() {
  const base = data.bases.find(b => b.name.toLowerCase() === $('#base').value.trim().toLowerCase());
  $('#implicit').textContent = base ? [base.class_name, base.implicit].filter(Boolean).join(' · ') : 'Select an exact base name from the list.';
  return base?.name;
}
async function loadItem(entry, sample) {
  const item = await api('parse-item', entry);
  if (!item.used_base) throw new Error(item.warnings?.join(' ') || 'Include the exact item base and item level.');
  const pool = await api('mods/' + encodeURIComponent(item.used_base));
  const mods = [...pool.prefixes, ...pool.suffixes];
  const same = state.item?.used_base === item.used_base && !sample;
  if (same) {
    state.goals = state.goals.filter(g => mods.find(m => m.id === g.id)?.level <= item.item_level);
  }
  if (!same) {
    state.goals = [];
    state.search = state.side = '';
    delete state.config.allowed;
    delete state.config.alternative;
    delete state.config.partial_text;
  }
  state.draft = null;
  state.entry = entry;
  state.item = item;
  state.lost = [];
  invalidatePlan();
  state.mods = mods;
  state.poolInfo = pool;
  state.methodFilter = '';
  state.base = item.base_name;
  state.level = item.item_level;
  syncBaseChoice();
  state.protected = item.matched.filter(a => !same || state.protected.includes(a.mod_id) ||
    !state.lastIds?.includes(a.mod_id)).map(a => a.mod_id);
  state.lastIds = item.matched.map(a => a.mod_id);
  state.config.risk = false;
  if (sample) {
    state.mode = 'paste';
    state.config = {...fresh().config,overrides:state.config.overrides};
    applyPreset(sample);
  }
  go(1);
}
function applyPreset(token) {
  const eligible = data.presets[token]?.filter(g => mod(g.id)?.level <= state.item.item_level) || [];
  state.goals = eligible.map(g => ({...g}));
  if (token === 'quiver' && state.item.base_name !== 'Primed Quiver') state.config.alternative = 'Primed Quiver';
}

function itemView(edit = false, it = state.item, session = state) {
  const token = it.used_base;
  const dps = it.dps;
  function affix(a) {
    const special = ['crafted','fractured','desecrated','forgemark'].filter(k => a[k]);
    const locked = it !== session.item || session.protected.includes(a.mod_id);
    const line = `<span>${esc(a.line)}${special.length ? `<small>${esc(special.join(' · '))}</small>` : ''}</span>`;
    return `<div class="affix"><b>${a.tier != null ? 'T' + esc(a.tier) : '?'}</b>${line}
      ${edit ? `<label class="guard"><input type="checkbox" data-protect="${esc(a.mod_id)}"
        aria-label="Protect ${esc(a.line)}"${checked(locked)}><span>${locked ? 'Protect' : 'Sacrifice'}</span></label>` :
        (locked ? '<small>Protected</small>' : '<small>Expendable</small>')}</div>`;
  }
  return `<aside class="panel item">
    <div class="item-head">
      ${['bow','quiver'].includes(token) ? `<img alt="" src="/static/workspace.${token}.svg" width="80" height="80">` : equipmentIcon(token)}
      <div><small>${esc(it.rarity)} · Item level ${esc(it.item_level)}${it.corrupted ? ' · Corrupted' : ''}</small>
        <h2>${esc(it.name || it.base_name)}</h2>
        ${it.name && it.name !== it.base_name ? esc(it.base_name) : ''}
        ${it.item_class && !it.base_name?.endsWith(it.item_class) ? `<small>${esc(it.item_class)}</small>` : ''}
      </div>
    </div>
    <div class="body stack">
      ${it.quality || it.sockets?.length ? `<div>Quality ${esc(it.quality || 0)}% ${it.sockets?.length ? ' · Sockets ' + esc(it.sockets) : ''}</div>` : ''}
      ${it.runes?.length ? `<div><h3>Runes</h3>${bullets(it.runes)}</div>` : ''}
      ${it.implicits.length ? `<div><h3>Implicit</h3>${it.implicits.map(i => esc(i.line)).join('<br>')}</div>` : ''}
      ${dps ? `<div><h3>Weapon DPS${it.dps_status === 'partial' ? ' · Partial' : ''}</h3>
        ${['physical','elemental','chaos'].filter(k => dps[k] != null && (k !== 'chaos' || dps[k]))
          .map(k => esc(dps[k]) + ' ' + k).join(' · ')}<br>
        ${dps.total == null ? 'Total unavailable' : esc(dps.total) + ' total'} · ${esc(dps.aps)} attacks/s</div>` :
        token === 'bow' ? '<p>Weapon DPS unavailable. Check the displayed weapon properties.</p>' : ''}
      ${edit && it.matched.length ? '<p>Keep protection on for valuable modifiers. Uncheck one to allow its removal.</p>' : ''}
      <div class="context-links"><a href="/equipment?pool=${encodeURIComponent(token)}&base=${encodeURIComponent(it.base_name)}&level=${it.item_level}" target="_blank" rel="noopener">Browse this item's modifiers ↗</a><a href="/methods?pool=${encodeURIComponent(token)}" target="_blank" rel="noopener">Methods and materials ↗</a></div>
      ${['Prefix','Suffix'].map(side => `
        <div class="${side}"><h3>${side}es <small>${it.safe ? esc(side === 'Prefix' ? it.open_prefixes : it.open_suffixes) + ' open' : 'Check slots'}</small></h3>
          ${it.matched.filter(a => a.affix_type === side).map(affix).join('') || '<p>None</p>'}
        </div>`).join('')}
      ${it.unmatched.length ? `<div><h3>Unidentified</h3>${bullets(it.unmatched)}</div>` : ''}
      ${warning(it.warnings)}
      ${!it.safe ? '<strong>Modification blocked. Correct the import or compare other bases.</strong>' : ''}
      ${edit ? btn('edit', 'Edit item', 'paste') : ''}
    </div>
  </aside>`;
}
// Keep the exact data identifier available while making compound group names readable.
const groupName = m => esc(m.group.replace(/([a-z])([A-Z])/g,'$1 $2'));
const modInfo = m => `<small>${esc(m.type)} · ${m.tier != null ? 'T' + esc(m.tier) + ' · ' : ''}ilvl ${esc(m.level)} · ${groupName(m)}</small>`;
function goalView() {
  const token = state.item.used_base;
  const currentTemplate = library.templates.find(t => t.token === token);
  return title('Set your crafting goal') + `
    <div class="split">
      <form id="goal" class="panel body stack">
        <div class="bar"><h2>Target modifiers</h2>
        ${data.presets[token]?.length ? btn('preset', token === 'bow' ? 'Physical bow preset' : 'Ice Shot preset','plus') : currentTemplate ? btn('template-goal','Suggested goals','plus') : ''}</div>
        <p>Pick the weakest tier you would accept. T1 is strongest. Select at least one required modifier.</p>
        <div id="targets"></div>
        <div class="pair">
          <label>Find a modifier<input id="search" type="search" placeholder="Life, resistance, damage, cast speed…" value="${esc(state.search)}"></label>
          <label>Side<select id="side">${['','Prefix','Suffix'].map(t => option(t,t || 'Both',state.side)).join('')}</select></label>
        </div>
        <label>Show method-compatible goals<select id="method-filter">${option('','All ordinary modifiers',state.methodFilter)}${option('essence','Reachable by a supported Essence',state.methodFilter)}${option('greater','Within Greater Exalted tier floor',state.methodFilter)}${option('perfect','Within Perfect Exalted tier floor',state.methodFilter)}</select></label>
        <p class="library-note">This filters eligible modifiers, not guaranteed outcomes. <a href="/equipment?pool=${encodeURIComponent(token)}&tab=desecrated" target="_blank" rel="noopener">Explore desecrated modifiers ↗</a></p>
        <div class="bar"><div id="found" role="status"></div><a class="skip" href="#continue">Skip modifier list</a></div>
        <div id="results" tabindex="0" role="region" aria-label="Matching modifiers"></div>
        <div class="bar" id="continue" tabindex="-1">${btn('edit','Item','back','link')}${forward('Set constraints')}</div>
      </form>
      ${itemView(true)}
    </div>`;
}
function targets() {
  clearRequiredError();
  $('#targets').innerHTML = state.goals.map((goal,i) => {
    const m = mod(goal.id);
    return `<div class="target ${m.type}">
        <div><strong>${esc(m.text)}</strong>${modInfo(m)}</div>
        <select data-goal="${i}" aria-label="Priority for ${esc(m.text)}">
          ${['required','preferred','optional'].map(s => option(s,s[0].toUpperCase()+s.slice(1),goal.status)).join('')}
        </select>
        <input data-roll="${i}" type="number" min="0" step="any" aria-label="Minimum roll for ${esc(m.text)}" placeholder="Min roll" value="${esc(goal.min_roll)}">
        <button type="button" data-action="remove" data-i="${i}" aria-label="Remove ${esc(m.text)}" class="link">${icon('close')}</button>
      </div>`;
  }).join('');
  if (state.goals.length) $('#targets').insertAdjacentHTML('beforeend', '<p class="hint">Min roll is optional and applies to the first value.</p>');
}
function sideCapacity(type) {
  return state.item.rare_capacity?.[type] ?? 0;
}
function conflict(m) {
  if (m.level > state.item.item_level) return 'Level too low';
  if (state.goals.some(g => mod(g.id).group === m.group)) return 'Group selected';
  // Orbs cannot add these. A grown item that already has one can still keep it as a goal.
  if (m.genesis && !state.item.matched.some(a => a.mod_id === m.id)) return 'Genesis Tree only';
  if (state.goals.filter(g => mod(g.id).type === m.type).length >= sideCapacity(m.type)) return 'Side full';
  return '';
}
function filterMods() {
  const terms = state.search.toLowerCase().split(/\s+/);
  const floor = state.methodFilter === 'greater' ? state.poolInfo?.tier_floor?.Exalted?.[0] : state.methodFilter === 'perfect' ? state.poolInfo?.tier_floor?.Exalted?.[1] : null;
  const results = state.mods.filter(m => (!state.side || m.type === state.side) &&
    (state.methodFilter !== 'essence' || m.essence_ok) && tierFloorAllows(m,state.mods,state.item.item_level,floor) &&
    terms.every(t => (m.text + ' ' + m.group + ' t' + m.tier).toLowerCase().includes(t)));
  $('#found').textContent = results.length ? results.length + ' matches' : 'No matching modifiers. Try a shorter search or both sides.';
  $('#results').innerHTML = results.map(m => {
    const reason = conflict(m);
    return `<button type="button" class="pick ${m.type}" data-action="add" data-id="${esc(m.id)}" ${reason ? 'disabled' : ''}>
      <span>${esc(m.text)}${modInfo(m)}</span>${reason ? `<small>${reason}</small>` : icon('plus')}</button>`;
  }).join('');
}
function budget(c = state.config) {
  const over = c.budget != null && c.spent > c.budget;
  return `<div class="budget">
    <span>Budget <b>${money(c.budget,c.unit)}</b></span>
    <span>Spent <b>${money(c.spent,c.unit)}</b></span>
    <span>Remaining <b>${money(remaining(c),c.unit)}</b></span>
    ${over ? `<span>Over budget <b>${money((ticks(c.spent)-ticks(c.budget))/SCALE,c.unit)}</b></span>` : ''}
  </div>`;
}
function numberField(name, label, required = false) {
  return `<label>${label}<input type="number" min="0" max="${MAX_AMOUNT}" step="any" name="${name}" id="${name}" ${required ? 'required' : ''} placeholder="Unknown" value="${esc(state.config[name])}"></label>`;
}
function optionsView() {
  const c = state.config;
  const alternatives = data.bases.filter(b => b.token === state.item.used_base && b.name !== state.item.base_name);
  return title('Set your constraints') + `
    <div class="split">
      <form id="options" class="panel body stack">
        <div class="bar"><h2>Budget and pricing</h2>${btn('prices','Currency rates','money','link')}</div>
        <div class="fields">
          ${numberField('budget','Total budget',true)}
          <label>Currency<select id="unit" ${state.points.length ? 'disabled' : ''}>${Object.keys(units).map(u => option(u,u,c.unit)).join('')}</select></label>
          ${numberField('max_attempt','Limit per action')}
        </div>
        ${state.points.length ? '<p>Currency is locked while this craft has a spending history.</p>' : ''}
        <fieldset class="priority"><legend>What matters most?</legend>
          ${Object.entries(priorities).map(([id,p]) => `<label class="guard"><input type="radio" name="priority" value="${id}"${checked(c.priority === id)}>
            <span><b>${p.title}</b><small>${p.detail}</small></span></label>`).join('')}
        </fieldset>
        <div class="bar"><h2>Asking prices</h2>${tradeLink()}</div>
        <p>Enter prices in the budget currency. Changing currency keeps the entered numbers. Leave unknown prices blank.</p>
        ${alternatives.length ? `<label>Alternative base for comparison<select name="alternative">
          ${option('','Same base only',c.alternative)}${alternatives.map(b => option(b.name,b.name + (b.implicit ? ' · ' + b.implicit : ''),c.alternative)).join('')}
        </select></label>` : ''}
        <div class="fields">
          ${numberField('finished_price','Finished item')}${numberField('partial_price','Partial item')}${numberField('base_price','Normal base')}
        </div>
        <div><label>Partial listing item text (optional)<textarea name="partial_text" id="partial" rows="3" maxlength="12000" spellcheck="false" placeholder="Paste the unfinished item to check possible actions…">${esc(c.partial_text)}</textarea></label>
          ${state.item.used_base === 'quiver' && data.examples.partial ? btn('partial','Try a sample Primed Quiver',null,'link') : ''}</div>
        <details><summary>Allowed currencies and risk</summary>
          <div class="stack">
            <label class="guard risk"><input name="risk" type="checkbox"${checked(c.risk)}>Allow actions that could remove protected modifiers</label>
            <div class="bar"><b>Allowed currencies</b>${btn('all','Select all',null,'link')}${btn('none','Clear all',null,'link')}</div>
            <div class="method-pills" aria-label="Method presets">${[['add','Add modifiers'],['essence','Essences'],['change','Reroll or remove']].map(([id,label]) => `<button type="button" data-action="method-group" data-id="${id}">${label}</button>`).join('')}<a href="/methods?pool=${encodeURIComponent(state.item.used_base)}" target="_blank" rel="noopener">Compare methods ↗</a></div>
            <div class="choices">${currencies().map(k => `<label class="guard"><input name="allowed" type="checkbox" value="${esc(k)}"${checked(!c.allowed || c.allowed.includes(k))}>${esc(k)}</label>`).join('')}</div>
          </div>
        </details>
        <details><summary>Advanced probability model</summary>
          <div class="stack">
            <label class="guard"><input name="experimental" type="checkbox"${checked(c.experimental)}>Use experimental uniform weights</label>
            <p>Assumes all eligible modifiers roll equally often. Simulated chances can differ substantially from actual game odds.</p>
          </div>
        </details>
        <div class="bar">${btn('previous','Goal','back','link')}${forward('Compare strategies')}</div>
      </form>
      <div class="stack context">${budget()}${itemView()}</div>
    </div>`;
}
function readOptions() {
  const form = new FormData($('#options'));
  const c = state.config;
  for (const k of ['budget','max_attempt','partial_price','base_price','finished_price']) {
    const value = form.get(k);
    const n = amount(value);
    $('#' + k).setCustomValidity(value && n == null ? amountError : '');
    if (n == null) delete c[k];
    else c[k] = n;
  }
  c.unit = $('#unit').value;
  c.allowed = form.getAll('allowed');
  c.priority = form.get('priority');
  c.experimental = form.has('experimental');
  c.risk = form.has('risk');
  for (const k of ['alternative','partial_text']) {
    const value = form.get(k)?.trim();
    if (value) c[k] = value;
    else delete c[k];
  }
  $('.budget').outerHTML = budget();
  invalidateIfChanged();
  sources();
}
const priorities = {
  safest: {title:'Safest next step', detail:'Guaranteed steps first, then the ones that put the least at risk.'},
  cheapest: {title:'Cheapest next step', detail:'Lowest rough cost to get your next stat, counting likely misses.'},
  route: {title:'Cheapest finished item', detail:'Lowest rough cost to reach every required stat. Can take up to 15 seconds.'}
};
function benchView(s) {
  return s.bench.length ? `<div class="bench"><h3>Work bench</h3>${s.bench.map(b =>
    `<p><strong>${esc(b.station)}</strong> · ${esc(b.how)}${b.inputs ? ` ${b.direct == null ? 'No direct price is known.' :
      'Cheaper than buying it for ' + money(b.direct) + '.'}` : ''}</p>`).join('')}</div>` : '';
}
const coeLink = '<a href="https://www.craftofexile.com/weightings?game=poe2" target="_blank" rel="noopener noreferrer">Craft of Exile ↗</a>';
const dbLink = '<a href="https://poe2db.tw/us/Modifiers" target="_blank" rel="noopener noreferrer">PoE2DB ↗</a>';
const oddsNote = p => p.odds.source === 'equal' ?
  'No odds estimate covers this item and these stats, so this assumes every possible stat is equally likely. The best tiers are probably rarer and cost more than shown.' :
  p.odds.borrowed ?
  `Nobody has published odds for this item type yet. This borrows them from similar items on ${coeLink} and ${dbLink}, so it is a rougher guess than usual.` :
  `This uses players' estimated odds from ${coeLink} and ${dbLink}. They can be wrong. The game does not publish the real odds.`;
const routeNames = {modify:'Finish the item you have', scratch:'Start with a normal base', buy:'Buy the finished item'};
function routeView(p) {
  const r = p.route;
  if (!r) return '';
  const old = p.warnings.length && Object.values(p.quotes).some(q => q.provenance === 'expired');
  return `<section class="route stack"><h3>Route to the finished item</h3>
    ${old ? warning(['Prices expired. These totals are out of date. Compare again.']) : ''}
    ${r.compared.length ? `<ul>${r.compared.map(c => `<li>${routeNames[c.id]} · ${c.id === 'buy' ? '' : 'about '}${money(c.total,p.unit)}${
      c.id === r.best ? ' · <strong>Cheapest</strong>' : ''}</li>`).join('')}</ul>` : ''}
    ${r.risks_protected ? warning(['This route can remove lines you protected if a step misses. No route was found that keeps them all safe.']) : ''}
    ${r.steps.length ? `<h4>${routeNames[r.start]}${r.start === 'scratch' && !r.base_included ? ' · base price not included' : ''}</h4>
      <ol>${r.steps.map(s => `<li><strong>${esc(s.action)}</strong> · ${money(s.cost,p.unit)} each try
        ${s.adds.length ? `<br>Aim for ${esc(s.adds.join(' and '))}` : ''}
        ${s.bench.map(b => `<br>${esc(b.station)} · ${esc(b.how)}`).join('')}
        <br>${s.certain ? 'Cannot miss.' : `Can miss.${s.if_missed.length ? ' If it does: ' + esc(s.if_missed.join(' or ')) + '.' : ''}`}</li>`).join('')}</ol>
      <p>This is the path if each step works. Totals include likely misses. ${oddsNote(p)}</p>
      <p>Bench marks are not part of the route. Minimum roll values are not counted.</p>` : ''}
    ${r.note ? `<p>${esc(r.note)}</p>` : ''}</section>`;
}
function checkRoute(p, input) {
  const r = p.route;
  if (r === null) return;
  expectResponse(input.priority === 'route' && recordLike(r) && string(r.status) && string(r.note) && price(r.total) &&
    [null,'modify','scratch','buy'].includes(r.best) && [null,'modify','scratch'].includes(r.start) && bool(r.base_included) && bool(r.risks_protected) &&
    Array.isArray(r.compared) && r.compared.every(c => Object.hasOwn(routeNames,c?.id) && price(c.total)) &&
    Array.isArray(r.steps) && r.steps.every(s => string(s?.action) && strings(s.materials) && price(s.cost) &&
      strings(s.adds) && strings(s.if_missed) && bool(s.certain) && Array.isArray(s.bench) &&
      s.bench.every(b => string(b?.station) && string(b.how))));
}
function estimateView(s) {
  return s.estimate == null || s.forced ? '' :
    `<p>Rough cost to get this stat · at least ${money(s.estimate)}. ${oddsNote(state.plan)}</p>`;
}
function planRequest(s = state) {
  return {...s.config, ...s.entry, goals:s.goals, protected:s.protected,
    sacrificable:s.item.matched.map(a => a.mod_id).filter(id => !s.protected.includes(id))};
}
async function plan() {
  readOptions();
  if (!state.config.allowed.length) throw new Error('Select at least one currency under Allowed currencies and risk.');
  await calculate({...state});
}
async function calculate(next) {
  next.lastRequest = structuredClone(planRequest(next));
  next.plan = await api('plan', next.lastRequest);
  expectResponse(next.plan.dps_status === next.item.dps_status &&
    JSON.stringify(next.plan.dps) === JSON.stringify(next.item.dps) &&
    next.plan.starts.scratch.used_base === next.item.used_base &&
    next.plan.starts.scratch.base_name === (next.config.alternative || next.item.base_name) &&
    next.plan.starts.scratch.item_level === next.item.item_level);
  next.historical = null;
  go(3,next);
}
// Each recorded step is a point. A point keeps what is needed to return to it.
// Going back and recording something else adds a second route from that point.
const pointOf = s => structuredClone({entry:s.entry, mode:s.mode, goals:s.goals, protected:s.protected, spent:s.config.spent,
  alternative:s.config.alternative, partial_text:s.config.partial_text, partial_price:s.config.partial_price});
// The current point also keeps later edits to its item, goals and protection.
const currentPoints = s => s.points.length ? s.points.map((p,i) => i === s.at ? {...p, ...pointOf(s)} : p) : [{parent:null, ...pointOf(s)}];
function pathTo(points, at) {
  const path = [];
  for (let i = at; i != null; i = points[i].parent) path.unshift(i);
  return path;
}
const recordsTo = (points, at) => pathTo(points,at).slice(1).map(i => points[i].record);
async function openPoint(session, points, at, step) {
  const point = points[at];
  const item = await api('parse-item', point.entry);
  if (!item.used_base) throw new Error('This saved item could not be read. No changes made.');
  let mods = session.mods, poolInfo = session.poolInfo;
  const sameClass = item.used_base === session.item?.used_base;
  if (!sameClass) {
    poolInfo = await api('mods/' + encodeURIComponent(item.used_base));
    mods = [...poolInfo.prefixes, ...poolInfo.suffixes];
  }
  const {spent, alternative, partial_text, partial_price} = point;
  const config = {...session.config, spent, alternative, partial_text, partial_price, risk:false};
  if (session.item && !sameClass) delete config.allowed;
  for (const key of ['alternative','partial_text','partial_price']) if (config[key] === undefined) delete config[key];
  const ids = item.matched.map(a => a.mod_id);
  const next = {...session, item, entry:point.entry, mode:point.mode, mods, poolInfo, config, points, at,
    goals: structuredClone(point.goals).filter(g => mods.find(m => m.id === g.id)?.level <= item.item_level),
    history: points.length ? recordsTo(points,at) : [], protected: point.protected.filter(id => ids.includes(id)), lastIds: ids,
    base:item.base_name, level:item.item_level, family:familyFor(item.used_base), pool:item.used_base,
    search:'', side:'', methodFilter:'', draft:null, lost:[], strategy:'', actionIndex:0, resultContext:null,
    result:'', paid:'', performed:null, plan:null, lastRequest:null, historical:null};
  if (step >= 3 && config.allowed?.length && next.goals.some(g => g.status === 'required')) return calculate(next);
  state = next;
  go(Math.min(step, next.goals.length ? 2 : 1));
}
function visit(at) {
  // Step forward follows the route visited last.
  const points = currentPoints(state);
  const path = pathTo(points,at);
  path.forEach((id,i) => { if (path[i + 1] != null) points[id] = {...points[id], next:path[i + 1]}; });
  return openPoint(state, points, at, 3);
}
function stepBar(s) {
  if (!s.points.length) return '';
  const {parent, next, record} = s.points[s.at];
  const n = pathTo(s.points,s.at).length - 1;
  return `<div class="bar step-bar"><span>${n ? `After step ${n} · ${esc(record.action)}` : 'Starting item'}</span>
    <span>${parent == null ? '' : btn('back','Step back','undo')}${next == null ? '' : btn('forward','Step forward','next')}</span></div>
    ${next == null ? '' : '<p>You are looking at an earlier point. Record a different result to start another route. The old one is kept.</p>'}`;
}

const STORE = 'craftpath.crafts.v1';
const MAX_SAVED = 10;
let saveFailed = false;
function savedCrafts() {
  try {
    const list = JSON.parse(localStorage.getItem(STORE) || '[]');
    return Array.isArray(list) ? list.filter(c => recordLike(c) && string(c.id) && recordLike(c.config) && Array.isArray(c.points) &&
      recordLike(c.current) && recordLike(c.current.entry) && Array.isArray(c.current.goals) && Array.isArray(c.current.protected)) : [];
  } catch { return []; }
}
function store(list) {
  try {
    localStorage.setItem(STORE, JSON.stringify(list));
    saveFailed = false;
  } catch { saveFailed = true; }
}
function save() {
  if (!state.item || !(state.goals.length || state.points.length)) return;
  const {id, points, at, step, config} = state;
  const craft = {id, at, step, config, points: points.length ? currentPoints(state) : [], current:pointOf(state),
    name:state.item.name || state.item.base_name, steps:state.history.length, saved:Date.now()};
  store([craft, ...savedCrafts().filter(c => c.id !== id)].slice(0,MAX_SAVED));
}
function savedView() {
  const list = savedCrafts().filter(c => c.id !== state.id);
  return list.length ? `<section class="panel body stack" id="saved"><h2>Saved crafts</h2>
    <p>Saved in this browser only. The newest ${MAX_SAVED} are kept.</p>
    ${list.map(c => `<div class="bar"><span><strong>${esc(c.name)}</strong> · ${c.steps === 1 ? '1 step' : (Number(c.steps) || 0) + ' steps'} recorded · ${esc(new Date(c.saved).toLocaleString())}</span>
      <span><button type="button" data-action="resume" data-id="${esc(c.id)}" aria-label="Continue ${esc(c.name)}">Continue ${icon('next')}</button>
      <button type="button" class="link" data-action="forget" data-id="${esc(c.id)}" aria-label="Delete saved ${esc(c.name)}">Delete</button></span></div>`).join('')}</section>` : '';
}
async function resume(id) {
  const craft = savedCrafts().find(c => c.id === id);
  if (!craft) throw new Error('This craft is no longer saved.');
  const {points, at, step} = craft;
  const valid = points.every((p,i) => recordLike(p) && recordLike(p.entry) && Array.isArray(p.goals) && Array.isArray(p.protected) &&
    (i ? Number.isInteger(p.parent) && p.parent >= 0 && p.parent < i && recordLike(p.record) : p.parent === null));
  if (!valid || (points.length && !points[at])) throw new Error('This saved craft is damaged and cannot be opened.');
  const session = {...fresh(), id, config:{...fresh().config, ...craft.config}};
  // A craft with no recorded step has one unlisted point: its current item.
  if (points.length) return openPoint(session, points, at, step);
  await openPoint(session, [{parent:null, ...craft.current}], 0, step);
  state.points = [];
  save();
}
function invalidatePlan() {
  if (state.plan) state.historical ??= {input:state.lastRequest, plan:state.plan};
  state.plan = state.lastRequest = null;
}
function invalidateIfChanged() {
  if (state.plan && JSON.stringify(planRequest()) !== JSON.stringify(state.lastRequest)) invalidatePlan();
}
function planWarnings(state) {
  const c = state.config;
  return warning([
    ...(c.spent >= c.budget ? ['Budget exhausted. Stop crafting or revise your limit before proceeding.'] : []),
    ...(c.risk ? ['You allowed removal of protected modifiers. Check every at-risk line first.'] : []),
    ...(c.experimental ? ['Experimental uniform weights. All modeled odds are hypothetical.'] : []),
    ...(state.lost?.length ? ['Previously protected and now missing: ' + state.lost.join(', ')] : []),
    ...state.plan.warnings
  ]);
}
const stepsFor = (id, p = state.plan) => p.steps.filter(step => step.strategy === id);
function firstStep(plan, strategy) {
  return strategy.id === 'forge' ?
    plan.steps.find(s => s.strategy === 'modify' && s.currency === strategy.next_currency) :
    plan.steps.find(s => s.strategy === strategy.id);
}
function expireQuote(q) {
  const independent = key => ['manual','denomination'].includes(q.rate_sources[key]);
  if (!independent(q.denomination)) q.ex_per_unit = null;
  if (!independent(q.currency)) q.ex_per_currency = null;
  Object.assign(q, {value:null, available:false, provenance:'expired'});
}
function currentMarket() {
  if (!staleMarket()) return market;
  const snapshot = structuredClone(market);
  snapshot.stale = true;
  snapshot.prices = {'Exalted Orb':1};
  for (const q of Object.values(snapshot.quotes || {})) {
    if (q.retrieved_at && q.provenance !== 'identity') expireQuote(q);
  }
  return snapshot;
}
function expireQuotes(session) {
  const p = session.plan;
  if (!p) return false;
  const due = Object.values(p.quotes).filter(q =>
    !['identity','expired'].includes(q.provenance) && expired(q.retrieved_at));
  if (!due.length) return false;
  session.historical ??= {input: session.lastRequest, plan: structuredClone(p)};
  for (const q of due) expireQuote(q);
  for (const s of p.steps) {
    if (s.materials.some(k => p.quotes[k].provenance === 'expired')) {
      Object.assign(s, {cost:null, estimate:null, conditional:true, expired:true});
    }
  }
  for (const a of p.strategies) {
    if (!firstStep(p,a)?.expired) continue;
    if (['modify','forge'].includes(a.id)) a.cost = null;
    a.entry_with_step = null;
    delete a.opening_advice;
    a.status = 'Quote expired · Recheck cost';
  }
  for (const r of p.reference) {
    if (p.quotes[r.currency].provenance === 'expired') r.cost = null;
  }
  // The original plan can also contain budget exclusions and rankings based
  // on the old prices. Keep those in the historical snapshot only.
  p.blocked = p.blocked.filter(line => !line.includes('exceeds the remaining budget or attempt cap'));
  p.summary = 'Prices expired. Recalculate before comparing routes.';
  p.warnings.push('Expired costs are unknown. Refresh prices before spending. You can still record a completed action.');
  return true;
}
function quoteLabel(q) {
  if (q.provenance === 'identity') return 'identity · same currency';
  const rates = Object.entries(q.rate_sources).map(([name,origin]) => name + ' via ' + origin);
  const age = q.retrieved_at ? ' · ' + new Date(q.retrieved_at).toLocaleString() +
    ' (15 min validity, league ' + (q.provider_league ? 'confirmed' : 'configured only') + ')' : '';
  return q.provenance + ' · ' + rates.join(' / ') + age;
}
function openingSource(p,a) {
  const first = firstStep(p,a);
  const ask = ['buy','partial','scratch'].includes(a.id) ?
    (a.cost == null ? 'Ask unavailable' : 'User-entered ask') : a.id === 'keep' ? 'Already owned' : 'No purchase';
  return `<p>${ask}${first ? `<br>First action · ${esc(first.currency)} · ${money(first.cost,p.unit)}
    ${first.materials.map(k => `<br>${esc(quoteLabel(p.quotes[k]))}`).join('')}
    ${['partial','scratch'].includes(a.id) ? `<br>Base plus first action · ${money(a.entry_with_step,p.unit)}` : ''}` : ''}
    ${a.opening_advice ? `<br>${esc(a.opening_advice)}` : ''}</p>`;
}
function planView(state) {
  const p = state.plan;
  return title('Compare strategies',btn('export','Export plan','export')) + `
    ${stepBar(state)}
    <div class="split"><div class="stack">
      <div class="panel body stack">
        <h2>${esc(p.summary)}</h2>
        ${planWarnings(state)}
        <p>Costs are minimums or asking prices. Random outcomes can add expense. ${p.route?.total == null ? 'Total cost, percentiles and the' : 'Route totals are rough estimates. The'} chance of finishing within budget ${p.route?.total == null ? 'are' : 'is'} unknown.</p>
        ${routeView(p)}
        <div>${p.strategies.map(strategy => `<section class="strategy" data-strategy="${esc(strategy.id)}">
          <div><small>${esc(strategy.status)}</small><h3>${esc(strategy.title)}</h3>
          <p>${esc(strategy.detail)}</p>
          ${openingSource(p,strategy)}</div>
          <div class="price">${money(strategy.cost,p.unit)}
          ${stepsFor(strategy.id,p).length ?
            `<button type="button" data-action="execute" data-id="${esc(strategy.id)}" aria-label="View steps for ${esc(strategy.title)}">View steps ${icon('next')}</button>`
            : ['partial','buy'].includes(strategy.id) ? tradeLink() : ''}</div>
        </section>`).join('')}</div>
        ${p.utility?.length ? `<details><summary>Quality and socket options</summary><p>Reference only. Check limits and cost in game before use.</p>${bullets(p.utility)}</details>` : ''}
        ${p.reference?.length ? `<details><summary>Other mechanics on this item</summary>
          <p>Reference only. These do not directly advance your selected goals.</p>
          ${p.reference.map(r => `<h3>${esc(r.currency)} · ${money(r.cost,p.unit)}</h3><p>${esc(r.reason)}</p>
          ${r.risks.length ? `<p>Modifiers at risk or subject to permanent locks</p>${bullets(r.risks)}` : ''}`).join('')}</details>` : ''}
        <details><summary>Unsupported mechanics</summary>
          ${bullets(Object.entries(p.unsupported).map(([k,v]) => k + ' · ' + v))}</details>
        ${p.blocked.length ? `<details><summary>Blocked actions (${p.blocked.length})</summary>${bullets(p.blocked)}</details>` : ''}
        <div class="bar">${btn('previous','Constraints','back','link')}${btn('track','Paste result and replan','paste')}</div>
      </div>
    </div><div class="stack context">${budget(state.config)}${itemView(false,state.item,state)}${goalSummary(state)}</div></div>`;
}
function goalSummary(state) {
  return `<section class="panel body"><h2>Your goal</h2>${bullets(state.goals.map(g =>
    g.status + ' · ' + state.mods.find(m => m.id === g.id).text + (g.min_roll == null ? '' : ' · minimum ' + g.min_roll)))}</section>`;
}
function executionItem() {
  return state.plan.starts?.[state.strategy] || state.item;
}
function executeView() {
  const steps = stepsFor(state.strategy);
  const s = steps[state.actionIndex];
  const strategy = state.plan.strategies.find(a => a.id === state.strategy);
  const c = state.config;
  const over = s && (c.spent >= c.budget || (s.cost != null && (s.cost > remaining(c) || s.cost > c.max_attempt)));
  return title('Execute and replan',btn('export','Export plan','export')) + `
    <div class="split">
      <div class="stack">
        ${!s || state.strategy === 'modify' ? planWarnings(state) : ''}
        ${s ? `<section class="panel body stack" id="step-info">
          <div><small>${esc(strategy.title)}</small><h2>${esc(s.currency)}</h2><p>${esc(strategy.detail)}</p></div>
          ${steps.length > 1 ? `<label>Choose one next action<select id="action">
            ${steps.map((a,i) => option(i, a.currency + ' · ' + money(a.cost) + (a.risks.length === 1 ? ' · ' + a.risks[0] : ''), state.actionIndex)).join('')}
          </select></label>` : ''}
          ${over ? warning(['Outside your budget or per-action limit. Stop here.']) : ''}
          <p>${esc(s.reason)}</p>
          <p class="certainty">${esc(s.certainty)}</p>
          ${benchView(s)}
          <div class="bar"><strong>Step cost · ${money(s.cost)}</strong>
          <span>${s.forced ? 'Guaranteed modifier' : s.probability == null ? 'Chance unknown' :
            (s.probability * 100).toPrecision(3) + '% · Experimental uniform weights'}</span></div>
          ${s.expired ? warning(['Quote expired. Check the cost before spending. You can still record a completed action.']) :
            (s.conditional || s.cost == null) ? warning(['Unpriced. Confirm the cost fits your budget before proceeding.']) : ''}
          ${estimateView(s)}
          <details><summary>Materials and price sources</summary>
            ${bullets(s.materials.map(k => {
              const q = state.plan.quotes[k];
              return k + ' · ' + money(q.value) + ' · ' + quoteLabel(q);
            }))}</details>
          <div><h3>At risk</h3>${s.risks.length ? warning(s.risks) : 'No removal risk identified.'}
          ${s.irreversible ? '<p class="risk">This action is irreversible.</p>' : ''}</div>
          <div class="outcomes">
            <div><strong>Hit</strong>${esc(s.success)}</div><div><strong>Alternative</strong>${esc(s.alternative)}</div>
            <div><strong>Miss</strong>${esc(s.miss)}</div>
          </div>
          ${s.pool?.length ? `<details><summary>Possible modifiers (${s.pool.length})</summary><div class="pool" tabindex="0">${bullets(s.pool)}</div></details>` : ''}
        </section>` : ''}
        <form id="result" class="panel body stack">
          <h2>Record your result</h2>
          <p>Paste the full item after one action. Include any purchase cost in the amount spent. A zero means you spent nothing.</p>
          <label>New item text<textarea id="result-text" required rows="5" maxlength="12000" spellcheck="false">${esc(state.result)}</textarea></label>
          <div class="fields">
            <label>Action taken<input id="performed" required maxlength="120" value="${esc(state.performed ?? s?.currency ?? '')}" placeholder="What changed?"></label>
            <label>Spent this step (${units[c.unit]})<input id="paid" required type="number" step="any" min="0" max="${MAX_AMOUNT}" value="${esc(state.paid)}"></label>
          </div>
          <div class="bar">${btn('previous','Plan','back','link')}${forward('Paste result and replan')}</div>
        </form>
      </div>
      <div class="stack context">${budget()}${itemView(false, executionItem())}${goalSummary(state)}</div>
    </div>`;
}
async function replan() {
  if (state.resultContext !== resultContext()) throw new Error('Reopen the selected action before recording it.');
  const payment = amount($('#paid').value);
  if (payment == null) throw new Error(amountError);
  const spent = (ticks(state.config.spent) + ticks(payment)) / SCALE;
  if (spent > MAX_AMOUNT) throw new Error('Total payments cannot exceed 10,000,000.');
  const entry = {text: $('#result-text').value.trim()};
  const item = await api('parse-item', entry);
  if (item.used_base !== state.item.used_base) throw new Error('Choose another item of the same type, or start a new craft.');
  const start = executionItem();
  const current = start.matched;
  const protectedBefore = start === state.item ? state.protected : current.map(a => a.mod_id);
  const initial = start === state.item ? state.entry : state.strategy === 'partial' ?
    {text:state.config.partial_text} : {base_name:start.base_name,item_level:start.item_level};
  const protectedIds = item.matched.filter(a => protectedBefore.includes(a.mod_id) ||
    !current.some(m => m.mod_id === a.mod_id)).map(a => a.mod_id);
  const record = {
    strategy: state.strategy, before: initial, after: entry, action: $('#performed').value, spent: payment,
    protected: [...protectedBefore], goals: structuredClone(state.goals), unit: state.config.unit
  };
  const points = currentPoints(state);
  const next = {...state, item, entry, history: [...state.history, record], protected: protectedIds,
    config: {...state.config, spent, risk: false},
    lost: current.filter(a => protectedBefore.includes(a.mod_id) && !protectedIds.includes(a.mod_id)).map(a => a.line),
    mode: 'paste', draft:null, lastIds: item.matched.map(a => a.mod_id), paid: '', performed: null, result: ''};
  if (state.strategy === 'partial') {
    delete next.config.partial_text;
    delete next.config.partial_price;
  }
  if (next.config.alternative === item.base_name) delete next.config.alternative;
  next.at = points.length;
  points[state.at] = {...points[state.at], next:next.at};
  next.points = [...points, {parent:state.at, record, ...pointOf(next)}];
  await calculate(next);
}
function showDialog(label, html) {
  modal.innerHTML = `
    <div class="bar"><h2 id="dialog-title">${label}</h2>
      <button type="button" class="link" data-action="close" aria-label="Close">${icon('close')}</button></div>
    <div id="dialog-error" role="alert" tabindex="-1"></div>
    <div id="dialog-status" role="status"></div>
    <button type="button" id="dialog-cancel" data-action="cancel" hidden>Cancel</button>
    <div id="dialog-body" class="stack">${html}</div>`;
  if (!modal.open) modal.showModal();
}
function priceDialog(draft = state.config.overrides) {
  const keys = [...new Set([...Object.keys(units), ...currencies(), ...Object.keys(draft)])].filter(k => k !== 'Exalted Orb');
  showDialog('Currency prices', `
    <form id="rates" class="stack">
      <div class="bar"><p>${esc(data.league)} · ${market.provider_league ? 'Provider confirmed' : 'Configured league'}<br>${esc(market.source || 'No provider data')} · ${esc(sourceTime())}</p>
        ${btn('refresh','Refresh','undo')}</div>
      ${warning([...(market.error ? [market.error] : []),...(staleMarket() ? ['Stale prices. Enter a current rate instead.'] : [])])}
      ${market.retry_after > 0 ? `<p>Next refresh available in about ${Math.ceil(market.retry_after / 60)} min.</p>` : ''}
      <p>Enter Exalted Orbs per unit. Manual prices replace provider values for this craft. Clear a field to remove its override.</p>
      <div class="rates">
        <div><strong>Currency</strong><strong>Provider</strong><strong>Manual (Ex)</strong></div>
        ${keys.map(k => `<div><label for="rate-${keys.indexOf(k)}">${esc(k)}</label>
          <span>${staleMarket() ? 'Stale' : market.prices?.[k] != null ? esc(market.prices[k]) + ' Ex' : 'Unavailable'}</span>
          <input name="${esc(k)}" id="rate-${keys.indexOf(k)}" type="number" step="any" min="0.0000000001" max="1000000000000" value="${esc(draft[k])}"></div>`).join('')}
      </div>
      <div class="bar">${btn('close','Cancel',null,'link')}${forward('Save prices')}</div>
    </form>`);
}
// A single next step stays in the same list. Several become separate routes.
function pointList(id) {
  const children = state.points.flatMap((p,i) => p.parent === id ? [i] : []);
  const {record:r} = state.points[id];
  const here = id === state.at;
  const n = pathTo(state.points,id).length - 1;
  const jump = here ? '<strong>You are here</strong>' :
    `<button type="button" data-action="visit" data-id="${id}" aria-label="Go here: ${n ? 'step ' + n + ', ' + esc(r.action) : 'starting item'}">Go here</button>`;
  return `<div class="bar point"${here ? ' aria-current="step"' : ''}>${r ? `<details><summary>${n}. ${esc(r.action)} · ${money(r.spent,r.unit)}</summary>
      <h3>Before</h3><pre>${esc(r.before.text || (r.before.base_name + ' · ilvl ' + r.before.item_level))}</pre>
      <h3>After</h3><pre>${esc(r.after.text)}</pre>
      <h3>Goals for this step</h3>${bullets(r.goals.map(g => g.status + ' · ' + (mod(g.id)?.text || g.id)))}
    </details>` : '<span>Starting item</span>'}${jump}</div>
    ${children.length === 1 ? pointList(children[0]) : children.map((c,i) =>
      `<section class="route-branch"><h3>Route ${i + 1} from ${n ? 'step ' + n : 'the starting item'}</h3>${pointList(c)}</section>`).join('')}`;
}
function historyDialog() {
  refreshPrices();
  invalidateIfChanged();
  const where = saveFailed ? 'This browser is not saving your crafts. Export before closing this tab to keep a copy.' : 'Your craft is saved in this browser.';
  showDialog('Craft history', state.points.length ? `
    ${budget()}
    ${state.historical ? `<p>Historical plan · ${money(state.historical.input.budget,state.historical.input.unit)} budget.
      ${state.plan ? 'The original quotes are included for reference.' : 'Settings changed. Compare again for current recommendations.'}</p>` : ''}
    <p>Go to any point to plan again from there. The item and the amount spent go back to that point here. Nothing is undone in the game. ${where}</p>
    <div class="points">${pointList(0)}</div>
    ${btn('export','Export plan and history','export')}` : `<p>Record a result from the plan to see your steps here. ${where}</p>`);
}
function exportPlan() {
  refreshPrices();
  invalidateIfChanged();
  const input = planRequest();
  const snapshot = {patch:data.patch, revision:data.revision, league:data.league,
    probabilityModel:input.experimental ? "assumed_uniform" : "eligibility_only",
    market:currentMarket(),
    item:state.item, input, remaining:remaining(input), plan:state.plan,
    historicalPlan:state.historical ?? null, history:state.history,
    points:state.points.length ? currentPoints(state) : [], currentPoint:state.at};
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(snapshot,null,2)], {type:'application/json'}));
  a.download = 'craftpath-plan.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href),1000);
}

function resultContext() {
  const s = stepsFor(state.strategy)[state.actionIndex];
  const start = executionItem();
  return JSON.stringify([state.entry, state.config.unit, state.strategy, start.base_name, start.item_level,
    state.strategy === 'partial' ? [state.config.partial_text,state.config.partial_price] : null,
    state.strategy === 'scratch' ? state.config.base_price : null, s?.currency, s?.materials, s?.risks]);
}
function enterExecution(id, index = 0) {
  state.strategy = id;
  state.actionIndex = index;
  const context = resultContext();
  if (state.resultContext !== context) {
    state.resultContext = context;
    state.performed = null;
    state.result = state.paid = '';
  }
  go(4);
}
const requiredError = 'Choose at least one required modifier.';
function clearRequiredError() {
  if ($('#error').textContent === requiredError && state.goals.some(g => g.status === 'required')) notice('');
}
function updateGoals(focusIndex) {
  invalidateIfChanged();
  targets();
  filterMods();
  const controls = document.querySelectorAll('[data-goal]');
  (controls[focusIndex] || $('#search')).focus();
}
function boot() {
  return run('Loading item data…', async () => {
    data = await api('workspace');
    [market,library] = await Promise.all([
      api('market').catch(() => ({prices:{}, error:'Price data unavailable. Use manual overrides.'})),
      api('library').catch(() => ({templates:[],error:'The guide catalogue is unavailable. You can still choose any supported base.'}))
    ]);
    $('#league').textContent = data.league;
    $('#site-nav').innerHTML = libraryNav('/',true);
    const params = new URLSearchParams(location.search);
    const template = library.templates.find(t => t.id === params.get('template'));
    if (template) return loadTemplate(template);
    const base = data.bases.find(b => b.name === params.get('base'));
    if (base) {
      const level = Math.max(1,Math.min(100,Number(params.get('level')) || 82));
      await loadItem({base_name:base.name,item_level:level});
      const wanted = (params.get('goals') || '').split(',').filter(Boolean);
      for (const id of wanted) {
        const m = mod(id);
        if (m && !conflict(m) && state.goals.length < 6) state.goals.push({id,status:'required'});
      }
      updateGoals(0);
      return;
    }
    go(0);
    if (library.error) notice(library.error);
  }).then(() => {
    if ($('#stage .loading')) $('#stage .loading').innerHTML = btn('retry','Try again','undo');
  });
}
async function loadTemplate(template) {
  await loadItem({base_name:template.base_name,item_level:template.item_level});
  state.goals = template.goals.filter(g => mod(g.id)?.level <= state.item.item_level).map(g => ({...g}));
  updateGoals(0);
}
function confirmNew(start) {
  showDialog('Start a new craft?', `
    <p>${saveFailed ? 'This clears your item, goals, budget, prices and history. This browser is not saving crafts, so export first to keep a copy.' :
      'This starts with an empty page. Your current craft stays under Saved crafts on the first page once it has a goal.'}</p>
    ${state.plan || state.points.length ? btn('export','Export session','export') : ''}
    <div class="bar">${btn('close','Cancel')}${btn('confirm','Start new craft','plus','primary')}</div>`);
  $('[data-action=confirm]').onclick = () => {
    modal.close();
    save();
    state = fresh();
    go(0);
    start?.();
  };
}
const actions = {
  retry: boot,
  prices: () => priceDialog(),
  history: historyDialog,
  back: () => run('Going back a step…', () => visit(state.points[state.at].parent)),
  forward: () => run('Going forward a step…', () => visit(state.points[state.at].next)),
  visit: ({id}) => {
    modal.close();
    return run('Opening this point…', () => visit(Number(id)));
  },
  resume: ({id}) => run('Opening your saved craft…', () => resume(id)),
  forget: ({id}) => {
    store(savedCrafts().filter(c => c.id !== id));
    go(0);
  },
  export: exportPlan,
  close: () => modal.close(),
  cancel: () => task?.abort(),
  reset: () => confirmNew(),
  confirm: () => {},
  help: () => showDialog('Using CraftPath', `
    <p>Paste English item text from the game or trade. Check the exact base, level and every affix. Use Edit item to correct an import.</p>
    <p>Choose required goals and protect valuable modifiers. Add current asking prices, then compare your options. You perform every action yourself in game.</p>
    <p>Record your actual spend and paste each result to replan. Use Step back or History to return to an earlier point and try another route. Your newest ${MAX_SAVED} crafts are saved in this browser. Export the plan to keep a copy elsewhere.</p>
    <p>Modifier eligibility comes from Path of Building. Actual spawn rates are unknown. Unverified operations are blocked.</p>
    ${tradeLink()}`),
  go: ({to}) => {
    if (Number(to) !== state.step) go(Number(to));
  },
  previous: () => go(state.step - 1),
  edit: () => go(0),
  clear: () => {
    state.draft = '';
    $('#raw').value = '';
    $('#raw').focus();
  },
  mode: ({mode}) => {
    state.mode = mode;
    go(0);
    $(mode === 'paste' ? '#raw' : '#base').focus();
  },
  family: ({id}) => {
    state.mode = 'build';
    state.family = id;
    state.pool = state.base = '';
    go(0);
    $('#pool').focus();
  },
  template: ({id}) => {
    const template = library.templates.find(t => t.id === id);
    if (!template) return notice('This template is unavailable. Choose a base to create your own goal.');
    const load = () => run('Loading equipment goal…', () => loadTemplate(template));
    if (state.item) confirmNew(load); else load();
  },
  'template-goal': () => {
    const template = library.templates.find(t => t.token === state.item.used_base);
    if (!template) return;
    state.goals = template.goals.filter(g => mod(g.id)?.level <= state.item.item_level).map(g => ({...g}));
    updateGoals(0);
    if (!state.goals.length) notice('Choose a lower tier for this item level.');
  },
  sample: ({key}) => {
    const load = () => run('Importing example…', () => loadItem({text:data.examples[key]},key));
    if (state.item) confirmNew(load);
    else load();
  },
  preset: () => {
    applyPreset(state.item.used_base);
    updateGoals(0);
    if (!state.goals.length) notice('This item level is too low for the preset. Select a lower tier.');
  },
  remove: ({i}) => {
    state.goals.splice(i,1);
    updateGoals(i);
  },
  add: ({id}) => {
    if (conflict(mod(id))) return;
    state.goals.push({id,status:'required'});
    updateGoals(state.goals.length - 1);
  },
  all: () => {
    document.querySelectorAll('[name=allowed]').forEach(el => el.checked = true);
    readOptions();
  },
  none: () => {
    document.querySelectorAll('[name=allowed]').forEach(el => el.checked = false);
    readOptions();
  },
  'method-group': ({id}) => {
    const pattern = id === 'essence' ? /Essence/ : id === 'add' ? /Transmutation|Augmentation|Regal|Exalted/ : /Chaos|Annulment|Divine|Iron|Hide|Gold/;
    document.querySelectorAll('[name=allowed]').forEach(el => el.checked = pattern.test(el.value));
    readOptions();
  },
  partial: () => {
    $('#partial').value = data.examples.partial;
    $('#partial_price').value = '';
    const alternative = $('[name=alternative]');
    if (alternative) alternative.value = state.item.base_name === 'Primed Quiver' ? '' : 'Primed Quiver';
    readOptions();
    $('#partial').focus();
  },
  execute: ({id}) => enterExecution(id),
  track: () => {
    enterExecution('');
    $('#result-text').focus();
  },
  refresh: () => run('Refreshing rates…', async () => {
    const draft = Object.fromEntries(new FormData($('#rates')));
    market = await api('market', {});
    invalidatePlan();
    sources();
    priceDialog(draft);
    if (state.step >= 3) go(2);
  })
};
modal.addEventListener('cancel', e => {
  if (task) { e.preventDefault(); task.abort(); }
});
$('#cancel').addEventListener('click', actions.cancel);
document.addEventListener('click', e => {
  const currentNav = e.target.closest('#site-nav a[aria-current="page"], a.brand');
  if (currentNav) { e.preventDefault(); if (!task && data && !state.item) go(0); return; }
  const button = e.target.closest('button[data-action]');
  if (button && (!task || button.dataset.action === 'cancel')) actions[button.dataset.action](button.dataset);
});
document.addEventListener('focusin', ({target:el}) => {
  if (el.id === 'performed') el.dataset.actionBeforeEdit = el.value;
});
document.addEventListener('input', ({target:el}) => {
  switch (el.id) {
    case 'raw': state.draft = el.value; break;
    case 'family': state.family = el.value; state.pool = state.base = ''; go(0); $('#pool').focus(); break;
    case 'pool': state.pool = el.value; state.base = ''; go(0); $('#base').focus(); break;
    case 'base':
      state.base = el.value;
      syncBaseChoice();
      if ($('#family')) $('#family').value = state.family;
      if ($('#pool')) $('#pool').innerHTML = option('','Choose an item class',state.pool) + classOptions().map(([id,label]) => option(id,label,state.pool)).join('');
      if ($('#bases')) $('#bases').innerHTML = baseChoices().map(b => option(b.name,b.class_name)).join('');
      previewBase();
      break;
    case 'level': state.level = el.value; break;
    case 'search': state.search = el.value; filterMods(); break;
    case 'side': state.side = el.value; filterMods(); break;
    case 'method-filter': state.methodFilter = el.value; filterMods(); break;
    case 'action': enterExecution(state.strategy,Number(el.value)); $('#action').focus(); break;
    case 'performed': {
      // Completing an initially blank description is one edit, not a new
      // action on every keystroke. Existing action changes still clear drafts.
      const previousAction = el.dataset.actionBeforeEdit ?? el.defaultValue;
      if (previousAction && state.performed !== el.value) {
        state.result = state.paid = $('#paid').value = $('#result-text').value = '';
      }
      state.performed = el.value;
      break;
    }
    case 'paid': state.paid = el.value; break;
    case 'result-text': state.result = el.value; break;
  }
  const {protect, goal, roll} = el.dataset;
  if (protect != null) {
    state.protected = [...document.querySelectorAll('[data-protect]:checked')].map(i => i.dataset.protect);
    el.nextElementSibling.textContent = el.checked ? 'Protect' : 'Sacrifice';
  }
  if (goal != null) {
    state.goals[goal].status = el.value;
    clearRequiredError();
  }
  if (roll != null) {
    if (!el.value) delete state.goals[roll].min_roll;
    else state.goals[roll].min_roll = Number(el.value);
  }
  if (el.form?.id === 'options') readOptions();
  if (protect != null || goal != null || roll != null) invalidateIfChanged();
});
document.addEventListener('submit', e => {
  e.preventDefault();
  if (task) return;
  notice('');
  switch (e.target.id) {
    case 'start': {
      const entry = state.mode === 'paste' ? {text:$('#raw').value.trim()} : {base_name:previewBase(),item_level:Number($('#level').value)};
      if (!entry.text && !entry.base_name) return notice('Paste item text or select an exact base name.');
      return run('Checking item and modifier pool…', () => loadItem(entry));
    }
    case 'goal':
      for (const side of ['Prefix', 'Suffix']) {
        if (state.goals.filter(g => mod(g.id).type === side).length > sideCapacity(side)) {
          return notice('Too many goals for this base. It allows ' + sideCapacity(side) + ' ' + side.toLowerCase() + 'es.');
        }
      }
      if (!state.goals.some(g => g.status === 'required')) return notice(requiredError);
      return go(2);
    case 'options': return run('Checking legal actions and costs…', plan);
    case 'result': return run('Checking the result and updating your plan…', replan);
    case 'rates': {
      const rates = new FormData(e.target);
      state.config.overrides = Object.fromEntries([...rates].filter(([,v]) => v).map(([k,v]) => [k,Number(v)]));
      invalidateIfChanged();
      modal.close();
      sources();
      if (state.step >= 3) go(2);
    }
  }
});
boot();
// Only a user request contacts the provider. Preserve live result controls,
// cursor and open material details when an estimate expires mid-entry.
function refreshPrices() {
  if (!data || task) return;
  if (staleMarket() && !$('#sources button')?.textContent.includes('Stale')) {
    sources();
    if (modal.open && $('#rates')) {
      $('#rates').insertAdjacentHTML('afterbegin', warning(['Stale prices. Enter a current rate instead.']));
      document.querySelectorAll('.rates span').forEach(el => el.textContent = 'Stale');
    }
  }
  if (!expireQuotes(state)) return;
  if (state.step === 3) $('#stage').innerHTML = planView(state);
  if (state.step === 4 && $('#step-info')) {
    const page = document.createElement('div');
    page.innerHTML = executeView();
    const replacement = page.querySelector('#step-info');
    const focused = $('#action')?.matches(':focus');
    $('#step-info').querySelectorAll('details').forEach((detail,i) => {
      replacement.querySelectorAll('details')[i].open = detail.open;
    });
    $('#step-info').replaceWith(replacement);
    if (focused) $('#action').focus({preventScroll:true});
  }
}
setInterval(refreshPrices, 1000);
// Edits between page changes are saved when the tab is hidden or closed.
window.addEventListener('pagehide', save);
document.addEventListener('visibilitychange', () => { if (document.hidden) save(); });
window.addEventListener('focus', refreshPrices);
document.addEventListener('visibilitychange', refreshPrices);
