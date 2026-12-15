// CraftPath guided planner. All item and plan decisions come from the server.
// Keep pasted text, overrides and history in this tab's memory only.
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
    step: 0, mode: 'paste', entry: {text: ''}, base: 'Primed Quiver', level: 82,
    item: null, mods: [], goals: [], search: '', side: '', protected: [], history: [],
    config: {budget: 100, unit: 'Divine Orb', spent: 0, overrides: {}, experimental: false, risk: false},
    plan: null, strategy: '', actionIndex: 0, result: '', paid: ''
  };
}
let state = fresh();
let data;
let market = {prices: {}};
let task;
const modal = $('#modal');
const money = (n, unit = state.config.unit) => n == null ? 'Unknown' :
  (n > 0 && n < .0001 ? '<0.0001' : Number(n).toLocaleString('en-US', {maximumFractionDigits: 4})) + ' ' + units[unit];
const mod = id => state.mods.find(m => m.id === id);
const tradeLink = () => `<a href="https://www.pathofexile.com/trade2/search/poe2/${encodeURIComponent(data.league)}" target="_blank" rel="noopener">Search trade ↗</a>`;
const staleMarket = () => market.stale ||
  (market.retrieved_at && Date.now() - Date.parse(market.retrieved_at) >= 15 * 60 * 1000);
const sourceTime = () => market.retrieved_at ? new Date(market.retrieved_at).toLocaleString() : 'Unavailable';
const currencies = () => data.methods?.[state.item?.used_base] || data.currencies;
const probabilities = () => state.config.experimental ? 'Assumed uniform · Experimental' : 'Eligibility only';
function sources() {
  $('#sources').innerHTML = `
    <span>${icon('data')} PoE2 ${esc(data.patch)}</span>
    <span>PoB ${esc(data.revision)}</span>
    <span>Odds · ${probabilities()}</span>
    <button data-action="prices" class="link">${icon('money')} Prices · ${Object.keys(state.config.overrides).length ? "Manual · " : ""}${staleMarket() ? 'Stale ' : ''}${esc(sourceTime())}</button>`;
}
function notice(message) {
  const box = modal.open ? $('#dialog-error') : $('#error');
  box.textContent = message;
  if (message) box.focus();
}
async function api(path, body) {
  const options = {signal: task.signal};
  if (body !== undefined) {
    Object.assign(options, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  }
  const response = await fetch('/api/' + path, options);
  const obj = await response.json().catch(() => ({}));
  if (!response.ok || !Object.keys(obj).length) throw new Error(obj.error || 'No usable response. Check the connection and retry.');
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
function go(step) {
  state.step = step;
  $('#error').textContent = '';
  $('#tools').innerHTML = btn('prices','Prices','money','link') + btn('history','History','history','link') +
    btn('help','Help','help','link') + (state.item ? btn('reset','New craft','plus') : '');
  $('#progress').innerHTML = stages.map((name, i) => `
    <li><button data-action="go" data-to="${i}" ${i > step ? 'disabled' : ''}
      ${i === step ? 'aria-current="step"' : ''}>
      <span>${i < step ? icon('check') : i + 1}</span>${name}</button></li>`).join('');
  sources();
  $('#stage').innerHTML = [startView, goalView, optionsView, planView, executeView][step]();
  if (step === 1) { targets(); filterMods(); }
  if (step === 0 && state.mode !== 'paste') previewBase();
  document.title = stages[step] + ' · CraftPath';
  window.scrollTo(0, 0);
  $('h1').focus({preventScroll: true});
}
const title = (text, info = '') => `<div class="heading"><h1 tabindex="-1">${text}</h1>${info}</div>`;
function startView() {
  const mode = state.mode;
  const paste = mode === 'paste';
  return title('Start your craft') + `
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
          <div class="pair">
            <label>Item base<input id="base" list="bases" autocomplete="off" required value="${esc(state.base)}"></label>
            <datalist id="bases">${data.bases.map(b => option(b.name,b.class_name)).join('')}</datalist>
            <label>Item level<input id="level" type="number" required min="1" max="100" value="${esc(state.level)}"></label>
          </div>
          <p id="implicit" role="status"></p>`}
          <div class="bar">${paste ? btn('clear','Clear',null,'link') : tradeLink()}
            ${forward(paste ? 'Import item' : 'Choose goals')}</div>
        </div>
      </form>
      <aside class="examples">
        <h2>Try an example</h2>
        <p>Explore an Ice Shot build with a ready-made goal.</p>
        ${[['quiver','Ice Shot quiver','Make room for attack speed'],['bow','Physical bow','Balance physical and cold damage']].map(([key, label, sub]) =>
          `<button class="sample" data-action="sample" data-key="${key}">
            <img alt="" src="/static/workspace.${key}.svg" width="100" height="100">
            <span><strong>${label}</strong>${sub}</span>${icon('next')}</button>`).join('')}
        <p class="hint">${icon('guard')} Examples use a 100 Divine budget. You can adjust it before planning.</p>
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
  state.plan = null;
  state.lastRequest = null;
  state.mods = mods;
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

function itemView(edit = false, it = state.item) {
  const token = it.used_base;
  const dps = it.dps;
  function affix(a) {
    const special = ['crafted','fractured','desecrated','forgemark'].filter(k => a[k]);
    const locked = it !== state.item || state.protected.includes(a.mod_id);
    const line = `<span>${esc(a.line)}${special.length ? `<small>${esc(special.join(' · '))}</small>` : ''}</span>`;
    return `<div class="affix"><b>${a.tier != null ? 'T' + esc(a.tier) : '?'}</b>${line}
      ${edit ? `<label class="guard"><input type="checkbox" data-protect="${esc(a.mod_id)}"
        aria-label="Protect ${esc(a.line)}"${checked(locked)}><span>${locked ? 'Protect' : 'Sacrifice'}</span></label>` :
        (locked ? '<small>Protected</small>' : '<small>Expendable</small>')}</div>`;
  }
  return `<aside class="panel item">
    <div class="item-head">
      ${['bow','quiver'].includes(token) ? `<img alt="" src="/static/workspace.${token}.svg" width="80" height="80">` : ''}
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
      ${dps ? `<div><h3>Weapon DPS</h3>${esc(dps.physical)} physical · ${esc(dps.elemental)} elemental<br>${dps.chaos ? esc(dps.chaos) + ' chaos · ' : ''}${esc(dps.total)} total · ${esc(dps.aps)} attacks/s</div>` : ''}
      ${edit && it.matched.length ? '<p>Keep protection on for valuable modifiers. Uncheck one to allow its removal.</p>' : ''}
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
  return title('Set your crafting goal') + `
    <div class="split">
      <form id="goal" class="panel body stack">
        <div class="bar"><h2>Target modifiers</h2>
        ${data.presets[token]?.length ? btn('preset', token === 'bow' ? 'Physical bow preset' : 'Ice Shot preset','plus') : ''}</div>
        <p>Pick the weakest tier you would accept. T1 is strongest. Select at least one required modifier.</p>
        <div id="targets"></div>
        <div class="pair">
          <label>Find a modifier<input id="search" type="search" placeholder="Attack speed, cold damage…" value="${esc(state.search)}"></label>
          <label>Side<select id="side">${['','Prefix','Suffix'].map(t => option(t,t || 'Both',state.side)).join('')}</select></label>
        </div>
        <div class="bar"><div id="found" role="status"></div><a class="skip" href="#continue">Skip modifier list</a></div>
        <div id="results" tabindex="0" role="region" aria-label="Matching modifiers"></div>
        <div class="bar" id="continue" tabindex="-1">${btn('edit','Item','back','link')}${forward('Set constraints')}</div>
      </form>
      ${itemView(true)}
    </div>`;
}
function targets() {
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
  const base = data.bases.find(b => b.name === state.item.base_name) || {};
  const field = type === 'Prefix' ? 'prefix_delta' : 'suffix_delta';
  return 3 + (state.item[field] ?? base[field] ?? 0);
}
function conflict(m) {
  if (m.level > state.item.item_level) return 'Level too low';
  if (state.goals.some(g => mod(g.id).group === m.group)) return 'Group selected';
  if (state.goals.filter(g => mod(g.id).type === m.type).length >= sideCapacity(m.type)) return 'Side full';
  return '';
}
function filterMods() {
  const terms = state.search.toLowerCase().split(/\s+/);
  const results = state.mods.filter(m => (!state.side || m.type === state.side) &&
    terms.every(t => (m.text + ' ' + m.group + ' t' + m.tier).toLowerCase().includes(t)));
  $('#found').textContent = results.length ? results.length + ' matches' : 'No matching modifiers. Try a shorter search or both sides.';
  $('#results').innerHTML = results.map(m => {
    const reason = conflict(m);
    return `<button type="button" class="pick ${m.type}" data-action="add" data-id="${esc(m.id)}" ${reason ? 'disabled' : ''}>
      <span>${esc(m.text)}${modInfo(m)}</span>${reason ? `<small>${reason}</small>` : icon('plus')}</button>`;
  }).join('');
}
function budget() {
  const c = state.config;
  return `<div class="budget">
    <span>Budget <b>${money(c.budget)}</b></span>
    <span>Spent <b>${money(c.spent)}</b></span>
    <span>${c.spent > c.budget ? 'Over budget' : 'Remaining'} <b>${money(Math.abs(c.budget - c.spent))}</b></span>
  </div>`;
}
function numberField(name, label, required = false) {
  return `<label>${label}<input type="number" min="0" max="10000000000" step="any" name="${name}" id="${name}" ${required ? 'required' : ''} placeholder="Unknown" value="${esc(state.config[name])}"></label>`;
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
          <label>Currency<select id="unit" ${state.history.length ? 'disabled' : ''}>${Object.keys(units).map(u => option(u,u,c.unit)).join('')}</select></label>
          ${numberField('max_attempt','Limit per action')}
        </div>
        ${state.history.length ? '<p>Currency is locked while this craft has a spending history.</p>' : ''}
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
    if (form.get(k) === '') delete c[k];
    else c[k] = Number(form.get(k));
  }
  c.unit = $('#unit').value;
  c.allowed = form.getAll('allowed');
  c.experimental = form.has('experimental');
  c.risk = form.has('risk');
  for (const k of ['alternative','partial_text']) {
    const value = form.get(k)?.trim();
    if (value) c[k] = value;
    else delete c[k];
  }
  $('.budget').outerHTML = budget();
  sources();
}
function planRequest(s = state) {
  return {...s.config, ...s.entry, goals:s.goals, protected:s.protected,
    sacrificable:s.item.matched.map(a => a.mod_id).filter(id => !s.protected.includes(id))};
}
async function plan() {
  readOptions();
  if (!state.config.allowed.length) throw new Error('Select at least one currency under Allowed currencies and risk.');
  state.plan = await api('plan', planRequest());
  state.lastRequest = structuredClone(planRequest());
  go(3);
}

function planWarnings() {
  const c = state.config;
  return warning([
    ...(c.spent >= c.budget ? ['Budget exhausted. Stop crafting or revise your limit before proceeding.'] : []),
    ...(c.risk ? ['You allowed removal of protected modifiers. Check every at-risk line first.'] : []),
    ...(c.experimental ? ['Experimental uniform weights. All modeled odds are hypothetical.'] : []),
    ...(state.lost?.length ? ['Previously protected and now missing: ' + state.lost.join(', ')] : []),
    ...state.plan.warnings
  ]);
}
const stepsFor = id => state.plan.steps.filter(step => step.strategy === id);
function planView() {
  const p = state.plan;
  return title('Compare strategies',btn('export','Export plan','export')) + `
    <div class="split"><div class="stack">
      <div class="panel body stack">
        <h2>${esc(p.summary)}</h2>
        ${planWarnings()}
        <p>Costs are minimums or asking prices. Random outcomes can add expense. Total cost, percentiles and the chance of finishing within budget are unknown.</p>
        <div>${p.strategies.map(strategy => `<section class="strategy">
          <div><small>${esc(strategy.status)}</small><h3>${esc(strategy.title)}</h3>
          <p>${esc(strategy.detail)}</p>
          ${strategy.next_currency ? `<p>First action · ${esc(strategy.next_currency)}
            ${strategy.id !== 'modify' ? `<br>Base plus first action · ${money(strategy.entry_with_step)}` : ''}</p>` : ''}</div>
          <div class="price">${money(strategy.cost)}
          ${stepsFor(strategy.id).length ?
            `<button type="button" data-action="execute" data-id="${esc(strategy.id)}" aria-label="View steps for ${esc(strategy.title)}">View steps ${icon('next')}</button>`
            : ['partial','buy'].includes(strategy.id) ? tradeLink() : ''}</div>
        </section>`).join('')}</div>
        ${p.utility?.length ? `<details><summary>Quality and socket options</summary><p>Reference only. Check limits and cost in game before use.</p>${bullets(p.utility)}</details>` : ''}
        ${p.reference?.length ? `<details><summary>Other mechanics on this item</summary>
          <p>Reference only. These do not directly advance your selected goals.</p>
          ${p.reference.map(r => `<h3>${esc(r.currency)} · ${money(r.cost)}</h3><p>${esc(r.reason)}</p>
          ${r.risks.length ? `<p>Modifiers at risk or subject to permanent locks</p>${bullets(r.risks)}` : ''}`).join('')}</details>` : ''}
        <details><summary>Unsupported mechanics</summary>
          ${bullets(Object.entries(p.unsupported).map(([k,v]) => k + ' · ' + v))}</details>
        ${p.blocked.length ? `<details><summary>Blocked actions (${p.blocked.length})</summary>${bullets(p.blocked)}</details>` : ''}
        <div class="bar">${btn('previous','Constraints','back','link')}${btn('track','Paste result and replan','paste')}</div>
      </div>
    </div><div class="stack context">${budget()}${itemView()}${goalSummary()}</div></div>`;
}
function goalSummary() {
  return `<section class="panel body"><h2>Your goal</h2>${bullets(state.goals.map(g =>
    g.status + ' · ' + mod(g.id).text + (g.min_roll == null ? '' : ' · minimum ' + g.min_roll)))}</section>`;
}
function executionItem() {
  return state.plan.starts?.[state.strategy] || state.item;
}
function executeView() {
  const steps = stepsFor(state.strategy);
  const s = steps[state.actionIndex];
  const strategy = state.plan.strategies.find(a => a.id === state.strategy);
  const c = state.config;
  const over = s && (c.spent >= c.budget || (s.cost != null && (s.cost > c.budget - c.spent || s.cost > c.max_attempt)));
  return title('Execute and replan',btn('export','Export plan','export')) + `
    <div class="split">
      <div class="stack">
        ${!s || state.strategy === 'modify' ? planWarnings() : ''}
        ${s ? `<section class="panel body stack">
          <div><small>${esc(strategy.title)}</small><h2>${esc(s.currency)}</h2><p>${esc(strategy.detail)}</p></div>
          ${steps.length > 1 ? `<label>Choose one next action<select id="action">
            ${steps.map((a,i) => option(i, a.currency + ' · ' + money(a.cost) + (a.risks.length === 1 ? ' · ' + a.risks[0] : ''), state.actionIndex)).join('')}
          </select></label>` : ''}
          ${over ? warning(['Outside your budget or per-action limit. Stop here.']) : ''}
          <p>${esc(s.reason)}</p>
          <div class="bar"><strong>Step cost · ${money(s.cost)}</strong>
          <span>${s.forced ? 'Guaranteed modifier' : s.probability == null ? 'Chance unknown' :
            (s.probability * 100).toPrecision(3) + '% · Experimental uniform weights'}</span></div>
          ${(s.conditional || s.cost == null) ? warning(['Unpriced. Confirm the cost fits your budget before proceeding.']) : ''}
          <details><summary>Materials and price sources</summary>
            ${bullets(s.materials.map(k => {
              const q = state.plan.quotes[k];
              return k + ' · ' + money(q.value) + ' · ' + q.provenance + (q.available ? ' · ' + q.source : '');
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
            <label>Spent this step (${units[c.unit]})<input id="paid" required type="number" step="any" min="0" max="10000000000" value="${esc(state.paid)}"></label>
          </div>
          <div class="bar">${btn('previous','Plan','back','link')}${forward('Paste result and replan')}</div>
        </form>
      </div>
      <div class="stack context">${budget()}${itemView(false, executionItem())}${goalSummary()}</div>
    </div>`;
}
async function replan() {
  const entry = {text: $('#result-text').value.trim()};
  const item = await api('parse-item', entry);
  if (item.used_base !== state.item.used_base) throw new Error('Choose another item of the same type, or start a new craft.');
  const payment = Number($('#paid').value);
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
  const next = {...state, item, entry, history: [...state.history, record], protected: protectedIds,
    config: {...state.config, spent: Number((state.config.spent + payment).toFixed(10)), risk: false},
    lost: current.filter(a => protectedBefore.includes(a.mod_id) && !protectedIds.includes(a.mod_id)).map(a => a.line),
    mode: 'paste', draft:null, lastIds: item.matched.map(a => a.mod_id), paid: '', performed: null, result: ''};
  if (state.strategy === 'partial') {
    delete next.config.partial_text;
    delete next.config.partial_price;
  }
  next.plan = await api('plan', planRequest(next));
  next.lastRequest = structuredClone(planRequest(next));
  state = next;
  go(3);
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
      <div class="bar"><p>${esc(data.league)}<br>${esc(market.source || 'No provider data')} · ${esc(sourceTime())}</p>
        ${btn('refresh','Refresh','undo')}</div>
      ${warning([...(market.error ? [market.error] : []),...(staleMarket() ? ['Stale prices. Enter a current rate instead.'] : [])])}
      ${market.retry_after > 0 ? `<p>Next refresh available in about ${Math.ceil(market.retry_after / 60)} min.</p>` : ''}
      <p>Enter Exalted Orbs per unit. Manual prices replace provider values for this craft. Clear a field to remove its override.</p>
      <div class="rates">
        <div><strong>Currency</strong><strong>Provider</strong><strong>Manual (Ex)</strong></div>
        ${keys.map(k => `<div><label for="rate-${keys.indexOf(k)}">${esc(k)}</label>
          <span>${market.prices?.[k] != null ? money(market.prices[k],'Exalted Orb') : 'Unavailable'}</span>
          <input name="${esc(k)}" id="rate-${keys.indexOf(k)}" type="number" step="any" min="0.00000001" value="${esc(draft[k])}"></div>`).join('')}
      </div>
      <div class="bar">${btn('close','Cancel',null,'link')}${forward('Save prices')}</div>
    </form>`);
}
function historyDialog() {
  showDialog('Craft history', state.history.length ? `
    ${budget()}
    ${state.history.map((r,i) => `<details><summary>${i+1}. ${esc(r.action)} · ${money(r.spent,r.unit)}</summary>
      <h3>Before</h3><pre>${esc(r.before.text || (r.before.base_name + ' · ilvl ' + r.before.item_level))}</pre>
      <h3>After</h3><pre>${esc(r.after.text)}</pre>
      <h3>Goals for this step</h3>${bullets(r.goals.map(g => g.status + ' · ' + (mod(g.id)?.text || g.id)))}
    </details>`).join('')}
    ${btn('export','Export plan and history','export')}` : '<p>Record a result from the plan to see your steps here. Export before closing this tab to keep a copy.</p>');
}
function exportPlan() {
  const snapshot = {patch:data.patch, revision:data.revision, league:data.league,
    probabilityModel:state.lastRequest?.experimental ? "assumed_uniform" : "eligibility_only", market, input:state.lastRequest ?? planRequest(), plan:state.plan, history:state.history};
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(snapshot,null,2)], {type:'application/json'}));
  a.download = 'craftpath-plan.json';
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href),1000);
}

function enterExecution(id) {
  state.strategy = id;
  state.actionIndex = 0;
  state.performed = null;
  go(4);
}
function updateGoals(focusIndex) {
  targets();
  filterMods();
  const controls = document.querySelectorAll('[data-goal]');
  (controls[focusIndex] || $('#search')).focus();
}
function boot() {
  return run('Loading item data…', async () => {
    data = await api('workspace');
    market = await api('market').catch(() => ({prices:{}, error:'Price data unavailable. Use manual overrides.'}));
    $('#league').textContent = data.league;
    go(0);
  }).then(() => {
    if ($('#stage .loading')) $('#stage .loading').innerHTML = btn('retry','Try again','undo');
  });
}
function confirmNew(start) {
  showDialog('Start a new craft?', `
    <p>This clears your item, goals, budget, prices and history in this tab.</p>
    ${state.plan ? btn('export','Export current plan','export') : ''}
    <div class="bar">${btn('close','Cancel')}${btn('confirm','Start new craft','plus','primary')}</div>`);
  $('[data-action=confirm]').onclick = () => {
    modal.close();
    state = fresh();
    go(0);
    start?.();
  };
}
const actions = {
  retry: boot,
  prices: () => priceDialog(),
  history: historyDialog,
  export: exportPlan,
  close: () => modal.close(),
  cancel: () => task?.abort(),
  reset: () => confirmNew(),
  confirm: () => {},
  help: () => showDialog('Using CraftPath', `
    <p>Paste English item text from the game or trade. Check the exact base, level and every affix. Use Edit item to correct an import.</p>
    <p>Choose required goals and protect valuable modifiers. Add current asking prices, then compare your options. You perform every action yourself in game.</p>
    <p>Record your actual spend and paste each result to replan. This tab keeps your history in memory until you reset or reload. Export the plan to keep a copy.</p>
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
  const button = e.target.closest('button[data-action]');
  if (button && (!task || button.dataset.action === 'cancel')) actions[button.dataset.action](button.dataset);
});
document.addEventListener('input', ({target:el}) => {
  switch (el.id) {
    case 'raw': state.draft = el.value; break;
    case 'base': state.base = el.value; previewBase(); break;
    case 'level': state.level = el.value; break;
    case 'search': state.search = el.value; filterMods(); break;
    case 'side': state.side = el.value; filterMods(); break;
    case 'action': state.actionIndex = Number(el.value); state.performed = null; go(4); $('#action').focus(); break;
    case 'performed': state.performed = el.value; break;
    case 'paid': state.paid = el.value; break;
    case 'result-text': state.result = el.value; break;
  }
  const {protect, goal, roll} = el.dataset;
  if (protect != null) {
    state.protected = [...document.querySelectorAll('[data-protect]:checked')].map(i => i.dataset.protect);
    el.nextElementSibling.textContent = el.checked ? 'Protect' : 'Sacrifice';
  }
  if (goal != null) state.goals[goal].status = el.value;
  if (roll != null) {
    if (!el.value) delete state.goals[roll].min_roll;
    else state.goals[roll].min_roll = Number(el.value);
  }
  if (el.form?.id === 'options') readOptions();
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
      if (!state.goals.some(g => g.status === 'required')) return notice('Choose at least one required modifier.');
      return go(2);
    case 'options': return run('Checking legal actions and costs…', plan);
    case 'result': return run('Checking the result and updating your plan…', replan);
    case 'rates': {
      const rates = new FormData(e.target);
      state.config.overrides = Object.fromEntries([...rates].filter(([,v]) => v).map(([k,v]) => [k,Number(v)]));
      modal.close();
      sources();
      if (state.step >= 3) go(2);
    }
  }
});
boot();
// Recheck the displayed age locally. Only a user request contacts the provider.
setInterval(() => {
  if (data && !task && staleMarket() && !$('#sources button')?.matches(':focus')) sources();
}, 60000);
