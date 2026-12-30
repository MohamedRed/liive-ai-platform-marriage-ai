'use strict';
const byId = id => document.getElementById(id);
const { packet, copy } = JSON.parse(byId('data').textContent);
const ranking = packet.schema === 'jm-ranking-review-v1';
const items = ranking
  ? Object.values(packet.items).flatMap(pool => Object.entries(pool.candidates).map(([code, view]) =>
      ({ code, source: pool.source, candidate: view, ratings: pool.ratings[code] })))
  : Object.entries(packet.items).map(([code, item]) => ({ code, ...item }));
const fields = Object.keys(items[0].ratings);
const selects = fields.filter(key => key !== 'evidence');
const hasEvidence = fields.includes('evidence');
let index = 0;

function values(key) {
  if (key === 'decision') return [null, ...Object.keys(copy.decisions)];
  if (ranking && key !== 'wording_clear') return [null, 0, 1, 2, 'unsure'];
  return [null, true, false];
}

function validDraftValue(item, field, value) {
  if (field !== 'evidence') return values(field).includes(value);
  return Array.isArray(value) && new Set(value).size === value.length &&
    value.every(number => item.answers.some(row => row.number === number));
}

const filled = (item, key) => key === 'evidence' ? item.ratings.evidence.length > 0 : item.ratings[key] !== null;
const complete = item => fields.every(key => filled(item, key));
const answered = () => items.some(item => fields.some(key => filled(item, key)));
const arabic = document.documentElement.lang === 'ar';
const progress = n => n + (arabic ? ' من ' : ' / ') + items.length;
const itemLabel = n => copy.pair + ' ' + progress(n + 1);

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

function update() {
  if (hasEvidence) {
    const cited = items[index].ratings.evidence;
    byId('citations').textContent = cited.length ? copy.cited + ' ' + cited.join(arabic ? '، ' : ', ') : copy.cite;
  }
  const done = items.filter(complete).length;
  items.forEach((item, i) => {
    byId('pair').options[i].text = itemLabel(i) + (complete(item) ? ' (' + copy.reviewed + ')' : '');
  });
  byId('count').textContent = copy.count + ' ' + progress(done);
  byId('finish').hidden = done !== items.length;
  byId('download').disabled = !byId('date').checkValidity();
  byId('previous').disabled = index === 0;
  byId('next').hidden = done === items.length && index === items.length - 1;
  byId('draft').disabled = !answered();
  byId('load').disabled = answered();
}

function show(n, focus = true) {
  index = n;
  byId('notice').textContent = '';
  byId('pair').selectedIndex = n;
  const container = byId('interviews');
  container.replaceChildren();
  renderItem(items[n], container);
  const { ratings } = items[n];
  for (const key of selects) byId(key).selectedIndex = values(key).indexOf(ratings[key]);
  update();
  if (focus) {
    byId('grade').parentElement.scrollTop = 0;
    byId('pair').focus({ preventScroll: true });
    byId('pair').scrollIntoView({ block: 'start' });
  }
}

function download(kind, data) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = ['jm', packet.scope, packet.copy.slice(0, 8), kind].join('-') + '.json';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

byId('draft').onclick = () => {
  download('draft', {
    copy: packet.copy, index,
    pairs: items.map(item => [item.code, ...fields.map(key => item.ratings[key])]),
  });
  byId('notice').textContent = copy.saved;
};

byId('load').onclick = () => byId('file').click();
byId('file').onchange = async event => {
  const file = event.target.files[0];
  event.target.value = '';
  if (!file) return;
  try {
    if (file.size > 16384) throw new Error();
    const draft = JSON.parse(await file.text());
    if (answered() || draft.copy !== packet.copy || !Number.isInteger(draft.index) ||
        !items[draft.index] || !Array.isArray(draft.pairs) || draft.pairs.length !== items.length) throw new Error();
    // Import choices only. Reject the entire draft before applying any changes.
    draft.pairs.forEach((row, i) => {
      if (!Array.isArray(row) || row.length !== fields.length + 1 || row[0] !== items[i].code ||
          !fields.every((key, j) => validDraftValue(items[i], key, row[j + 1]))) throw new Error();
    });
    draft.pairs.forEach((row, i) => fields.forEach((key, j) => { items[i].ratings[key] = row[j + 1]; }));
    show(draft.index);
    byId('notice').textContent = copy.loaded;
  } catch {
    byId('notice').textContent = copy.invalid;
  }
};

byId('download').onclick = () => {
  if (!items.every(complete) || !byId('date').reportValidity()) return;
  download('review', { ...packet, reviewed_on: byId('date').value });
};

for (const id of ['guide', 'grade', 'privacy', 'load', 'draft', 'next', 'previous', 'dateLabel', 'download']) {
  byId(id).textContent = copy[id];
}
for (const id of ['jump', 'return']) {
  byId(id).textContent = copy.jump;
  byId(id).onclick = event => {
    event.preventDefault();
    byId('grade').focus({ preventScroll: true });
    byId('grade').scrollIntoView({ block: 'start' });
  };
}
for (const key of selects) {
  const label = element('label', copy[key]);
  const select = document.createElement('select');
  select.id = key;
  const names = key === 'decision' ? [copy.clarity[0], ...Object.values(copy.decisions)]
    : ranking && key !== 'wording_clear' ? copy.choices : copy.clarity;
  names.forEach((name, i) => select.add(new Option(name, String(i))));
  select.onchange = () => {
    items[index].ratings[key] = values(key)[select.selectedIndex];
    byId('notice').textContent = '';
    update();
  };
  label.append(select);
  byId('ratings').append(label);
}
const today = new Date();
byId('date').max = new Date(today.getTime() - today.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
byId('date').oninput = update;
byId('pair').setAttribute('aria-label', copy.pair);
items.forEach((_, i) => byId('pair').add(new Option(itemLabel(i), String(i))));
byId('pair').onchange = event => show(event.target.selectedIndex);
byId('previous').onclick = () => show(index - 1);
byId('next').onclick = () => {
  if (index + 1 < items.length) return show(index + 1);
  const remaining = items.findIndex(item => !complete(item));
  if (remaining >= 0) {
    show(remaining);
    byId('notice').textContent = copy.incomplete;
  }
};
