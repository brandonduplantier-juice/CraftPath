// Presentation helpers shared by the planner, catalogue and probability lab.
export const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, char =>
  ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));

export const families = [
  {id:'weapons', label:'Weapons', description:'Melee, ranged and caster weapons'},
  {id:'armour', label:'Armour', description:'Body armour, helmets, gloves and boots'},
  {id:'jewellery', label:'Jewellery', description:'Rings, amulets and belts'},
  {id:'offhands', label:'Offhands', description:'Shields, focuses and quivers'}
];

export function familyFor(value = '') {
  const t = value.toLowerCase();
  if (/ring|amulet|belt/.test(t)) return 'jewellery';
  if (/shield|focus|quiver|buckler/.test(t)) return 'offhands';
  if (/body|armour|armor|helmet|glove|boot/.test(t)) return 'armour';
  return 'weapons';
}

export function tierFloorAllows(mod, rows, itemLevel, floor) {
  if (floor == null) return true;
  if (itemLevel < floor || mod.level > itemLevel) return false;
  const highest = Math.max(...rows.filter(row => row.group === mod.group && row.level <= itemLevel).map(row => row.level));
  return mod.level >= Math.min(floor,highest);
}

export function equipmentIcon(value, extra = '') {
  const t = String(value || '').toLowerCase();
  let path;
  if (/bow|quiver/.test(t) && !/crossbow/.test(t)) path = 'M8 3q14 9 0 18M8 3l5 9-5 9M3 12h19m-4-3 4 3-4 3';
  else if (/crossbow/.test(t)) path = 'M3 4q9 10 18 0M3 4l9 5 9-5M12 3v18m-3 0h6';
  else if (/boot/.test(t)) path = 'M7 3h9v11l5 3v4H4v-6h3V3zM7 7h9';
  else if (/glove/.test(t)) path = 'M6 14V6h3V3h3v3h3V5h3v11l-4 5H8l-5-7v-3h3';
  else if (/helmet/.test(t)) path = 'M4 17V11a8 8 0 0 1 16 0v6l-5 4v-7H9v7l-5-4zM8 10h8';
  else if (/ring|jewellery/.test(t)) path = 'M8 4h8l2 4-6 5-6-5 2-4zM7 11a7 7 0 1 0 10 0';
  else if (/amulet/.test(t)) path = 'M4 3q0 12 8 14 8-2 8-14M12 14l4 4-4 4-4-4 4-4z';
  else if (/belt/.test(t)) path = 'M2 8h20v9H2V8zM9 6h6v13H9V6zm3 6h7';
  else if (/wand|staff|sceptre|focus/.test(t)) path = 'M5 22 17 7m-3-4 5-2 3 5-5 3-3-6zM4 7h3m-2-2v4M10 2v3';
  else if (/shield|offhand/.test(t)) path = 'M12 2 3 6v7q0 5 9 9 9-4 9-9V6l-9-4zM12 4v15';
  else if (/armour|armor|body/.test(t)) path = 'M8 3h8l6 5-4 5-2-2v10H8V11l-2 2-4-5 6-5zM8 3q4 6 8 0';
  else path = 'M17 2 22 7 9 20l-5-5L17 2zM7 12l5 5M3 21l4-4';
  return `<svg class="equipment-icon ${escapeHtml(extra)}" viewBox="0 0 24 24" aria-hidden="true"><path d="${path}"/></svg>`;
}

export function tradeUrl(league, base, level, rarity = '') {
  const query = {query:{status:{option:'online'}, filters:{misc_filters:{filters:{ilvl:{min:Number(level)||1}}}}},sort:{price:'asc'}};
  if (base) query.query.type = base;
  if (rarity) query.query.filters.type_filters = {filters:{rarity:{option:rarity}}};
  return 'https://www.pathofexile.com/trade2/search/poe2/' + encodeURIComponent(league || 'Standard') + '?q=' + encodeURIComponent(JSON.stringify(query));
}

export function safeUrl(value) {
  try { const url = new URL(value, location.origin); return ['http:','https:'].includes(url.protocol) ? url.href : null; }
  catch { return null; }
}

export function sourceLinks(sources = []) {
  if (!Array.isArray(sources)) sources = [sources];
  return sources.map(source => {
    const label = typeof source === 'string' ? source : source.label || source.title || source.url;
    const raw = typeof source === 'string' ? source : source.url;
    const href = /^https?:\/\//i.test(raw || '') ? safeUrl(raw) : null;
    return href ? `<a href="${escapeHtml(href)}" target="_blank" rel="noopener">${escapeHtml(label)} ↗</a>` : escapeHtml(label);
  }).filter(Boolean).join(' · ');
}

// Historical reference text contains a little formatting. Retain only text,
// emphasis, lists and safe links; never install arbitrary provider markup.
export function referenceText(value) {
  const document = new DOMParser().parseFromString(String(value ?? ''), 'text/html');
  const allowed = new Set(['B','STRONG','EM','I','CODE','BR','UL','OL','LI','P']);
  function clean(node) {
    if (node.nodeType === Node.TEXT_NODE) return escapeHtml(node.textContent);
    if (node.nodeType !== Node.ELEMENT_NODE) return '';
    const children = [...node.childNodes].map(clean).join('');
    if (node.tagName === 'A') {
      const href = safeUrl(node.getAttribute('href'));
      return href ? `<a href="${escapeHtml(href)}" target="_blank" rel="noopener">${children} ↗</a>` : children;
    }
    if (!allowed.has(node.tagName)) return children;
    const tag = node.tagName.toLowerCase();
    return tag === 'br' ? '<br>' : `<${tag}>${children}</${tag}>`;
  }
  return [...document.body.childNodes].map(clean).join('');
}

export function libraryNav(current, separate = false) {
  return [['/','Planner'],['/equipment','Equipment & modifiers'],['/guides','Guides'],['/methods','Methods & materials'],['/lab','Probability lab']]
    .map(([href,label]) => `<a href="${href}"${href === current ? ' aria-current="page"' : ''}${separate && href !== current ? ' target="_blank" rel="noopener" title="Opens in another tab to keep your current craft"' : ''}>${escapeHtml(label)}</a>`).join('');
}

// Every game picture goes through here. See static/game/README.md to swap or remove them.
let art = {};
export async function loadPictures() {
  art = await fetch('/static/game/art.json').then(r => r.json()).catch(() => ({}));
}
export const hasPicture = name => Object.hasOwn(art,name);
export const picture = (name, token = name, style = '') => hasPicture(name) ?
  `<img class="art ${style}" src="/static/game/${escapeHtml(art[name])}" data-token="${escapeHtml(token)}" alt="" loading="lazy">` : equipmentIcon(token,style);
// A picture that fails to load falls back to the drawn icon.
document.addEventListener('error', ({target:el}) => {
  if (el.matches?.('img.art')) el.outerHTML = equipmentIcon(el.dataset.token,el.className.replace('art',''));
}, true);

const classNames = {Warstaff:'Quarterstaff', TowerShield:'Tower Shield', CrestShield:'Crest Shield', TrapTool:'Trap'};
export const className = name => classNames[name] || name;
// The menu nests family, then class, then the kind of base where one class has several.
const kindNames = {str:'Armour', dex:'Evasion', int:'Energy shield', cannon:'Cannon'};
export function kindName(token) {
  const kinds = token.replace(/^(body|boots|gloves|helmet|shield|staff|wand|crossbow)_?/,'').split('_').filter(Boolean);
  if (kinds.includes('ring')) return 'All three with a ring slot';
  if (kinds.join() === 'str,dex,int') return 'All three';
  return kinds.length ? kinds.map(k => kindNames[k] || k[0].toUpperCase() + k.slice(1)).join(' and ') : 'Standard';
}
export const menuRow = (depth, level, id, label, open, image) => `<button type="button" class="menu-row depth-${depth}" data-action="menu" data-level="${level}" data-id="${escapeHtml(id)}" aria-expanded="${open}">
  ${image}<span>${escapeHtml(label)}</span><span class="mark" aria-hidden="true">${open ? '−' : '+'}</span></button>`;
export const familyPictures = {weapons:'Warmonger Bow', armour:'Slipstrike Vest', jewellery:'Ruby Ring', offhands:'Primed Quiver'};
