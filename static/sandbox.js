const $ = id => document.getElementById(id);
const add = (el, tag, text) => {
  const node = document.createElement(tag);
  node.textContent = text;
  el.append(node);
  return node;
};
const form = $('lab'), answer = $('answer');
let controller, generation = 0;
function reset() {
  controller?.abort();
  answer.replaceChildren();
  add(answer, 'h2', 'Conditional estimates');
  add(answer, 'p', 'Run the model using your current inputs.');
}
function fail(error) {
  answer.replaceChildren();
  add(answer, 'p', error.name === 'AbortError' ? 'Cancelled.' : error.message);
}
async function request(path, init) {
  const res = await fetch('/api/' + path, init);
  const value = await res.json();
  if (!res.ok) throw Error(value.error || 'Unavailable. Try again.');
  return value;
}
function rate(key, required) {
  const label = add($('rates'), 'label', key);
  const input = add(label, 'input', '');
  Object.assign(input, {type:'number', name:key, step:'any', min:'0.0000000001', required});
  if (key === 'Exalted Orb') {
    input.value = '1';
    input.readOnly = true;
  }
}
async function choose() {
  reset();
  const current = ++generation;
  $('targets-lab').replaceChildren();
  $('rates').replaceChildren();
  form.querySelector('[type=submit]').disabled = true;
  const token = $('class').value;
  const [mods, catalog] = await Promise.all([request('mods/' + token), request('workspace')]);
  if (current !== generation) return;
  for (let i = 1; i <= 3; i++) {
    const select = add(add($('targets-lab'), 'label', 'Goal ' + i), 'select', '');
    select.required = i === 1;
    select.add(new Option(i === 1 ? 'Select a modifier' : 'Optional', ''));
    for (const m of [...mods.prefixes, ...mods.suffixes]) {
      if (m.level > Number($('level').value)) continue;
      const option = new Option(m.type + ' · T' + m.tier + ' · ' + m.text + ' · L' + m.level, m.id);
      option.dataset.side = m.type;
      select.add(option);
    }
  }
  rate('White Base', true);
  for (const key of catalog.methods[token]) {
    if (/Transmutation|Augmentation|Regal Orb|Exalted Orb|^(Lesser |Greater )?Essence of |Coronation|Exaltation/.test(key))
      rate(key, false);
  }
  form.querySelector('[type=submit]').disabled = false;
}
form.oninput = reset;
$('class').onchange = $('level').onchange = () => choose().catch(fail);
$('stop').onclick = () => controller?.abort();
form.onsubmit = async event => {
  event.preventDefault();
  const body = {base:$('class').value, item_level:Number($('level').value),
    prefixes:[], suffixes:[], experimental:$('consent').checked, prices:{}};
  if ($('budget').value !== '') body.budget = Number($('budget').value);
  for (const select of $('targets-lab').querySelectorAll('select')) {
    if (select.value) body[select.selectedOptions[0].dataset.side === 'Prefix' ? 'prefixes' : 'suffixes'].push(select.value);
  }
  for (const [name,value] of new FormData(form)) if (value) body.prices[name] = Number(value);
  controller = new AbortController();
  answer.textContent = 'Evaluating reachable states…';
  form.querySelector('[type=submit]').disabled = true;
  $('stop').hidden = false;
  try {
    const r = await request('solve', {method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify(body), signal:controller.signal});
    answer.replaceChildren();
    add(answer, 'h2', 'Experimental · uniform weights');
    add(answer, 'p', r.msg);
    if (r.status !== 'ok') return;
    const ex = value => value.toLocaleString('en', {maximumSignificantDigits:5}) + ' Ex';
    add(answer, 'h3', 'Expected cost · ' + ex(r.expected_cost));
    const d = r.distribution;
    if (d.median != null) {
      add(answer, 'p', 'Median ' + ex(d.median) + ' · 90th percentile ' + ex(d.p90));
      if (d.within_budget != null) add(answer, 'p', 'Within budget · ' + (100*d.within_budget).toPrecision(4) + '%');
    }
    add(answer, 'h3', 'Example success branch');
    for (const step of r.steps) add(answer, 'p', step.action + ' · ' + ex(step.cost) +
      ' · chance of progress ' + (100*step.p).toPrecision(4) + '%');
  } catch (error) {
    fail(error);
  } finally {
    $('stop').hidden = true;
    form.querySelector('[type=submit]').disabled = false;
  }
};
try {
  for (const b of await request('bases')) {
    if (b.availability !== 'unconfirmed' && b.count)
      $('class').add(new Option(b.label, b.token, false, b.token === 'quiver'));
  }
  await choose();
} catch (error) {
  fail(error);
}
