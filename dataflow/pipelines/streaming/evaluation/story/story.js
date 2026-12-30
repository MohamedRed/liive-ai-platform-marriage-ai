'use strict';

const byId = id => document.getElementById(id);
const { documentElement } = document;
const figure = document.querySelector('figure');
const mode = byId('mode');
const language = byId('language');
const play = byId('play');
let page = 0;
let finished = false;
let ended = false;

function render() {
  const copy = editions[language.value];
  documentElement.lang = language.value;
  documentElement.dir = language.value === 'ar' ? 'rtl' : 'ltr';
  document.title = copy.title;
  language.setAttribute('aria-label', copy.language);
  mode.setAttribute('aria-label', copy.format);
  copy.modes.forEach((label, i) => { mode.options[i].text = label; });
  for (const key of ['title', 'skip', 'back', 'privacy', 'restart', 'done']) {
    byId(key).textContent = copy[key];
  }
  const [chapter, scene, reflect] = copy.pages[page];
  byId('chapter').textContent = chapter;
  byId('scene').textContent = scene;
  byId('reflect').textContent = reflect;
  byId('back').hidden = page === 0;
  byId('next').textContent = page === copy.pages.length - 1 ? copy.finish : copy.next;
  byId('reading').hidden = finished;
  byId('ending').hidden = !finished;
  byId('art').alt = copy.alt;
  figure.hidden = mode.value === 'text';
  figure.classList.remove('moving', 'playing');
  play.hidden = mode.value !== 'motion';
  play.textContent = copy.play;
  ended = false;
}

function move(index) {
  finished = index === editions[language.value].pages.length;
  if (!finished) page = index;
  render();
  byId(finished ? 'done' : 'chapter').focus();
}

play.onclick = () => {
  if (ended) {
    figure.classList.remove('moving');
    figure.getBoundingClientRect();
    ended = false;
  }
  figure.classList.add('moving');
  const playing = figure.classList.toggle('playing');
  const copy = editions[language.value];
  play.textContent = playing ? copy.pause : copy.play;
};

byId('train').onanimationend = () => {
  ended = true;
  figure.classList.remove('playing');
  play.textContent = editions[language.value].replay;
};

function pause() {
  if (figure.classList.contains('playing')) play.click();
}

document.addEventListener('visibilitychange', () => {
  if (document.hidden) pause();
});
window.addEventListener('pagehide', pause);
window.matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change', event => {
  if (event.matches) pause();
});
byId('back').onclick = () => move(page - 1);
byId('next').onclick = () => move(page + 1);
byId('skip').onclick = () => {
  finished = true;
  render();
  byId('done').hidden = true;
  byId('restart').focus();
};
byId('restart').onclick = () => {
  byId('done').hidden = false;
  move(0);
};
mode.onchange = language.onchange = render;
render();
