import {escapeHtml as esc, families, tradeUrl, libraryNav, sourceLinks, referenceText, tierFloorAllows,
  picture, hasPicture, loadPictures, className, kindName, menuRow, familyPictures} from './ui-common.js';

const $ = selector => document.querySelector(selector);
const view = $('#library-view');
const params = new URLSearchParams(location.search);
const page = location.pathname.startsWith('/guides') ? 'guides' : location.pathname.startsWith('/methods') ? 'methods' : 'equipment';
let data, config = {}, poolData = null, generation = 0, referenceData = null;
const state = {family:params.get('family') || '',pool:params.get('pool') || '',base:params.get('base') || '',
  level:Math.max(1,Math.min(100,Number(params.get('level')) || 82)),tab:params.get('tab') === 'desecrated' ? 'desecrated' : 'ordinary',
  menu:{},search:'',side:'',method:'',showLocked:false,goals:[],collection:'current',classId:'',slot:'',budget:'',
  methodFamily:'',methodStatus:'',reference:params.get('reference') || '',limit:80};
const option = (value,label,current) => `<option value="${esc(value)}"${value === current ? ' selected' : ''}>${esc(label)}</option>`;
const check = value => value ? ' checked' : '';
const titleCase = value => String(value || '').replace(/_/g,' ').replace(/\b\w/g,c => c.toUpperCase());
const list = values => values?.length ? `<ul>${values.map(v => `<li>${referenceText(v)}</li>`).join('')}</ul>` : '';
function fail(error) {
  $('#library-error').hidden = false;
  $('#library-error').textContent = error.message || String(error);
}
async function request(path) {
  const response = await fetch(path);
  const body = await response.json();
  if (!response.ok) throw Error(body.error || 'Unable to load this catalogue. Try again.');
  return body;
}
function allClasses() {
  return data.equipment.flatMap(f => f.classes.map(c => ({...c,family:f.id})));
}
function selectedClass() { return allClasses().find(c => c.token === state.pool); }
function selectedBase() { return selectedClass()?.bases.find(b => b.name === state.base); }
function plannerLink(base, goals = []) {
  const query = new URLSearchParams({base:base || state.base,level:state.level});
  if (goals.length) query.set('goals',goals.join(','));
  return '/?' + query;
}
function contextLinks() {
  return `<div class="context-links"><a href="/methods">Methods and materials</a><a id="base-lab" href="/lab?base=${encodeURIComponent(state.base)}&pool=${encodeURIComponent(state.pool)}&level=${state.level}">Model a craft</a><a href="/guides?family=${encodeURIComponent(state.family)}">Find equipment goal templates</a></div>`;
}
function intro(title,description) {
  return `<div class="page-intro"><h1>${title}</h1><p>${description}</p></div>`;
}
// The same nested menu as the planner. It also lists bases that cannot be planned yet.
const groupOf = c => className(c.class_name);
const note = availability => availability === 'available' ? '' : ' · ' + titleCase(availability);
function menuView() {
  const {family,group} = state.menu;
  return data.equipment.map(f => {
    const open = family === f.id;
    const groups = open ? [...new Set(f.classes.map(groupOf))].sort() : [];
    return menuRow(1,'family',f.id,f.label,open,picture(familyPictures[f.id],f.id)) + groups.map(g => {
      const kinds = f.classes.filter(c => groupOf(c) === g);
      return menuRow(2,'group',g,g + (kinds.length === 1 ? note(kinds[0].availability) : ''),group === g,'') + (group !== g ? '' : kinds.length === 1 ? baseRows(kinds[0]) :
        kinds.map(c => menuRow(3,'kind',c.token,kindName(c.token) + note(c.availability),state.menu.kind === c.token,'') + (state.menu.kind === c.token ? baseRows(c) : '')).join(''));
    }).join('');
  }).join('');
}
function baseRows(kind) {
  return `<div class="base-list">${kind.bases.map(b => `<button type="button" class="menu-row base" data-base="${esc(b.name)}"${b.name === state.base && kind.token === state.pool ? ' aria-current="true"' : ''}>${picture(b.name,kind.token)}<span>${esc(b.name)}<small>${esc([b.implicit,b.craftable ? '' : titleCase(b.availability)].filter(Boolean).join(' · '))}</small></span></button>`).join('')}</div>`;
}
function sidebar() {
  return `<section class="panel" id="equipment-menu"><div class="body stack"><h2>Choose equipment</h2>
      <label>Item level<input id="equipment-level" type="number" min="1" max="100" value="${state.level}"></label></div>
      ${menuView()}</section>
    ${selectedClass() ? '<a class="jump" href="#equipment-detail">See its modifiers ↓</a>' + contextLinks() : '<div class="context-links"><a href="/guides">Start with an equipment goal template →</a></div>'}`;
}
function baseCard() {
  const base = selectedBase();
  return base ? `<section class="panel body base-card">${picture(base.name,state.pool)}
    <div><h2>${esc(base.name)}</h2><p>${esc(base.implicit || 'No built-in modifier')}</p>
      <p class="library-note">A Rare one holds ${3 + base.prefix_delta} prefixes and ${3 + base.suffix_delta} suffixes${base.transformed ? ' · Transformed base' : ''}</p></div>
    <div class="stack">${base.craftable ? `<a id="plan-base" href="${esc(plannerLink(base.name))}" class="primary-link">Plan this base →</a>` : `<p class="risk">${titleCase(base.availability)}. This base can't be planned yet.</p>`}
      <a id="base-trade" href="${esc(tradeUrl(data.league,base.name,state.level,'normal'))}" target="_blank" rel="noopener">Find this normal base on trade ↗</a></div></section>` : '';
}
// Opening a menu row must not lose the visitor's place in the list or on the keyboard.
function renderSidebar() {
  const box = $('.library-sidebar'), row = document.activeElement?.closest?.('.menu-row');
  const same = row && (row.dataset.base ? `[data-base="${CSS.escape(row.dataset.base)}"]` : `[data-level="${row.dataset.level}"][data-id="${CSS.escape(row.dataset.id)}"]`);
  const top = $('.base-list')?.scrollTop || 0;
  box.innerHTML = sidebar();
  if (same) $('.library-sidebar ' + same)?.focus({preventScroll:true});
  if (row?.dataset.base && $('.base-list')) $('.base-list').scrollTop = top;
}
function equipment() {
  const current = selectedClass();
  if (!$('.library-sidebar')) view.innerHTML = intro('Equipment & modifiers','Pick any item type to see every stat it can roll, then send the ones you want to the planner.') +
    '<div class="catalogue-layout"><aside class="stack library-sidebar"></aside><section class="stack" id="equipment-detail"></section></div>';
  renderSidebar();
  $('#equipment-detail').innerHTML = current ? baseCard() + `<div class="panel body stack"><h2>${esc(current.label)} modifiers</h2>
      <p class="library-count">${current.ordinary_count} ordinary · ${current.desecrated_count} desecrated entries</p>
      <div class="library-tabs" role="group" aria-label="Modifier pool"><button data-tab="ordinary" aria-pressed="${state.tab === 'ordinary'}">Ordinary modifiers</button><button data-tab="desecrated" aria-pressed="${state.tab === 'desecrated'}">Desecrated modifiers</button></div>
      <div class="library-controls"><label>Search modifiers<input id="modifier-search" type="search" placeholder="Life, resistance, minions, damage…" value="${esc(state.search)}"></label><label>Side<select id="modifier-side">${option('','Both sides',state.side)}${option('Prefix','Prefixes',state.side)}${option('Suffix','Suffixes',state.side)}</select></label>
      ${state.tab === 'ordinary' ? `<label>Method compatibility<select id="modifier-method">${option('','All ordinary methods',state.method)}${option('essence','Supported Essence targets',state.method)}${option('greater','Greater Exalted tier floor',state.method)}${option('perfect','Perfect Exalted tier floor',state.method)}</select></label>` : ''}</div>
      ${state.tab === 'ordinary' ? '' : '<p class="library-note">Eligibility reference. Reveal probabilities and execution outcomes are not established; these rows are not ordinary planner targets.</p>'}
      <label class="guard"><input id="show-locked" type="checkbox"${check(state.showLocked)}>Include modifiers above this item level</label>
      <div id="selected-goals"></div><div id="modifier-count" role="status" class="library-count"></div></div>
    <div id="modifier-table"><p class="loading" role="status">Loading modifiers…</p></div>` :
    '<div class="waiting"><h2>No item type picked yet</h2><p>Open the menu and choose one. Pick an exact base to plan it.</p><p><a href="/">Paste an item you already own →</a></p></div>';
  if (current && poolData) renderModifiers();
}
function openMenu(level,id) {
  const menu = state.menu, close = menu[level] === id;
  if (level === 'family') state.menu = {family:close ? '' : id};
  if (level === 'group') state.menu = {family:menu.family,group:close ? '' : id};
  if (level === 'kind') menu.kind = close ? '' : id;
  // A type with one kind has no third level, so opening it already names the pool.
  const kinds = data.equipment.find(f => f.id === menu.family)?.classes.filter(c => groupOf(c) === id) || [];
  const pool = close ? '' : level === 'kind' ? id : level === 'group' && kinds.length === 1 ? kinds[0].token : '';
  if (!pool || pool === state.pool) return renderSidebar();
  state.pool = pool; state.base = ''; state.family = menu.family; state.goals = []; state.limit = 80;
  loadPool();
}
async function loadPool() {
  const ticket = ++generation;
  poolData = null;
  equipment();
  if (!state.pool) return;
  try {
    const [ordinary,desecrated] = await Promise.all([
      request('/api/mods/' + encodeURIComponent(state.pool)),request('/api/desecrated/' + encodeURIComponent(state.pool))
    ]);
    if (ticket !== generation) return;
    poolData = {ordinary,desecrated};
    renderModifiers();
  } catch (error) {
    if (ticket !== generation) return;
    $('#modifier-table').innerHTML = '<div class="library-empty">The modifier pool could not be loaded. <button data-retry-pool>Try again</button></div>';
    fail(error);
  }
}
function normalRows() { return [...(poolData?.ordinary.prefixes || []),...(poolData?.ordinary.suffixes || [])]; }
function renderModifiers() {
  if (!poolData || !$('#modifier-table')) return;
  const source = poolData[state.tab];
  const rows = [...(source.prefixes || []),...(source.suffixes || [])];
  const terms = state.search.toLowerCase().split(/\s+/).filter(Boolean);
  const floor = state.method === 'greater' ? poolData.ordinary.tier_floor?.Exalted?.[0] : state.method === 'perfect' ? poolData.ordinary.tier_floor?.Exalted?.[1] : null;
  const filtered = rows.filter(m => (!state.side || m.type === state.side) && (state.showLocked || m.level <= state.level) &&
    (state.tab !== 'ordinary' || (tierFloorAllows(m,rows,state.level,floor) && (state.method !== 'essence' || m.essence_ok))) &&
    terms.every(term => [m.text,m.group,m.id,'T'+m.tier].join(' ').toLowerCase().includes(term)));
  $('#modifier-count').textContent = `${filtered.length} matching modifiers · ${state.tab === 'ordinary' ? 'actual spawn weights unknown' : 'reveal odds unknown'}`;
  const chosen = normalRows().filter(m => state.goals.includes(m.id));
  const base = selectedBase();
  $('#selected-goals').innerHTML = chosen.length ? `<div class="current-preset"><strong>${chosen.length} selected goal${chosen.length === 1 ? '' : 's'}</strong><div class="method-pills">${chosen.map(m => `<button data-remove-goal="${esc(m.id)}" aria-label="Remove ${esc(m.text)}">${esc(m.text)} ×</button>`).join('')}</div>${base?.craftable ? `<a href="${esc(plannerLink(base.name,state.goals))}">Create a plan with these goals →</a>` : '<p>Select a supported exact base to plan these goals.</p>'}</div>` : '';
  const visible = filtered.slice(0,state.limit);
  $('#modifier-table').innerHTML = visible.length ? `<div class="table-wrap"><table class="catalogue-table" role="table" aria-label="Modifier catalogue"><thead role="rowgroup"><tr role="row"><th id="modifier-heading" scope="col" role="columnheader">Modifier</th><th id="modifier-side-heading" scope="col" role="columnheader">Side / tier</th><th id="modifier-level-heading" scope="col" role="columnheader">Item level</th><th id="modifier-method-heading" scope="col" role="columnheader">Methods / goal</th></tr></thead><tbody role="rowgroup">${visible.map(m => {
    const text = Array.isArray(m.text) ? m.text.join(' / ') : m.text;
    const id = m.id || m.mod_id;
    const selected = state.goals.includes(id);
    const capacity = 3 + (m.type === 'Prefix' ? base?.prefix_delta || 0 : base?.suffix_delta || 0);
    const conflict = chosen.some(g => g.group === m.group) || chosen.filter(g => g.type === m.type).length >= capacity;
    const disabled = !base?.craftable || m.level > state.level || state.goals.length >= 6 || conflict;
    return `<tr class="modifier-row ${esc(m.type)}" role="row"><td class="modifier-cell-main" role="cell" headers="modifier-heading"><span class="modifier-text">${esc(text)}</span><small>${esc(m.group || '')}</small></td><td class="side-cell" role="cell" headers="modifier-side-heading"><span class="mobile-cell-label" aria-hidden="true">Side / tier</span>${esc(m.type)}${m.tier == null ? '' : ' · T' + esc(m.tier)}</td><td role="cell" headers="modifier-level-heading"><span class="mobile-cell-label" aria-hidden="true">Item level</span>${esc(m.level)}${m.level > state.level ? '<small>Above selected level</small>' : ''}</td><td class="modifier-cell-actions" role="cell" headers="modifier-method-heading"><span class="mobile-cell-label" aria-hidden="true">Methods / goal</span>${state.tab === 'ordinary' ? `${m.essence_sources?.length ? `<details><summary>Essence options</summary>${list(m.essence_sources)}</details>` : '<small>Random ordinary roll</small>'}<button data-add-goal="${esc(id)}"${selected || disabled ? ' disabled' : ''}>${selected ? 'Selected' : 'Use as goal'}</button>` : '<span class="tag">Reference only</span>'}</td></tr>`;
  }).join('')}</tbody></table></div>${filtered.length > visible.length ? `<p><button data-more>Show more modifiers (${filtered.length-visible.length} remaining)</button></p>` : ''}` : '<div class="library-empty">No matching modifiers. Change the search, side, method or item level.</div>';
}

function guideFilters() {
  const historic = state.collection === 'historical';
  return `<div class="panel body stack"><div class="library-tabs" role="group" aria-label="Guide collection"><button data-collection="current" aria-pressed="${!historic}">Current goal templates (${data.templates.length})</button><button data-collection="historical" aria-pressed="${historic}">Historical recipes (${data.guides.recipes.length})</button></div>
    <div class="library-controls"><label>Search ${historic ? 'recipes' : 'templates'}<input type="search" id="guide-search" value="${esc(state.search)}" placeholder="Equipment, goal or method…"></label>
    ${historic ? `<label>Character class<select id="guide-class">${option('','All classes and shared gear',state.classId)}${Object.entries(data.guides.classes).map(([id,c]) => option(id,c.label,state.classId)).join('')}${option('shared','Shared armour and jewellery',state.classId)}</select></label><label>Equipment slot<select id="guide-slot">${option('','All slots',state.slot)}${[...new Set(data.guides.recipes.map(r => r.slot))].map(s => option(s,titleCase(s),state.slot)).join('')}</select></label><label>Budget tier<select id="guide-budget">${option('','All budgets',state.budget)}${[['low','Low budget'],['med','Mid budget'],['high','High end']].map(([id,label]) => option(id,label,state.budget)).join('')}</select></label>` : `<label>Equipment family<select id="guide-family">${option('','All families',state.family)}${families.map(f => option(f.id,f.label,state.family)).join('')}</select></label>`}</div>
    <p class="library-note">${historic ? 'Preserved 0.5 recipes, including their original estimates and sources. These are historical references; they do not establish current mechanics or prices.' : 'Compatible ordinary goals from the current catalogue. These are editable starting points, not a claim that a completed item or fixed-cost recipe is guaranteed.'}</p></div>`;
}
function guides() {
  view.innerHTML = intro('Crafting guides','Start with goals for any equipment pool, or browse the original class, slot and budget recipes with their historical context intact.') + guideFilters() + '<p id="guide-count" role="status" class="library-count"></p><div id="guide-results" class="cards"></div>';
  renderGuides();
}
function renderGuides() {
  const historical = state.collection === 'historical';
  const source = historical ? data.guides.recipes : data.templates;
  const terms = state.search.toLowerCase().split(/\s+/).filter(Boolean);
  const rows = source.filter(r => terms.every(t => JSON.stringify(r).toLowerCase().includes(t)) &&
    (historical ? (!state.classId || r.class_id === state.classId || (state.classId !== 'shared' && r.class_id === 'shared')) && (!state.slot || r.slot === state.slot) && (!state.budget || r.budget === state.budget) : !state.family || r.family === state.family));
  $('#guide-count').textContent = rows.length + (historical ? ' historical recipes' : ' current goal templates');
  $('#guide-results').innerHTML = rows.length ? rows.map(r => historical ? `<article class="panel body stack guide-card"><span class="tag historical">Historical · ${esc(r.patch)}</span><h2>${esc(r.title)}</h2><p>${referenceText(r.base)}</p><p class="library-note">Item level: ${esc(r.ilvl || 'See recipe')}</p><details><summary>Read original recipe</summary><ol class="recipe-steps">${r.steps.map(step => `<li>${referenceText(step)}</li>`).join('')}</ol>${r.est_cost ? `<p><strong>Historical estimate:</strong> ${esc(r.est_cost)}. Not a current quote.</p>` : ''}${r.flag ? `<p class="warning">${referenceText(r.flag)}</p>` : ''}<p class="library-note">Original source: ${referenceText(r.source || 'Unspecified')}</p></details>${r.review_notes?.length ? `<details><summary>What needs rechecking now</summary>${list(r.review_notes)}</details>` : ''}<a href="/equipment">Check current bases and modifiers →</a></article>` : `<article class="panel body stack guide-card"><div class="card-head">${picture(r.base_name,r.token)}<div><h2>${esc(r.title)}</h2><p class="library-note">${esc(r.base_name)} · item level ${r.item_level}</p></div></div><p>${esc(r.description)}</p>${list((r.goal_details || []).map(g => (Array.isArray(g.text) ? g.text.join(' / ') : g.text) + ' · ' + g.side + ' · T' + g.tier))}<div class="bar"><a href="/?template=${encodeURIComponent(r.id)}">Use these goals →</a><a href="/equipment?pool=${encodeURIComponent(r.token)}&base=${encodeURIComponent(r.base_name)}&level=${r.item_level}">Inspect modifiers</a></div><details><summary>Data source</summary><p class="library-note">${esc(r.patch)}</p>${sourceLinks(r.sources)}</details></article>`).join('') : '<div class="library-empty">No matching guides. Try another class, slot, family or search.</div>';
}

function referenceValue(value) {
  if (Array.isArray(value)) return value.every(v => typeof v !== 'object') ? list(value) : value.map(v => `<div>${referenceValue(v)}</div>`).join('');
  if (value && typeof value === 'object') return `<dl>${Object.entries(value).map(([k,v]) => `<dt>${esc(titleCase(k))}</dt><dd>${referenceValue(v)}</dd>`).join('')}</dl>`;
  return referenceText(value);
}
function methods() {
  view.innerHTML = intro('Methods & materials','Find how crafting operations work, inspect their requirements, and browse the materials behind them.') + `
    <div class="panel body stack"><div class="library-controls"><label>Search methods<input id="method-search" type="search" value="${esc(state.search)}" placeholder="Essence, fracture, rune, reforge…"></label><label>Method family<select id="method-family">${option('','All methods',state.methodFamily)}${[...new Set(data.methods.map(m => m.family))].map(f => option(f,f,state.methodFamily)).join('')}</select></label><label>Planner support<select id="method-status">${option('','All statuses',state.methodStatus)}${option('executable','Supported operations',state.methodStatus)}${option('reference_only','Reference only',state.methodStatus)}</select></label></div><p class="library-note">Supported operations still depend on item level, rarity, occupied slots, protections and materials. Unknown outcomes remain visible as references.</p><div id="method-count" role="status" class="library-count"></div></div>
    <div id="method-results" class="cards" style="margin-block:1rem"></div>
    <section class="panel body stack" id="materials"><h2>Material and item references</h2><p>Search the underlying catalogue without turning unverified mechanics into crafting instructions.</p><div class="method-pills">${data.references.map(r => `<button data-reference="${esc(r.id)}" aria-pressed="${state.reference === r.id}">${esc(r.label)} (${r.count})</button>`).join('')}</div><div id="reference-results"></div></section>
    <section class="panel body stack" style="margin-top:1rem"><h2>Historical method guides</h2><p class="library-note">Preserved from ${esc(data.guides.patch)}. Original claims and estimates require revalidation before use under the current patch.</p>${['desecration','fracturing','plus_skills_tech'].filter(k => data.guides[k]).map(k => `<details><summary>${esc(data.guides[k].title || titleCase(k))} <span class="tag historical">Historical</span></summary><div class="reference-record">${referenceValue(data.guides[k])}</div></details>`).join('')}${(data.guides.methods || []).map(m => `<details><summary>${esc(m.title)} <span class="tag historical">Historical</span></summary><div class="reference-record">${referenceValue(m)}</div></details>`).join('')}</section>
    <section class="panel body stack" style="margin-top:1rem"><h2>Trade and local market tools</h2><p>The equipment browser opens official trade searches with your selected base and item level. Enter actual asking prices in the planner to compare them with a craft.</p><p>${config.market_available ? 'This is the local edition. Authenticated market endpoints run on your own machine.' : 'Authenticated item price checks run in the local edition; the public website does not accept your account session cookie.'}</p><a href="https://github.com/brandonduplantier-juice/CraftPath/releases" target="_blank" rel="noopener">Desktop releases and local setup ↗</a><a href="/equipment">Choose a base for an official trade search →</a></section>`;
  renderMethods();
  if (referenceData) renderReference();
}
function renderMethods() {
  const terms = state.search.toLowerCase().split(/\s+/).filter(Boolean);
  const rows = data.methods.filter(m => (!state.methodFamily || m.family === state.methodFamily) && (!state.methodStatus || m.status === state.methodStatus) && terms.every(t => [m.name,m.summary,...m.requirements,...m.limitations].join(' ').toLowerCase().includes(t)));
  $('#method-count').textContent = rows.length + ' matching methods';
  $('#method-results').innerHTML = rows.length ? rows.map(m => `<article class="panel body stack guide-card"><div class="card-head">${hasPicture(m.name) ? picture(m.name) : ''}<div><h2>${esc(m.name)}</h2><p class="library-note">${esc(m.family)} · <span class="tag ${m.status === 'executable' ? 'current' : ''}">${m.status === 'executable' ? 'The planner uses this' : 'Reference only'}</span></p></div></div><p>${esc(m.summary)}</p><details><summary>Requirements and limits</summary><h3>Requirements</h3>${list(m.requirements)}<h3>Limits</h3>${list(m.limitations)}<p class="library-note">${esc(m.patch)}</p>${sourceLinks(m.sources)}</details><a href="/">Check this method on an item →</a></article>`).join('') : '<div class="library-empty">No matching methods.</div>';
}
async function loadReference(id) {
  const meta = data.references.find(r => r.id === id);
  if (!meta) return;
  state.reference = id;
  state.limit = 80;
  referenceData = null;
  document.querySelectorAll('[data-reference]').forEach(b => b.setAttribute('aria-pressed',b.dataset.reference === id));
  $('#reference-results').innerHTML = '<p role="status">Loading reference…</p>';
  const ticket = ++generation;
  try {
    const value = await request(meta.endpoint);
    if (ticket !== generation) return;
    referenceData = value;
    renderReference();
  } catch (error) { if (ticket === generation) { $('#reference-results').innerHTML = '<p>Unable to load this reference. Select it to retry.</p>'; fail(error); } }
}
function renderReference() {
  const ref = referenceData;
  if (!ref) return;
  $('#reference-results').innerHTML = `<h3>${esc(ref.label)}</h3><p class="library-note">${esc(ref.description)}</p><label>Search ${esc(ref.label.toLowerCase())}<input type="search" id="reference-search" placeholder="Name, effect or item class…"></label><p id="reference-count" role="status" class="library-count"></p><div id="reference-rows"></div><p class="library-note">${sourceLinks(ref.sources)}</p>`;
  filterReference();
}
function filterReference() {
  const terms = $('#reference-search').value.toLowerCase().split(/\s+/).filter(Boolean);
  const records = (referenceData.records || []).filter(r => terms.every(t => JSON.stringify(r).toLowerCase().includes(t)));
  $('#reference-count').textContent = records.length + ' records';
  $('#reference-rows').innerHTML = records.slice(0,state.limit).map(r => `<details class="reference-record"><summary>${hasPicture(r.name) ? picture(r.name) : ''}${esc(r.name || r.label || r.id)}${r.class_name ? ' · '+esc(r.class_name) : ''}</summary>${r.description ? `<p>${esc(r.description)}</p>` : ''}${referenceValue(Object.fromEntries(Object.entries(r).filter(([k]) => !['name','label','description'].includes(k))))}</details>`).join('') + (records.length > state.limit ? '<p><button data-more-reference>Show more records</button></p>' : '');
}
document.addEventListener('click', event => {
  const button = event.target.closest('button');
  if (!button) return;
  $('#library-error').hidden = true;
  if (button.dataset.action === 'menu') openMenu(button.dataset.level,button.dataset.id);
  if (button.dataset.base) { state.base = button.dataset.base; state.goals = []; equipment(); }
  if (button.dataset.tab) { state.tab = button.dataset.tab; state.limit = 80; equipment(); }
  if (button.dataset.collection) { state.collection = button.dataset.collection; state.search = ''; guides(); }
  if (button.hasAttribute('data-retry-pool')) loadPool();
  if (button.dataset.addGoal && !button.disabled) { state.goals.push(button.dataset.addGoal); renderModifiers(); }
  if (button.dataset.removeGoal) { state.goals = state.goals.filter(id => id !== button.dataset.removeGoal); renderModifiers(); }
  if (button.hasAttribute('data-more')) { state.limit += 80; renderModifiers(); }
  if (button.dataset.reference) loadReference(button.dataset.reference);
  if (button.hasAttribute('data-more-reference')) { state.limit += 80; filterReference(); }
});
document.addEventListener('input', ({target:el}) => {
  switch (el.id) {
    case 'equipment-level':
      state.level = Math.max(1,Math.min(100,Number(el.value) || 1));
      state.goals = state.goals.filter(id => normalRows().find(m => m.id === id)?.level <= state.level);
      renderModifiers();
      if ($('#plan-base')) $('#plan-base').href = plannerLink(state.base);
      if ($('#base-trade')) $('#base-trade').href = tradeUrl(data.league,state.base,state.level,'normal');
      if ($('#base-lab')) $('#base-lab').href = '/lab?' + new URLSearchParams({base:state.base,pool:state.pool,level:state.level});
      break;
    case 'modifier-search': state.search = el.value; state.limit = 80; renderModifiers(); break;
    case 'modifier-side': state.side = el.value; renderModifiers(); break;
    case 'modifier-method': state.method = el.value; renderModifiers(); break;
    case 'show-locked': state.showLocked = el.checked; renderModifiers(); break;
    case 'guide-search': state.search = el.value; renderGuides(); break;
    case 'guide-class': state.classId = el.value; renderGuides(); break;
    case 'guide-slot': state.slot = el.value; renderGuides(); break;
    case 'guide-budget': state.budget = el.value; renderGuides(); break;
    case 'guide-family': state.family = el.value; renderGuides(); break;
    case 'method-search': state.search = el.value; renderMethods(); break;
    case 'method-family': state.methodFamily = el.value; renderMethods(); break;
    case 'method-status': state.methodStatus = el.value; renderMethods(); break;
    case 'reference-search': state.limit = 80; filterReference(); break;
  }
});
try {
  [data,config] = await Promise.all([request('/api/library'),request('/api/config').catch(() => ({})),loadPictures()]);
  $('#site-nav').innerHTML = libraryNav('/' + page);
  $('#league').textContent = data.league;
  $('#library-source').textContent = 'PoE2 ' + data.patch + ' · Data ' + data.revision;
  const linked = state.pool && selectedClass();
  if (linked) { state.family = linked.family; state.menu = {family:linked.family,group:groupOf(linked),kind:linked.token}; }
  document.title = ({equipment:'Equipment & modifiers',guides:'Crafting guides',methods:'Methods & materials'}[page]) + ' · CraftPath';
  if (page === 'guides') { if (params.get('collection') === 'historical') state.collection = 'historical'; guides(); }
  else if (page === 'methods') { methods(); if (state.reference) await loadReference(state.reference); }
  else await loadPool();
} catch (error) { view.innerHTML = '<div class="library-empty"><h1>Crafting library unavailable</h1><p>Reload to retry, or return to the <a href="/">planner</a>.</p></div>'; fail(error); }
