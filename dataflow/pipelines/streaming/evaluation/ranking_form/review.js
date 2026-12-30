'use strict';
const byId = id => document.getElementById(id);
const { packet, copy } = JSON.parse(byId('data').textContent);
const fields = ['forward', 'reverse', 'mutual', 'wording_clear'];
const values = key => key === 'wording_clear' ? [null, true, false] : [null, 0, 1, 2, 'unsure'];
const pairs = Object.values(packet.items).flatMap(pool => Object.entries(pool.candidates).map(([code, view]) =>
  ({ code, source: pool.source, candidate: view, ratings: pool.ratings[code] })));
let index = 0;
const complete = pair => fields.every(key => pair.ratings[key] !== null);
const answered = () => pairs.some(pair => fields.some(key => pair.ratings[key] !== null));
const pairLabel = n => copy.pair + ' ' + (n + 1) + ' / ' + pairs.length;
const people = document.documentElement.lang === 'ar' ? ['أ', 'ب'] : ['A', 'B'];

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}

function blocks(rows, person) {
  const questions = new Map();
  for (const { language, question, answer } of rows) {
    if (!questions.has(question)) {
      const article = document.createElement('article');
      const heading = document.createElement('h3');
      const prompt = element('span', question);
      prompt.lang = language;
      prompt.dir = 'auto';
      heading.append(element('bdi', person), prompt);
      article.append(heading);
      questions.set(question, article);
    }
    const response = element('p', answer);
    response.lang = language;
    response.dir = 'auto';
    questions.get(question).append(response);
  }
  return [...questions.values()];
}

function update() {
  const done = pairs.filter(complete).length;
  pairs.forEach((pair, i) => {
    byId('pair').options[i].text = pairLabel(i) + (complete(pair) ? ' (' + copy.reviewed + ')' : '');
  });
  byId('count').textContent = copy.count + ' ' + done + ' / ' + pairs.length;
  byId('finish').hidden = done !== pairs.length;
  byId('download').disabled = !byId('date').checkValidity();
  byId('previous').disabled = index === 0;
  byId('next').hidden = done === pairs.length && index === pairs.length - 1;
  byId('draft').disabled = !answered();
  byId('load').disabled = answered();
}

function show(n, focus = true) {
  index = n;
  byId('notice').textContent = '';
  byId('pair').selectedIndex = n;
  const { source, candidate, ratings } = pairs[n];
  const a = blocks(source, people[0]);
  const b = blocks(candidate, people[1]);
  const container = byId('interviews');
  container.replaceChildren();
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    const row = document.createElement('div');
    if (a[i]) row.append(a[i]);
    if (b[i]) row.append(b[i]);
    container.append(row);
  }
  for (const key of fields) byId(key).selectedIndex = values(key).indexOf(ratings[key]);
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
    pairs: pairs.map(pair => [pair.code, ...fields.map(key => pair.ratings[key])]),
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
        !pairs[draft.index] || !Array.isArray(draft.pairs) || draft.pairs.length !== pairs.length) throw new Error();
    // Import choices only. Reject the entire draft before applying any changes.
    draft.pairs.forEach((row, i) => {
      if (!Array.isArray(row) || row.length !== fields.length + 1 || row[0] !== pairs[i].code ||
          !fields.every((key, j) => values(key).includes(row[j + 1]))) throw new Error();
    });
    draft.pairs.forEach((row, i) => fields.forEach((key, j) => { pairs[i].ratings[key] = row[j + 1]; }));
    show(draft.index);
    byId('notice').textContent = copy.loaded;
  } catch {
    byId('notice').textContent = copy.invalid;
  }
};

byId('download').onclick = () => {
  if (!pairs.every(complete) || !byId('date').reportValidity()) return;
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
for (const key of fields) {
  const label = element('label', copy[key]);
  const select = document.createElement('select');
  select.id = key;
  const names = key === 'wording_clear' ? copy.clarity : copy.choices;
  names.forEach((name, i) => select.add(new Option(name, String(i))));
  select.onchange = () => {
    pairs[index].ratings[key] = values(key)[select.selectedIndex];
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
pairs.forEach((_, i) => byId('pair').add(new Option(pairLabel(i), String(i))));
byId('pair').onchange = event => show(event.target.selectedIndex);
byId('previous').onclick = () => show(index - 1);
byId('next').onclick = () => {
  if (index + 1 < pairs.length) return show(index + 1);
  const remaining = pairs.findIndex(pair => !complete(pair));
  if (remaining >= 0) {
    show(remaining);
    byId('notice').textContent = copy.incomplete;
  }
};
show(0, false);
