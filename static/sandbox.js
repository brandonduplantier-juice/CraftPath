import {escapeHtml as esc, libraryNav, familyFor, picture, loadPictures} from './ui-common.js';
const $ = id => document.getElementById(id);
const form = $('lab'), answer = $('answer');
form.inert = true;
let controller, generation = 0, poolLoad = 0, catalogue, workspace, mods = [], owned = null, protectedIds = new Set();
let selected = Array(6).fill(''), savedRates = {}, lastResult = null, lastInput = null;
const params = new URLSearchParams(location.search);
const option = (value,label,current) => `<option value="${esc(value)}"${value === current ? ' selected' : ''}>${esc(label)}</option>`;
const number = n => Number.isFinite(n) ? n.toLocaleString('en-US',{maximumFractionDigits:8}) : 'Unknown';
const ex = n => Number.isFinite(n) ? number(n) + ' Ex' : 'Unknown';
const pct = n => Number.isFinite(n) ? (100*n).toLocaleString('en-US',{maximumFractionDigits:3}) + '%' : 'Unknown';
const list = values => Array.isArray(values) && values.length ? `<ul>${values.map(v => `<li>${esc(typeof v === 'object' ? JSON.stringify(v) : v)}</li>`).join('')}</ul>` : '';
function allClasses() { return catalogue.equipment.flatMap(f => f.classes.map(c => ({...c,family:f.id}))); }
function currentClass() { return allClasses().find(c => c.token === $('class').value); }
function reset() {
  controller?.abort(); generation++; lastResult = lastInput = null;
  answer.innerHTML = '<h2>Conditional estimates</h2><p>Run the model using your current item, goals and prices.</p>';
  $('stop').hidden = true;
  form.querySelector('[type=submit]').disabled = !mods.length;
}
function fail(error) { answer.innerHTML = `<h2>${error.name === 'AbortError' ? 'Cancelled' : 'Check this scenario'}</h2><p>${esc(error.name === 'AbortError' ? 'No calculation was saved.' : error.message)}</p>`; }
async function request(path, body, signal) {
  const response = await fetch('/api/' + path, body === undefined ? {signal} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal});
  const value = await response.json(); signal?.throwIfAborted();
  if (!response.ok) throw Error(value.error || 'Unavailable. Try again.');
  return value;
}
function poolChoices(token = '') {
  const family = $('lab-family').value;
  const available = allClasses().filter(c => c.availability === 'available' && (!family || c.family === family));
  $('class').innerHTML = option('','Choose equipment',token) + available.map(c => option(c.token,c.label,token)).join('');
}
function baseChoices(base = '') {
  const choices = currentClass()?.bases.filter(b => b.craftable) || [];
  $('lab-base').innerHTML = option('','Choose an exact base',base) + choices.map(b => option(b.name,b.name,base)).join('');
}
function updateLinks() { $('lab-browse').href = '/equipment?' + new URLSearchParams({pool:$('class').value,base:$('lab-base').value,level:$('level').value}); }
function renderTargets() {
  const terms = $('lab-goal-search').value.toLowerCase().split(/\s+/).filter(Boolean);
  const eligible = mods.filter(m => m.level <= Number($('level').value));
  $('targets-lab').innerHTML = selected.map((value,i) => `<label>Goal ${i+1}${i ? ' (optional)' : ''}<select data-lab-goal="${i}"${i ? '' : ' required'}>${option('',i ? 'No additional goal' : 'Select a modifier',value)}${eligible.filter(m => m.id === value || terms.every(t => [m.text,m.group,'T'+m.tier].join(' ').toLowerCase().includes(t))).map(m => option(m.id,m.type+' · T'+m.tier+' · '+m.text+' · L'+m.level,value)).join('')}</select></label>`).join('');
}
function rememberRates() { for (const input of $('rates').querySelectorAll('input')) savedRates[input.name] = input.value; }
function renderRates() {
  const names = ['White Base',...(workspace.methods[$('class').value] || []).filter(name => /Transmutation|Augmentation|Regal Orb|Exalted Orb|Chaos Orb|Annulment|Essence|Coronation|Exaltation|Whittling/.test(name))];
  $('rates').innerHTML = [...new Set(names)].map((name,i) => `<label data-rate-name="${esc(name.toLowerCase())}" for="lab-cost-${i}">${esc(name)}${name === 'Exalted Orb' ? ' · 1 Ex or blank to exclude' : ''}<input id="lab-cost-${i}" name="${esc(name)}" type="number" min="${name === 'Exalted Orb' ? '1' : '0.0000000001'}" max="${name === 'Exalted Orb' ? '1' : '1000000000000'}" step="any" value="${esc(savedRates[name] ?? (name === 'Exalted Orb' ? '1' : ''))}" placeholder="Exclude method"></label>`).join('');
  filterRates();
}
function filterRates() {
  const query = $('lab-rate-search').value.toLowerCase().trim();
  $('rates').querySelectorAll('[data-rate-name]').forEach(row => row.hidden = !row.dataset.rateName.includes(query));
}
async function choose({keepTargets = false, base = ''} = {}) {
  reset(); rememberRates();
  // Editing the form resets results, but must not discard a pool still loading.
  const ticket = ++poolLoad, token = $('class').value;
  if (!keepTargets) selected = Array(6).fill('');
  mods = []; $('targets-lab').innerHTML = ''; $('rates').innerHTML = '';
  form.querySelector('[type=submit]').disabled = true;
  baseChoices(base); updateLinks();
  if (!token) return;
  const response = await request('mods/' + encodeURIComponent(token));
  if (ticket !== poolLoad) return;
  mods = [...response.prefixes,...response.suffixes];
  selected = selected.map(id => mods.some(m => m.id === id && m.level <= Number($('level').value)) ? id : '');
  renderTargets(); renderRates(); form.querySelector('[type=submit]').disabled = false;
}
function renderOwned() {
  if (!owned) { $('lab-owned').innerHTML = ''; return; }
  $('lab-owned').innerHTML = `<div class="lab-owned stack"><div class="card-head">${picture(owned.base_name,owned.used_base)}<div><h3>${esc(owned.name || owned.base_name)}</h3><p>${esc(owned.base_name)} · ${esc(owned.rarity)} · ilvl ${owned.item_level}</p></div></div>${owned.warnings?.length ? `<div class="warning">${list(owned.warnings)}</div>` : ''}<p class="library-note">Keep valuable modifiers protected. Unchecking a removable modifier permits its loss; it does not choose a random outcome.</p>${owned.matched.map(m => `<label class="guard"><input type="checkbox" data-lab-protect="${esc(m.mod_id)}"${protectedIds.has(m.mod_id) ? ' checked' : ''}${m.fractured ? ' disabled' : ''}><span>${esc(m.line)}${m.fractured ? ' · Fractured' : m.desecrated ? ' · Desecrated' : ''}</span></label>`).join('')}</div>`;
}
async function importOwned() {
  const text = $('lab-raw').value.trim();
  if (!text) throw Error('Paste the full item text first.');
  reset(); poolLoad++; const ticket = generation; $('lab-import').disabled = true;
  try {
    const item = await request('parse-item',{text});
    if (ticket !== generation) return;
    if (!item.ok || !item.used_base) throw Error('The item could not be identified. Include its exact base and item level.');
    if (!allClasses().some(c => c.token === item.used_base && c.availability === 'available')) throw Error('This equipment pool is not available for modelling. Inspect its status in the equipment browser.');
    owned = item; protectedIds = new Set(item.matched.map(m => m.mod_id));
    $('lab-family').value = familyFor(item.used_base); poolChoices(item.used_base); $('level').value = item.item_level;
    await choose({base:item.base_name}); renderOwned();
  } finally { $('lab-import').disabled = false; }
}
function stateText(value) {
  if (typeof value === 'string') return value;
  if (!value) return '';
  if (value.rarity) return [value.rarity,value.open_prefixes != null ? value.open_prefixes+' open prefixes' : '',value.open_suffixes != null ? value.open_suffixes+' open suffixes' : '',
    ...(value.affixes || []).map(a => a.representative ? a.group.replace(/([a-z])([A-Z])/g,'$1 $2') + (a.goal ? ' (target tier or better)' : ' (other tier in group)') : a.text)
  ].filter(Boolean).join(' · ');
  return JSON.stringify(value);
}
function modelState(value) {
  if (!value || typeof value !== 'object') return `<p>${esc(stateText(value))}</p>`;
  const affixes = (value.affixes || []).map(a => {
    const text = a.representative ? a.group.replace(/([a-z])([A-Z])/g,'$1 $2') + (a.goal ? ' · target tier or better' : ' · non-target tiers grouped') : a.text;
    const flags = ['protected','fractured','crafted','desecrated'].filter(k => a[k]);
    return `<li>${esc(text)}${flags.length ? ` <small>(${esc(flags.join(', '))})</small>` : ''}</li>`;
  });
  return `<p>${esc(value.rarity)} · ${value.open_prefixes} open prefixes · ${value.open_suffixes} open suffixes</p>${affixes.length ? '<ul>'+affixes.join('')+'</ul>' : '<p>No explicit modifiers</p>'}`;
}
function renderResult(r) {
  const status = r.status;
  answer.innerHTML = `<h2>${status === 'ok' ? 'Experimental model result' : status === 'limited' ? 'Search limit reached' : status === 'unreachable' ? 'No route within this model' : 'Scenario needs review'}</h2><p>${esc(r.msg || '')}</p>`;
  if (status !== 'ok') { answer.insertAdjacentHTML('beforeend',list(r.limitations)+list(r.restricted)+(r.diagnostics ? `<details><summary>Search details</summary><pre>${esc(JSON.stringify(r.diagnostics,null,2))}</pre></details>` : '')); return; }
  const original = r.item;
  answer.insertAdjacentHTML('beforeend',`<details><summary>Starting item and protections</summary>${original ? `<h3>${esc(original.name || original.base_name)}</h3><p>${esc(original.base_name)} · ${esc(original.rarity)} · item level ${original.item_level}</p>${list((original.matched || []).map(m => m.line + (r.start_state?.affixes?.find(a => a.id === m.mod_id)?.protected ? ' · Protected' : '') + (m.fractured ? ' · Fractured' : '') + (m.desecrated ? ' · Desecrated' : '')))}` : modelState(r.start_state)}</details>
    ${r.search ? `<p class="library-note">Search: ${number(r.search.states)} states · ${number(r.search.transitions)} transitions · ${esc(String(r.policy_scope || '').replace(/_/g,' '))}</p>` : ''}`);
  const d = r.distribution || {};
  answer.insertAdjacentHTML('beforeend',`<div class="lab-metrics"><div><span>Expected further cost</span><strong>${ex(r.expected_cost)}</strong></div>${Number.isFinite(r.budget) ? `<div><span>Entered budget</span><strong>${ex(r.budget)}</strong></div>` : ''}${Number.isFinite(d.median) ? `<div><span>Median</span><strong>${ex(d.median)}</strong></div>` : ''}${Number.isFinite(d.p90) ? `<div><span>90th percentile</span><strong>${ex(d.p90)}</strong></div>` : ''}${Number.isFinite(d.within_budget) ? `<div><span>Within budget, assumed model</span><strong>${pct(d.within_budget)}</strong></div>` : ''}</div>
    <p class="library-note">Initial item cost excluded. ${r.policy_scope === 'bounded_recovery' ? 'Recovery search is bounded; this is not a globally optimal route.' : r.policy_scope === 'exhaustive_within_model' ? 'Search is exhaustive within the stated model and available methods.' : 'Results apply to the stated model and search scope.'}</p>
    ${r.over_budget ? '<p class="warning">The modelled expected cost exceeds your entered budget. This is an average under assumptions, not a spending guarantee.</p>' : ''}${list(r.limitations)}${list(r.restricted)}${r.missing_prices?.length ? `<details><summary>Methods without prices</summary>${list(r.missing_prices)}</details>` : ''}<h3>Example path and alternative outcomes</h3><p class="library-note">Every probability uses the uniform assumption. Random results can take a different branch; this is not a guaranteed sequence.</p>`);
  for (const [i,s] of (r.steps || []).entries()) {
    const outcomes = s.outcomes || [], secured = (s.secures || []).map(g => g.text || mods.find(m => m.id === g.mod)?.text || g.group || g.mod);
    let html = `<section class="lab-step"><span class="step-label">Step ${s.n || i+1}${s.rarity ? ' · '+esc(s.rarity) : ''}</span><h3>${esc(s.action)}</h3><p>Action cost <strong>${ex(s.cost_each ?? s.cost)}</strong> · Chance of progress <strong>${pct(s.p_useful ?? s.p)}</strong></p>${Number.isFinite(s.expected_remaining) ? `<p>Expected remaining cost: ${ex(s.expected_remaining)}</p>` : ''}${s.setup_note ? `<p>${esc(s.setup_note)}</p>` : ''}${secured.length ? `<p><strong>Target tier or better</strong></p>${list(secured)}` : ''}`;
    if (outcomes.length) html += `<details><summary>Possible next outcomes (${s.outcomes_count || outcomes.length})</summary><div class="stack">${outcomes.map(o => `<div class="lab-branches"><div><strong>${pct(o.p)} · ${o.goal ? 'Target reached' : o.progress ? 'Progress' : o.lost?.length ? 'Modifier loss' : 'Other result'}</strong>${modelState(o.state)}${o.lost?.length ? `<p>Lost groups: ${esc(o.lost.map(id => (mods.find(m => m.id === id)?.group || id).replace(/([a-z])([A-Z])/g,'$1 $2')).join(', '))}</p>` : ''}</div><div><strong>${esc(o.goal ? 'Complete' : o.next_action || 'No continuation in this model')}</strong>${Number.isFinite(o.expected_remaining) ? `<p>Expected remaining: ${ex(o.expected_remaining)}</p>` : ''}</div></div>`).join('')}</div>${Number.isFinite(s.shown_probability) && s.shown_probability < .999999 ? `<p class="library-note">Displayed outcomes cover ${pct(s.shown_probability)} of probability mass; ${s.outcomes_count} outcomes exist.</p>` : ''}</details>`;
    if (s.on_fail) html += `<details><summary>If the action misses · ${pct(s.on_fail.p)}</summary><p>${esc(s.on_fail.advice || '')}</p>${s.on_fail.next_action ? `<p>Next action: ${esc(s.on_fail.next_action)}</p>` : list(s.on_fail.next_actions)}${s.on_fail.bricked_p > 0 ? `<p>No completing policy was found for ${pct(s.on_fail.bricked_p)} of outcomes in this model.</p>` : ''}</details>`;
    answer.insertAdjacentHTML('beforeend',html+'</section>');
  }
  if (r.example_reaches_goal === false) answer.insertAdjacentHTML('beforeend','<p class="warning">This example branch stops before completion or revisits a model state. It is not a complete step-by-step recipe.</p>');
  answer.insertAdjacentHTML('beforeend','<button type="button" id="lab-export">Export model and assumptions</button>');
  $('lab-export').onclick = () => { const url = URL.createObjectURL(new Blob([JSON.stringify({patch:catalogue.patch,revision:catalogue.revision,input:lastInput,result:lastResult},null,2)],{type:'application/json'})); const link = document.createElement('a'); link.href=url; link.download='craftpath-model.json'; link.click(); setTimeout(() => URL.revokeObjectURL(url),1000); };
}
form.addEventListener('input', event => {
  const el = event.target;
  if (['lab-goal-search','lab-rate-search'].includes(el.id)) { if (el.id === 'lab-goal-search') renderTargets(); else filterRates(); return; }
  reset();
  if (el.dataset.labGoal != null) selected[Number(el.dataset.labGoal)] = el.value;
  if (el.dataset.labProtect) { if (el.checked) protectedIds.add(el.dataset.labProtect); else protectedIds.delete(el.dataset.labProtect); }
  if (el.id === 'lab-raw' && owned && el.value.trim() !== owned.original_text) $('lab-owned').innerHTML = '<p class="warning">Item text changed. Import it again to update the starting state.</p>';
  if (el.id === 'level') { selected = selected.map(id => mods.find(m => m.id === id)?.level <= Number(el.value) ? id : ''); renderTargets(); updateLinks(); }
  if (el.id === 'lab-base') updateLinks();
});
$('lab-mode').onchange = async () => {
  const isOwned = $('lab-mode').value === 'owned'; $('lab-import-panel').hidden = !isOwned;
  for (const id of ['lab-family','class','lab-base','level']) $(id).disabled = isOwned;
  owned=null; protectedIds.clear(); $('lab-owned').innerHTML='';
  if (isOwned) { poolLoad++; mods=[]; selected=Array(6).fill(''); $('targets-lab').innerHTML=''; $('rates').innerHTML=''; form.querySelector('[type=submit]').disabled=true; }
  else await choose({base:$('lab-base').value}).catch(fail);
};
$('lab-family').onchange = () => { poolChoices(); choose().catch(fail); };
$('class').onchange = () => choose().catch(fail);
$('lab-import').onclick = () => importOwned().catch(fail);
$('stop').onclick = () => { reset(); fail(new DOMException('Cancelled','AbortError')); };
form.onsubmit = async event => {
  event.preventDefault(); if (!form.reportValidity()) return;
  if ($('lab-mode').value === 'owned' && (!owned || owned.original_text !== $('lab-raw').value.trim())) return fail(Error('Import the current item text before running the model.'));
  const body = {base:$('class').value,base_name:$('lab-base').value,item_level:Number($('level').value),prefixes:[],suffixes:[],experimental:$('consent').checked,prices:{}};
  if (owned) { body.text=owned.original_text; body.protected=[...protectedIds]; }
  if ($('budget').value !== '') body.budget=Number($('budget').value);
  for (const id of selected.filter(Boolean)) { const mod=mods.find(m => m.id === id); if (mod) body[mod.type === 'Prefix' ? 'prefixes' : 'suffixes'].push(id); }
  for (const input of $('rates').querySelectorAll('input')) if (input.value) body.prices[input.name]=Number(input.value);
  controller?.abort(); const ctl=controller=new AbortController(), ticket=++generation;
  answer.innerHTML='<p role="status">Evaluating reachable states and recovery paths…</p>'; form.querySelector('[type=submit]').disabled=true; $('stop').hidden=false;
  try { const r=await request('solve',body,ctl.signal); if (ticket !== generation) return; lastInput=body; lastResult=r; renderResult(r); }
  catch (error) { if (ticket === generation) fail(error); }
  finally { if (ticket === generation) { $('stop').hidden=true; form.querySelector('[type=submit]').disabled=!mods.length; } }
};
try {
  [catalogue,workspace]=await Promise.all([request('library'),request('workspace'),loadPictures()]); $('site-nav').innerHTML=libraryNav('/lab'); $('lab-league').textContent=catalogue.league;
  $('lab-family').innerHTML+=catalogue.equipment.map(f => option(f.id,f.label,'')).join('');
  const template=catalogue.templates.find(t => t.id === params.get('template')), wantedBase=template?.base_name || params.get('base') || '';
  const pool=allClasses().find(c => c.token === (template?.token || params.get('pool')) || (wantedBase && c.bases.some(b => b.name === wantedBase)));
  if (pool) $('lab-family').value=pool.family;
  poolChoices(pool?.token || ''); $('level').value=Math.max(1,Math.min(100,Number(template?.item_level || params.get('level')) || 82));
  selected=[...(template?.goals.map(g => g.id) || (params.get('goals') || '').split(',').filter(Boolean)),...Array(6).fill('')].slice(0,6);
  await choose({keepTargets:true,base:wantedBase});
  form.dataset.ready = 'true';
} catch (error) { fail(error); }
finally { form.inert = false; }
