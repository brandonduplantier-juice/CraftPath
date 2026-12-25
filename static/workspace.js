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
// Every game picture goes through here. See static/game/README.md to swap or remove them.
const picture = (name, token = name, style = '') => Object.hasOwn(art,name) ?
  `<img class="art ${style}" src="/static/game/${esc(art[name])}" data-token="${esc(token)}" alt="" loading="lazy">` : equipmentIcon(token,style);
const btn = (action, label, symbol, style = '') => `<button type="button" data-action="${action}" class="${style}">${symbol ? icon(symbol) : ''}${label}</button>`;
const forward = label => `<button type="submit" class="primary">${label}${icon('next')}</button>`;
const option = (id, label, current) => `<option value="${esc(id)}"${current === id ? ' selected' : ''}>${esc(label)}</option>`;
const bullets = arr => arr?.length ? `<ul>${arr.map(t => `<li>${esc(t)}</li>`).join('')}</ul>` : '';
const warning = arr => arr?.length ? `<div class="warning">${bullets(arr)}</div>` : '';
const checked = condition => condition ? ' checked' : '';
// Views keep the step numbers older saved crafts use. 1 and 2 were pages that are now part of setup.
const SETUP = 0, COMPARE = 3, CRAFT = 4;
const tabs = [[SETUP,'Setup'], [CRAFT,'Craft'], [COMPARE,'Compare']];
const units = {'Divine Orb': 'Div', 'Exalted Orb': 'Ex', 'Chaos Orb': 'Chaos'};
function fresh() {
  return {
    id: crypto.randomUUID?.() ?? String(Math.random()).slice(2), points: [], at: 0,
    step: SETUP, mode: 'paste', entry: {text: ''}, level: 82, menu: {}, find: '',
    item: null, mods: [], goals: [], slot: '', stat: '', search: '', protected: [], history: [],
    config: {unit: 'Exalted Orb', spent: 0, overrides: {}, priority: 'safest', experimental: false, risk: false},
    plan: null, strategy: '', actionIndex: 0, result: '', paid: '', outcome: null
  };
}
let state = fresh();
let data;
let library = {templates:[]};
let market = {prices: {}};
let art = {};
let pricesReady = Promise.resolve();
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
// The server always works with a budget. No limit is sent as the largest amount it accepts.
const budgetFor = c => c.budget ?? MAX_AMOUNT;
const amountError = 'Use an amount from 0 to 10,000,000 with at most 8 decimal places.';
const money = (n, unit = state.config.unit) => n == null ? 'Unknown' :
  Number(n).toLocaleString('en-US', {maximumFractionDigits: 8}) + ' ' + units[unit];
const mod = id => state.mods.find(m => m.id === id);
const tradeLink = (base = state.item?.base_name, level = state.item?.item_level || state.level, rarity = '') =>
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
  checkRestart(p);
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
      string(s.certainty) && s.certainty && bool(s.reveals) && price(s.estimate) && Array.isArray(s.bench) &&
      s.bench.every(b => string(b?.station) && string(b.how)) &&
      strings(s.risks) && strings(s.pool) && [s.conditional,s.irreversible,s.forced].every(bool) &&
      price(s.cost) && s.conditional === (s.cost === null) && price(s.probability) && s.probability <= 1);
    const components = s.materials.map(k => p.quotes[k].value);
    expectResponse(s.currency === materialList(s.materials).join(' + ') &&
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
function toolsView(next) {
  const rate = !staleMarket() && market.prices?.['Divine Orb'];
  return (rate ? `<span class="rate">${picture('Divine Orb')}<span>1 Divine = ${esc(Number(rate).toLocaleString('en-US',{maximumFractionDigits:0}))} Exalted</span></span>` : '') +
    btn('prices','Prices','money','link') + btn('saved','Saved crafts','data','link') + btn('history','History','history','link') +
    btn('help','Help','help','link') + (next.item ? btn('reset','New craft','plus','link') : '');
}
function go(step, next = state) {
  if (step === 1 || step === 2) step = SETUP;
  if (step !== SETUP) expireQuotes(next);
  const tools = toolsView(next);
  const progress = tabs.map(([id,name]) => `
    <li><button data-action="go" data-to="${id}" ${id !== SETUP && !next.plan ? 'disabled' : ''}
      ${id === step ? 'aria-current="step"' : ''}>${name}</button></li>`).join('');
  // Render the plan from the candidate session, without installing it. Retain
  // the actual old nodes (including the form controls) until rendering succeeds.
  const view = {[SETUP]:setupView, [COMPARE]:planView, [CRAFT]:craftView}[step](next);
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
    document.title = tabs.find(([id]) => id === step)[1] + ' · CraftPath';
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
  document.body.dataset.place = step === CRAFT && placeOf(stepNow());
  save();
}
const title = (text, info = '') => `<div class="heading"><h1 tabindex="-1">${text}</h1>${info}</div>`;
const classNames = {Warstaff:'Quarterstaff', TowerShield:'Tower Shield', CrestShield:'Crest Shield', TrapTool:'Trap'};
const className = name => classNames[name] || name;
// The menu nests family, then class, then the kind of base where one class has several.
const kindNames = {str:'Armour', dex:'Evasion', int:'Energy shield', cannon:'Cannon'};
function kindName(token) {
  const kinds = token.replace(/^(body|boots|gloves|helmet|shield|staff|wand|crossbow)_?/,'').split('_').filter(Boolean);
  if (kinds.includes('ring')) return 'All three with a ring slot';
  if (kinds.join() === 'str,dex,int') return 'All three';
  return kinds.length ? kinds.map(k => kindNames[k] || k[0].toUpperCase() + k.slice(1)).join(' and ') : 'Standard';
}
const menuRow = (depth, level, id, label, open, image) => `<button type="button" class="menu-row depth-${depth}" data-action="menu" data-level="${level}" data-id="${esc(id)}" aria-expanded="${open}">
  ${image}<span>${esc(label)}</span><span class="mark" aria-hidden="true">${open ? '−' : '+'}</span></button>`;
const baseRows = bases => `<div class="base-list">${bases.map(b => `<button type="button" class="menu-row base" data-action="base" data-name="${esc(b.name)}"
  ${b.name === state.item?.base_name ? 'aria-current="true"' : ''}>${picture(b.name,b.token)}<span>${esc(b.name)}${b.implicit ? `<small>${esc(b.implicit)}</small>` : ''}</span></button>`).join('')}</div>`;
const familyPictures = {weapons:'Warmonger Bow', armour:'Slipstrike Vest', jewellery:'Ruby Ring', offhands:'Primed Quiver'};
function menuView() {
  const find = state.find.trim().toLowerCase();
  if (find) {
    const hits = data.bases.filter(b => (b.name + ' ' + className(b.class_name)).toLowerCase().includes(find));
    return hits.length ? baseRows(hits.slice(0,40)) + (hits.length > 40 ? `<p class="hint">Showing 40 of ${hits.length}. Type more of the name.</p>` : '') :
      '<p class="hint">No base has that name.</p>';
  }
  const {family, group, kind} = state.menu;
  return families.map(f => {
    const open = family === f.id;
    const bases = open ? data.bases.filter(b => familyFor(b.token) === f.id) : [];
    const groups = [...new Set(bases.map(b => b.class_name))].sort((a,b) => className(a).localeCompare(className(b)));
    return menuRow(1,'family',f.id,f.label,open,picture(familyPictures[f.id],f.id)) + groups.map(g => {
      const inside = bases.filter(b => b.class_name === g);
      const kinds = [...new Set(inside.map(b => b.token))];
      return menuRow(2,'group',g,className(g),group === g,'') + (group !== g ? '' : kinds.length === 1 ? baseRows(inside) :
        kinds.map(k => menuRow(3,'kind',k,kindName(k),kind === k,'') + (kind === k ? baseRows(inside.filter(b => b.token === k)) : '')).join(''));
    }).join('');
  }).join('');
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
function chooserView() {
  return `<form id="start" class="panel body stack">
      <div><label for="raw" class="label">Paste an item you own</label>
        <p>In the game, hover the item and press <span class="key-combo"><kbd>Ctrl</kbd> + <kbd>C</kbd></span>. Then paste it here.</p></div>
      <textarea id="raw" required maxlength="12000" rows="5" spellcheck="false" placeholder="Paste item text">${esc(state.draft ?? state.entry.text)}</textarea>
      <div class="bar">${btn('clear','Clear',null,'link')}<button type="submit">Read item</button></div>
    </form>
    <form id="pick" class="panel">
      <div class="body stack"><h3>Or pick a base</h3>
        <div class="pair"><label>Find a base<input id="base" type="search" autocomplete="off" placeholder="Bow, vest, ring…" value="${esc(state.find)}"></label>
        <label>Item level<input id="level" type="number" required min="1" max="100" value="${esc(state.level)}"></label></div></div>
      <button type="submit" hidden>Use this base</button>
      <div id="menu">${menuView()}</div>
    </form>`;
}
function examplesView() {
  return `<div class="panel body stack examples">
    <p>Paste an item or pick a base first. Then choose the stats you want here.</p>
    <h3>Or start from an example</h3>
    ${[['quiver','Ice Shot quiver','Make room for attack speed','Serrated Quiver'],['bow','Physical bow','Balance physical and cold damage','Warmonger Bow']].map(([key,label,sub,base]) =>
      `<button type="button" class="sample" data-action="sample" data-key="${key}">${picture(base,key)}<span><strong>${label}</strong>${sub}</span>${icon('next')}</button>`).join('')}
    ${exampleTemplates().map(t => `<button type="button" class="sample" data-action="template" data-id="${esc(t.id)}">
      ${picture(t.base_name,t.token)}<span><strong>${esc(t.title)}</strong>${esc(t.base_name)}</span>${icon('next')}</button>`).join('')}
    <p><a href="/guides" target="_blank" rel="noopener">See all guides ↗</a></p></div>`;
}
function setupView(s) {
  const it = s.item;
  const token = it?.used_base;
  const suggestion = !it ? '' : data.presets[token]?.length ? btn('preset',token === 'bow' ? 'Physical bow preset' : 'Ice Shot preset','plus') :
    library.templates.some(t => t.token === token) ? btn('template-goal','Suggested goals','plus') : '';
  return `<h1 tabindex="-1" class="sr-only">Set up your craft</h1>
    ${it ? '' : savedView(s)}
    <div class="columns">
      <section class="stack" aria-labelledby="own"><h2 id="own">1. Your item</h2>
        ${it ? itemView(true) + `<details id="change" class="panel chooser"><summary>Use a different item</summary>${chooserView()}</details>` : chooserView()}
      </section>
      <section class="stack" id="goal" aria-labelledby="want"><div class="bar"><h2 id="want">2. The stats you want</h2>${suggestion}</div>
        ${it ? `<div id="targets" class="stack">${slotsView()}</div>${optionsView()}` : examplesView()}
      </section>
      <section class="stack" aria-labelledby="finished"><h2 id="finished">3. Your finished item</h2>
        ${it ? `<div id="preview">${previewView()}</div>
          <button type="submit" form="options" class="primary big">${s.points.length ? 'Continue crafting' : 'Start crafting'}</button>` :
          '<div class="waiting">Your finished item appears here.</div>'}
      </section>
    </div>`;
}
const pickBase = name => run('Loading this base…', () => {
  const level = Number($('#level').value);
  if (!Number.isInteger(level) || level < 1 || level > 100) throw new Error('Item level must be a whole number from 1 to 100.');
  state.mode = 'build';
  return loadItem({base_name:name,item_level:level});
});
const goalMods = pool => [...pool.prefixes, ...pool.suffixes, ...pool.essence_goals, ...pool.well_goals];
async function loadItem(entry, sample) {
  const item = await api('parse-item', entry);
  if (!item.used_base) throw new Error(item.warnings?.join(' ') || 'Include the exact item base and item level.');
  const pool = await api('mods/' + encodeURIComponent(item.used_base));
  const mods = goalMods(pool);
  const same = state.item?.used_base === item.used_base && !sample;
  if (same) {
    state.goals = state.goals.filter(g => mods.find(m => m.id === g.id)?.level <= item.item_level);
  }
  if (!same) {
    state.goals = [];
    state.search = '';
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
  state.level = item.item_level;
  state.slot = state.stat = state.find = '';
  state.protected = item.matched.filter(a => !same || state.protected.includes(a.mod_id) ||
    !state.lastIds?.includes(a.mod_id)).map(a => a.mod_id);
  state.lastIds = item.matched.map(a => a.mod_id);
  state.config.risk = false;
  if (sample) {
    state.mode = 'paste';
    state.config = {...fresh().config,overrides:state.config.overrides,priority:state.config.priority};
    applyPreset(sample);
  }
  go(SETUP);
}
function applyPreset(token) {
  const eligible = data.presets[token]?.filter(g => mod(g.id)?.level <= state.item.item_level) || [];
  state.goals = eligible.map(g => ({...g}));
  if (token === 'quiver' && state.item.base_name !== 'Primed Quiver') state.config.alternative = 'Primed Quiver';
}

// A goal is met by a line of the same kind that is at least as strong.
function meets(goal, it, mods) {
  const want = mods.find(m => m.id === goal.id);
  return it.matched.some(a => {
    const has = mods.find(m => m.id === a.mod_id);
    return (a.mod_id === goal.id || (has && has.group === want.group && has.type === want.type && has.level >= want.level)) &&
      (goal.min_roll == null || a.values[0] >= goal.min_roll);
  });
}
const goalLines = (it, goals, mods) => new Set(it.matched.filter(a =>
  goals.some(g => meets(g,{matched:[a]},mods))).map(a => a.mod_id));
function itemView(edit = false, it = state.item, session = state, {risks = [], before = null} = {}) {
  const token = it.used_base;
  const dps = it.dps;
  const wanted = goalLines(it,session.goals,session.mods);
  function affix(a) {
    const special = ['crafted','fractured','desecrated','forgemark'].filter(k => a[k]);
    const kept = it !== session.item || session.protected.includes(a.mod_id);
    const isNew = before && !before.matched.some(b => b.mod_id === a.mod_id);
    const tag = risks.includes(a.line) ? '<small class="tag risk">At risk</small>' : isNew ? `<small class="tag new">${wanted.has(a.mod_id) ? 'New goal' : 'New'}</small>` :
      wanted.has(a.mod_id) ? '<small class="tag">Goal</small>' : before || kept ? '' : '<small class="tag">Can lose</small>';
    return `<div class="affix"><b>${a.tier != null ? 'T' + esc(a.tier) : '?'}</b>
      <span>${esc(a.line)}${special.length ? `<small>${esc(special.join(' · '))}</small>` : ''}</span>
      ${edit ? `<label class="guard"><input type="checkbox" data-protect="${esc(a.mod_id)}"
        aria-label="Protect ${esc(a.line)}"${checked(kept)}><span>${kept ? 'Keep' : 'Can lose'}</span></label>` : tag}</div>`;
  }
  const side = name => {
    const open = name === 'Prefix' ? it.open_prefixes : it.open_suffixes;
    const slots = it.safe && !edit ? Math.max(0,open) : 0;
    return `<div class="${name}"><h3>${name}es <small>${!it.safe ? 'Check slots' : it.rarity === 'Normal' ? 'None yet' : esc(open) + ' open'}</small></h3>
      ${it.matched.filter(a => a.affix_type === name).map(affix).join('')}
      ${'<div class="affix empty"><span>Open slot</span></div>'.repeat(slots)}</div>`;
  };
  return `<div class="panel item">
    <div class="item-head ${esc(it.rarity.toLowerCase())}">
      <h3>${esc(it.name || it.base_name)}</h3>
      ${it.name && it.name !== it.base_name ? `<span>${esc(it.base_name)}</span>` : ''}
      <small>${esc(it.rarity)} · Item level ${esc(it.item_level)}${it.corrupted ? ' · Corrupted' : ''}</small>
    </div>
    <div class="item-art">${picture(it.base_name,token)}</div>
    <div class="body stack">
      ${it.quality || it.sockets?.length ? `<div>Quality ${esc(it.quality || 0)}% ${it.sockets?.length ? ' · Sockets ' + esc(it.sockets) : ''}</div>` : ''}
      ${it.runes?.length ? `<div><h3>Runes</h3>${bullets(it.runes)}</div>` : ''}
      ${it.implicits.length ? `<div class="implicit">${it.implicits.map(i => esc(i.line)).join('<br>')}</div>` : ''}
      ${dps ? `<div><h3>Weapon DPS${it.dps_status === 'partial' ? ' · Partial' : ''}</h3>
        ${['physical','elemental','chaos'].filter(k => dps[k] != null && (k !== 'chaos' || dps[k]))
          .map(k => esc(dps[k]) + ' ' + k).join(' · ')}<br>
        ${dps.total == null ? 'Total unavailable' : esc(dps.total) + ' total'} · ${esc(dps.aps)} attacks/s</div>` : ''}
      ${edit && it.matched.length ? '<p>Uncheck a stat if the plan may replace it.</p>' : ''}
      ${side('Prefix')}${side('Suffix')}
      ${it.unmatched.length ? `<div><h3>Unidentified</h3>${bullets(it.unmatched)}</div>` : ''}
      ${warning(it.warnings)}
      ${!it.safe ? '<strong>Modification blocked. Correct the import or compare other bases.</strong>' : ''}
      ${edit ? `<div class="context-links"><a href="/equipment?pool=${encodeURIComponent(token)}&base=${encodeURIComponent(it.base_name)}&level=${it.item_level}" target="_blank" rel="noopener">Browse this item's stats ↗</a></div>
        ${btn('edit', 'Edit item', 'paste')}` : ''}
    </div>
  </div>`;
}
// What the item looks like with every goal on it. Lines the plan may replace are left out.
function previewView() {
  const it = state.item;
  const kept = it.matched.filter(a => state.protected.includes(a.mod_id));
  const side = name => {
    const goals = sideGoals(name).map(g => mod(g.id));
    const rows = goals.map(m => `<div class="affix"><span>${esc(m.text)}</span><small class="tag">Goal</small></div>`);
    const extra = kept.filter(a => a.affix_type === name && !goals.some(m => m.id === a.mod_id || m.group === mod(a.mod_id)?.group))
      .map(a => `<div class="affix"><span>${esc(a.line)}</span><small class="tag">Kept</small></div>`);
    const free = Math.max(0,sideCapacity(name) - rows.length - extra.length);
    return `<div class="${name}"><h3>${name}es</h3>${rows.join('')}${extra.join('')}${'<div class="affix empty"><span>Any stat</span></div>'.repeat(free)}</div>`;
  };
  return `<div class="panel item"><div class="item-head rare"><h3>${esc(it.base_name)}</h3><small>Rare · Item level ${esc(it.item_level)}</small></div>
    <div class="item-art">${picture(it.base_name,it.used_base)}</div><div class="body stack">${side('Prefix')}${side('Suffix')}</div></div>`;
}
const sideGoals = (side, s = state) => s.goals.filter(g => s.mods.find(m => m.id === g.id)?.type === side);
const sideNames = {Prefix:['prefix','prefixes'], Suffix:['suffix','suffixes']};
// The goal in the open slot, as its place in state.goals. -1 for an empty slot.
function slotGoal() {
  const [side,i] = state.slot.split(':');
  return state.goals.indexOf(sideGoals(side)[i]);
}
function slotView(side, i) {
  const goal = sideGoals(side)[i];
  const id = `${side}:${i}`;
  const open = state.slot === id;
  const m = goal && mod(goal.id);
  const at = state.goals.indexOf(goal);
  return `<div class="slot ${side}${open ? ' open' : ''}">
    <button type="button" class="slot-head" data-action="slot" data-id="${id}" aria-expanded="${open}">
      <small>${side}</small><span>${m ? esc(m.text) : 'Any stat is fine'}</span>
      <b>${m ? (m.tier != null ? `Tier ${esc(m.tier)}${m.tier > 1 ? ' or better' : ''}` : 'Special') + (goal.status === 'required' ? '' : ' · ' + goal.status) : 'Choose'}</b></button>
    ${m ? `<div class="slot-edit"${open ? '' : ' hidden'}>
      <label>How important<select data-goal="${at}" aria-label="Priority for ${esc(m.text)}">
        ${['required','preferred','optional'].map(v => option(v,v[0].toUpperCase()+v.slice(1),goal.status)).join('')}</select></label>
      <label>Lowest roll (optional)<input data-roll="${at}" type="number" min="0" step="any" aria-label="Minimum roll for ${esc(m.text)}" placeholder="Any" value="${esc(goal.min_roll)}"></label>
      <button type="button" data-action="remove" data-i="${at}" aria-label="Remove ${esc(m.text)}">Remove</button></div>` : ''}
    ${open ? `<div class="picker">
      <div class="pair"><label>Find a stat<input id="search" type="search" placeholder="Life, resistance, damage…" value="${esc(state.search)}"></label>
      <label>Show<select id="method-filter">${[['','All stats'],['essence','From an Essence'],['greater','Greater Exalted'],['perfect','Perfect Exalted']].map(([v,l]) => option(v,l,state.methodFilter)).join('')}</select></label></div>
      <div id="found" role="status"></div>
      <div id="results" tabindex="0" role="region" aria-label="Matching stats"></div></div>` : ''}
  </div>`;
}
function slotsView() {
  return ['Prefix','Suffix'].map(side => {
    const n = Math.max(sideCapacity(side),sideGoals(side).length);
    return `<div class="slots ${side}"><h3>${n} ${sideNames[side][n === 1 ? 0 : 1]}</h3>${Array.from({length:n},(_,i) => slotView(side,i)).join('')}</div>`;
  }).join('') + '<p class="hint">Tier 1 is the strongest. Pick the weakest tier you would accept. Each extra stat makes the craft cost more.</p>';
}
function sideCapacity(type) {
  return state.item.rare_capacity?.[type] ?? 0;
}
function conflict(m) {
  const others = state.goals.filter((g,i) => i !== (state.slot ? slotGoal() : -1)).map(g => mod(g.id));
  if (m.level > state.item.item_level) return 'Level too low';
  if (others.some(o => o.group === m.group)) return 'Already chosen';
  // Orbs cannot add these. A grown item that already has one can still keep it as a goal.
  if (m.only_from && others.some(o => o.source === m.source)) return m.source === 'essence' ? 'Only one Perfect Essence stat fits' : 'Only one Well of Souls stat fits';
  if (m.genesis && !state.item.matched.some(a => a.mod_id === m.id)) return 'Genesis Tree only';
  if (others.filter(o => o.type === m.type).length >= sideCapacity(m.type)) return 'Side full';
  return '';
}
const statName = m => m.text.replace(/\(?-?\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?)?\)?/g,'#');
function filterMods() {
  const side = state.slot.split(':')[0];
  const terms = state.search.toLowerCase().split(/\s+/);
  const floor = state.methodFilter === 'greater' ? state.poolInfo?.tier_floor?.Exalted?.[0] : state.methodFilter === 'perfect' ? state.poolInfo?.tier_floor?.Exalted?.[1] : null;
  const results = state.mods.filter(m => m.type === side &&
    (state.methodFilter !== 'essence' || m.essence_ok) && (floor == null || !m.only_from) && tierFloorAllows(m,state.mods,state.item.item_level,floor) &&
    terms.every(t => (m.text + ' ' + m.group + ' t' + m.tier).toLowerCase().includes(t)));
  const groups = Map.groupBy ? Map.groupBy(results,m => m.group) : results.reduce((map,m) => map.set(m.group,[...(map.get(m.group) || []),m]),new Map());
  // A short search result opens by itself.
  const auto = state.search.trim() && groups.size <= 4;
  $('#found').textContent = groups.size ? groups.size + (groups.size === 1 ? ' stat' : ' stats') : 'No matching stats. Try a shorter search.';
  $('#results').innerHTML = [...groups].map(([group,mods]) => {
    const open = auto || state.stat === group;
    return `<button type="button" class="menu-row" data-action="stat" data-id="${esc(group)}" aria-expanded="${Boolean(open)}"><span>${esc(statName(mods[0]))}</span><span class="mark" aria-hidden="true">${open ? '−' : '+'}</span></button>
      ${open ? mods.map(m => {
        const reason = conflict(m);
        return `<button type="button" class="pick ${m.type}" data-action="add" data-id="${esc(m.id)}" ${reason ? 'disabled' : ''}>
          <span>${esc(m.text)}</span><small>${m.tier != null ? 'Tier ' + esc(m.tier) + ' · ' : ''}${m.only_from ? 'Only from ' + esc(m.only_from) + ' · ' : ''}${reason || 'level ' + esc(m.level)}</small></button>`;
      }).join('') : ''}`;
  }).join('');
}
function budget(c = state.config) {
  const over = c.budget != null && c.spent > c.budget;
  return `<div class="budget">
    ${c.budget == null ? '' : `<span>Budget <b>${money(c.budget,c.unit)}</b></span>`}
    <span>Spent <b>${money(c.spent,c.unit)}</b></span>
    ${c.budget == null ? '' : `<span>Remaining <b>${money(remaining(c),c.unit)}</b></span>`}
    ${over ? `<span>Over budget <b>${money((ticks(c.spent)-ticks(c.budget))/SCALE,c.unit)}</b></span>` : ''}
  </div>`;
}
function numberField(name, label, required = false, blank = 'Unknown') {
  return `<label>${label}<input type="number" min="0" max="${MAX_AMOUNT}" step="any" name="${name}" id="${name}" ${required ? 'required' : ''} placeholder="${blank}" value="${esc(state.config[name])}"></label>`;
}
function optionsView() {
  const c = state.config;
  const alternatives = data.bases.filter(b => b.token === state.item.used_base && b.name !== state.item.base_name);
  return `<form id="options" class="stack">
    <fieldset class="priority"><legend>How should it plan?</legend>
      ${Object.entries(priorities).map(([id,p]) => `<label class="choice"><input type="radio" name="priority" value="${id}"${checked(c.priority === id)}>
        <span><b>${p.title}</b><small>${p.detail}</small></span></label>`).join('')}
    </fieldset>
    <details class="panel more" id="more-budget"><summary>Budget and currency</summary>
      <div class="stack">
        <div class="fields">
          ${numberField('budget','Total budget (optional)',false,'No limit')}
          <label>Currency<select id="unit" ${state.points.length ? 'disabled' : ''}>${Object.keys(units).map(u => option(u,u,c.unit)).join('')}</select></label>
          ${numberField('max_attempt','Limit per step (optional)',false,'No limit')}
        </div>
        ${state.points.length ? '<p>Currency is locked while this craft has a spending history.</p>' : ''}
        ${btn('prices','Currency rates','money','link')}
      </div></details>
    <details class="panel more" id="more-prices"><summary>Compare with buying or another base</summary>
      <div class="stack">
        <p>Enter asking prices in the budget currency. Leave unknown prices blank. ${tradeLink()}</p>
        <div class="fields">
          ${numberField('finished_price','Finished item')}${numberField('partial_price','Partial item')}${numberField('base_price','Normal base')}
        </div>
        ${alternatives.length ? `<label>Another base to compare<select name="alternative">
          ${option('','Same base only',c.alternative)}${alternatives.map(b => option(b.name,b.name + (b.implicit ? ' · ' + b.implicit : ''),c.alternative)).join('')}
        </select></label>` : ''}
        <div><label>Text of a partial item for sale (optional)<textarea name="partial_text" id="partial" rows="3" maxlength="12000" spellcheck="false" placeholder="Paste an unfinished item to check it…">${esc(c.partial_text)}</textarea></label>
          ${state.item.used_base === 'quiver' && data.examples.partial ? btn('partial','Try a sample Primed Quiver',null,'link') : ''}</div>
      </div></details>
    <details class="panel more" id="more-risk"><summary>Allowed materials and risk</summary>
      <div class="stack">
        <label class="guard risk"><input name="risk" type="checkbox"${checked(c.risk)}>Allow steps that could remove stats you want to keep</label>
        <div class="bar"><b>Allowed materials</b><span>${btn('all','Select all',null,'link')} ${btn('none','Clear all',null,'link')}</span></div>
        <div class="method-pills" aria-label="Material groups">${[['add','Add stats'],['essence','Essences'],['change','Reroll or remove']].map(([id,label]) => `<button type="button" data-action="method-group" data-id="${id}">${label}</button>`).join('')}</div>
        <div class="choices">${currencies().map(k => `<label class="guard"><input name="allowed" type="checkbox" value="${esc(k)}"${checked(!c.allowed || c.allowed.includes(k))}>${picture(k)}<span>${esc(k)}</span></label>`).join('')}</div>
        <a href="/methods?pool=${encodeURIComponent(state.item.used_base)}" target="_blank" rel="noopener">What each material does ↗</a>
      </div></details>
    <details class="panel more" id="more-odds"><summary>Experimental chances</summary>
      <div class="stack">
        <label class="guard"><input name="experimental" type="checkbox"${checked(c.experimental)}>Show a chance for each step</label>
        <p>Assumes every possible stat is equally likely. Real chances can be very different.</p>
      </div></details>
  </form>`;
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
  invalidateIfChanged();
  sources();
}
const priorities = {
  safest: {title:'Safest step', detail:'Guaranteed steps first, then the ones that put the least at risk. Between equals, the lower cost.'},
  cheapest: {title:'Cheapest step', detail:'Lowest rough cost to get your next stat, counting likely misses.'},
  route: {title:'Cheapest finished item', detail:'Lowest rough cost to reach every required stat. Can take up to 15 seconds.'}
};
function benchView(s) {
  return s.bench.length ? `<div class="bench"><h3>${placeOf(s) === 'well' ? 'Where to go' : 'Work bench'}</h3>${s.bench.map(b =>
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
  const rough = n => money(Number(n.toPrecision(3)),p.unit);
  const r = p.route;
  if (!r) return '';
  const old = p.warnings.length && Object.values(p.quotes).some(q => q.provenance === 'expired');
  return `<section class="route stack"><h3>Route to the finished item</h3>
    ${old ? warning(['Prices expired. These totals are out of date. Compare again.']) : ''}
    ${r.compared.length ? `<ul>${r.compared.map(c => `<li>${routeNames[c.id]} · ${c.id === 'buy' ? money(c.total,p.unit) : 'about ' + rough(c.total)}${
      c.id === r.best ? ' · <strong>Cheapest</strong>' : ''}</li>`).join('')}</ul>` : ''}
    ${r.note ? warning([r.note]) : ''}
    ${r.direct == null ? '' : `<p>If every step works the first time, it costs about ${rough(r.direct)}. The totals above count likely misses, so they can be far higher.</p>`}
    ${r.risks_protected ? warning(['This route can remove lines you protected if a step misses. No route was found that keeps them all safe.']) : ''}
    ${r.steps.length ? `<h4>${routeNames[r.start]}${r.start === 'scratch' && !r.base_included ? ' · base price not included' : ''}</h4>
      <ol>${r.steps.map(s => `<li><strong>${esc(s.action)}</strong> · ${money(s.cost,p.unit)} each try
        ${s.adds.length ? `<br>Aim for ${esc(s.adds.join(' and '))}` : ''}
        ${s.locks ? '<br>Locks one line at random for good, so later steps cannot remove it.' : ''}
        ${s.bench.map(b => `<br>${esc(b.station)} · ${esc(b.how)}`).join('')}
        <br>${s.certain ? s.locks ? 'Every line it can lock is one you want.' : 'Cannot miss.' : `Can miss.${s.if_missed.length ? ' If it does: ' + esc(s.if_missed.join(' or ')) + '.' : ''}`}</li>`).join('')}</ol>
      <p>This is the path if each step works. Totals include likely misses. ${oddsNote(p)}</p>
      <p>Bench marks are not part of the route. Minimum roll values are not counted.</p>` : ''}
    </section>`;
}
function checkRestart(p) {
  const r = p.restart;
  expectResponse(r === null || (recordLike(r) && price(r.total) && price(r.step) && bool(r.base_known) && string(r.note)));
}
function checkRoute(p, input) {
  const r = p.route;
  if (r === null) return;
  expectResponse(input.priority === 'route' && recordLike(r) && string(r.status) && string(r.note) && price(r.total) && price(r.direct) &&
    [null,'modify','scratch','buy'].includes(r.best) && [null,'modify','scratch'].includes(r.start) && bool(r.base_included) && bool(r.risks_protected) &&
    Array.isArray(r.compared) && r.compared.every(c => Object.hasOwn(routeNames,c?.id) && price(c.total)) &&
    Array.isArray(r.steps) && r.steps.every(s => string(s?.action) && strings(s.materials) && price(s.cost) &&
      strings(s.adds) && strings(s.if_missed) && bool(s.certain) && bool(s.locks) && Array.isArray(s.bench) &&
      s.bench.every(b => string(b?.station) && string(b.how))));
}
function planRequest(s = state) {
  return {...s.config, budget:budgetFor(s.config), ...s.entry, goals:s.goals, protected:s.protected,
    sacrificable:s.item.matched.map(a => a.mod_id).filter(id => !s.protected.includes(id))};
}
async function plan() {
  readOptions();
  if (!state.config.allowed.length) throw new Error('Select at least one currency under Allowed materials and risk.');
  await calculate({...state});
}
async function calculate(next) {
  await pricesReady;
  next.lastRequest = structuredClone(planRequest(next));
  next.plan = await api('plan', next.lastRequest);
  expectResponse(next.plan.dps_status === next.item.dps_status &&
    JSON.stringify(next.plan.dps) === JSON.stringify(next.item.dps) &&
    next.plan.starts.scratch.used_base === next.item.used_base &&
    next.plan.starts.scratch.base_name === (next.config.alternative || next.item.base_name) &&
    next.plan.starts.scratch.item_level === next.item.item_level);
  next.historical = null;
  choose(suggested(next),undefined,next);
  go(CRAFT,next);
}
// The path to open first: the full route's start, a new base when that costs less than the next step, else the item in hand, else the normal base that was picked.
function suggested(s) {
  const has = id => id && stepsFor(id,s.plan).length;
  return [s.plan.route?.start, s.plan.restart?.base_known ? 'scratch' : '', 'modify', s.entry.base_name || s.item.rarity === 'Normal' ? 'scratch' : ''].find(has) || '';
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
    mods = goalMods(poolInfo);
  }
  const {spent, alternative, partial_text, partial_price} = point;
  const config = {...session.config, spent, alternative, partial_text, partial_price, risk:false};
  if (session.item && !sameClass) delete config.allowed;
  for (const key of ['alternative','partial_text','partial_price']) if (config[key] === undefined) delete config[key];
  const ids = item.matched.map(a => a.mod_id);
  const next = {...session, item, entry:point.entry, mode:point.mode, mods, poolInfo, config, points, at,
    goals: structuredClone(point.goals).filter(g => mods.find(m => m.id === g.id)?.level <= item.item_level),
    history: points.length ? recordsTo(points,at) : [], protected: point.protected.filter(id => ids.includes(id)), lastIds: ids,
    level:item.item_level, slot:'', stat:'', search:'', methodFilter:'', draft:null, lost:[], strategy:'', actionIndex:0, resultContext:null,
    result:'', paid:'', performed:null, outcome:null, plan:null, lastRequest:null, historical:null};
  if (step >= COMPARE && config.allowed?.length && next.goals.some(g => g.status === 'required')) return calculate(next);
  state = next;
  go(SETUP);
}
function visit(at) {
  // Step forward follows the route visited last.
  const points = currentPoints(state);
  const path = pathTo(points,at);
  path.forEach((id,i) => { if (path[i + 1] != null) points[id] = {...points[id], next:path[i + 1]}; });
  return openPoint(state, points, at, CRAFT);
}
function stepBar(s) {
  if (!s.points.length) return '';
  const {parent, next, record} = s.points[s.at];
  const n = pathTo(s.points,s.at).length - 1;
  return `<div class="bar step-bar"><span>${n ? `After step ${n} · ${esc(record.action)}` : 'Starting item'}</span>
    <span>${parent == null ? '' : btn('back','Step back','undo')}${next == null ? '' : btn('forward','Step forward','next')}</span></div>
    ${next == null ? '' : '<p class="hint">You are looking at an earlier point. Record a different result to start another route. The old one is kept.</p>'}`;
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
function savedView(s = state) {
  const list = savedCrafts().filter(c => c.id !== s.id);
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
  document.querySelectorAll('#progress button').forEach(el => { if (Number(el.dataset.to) !== SETUP) el.disabled = true; });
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
    ${[...new Set(first.materials)].map(k => `<br>${esc(quoteLabel(p.quotes[k]))}`).join('')}
    ${['partial','scratch'].includes(a.id) ? `<br>Base plus first action · ${money(a.entry_with_step,p.unit)}` : ''}` : ''}
    ${a.opening_advice ? `<br>${esc(a.opening_advice)}` : ''}</p>`;
}
function planView(state) {
  const p = state.plan;
  return title('Compare your options',btn('export','Export plan','export')) + `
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
        <div class="bar">${btn('previous','Setup','back','link')}${btn('track','Record something else','paste')}</div>
      </div>
    </div><div class="stack context">${budget(state.config)}${itemView(false,state.item,state)}${goalSummary(state)}</div></div>`;
}
function goalSummary(state) {
  return `<section class="panel body"><h2>Your goal</h2>${bullets(state.goals.map(g =>
    g.status + ' · ' + state.mods.find(m => m.id === g.id).text + (g.min_roll == null ? '' : ' · minimum ' + g.min_roll)))}</section>`;
}
function executionItem(s = state) {
  return s.plan.starts?.[s.strategy] || s.item;
}
const stepNow = (s = state) => s.plan && stepsFor(s.strategy,s.plan)[s.actionIndex];
// What a blank "spent" field records. Null when it cannot be known.
function shownCost(s = state) {
  const step = stepNow(s);
  if (!step || step.cost == null) return null;
  const a = s.plan.strategies.find(x => x.id === s.strategy);
  if (s.strategy === 'partial') return a.entry_with_step;
  return s.strategy === 'scratch' && s.config.base_price != null ? a.entry_with_step : step.cost;
}
// Material names in order, with a count for repeats. The server names steps the same way.
const materialList = list => [...new Set(list)].map(k => {
  const n = list.filter(m => m === k).length;
  return n === 1 ? k : `${n} × ${k}`;
});
// Which place recolours the window while a step is open.
const placeOf = step => !step?.bench.length ? '' : step.bench.some(b => b.station === 'Well of Souls') ? 'well' : 'forge';
function instructions(step, start) {
  const omens = step.materials.filter(k => k.startsWith('Omen'));
  const rest = step.materials.filter(k => !k.startsWith('Omen'));
  const varric = step.bench.some(b => b.station.startsWith('Varric'));
  const well = placeOf(step) === 'well';
  return [
    ...step.bench.filter(b => b.inputs).map(b => `Take the materials to <strong>${esc(b.station)}</strong>. ${esc(b.how)}`),
    ...(varric ? step.bench.filter(b => !b.inputs).flatMap(b => [`Take the item to <strong>${esc(b.station)}</strong>.`,
      `Put one <strong>${esc(rest[0])}</strong> on ${step.risks.length > 1 ? 'each of these stats' : 'this stat'}: ${step.risks.map(r => `<strong>${esc(r)}</strong>`).join(' and ')}.`,
      'Mark any other stat you want changed too. The item can only be reforged once.', 'Reforge the item.']) : [
      ...omens.map(k => `Right-click <strong>${esc(k)}</strong> to switch it on.`),
      ...rest.map(k => `Use one <strong>${esc(k)}</strong> on your ${esc(start.base_name)}.`)]),
    ...(well ? ['Go to the <strong>Well of Souls</strong>, put the item in and reveal the hidden stat.',
      `Keep one of the three. ${step.reveals ? 'Take your goal stat if it is there.' : 'Take the one closest to your goals.'} You choose only once.`] : []),
    'Hover the item, press Ctrl+C, and paste it below.'
  ];
}
const met = (it, s) => s.goals.filter(g => meets(g,it,s.mods));
function trailView(s) {
  const path = pathTo(currentPoints(s),s.at);
  const short = name => name.length > 26 ? name.slice(0,25) + '…' : name;
  return `<ol class="trail" aria-label="Steps so far">${path.map((id,i) => {
    const r = s.points[id]?.record;
    const label = r ? r.action : 'Start';
    const inner = `${picture(r ? r.action.split(' + ').at(-1) : executionBase(s,path[0]),s.item.used_base)}<span>${esc(short(label))}</span>`;
    return `<li>${id === s.at ? `<span class="here" aria-current="step">${inner}</span>` :
      `<button type="button" data-action="visit" data-id="${id}" title="Go back to after this step">${inner}</button>`}</li>`;
  }).join('')}</ol>`;
}
// The first point stores item text or a base name. The current item is close enough for its picture.
const executionBase = (s, id) => s.points[id]?.entry.base_name || s.item.base_name;
const isFinished = s => s.plan.strategies.some(a => a.id === 'modify' && a.status === 'Requirements met');
function doneView(s) {
  const finished = isFinished(s);
  return `<div class="panel do body stack" id="step-info"><h3>${s.tracking ? 'Record something else' : finished ? 'Finished' : 'No step to suggest for this item'}</h3>
    ${finished ? '<p>Every required stat is on the item.</p>' : s.tracking ? '<p>Use this for a purchase or any step the planner did not suggest.</p>' : ''}
    <p>${esc(s.plan.summary)}</p>
    ${finished && !s.tracking ? '' : planWarnings(s)}
    ${!finished && !s.tracking && s.plan.blocked.length ? `<details open><summary>Why (${s.plan.blocked.length})</summary>${bullets(s.plan.blocked)}</details>` : ''}
    <div class="bar">${btn('compare','Compare buying or starting over','compare')}${btn('previous','Change goals or limits')}${finished && !s.tracking ? btn('track','Record something else') : ''}</div></div>`;
}
const buying = s => s.strategy === 'partial' || (s.strategy === 'scratch' && (s.item.rarity !== 'Normal' || s.plan.starts.scratch.base_name !== s.item.base_name));
function doView(s) {
  const p = s.plan, c = s.config;
  const steps = stepsFor(s.strategy,p);
  const step = steps[s.actionIndex];
  if (!step) return doneView(s);
  const strategy = p.strategies.find(a => a.id === s.strategy);
  const start = executionItem(s);
  const left = remaining(c);
  const over = (left != null && (c.spent >= c.budget || step.cost > left)) || (step.cost != null && step.cost > c.max_attempt);
  const cash = n => money(n,p.unit);
  // A base picked from the menu with no price counts as one the person already has.
  const reason = s.strategy === 'scratch' && s.config.base_price == null && !buying(s) ? step.reason.replace('Acquire and verify the starting base first. ','') : step.reason;
  return `<div class="panel do body stack" id="step-info">
    <div class="do-head">${[...new Set(step.materials)].map(k => picture(k)).join('')}<h3>${esc(step.currency)}</h3></div>
    ${p.restart && s.strategy === (p.restart.base_known ? 'scratch' : 'modify') ? warning([p.restart.note]) : ''}
    ${buying(s) ? `<p><strong>${esc(strategy.title)}.</strong> ${esc(strategy.detail)}</p>` : ''}
    <ol class="how">${instructions(step,start).map(t => `<li><span>${t}</span></li>`).join('')}</ol>
    <p>${esc(reason)}</p>
    <dl><div><dt>This step costs</dt> <dd>${cash(step.cost)}</dd></div>
      ${step.estimate == null || step.forced ? '' : `<div><dt>Rough cost to get this stat</dt> <dd>${cash(Number(step.estimate.toPrecision(3)))} or more</dd></div>`}
      ${step.forced ? '<div><dt>Chance</dt> <dd>Guaranteed</dd></div>' : step.probability == null ? '' :
        `<div><dt>Experimental chance</dt> <dd>${(step.probability * 100).toPrecision(3)}%</dd></div>`}</dl>
    ${over ? warning(['Outside your budget or per-step limit. Stop here.']) : ''}
    ${step.expired ? warning(['Quote expired. Check the cost before spending. You can still record a completed action.']) :
      step.cost == null ? warning(['Unpriced. Confirm the cost fits your budget before proceeding.']) : ''}
    <div class="wrong"><h4>What can go wrong</h4><p>${esc(step.certainty)}</p>
      ${step.risks.length ? `<p>You could lose:</p>${warning(step.risks)}` : ''}
      ${step.irreversible ? '<p class="risk">This action is irreversible.</p>' : ''}</div>
    ${buying(s) ? '' : planWarnings(s)}
    ${steps.length > 1 ? `<label>Other ways to do this step<select id="action">
      ${steps.map((a,i) => option(i, a.currency + ' · ' + cash(a.cost) + (a.risks.length === 1 ? ' · ' + a.risks[0] : ''), s.actionIndex)).join('')}
    </select></label>` : ''}
    <details class="sources"><summary>Materials and price sources</summary>
      ${bullets([...new Set(step.materials)].map(k => k + ' · ' + cash(p.quotes[k].value) + ' · ' + quoteLabel(p.quotes[k])))}
      ${benchView(step)}${step.estimate == null || step.forced ? '' : `<p>${oddsNote(p)}</p>`}</details>
    <details><summary>What to do with the result</summary><div class="outcomes">
      <div><strong>Hit</strong>${esc(step.success)}</div><div><strong>Something else</strong>${esc(step.alternative)}</div><div><strong>Miss</strong>${esc(step.miss)}</div></div></details>
    ${step.pool?.length ? `<details><summary>Possible stats (${step.pool.length})</summary><div class="pool" tabindex="0">${bullets(step.pool)}</div></details>` : ''}
  </div>`;
}
function resultForm(s) {
  const step = stepNow(s);
  const cost = shownCost(s);
  const action = `<label>What you did<input id="performed" ${step ? '' : 'required'} maxlength="120" value="${esc(s.performed ?? step?.currency ?? '')}" placeholder="What changed?"></label>`;
  return `<form id="result" class="stack">
    <label for="result-text" class="big-label">Paste what you got</label>
    <textarea id="result-text" required rows="7" maxlength="12000" spellcheck="false" placeholder="Hover the item in the game, press Ctrl+C, then paste it here">${esc(s.result)}</textarea>
    <div class="fields">
      <label>Spent this step (${units[s.config.unit]})<input id="paid" ${cost == null ? 'required' : ''} type="number" step="any" min="0" max="${MAX_AMOUNT}"
        placeholder="${cost == null ? 'Type 0 if nothing' : 'Blank uses ' + cost}" value="${esc(s.paid)}"></label>
      ${step ? '' : action}
    </div>
    ${step ? `<details><summary>I did something different</summary>${action}</details>` : ''}
    <div class="bar">${btn('clear-result','Clear',null,'link')}<button type="submit" class="primary">Read my item</button></div>
  </form>`;
}
function verdict(s) {
  const {item} = s.outcome;
  const start = executionItem(s);
  const had = met(start,s), has = met(item,s);
  const gained = has.filter(g => !had.includes(g));
  const keep = start === s.item ? s.protected : start.matched.map(a => a.mod_id);
  const lost = start.matched.filter(a => keep.includes(a.mod_id) && !item.matched.some(b => b.mod_id === a.mod_id)).map(a => a.line);
  const locked = item.matched.find(a => a.fractured && start.matched.some(b => b.mod_id === a.mod_id && !b.fractured));
  const good = locked && has.some(g => meets(g,{...item,matched:[locked]},s.mods));
  const needed = s.goals.filter(g => g.status === 'required');
  const done = needed.length > 0 && needed.every(g => has.includes(g));
  const same = item.rarity === start.rarity && item.matched.length === start.matched.length && item.matched.every(a => start.matched.some(b => b.mod_id === a.mod_id && b.line === a.line));
  const names = gained.map(g => s.mods.find(m => m.id === g.id).text).join(' and ');
  return {done, html:(done ? '<strong>Finished.</strong> Every required stat is on the item.' :
    gained.length ? `<strong>Hit.</strong> You got ${esc(names)}.` :
    locked ? `<strong>${good ? 'Locked a stat you want' : 'Wrong line locked'}.</strong> ${esc(locked.line.replace(' (fractured)',''))} can never be changed or removed.` :
    same ? '<strong>Nothing changed.</strong> Check that you copied the item after the step.' :
    '<strong>Missed.</strong> No new goal is on the item. The next step works from here.') +
    (lost.length ? ` <span class="risk">You lost ${esc(lost.join(' and '))}.</span>` : '')};
}
function outcomeView(s) {
  const o = s.outcome;
  if (!o) return '<div class="waiting">Your updated item appears here after you paste it.</div>';
  const {done, html} = verdict(s);
  const start = executionItem(s);
  return itemView(false,o.item,{...s,item:o.item,protected:o.item.matched.map(a => a.mod_id)},{before:start}) + (o.bricked ? `
    <div class="panel body stack bricked" id="bricked" tabindex="-1"><h3>This item is bricked</h3>
      <p>What you spent stays in your total. What next?</p>
      <button type="button" class="card" data-action="restart"><b>Start again on a new base</b><small>Same goals. This attempt is saved in History.</small></button>
      <button type="button" class="card" data-action="regoal"><b>Keep it and change the goals</b><small>Pick new stats that fit what it has.</small></button>
      <button type="button" class="card" data-action="unbrick"><b>It is not bricked</b><small>Go back to the three choices.</small></button></div>` : `
    <div class="stack decide"><p class="verdict">${html}</p>
      <button type="button" class="primary big" data-action="continue">${done ? 'Finish' : 'Continue'}</button>
      <div class="twin"><button type="button" data-action="undo">Go back</button><button type="button" class="danger" data-action="brick">Bricked</button></div>
      <p class="hint">Go back returns to before this step here. It cannot undo anything in the game.</p></div>`);
}
function showOutcome(focus) {
  $('#outcome').innerHTML = outcomeView(state);
  if (focus) $(focus)?.focus();
}
function dropOutcome() {
  if (!state.outcome) return;
  state.outcome = null;
  showOutcome();
}
function craftView(s) {
  const step = stepNow(s);
  const n = pathTo(currentPoints(s),s.at).length;
  const needed = s.goals.filter(g => g.status === 'required');
  const have = met(s.item,s).filter(g => g.status === 'required').length;
  const place = step?.bench[0]?.station;
  const over = !step && !s.tracking && isFinished(s);
  return `<h1 tabindex="-1" class="sr-only">Step ${n}</h1>
    ${place ? `<div class="place" id="place">${picture(step.materials[0])}<div><strong>Go to ${placeOf(step) === 'well' ? 'the ' : ''}${esc(place)}</strong><span>${placeOf(step) === 'well' ? 'Use the bone first, then reveal the hidden stat there.' : 'This step happens at a bench, not in your inventory.'}</span></div></div>` : ''}
    <div class="bar status-row">${trailView(s)}<div class="tally"><span>${have} of ${needed.length} required stats done</span>${budget(s.config)}</div></div>
    ${stepBar(s)}
    <div class="columns">
      <section class="stack" aria-labelledby="now"><h2 id="now">Your item now</h2>${itemView(false,executionItem(s),s,{risks:step?.risks})}${goalSummary(s)}</section>
      <section class="stack" aria-labelledby="do"><h2 id="do">Do this</h2>${doView(s)}
        ${s.plan.route ? `<details class="panel more"><summary>The whole route</summary>${routeView(s.plan)}</details>` : ''}${over ? '' : resultForm(s)}</section>
      <section class="stack" aria-labelledby="after"${over ? ' hidden' : ''}><h2 id="after">Your updated item</h2><div id="outcome" class="stack" tabindex="-1">${outcomeView(s)}</div></section>
    </div>
    <div class="bar foot">${btn('previous','Change goals or limits','back','link')}${btn('compare','Compare buying or starting over','compare','link')}${btn('export','Export plan','export','link')}</div>`;
}
// Read the pasted result and show it. Nothing is recorded until the person chooses what to do with it.
async function readResult() {
  if (state.resultContext !== resultContext()) throw new Error('Reopen the selected action before recording it.');
  const typed = $('#paid').value.trim();
  const payment = typed ? amount(typed) : shownCost();
  if (payment == null) throw new Error(typed ? amountError : 'Type what you spent on this step.');
  const spent = (ticks(state.config.spent) + ticks(payment)) / SCALE;
  if (spent > MAX_AMOUNT) throw new Error('Total payments cannot exceed 10,000,000.');
  const entry = {text: $('#result-text').value.trim()};
  const action = $('#performed').value.trim() || stepNow()?.currency;
  const item = await api('parse-item', entry);
  if (item.used_base !== state.item.used_base) throw new Error('Choose another item of the same type, or start a new craft.');
  state.outcome = {item, entry, payment, spent, action, bricked:false};
  showOutcome();
  $('#outcome').scrollIntoView({block:'nearest'});
}
// The session after the shown result is recorded. The current one is left alone until the new plan is ready.
function recorded() {
  const {item, entry, payment, spent, action, bricked} = state.outcome;
  const start = executionItem();
  const current = start.matched;
  const protectedBefore = start === state.item ? state.protected : current.map(a => a.mod_id);
  const initial = start === state.item ? state.entry : state.strategy === 'partial' ?
    {text:state.config.partial_text} : {base_name:start.base_name,item_level:start.item_level};
  const protectedIds = item.matched.filter(a => protectedBefore.includes(a.mod_id) ||
    !current.some(m => m.mod_id === a.mod_id)).map(a => a.mod_id);
  const record = {
    strategy: state.strategy, before: initial, after: entry, action, spent: payment,
    protected: [...protectedBefore], goals: structuredClone(state.goals), unit: state.config.unit, ...(bricked && {bricked})
  };
  const points = currentPoints(state);
  const next = {...state, item, entry, history: [...state.history, record], protected: protectedIds,
    config: {...state.config, spent, risk: false},
    lost: current.filter(a => protectedBefore.includes(a.mod_id) && !protectedIds.includes(a.mod_id)).map(a => a.line),
    mode: 'paste', draft:null, lastIds: item.matched.map(a => a.mod_id), paid: '', performed: null, result: '', outcome: null};
  if (state.strategy === 'partial') {
    delete next.config.partial_text;
    delete next.config.partial_price;
  }
  if (next.config.alternative === item.base_name) delete next.config.alternative;
  next.at = points.length;
  points[state.at] = {...points[state.at], next:next.at};
  next.points = [...points, {parent:state.at, record, ...pointOf(next)}];
  return next;
}
async function restart() {
  const broken = recorded();
  const entry = {base_name:broken.item.base_name, item_level:broken.item.item_level};
  const item = await api('parse-item', entry);
  const price = broken.config.base_price ?? 0;
  const spent = (ticks(broken.config.spent) + ticks(price)) / SCALE;
  if (spent > MAX_AMOUNT) throw new Error('Total payments cannot exceed 10,000,000.');
  const record = {strategy:'restart', before:broken.entry, after:entry, action:'New base', spent:price,
    protected:[], goals:structuredClone(broken.goals), unit:broken.config.unit};
  const next = {...broken, item, entry, mode:'build', history:[...broken.history,record], protected:[], lastIds:[], lost:[],
    config:{...broken.config, spent}, at:broken.points.length};
  const points = [...broken.points];
  points[broken.at] = {...points[broken.at], next:next.at};
  next.points = [...points, {parent:broken.at, record, ...pointOf(next)}];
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
  return `<div class="bar point"${here ? ' aria-current="step"' : ''}>${r ? `<details><summary>${n}. ${esc(r.action)} · ${money(r.spent,r.unit)}${r.bricked ? ' · Bricked' : ''}</summary>
      <h3>Before</h3><pre>${esc(r.before.text || (r.before.base_name + ' · ilvl ' + r.before.item_level))}</pre>
      <h3>After</h3><pre>${esc(r.after.text || (r.after.base_name + ' · ilvl ' + r.after.item_level))}</pre>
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
    ${state.historical ? `<p>Historical plan · ${state.historical.input.budget === MAX_AMOUNT ? 'no' : money(state.historical.input.budget,state.historical.input.unit)} budget.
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

function resultContext(session = state) {
  const s = stepsFor(session.strategy,session.plan)[session.actionIndex];
  const start = executionItem(session);
  return JSON.stringify([session.entry, session.config.unit, session.strategy, start.base_name, start.item_level,
    session.strategy === 'partial' ? [session.config.partial_text,session.config.partial_price] : null,
    session.strategy === 'scratch' ? session.config.base_price : null, s?.currency, s?.materials, s?.risks]);
}
// Choose what to do next. A draft result stays only while it belongs to the same action.
function choose(id, index, session = state) {
  const first = session.plan.route?.steps[0]?.materials.join(' + ');
  session.strategy = id;
  session.tracking = false;
  session.actionIndex = index ?? Math.max(0, stepsFor(id,session.plan).findIndex(s => s.currency === first));
  session.outcome = null;
  const context = resultContext(session);
  if (session.resultContext !== context) {
    session.resultContext = context;
    session.performed = null;
    session.result = session.paid = '';
  }
}
function enterExecution(id, index) {
  choose(id,index);
  go(CRAFT);
}
const requiredError = 'Choose at least one required modifier.';
function clearRequiredError() {
  if ($('#error').textContent === requiredError && state.goals.some(g => g.status === 'required')) notice('');
}
function updateGoals(focus) {
  invalidateIfChanged();
  clearRequiredError();
  $('#targets').innerHTML = slotsView();
  if (state.slot) filterMods();
  $('#preview').innerHTML = previewView();
  (focus && $(focus) || $('#targets button')).focus();
}
function boot() {
  return run('Loading item data…', async () => {
    data = await api('workspace');
    [market,library,art] = await Promise.all([
      api('market').catch(() => ({prices:{}, error:'Price data unavailable. Use manual overrides.'})),
      api('library').catch(() => ({templates:[],error:'The guide catalogue is unavailable. You can still choose any supported base.'})),
      fetch('/static/game/art.json').then(r => r.json()).catch(() => ({}))
    ]);
    if (staleMarket() || !market.retrieved_at) loadPrices();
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
      updateGoals();
      return;
    }
    go(SETUP);
    if (library.error) notice(library.error);
  }).then(() => {
    if ($('#stage .loading')) $('#stage .loading').innerHTML = btn('retry','Try again','undo');
  });
}
// The server keeps prices for 15 minutes and limits how often it asks the provider.
// Load them once in the background so the first plan already has costs.
function loadPrices() {
  pricesReady = fetch('/api/market',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}',signal:AbortSignal.timeout(8000)})
    .then(r => r.ok ? r.json() : null).then(fresh => {
      if (!recordLike(fresh) || !recordLike(fresh.prices)) return;
      market = fresh;
      sources();
      if (!task) $('#tools').innerHTML = toolsView(state);
    }).catch(() => {});
}
async function loadTemplate(template) {
  await loadItem({base_name:template.base_name,item_level:template.item_level});
  state.goals = template.goals.filter(g => mod(g.id)?.level <= state.item.item_level).map(g => ({...g}));
  updateGoals();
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
    go(SETUP);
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
    <p><strong>Set up.</strong> Paste an item you own or pick a base. Choose up to 3 prefixes and 3 suffixes. Uncheck any stat on your item that the plan may replace, then press Start crafting.</p>
    <p><strong>Craft.</strong> Do the step in the game, paste the item you got, then choose what happens next. Continue plans the next step. Go back returns to before the step and keeps the attempt in History. Bricked lets you start on a new base or change your goals. A bench step changes the look of the page and names the bench.</p>
    <p><strong>Compare.</strong> See the costs of finishing your item, buying one or starting over. Add asking prices on the Setup page first.</p>
    <p>You do every step yourself in the game. Nothing here can undo a craft there. Your newest ${MAX_SAVED} crafts are saved in this browser. Export the plan to keep a copy elsewhere.</p>
    <p>Modifier eligibility comes from Path of Building. Actual spawn rates are unknown. Unverified operations are blocked.</p>
    ${tradeLink()}`),
  go: ({to}) => {
    if (Number(to) !== state.step) go(Number(to));
  },
  previous: () => go(SETUP),
  edit: () => {
    if (state.step !== SETUP) go(SETUP);
    $('#change').open = true;
    $('#raw').focus();
  },
  saved: () => showDialog('Saved crafts', savedView() || '<p>No other crafts are saved in this browser yet.</p>'),
  clear: () => {
    state.draft = '';
    $('#raw').value = '';
    $('#raw').focus();
  },
  menu: ({level, id}) => {
    const {family, group, kind} = state.menu;
    state.menu = level === 'family' ? {family:family === id ? '' : id} : level === 'group' ? {family, group:group === id ? '' : id} :
      {family, group, kind:kind === id ? '' : id};
    $('#menu').innerHTML = menuView();
    [...document.querySelectorAll(`#menu [data-level="${level}"]`)].find(el => el.dataset.id === id)?.focus();
  },
  base: ({name}) => {
    const load = () => pickBase(name);
    if (!state.points.length) return load();
    const level = $('#level').value;
    confirmNew(() => { $('#level').value = state.level = level; load(); });
  },
  slot: ({id}) => {
    state.slot = state.slot === id ? '' : id;
    state.stat = state.search = '';
    updateGoals(`[data-action=slot][data-id="${id}"]`);
  },
  stat: ({id}) => {
    state.stat = state.stat === id ? '' : id;
    filterMods();
    [...document.querySelectorAll('[data-action=stat]')].find(el => el.dataset.id === id)?.focus();
  },
  compare: () => go(COMPARE),
  'clear-result': () => {
    state.result = $('#result-text').value = '';
    dropOutcome();
    $('#result-text').focus();
  },
  continue: () => run('Updating your plan…', () => calculate(recorded())),
  undo: () => {
    // Keep the attempt as its own route and stay at the point before it.
    const points = recorded().points;
    points[state.at] = {...points[state.at], next:points.length - 1};
    state = {...state, points, outcome:null, result:'', paid:'', performed:null};
    go(CRAFT);
    $('#status').textContent = 'Back to before this step. The attempt is kept in History.';
  },
  brick: () => {
    state.outcome.bricked = true;
    showOutcome('#bricked');
  },
  unbrick: () => {
    state.outcome.bricked = false;
    showOutcome('#outcome');
  },
  restart: () => run('Starting on a new base…', restart),
  regoal: () => {
    const next = recorded();
    next.historical = {input:next.lastRequest, plan:next.plan};
    next.plan = next.lastRequest = null;
    state = next;
    go(SETUP);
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
    updateGoals();
    if (!state.goals.length) notice('Choose a lower tier for this item level.');
  },
  sample: ({key}) => {
    const load = () => run('Importing example…', () => loadItem({text:data.examples[key]},key));
    if (state.item) confirmNew(load);
    else load();
  },
  preset: () => {
    applyPreset(state.item.used_base);
    updateGoals();
    if (!state.goals.length) notice('This item level is too low for the preset. Select a lower tier.');
  },
  remove: ({i}) => {
    state.goals.splice(i,1);
    updateGoals(`[data-action=slot][data-id="${state.slot}"]`);
  },
  add: ({id}) => {
    if (conflict(mod(id))) return;
    const i = slotGoal();
    if (i >= 0) state.goals[i] = {id,status:state.goals[i].status};
    else state.goals.push({id,status:'required'});
    // A new goal joins the end of its side, which is the first empty slot.
    const side = mod(id).type;
    const slot = `${side}:${sideGoals(side).findIndex(g => g.id === id)}`;
    state.slot = state.stat = state.search = '';
    updateGoals(`[data-action=slot][data-id="${slot}"]`);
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
    choose('');
    state.tracking = true;
    go(CRAFT);
    $('#result-text').focus();
  },
  refresh: () => run('Refreshing rates…', async () => {
    const draft = Object.fromEntries(new FormData($('#rates')));
    market = await api('market', {});
    invalidatePlan();
    sources();
    priceDialog(draft);
    if (state.step !== SETUP) go(SETUP);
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
    case 'base': state.find = el.value; $('#menu').innerHTML = menuView(); break;
    case 'level': state.level = el.value; break;
    case 'search': state.search = el.value; filterMods(); break;
    case 'method-filter': state.methodFilter = el.value; filterMods(); break;
    case 'action': enterExecution(state.strategy,Number(el.value)); $('#action').focus(); break;
    case 'performed': {
      // Completing an initially blank description is one edit, not a new
      // action on every keystroke. Existing action changes still clear drafts.
      const previousAction = el.dataset.actionBeforeEdit ?? el.defaultValue;
      if (previousAction && state.performed !== el.value) {
        state.result = state.paid = $('#paid').value = $('#result-text').value = '';
      }
      dropOutcome();
      state.performed = el.value;
      break;
    }
    case 'paid': state.paid = el.value; dropOutcome(); break;
    case 'result-text': state.result = el.value; dropOutcome(); break;
  }
  const {protect, goal, roll} = el.dataset;
  if (protect != null) {
    state.protected = [...document.querySelectorAll('[data-protect]:checked')].map(i => i.dataset.protect);
    el.nextElementSibling.textContent = el.checked ? 'Keep' : 'Can lose';
    $('#preview').innerHTML = previewView();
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
      state.mode = 'paste';
      return run('Checking item and stats…', () => loadItem({text:$('#raw').value.trim()}));
    }
    case 'pick': {
      const name = $('#base').value.trim().toLowerCase();
      const base = data.bases.find(b => b.name.toLowerCase() === name);
      return base ? pickBase(base.name) : notice('Choose a base from the list.');
    }
    case 'options':
      for (const side of ['Prefix', 'Suffix']) {
        if (state.goals.filter(g => mod(g.id).type === side).length > sideCapacity(side)) {
          return notice('Too many goals for this base. It allows ' + sideCapacity(side) + ' ' + side.toLowerCase() + 'es.');
        }
      }
      if (!state.goals.some(g => g.status === 'required')) return notice(requiredError);
      return run(state.config.priority === 'route' ? 'Planning the whole route. This can take up to 15 seconds…' : 'Checking steps and costs. A full item can take up to 10 seconds…', plan);
    case 'result': return run('Reading your item…', readResult);
    case 'rates': {
      const rates = new FormData(e.target);
      state.config.overrides = Object.fromEntries([...rates].filter(([,v]) => v).map(([k,v]) => [k,Number(v)]));
      invalidateIfChanged();
      modal.close();
      sources();
      if (state.step !== SETUP) go(SETUP);
    }
  }
});
// A picture that fails to load falls back to the drawn icon.
document.addEventListener('error', ({target:el}) => {
  if (el.matches?.('img.art')) el.outerHTML = equipmentIcon(el.dataset.token,el.className.replace('art',''));
}, true);
boot();
// Prices are not refreshed while a craft is open. Preserve live result controls,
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
  if (state.step === COMPARE) $('#stage').innerHTML = planView(state);
  if (state.step === CRAFT && $('#step-info')) {
    const page = document.createElement('div');
    page.innerHTML = craftView(state);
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
