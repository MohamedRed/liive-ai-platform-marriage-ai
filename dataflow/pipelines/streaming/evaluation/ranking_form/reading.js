function paragraph(value, language) {
  const text = element('p', value);
  text.dir = 'auto';
  if (language) text.lang = language;
  return text;
}

function section(container, title, ...content) {
  const article = document.createElement('article');
  article.append(element(container.firstElementChild ? 'h3' : 'h2', title), ...content);
  container.append(article);
}

function citeAnswers(item, container) {
  const list = document.createElement('fieldset');
  list.append(element('legend', copy.evidence));
  for (const { number, text } of item.answers) {
    const row = document.createElement('label');
    const check = document.createElement('input');
    check.type = 'checkbox';
    check.value = number;
    check.checked = item.ratings.evidence.includes(number);
    check.onchange = () => {
      item.ratings.evidence = [...list.querySelectorAll('input:checked')].map(box => box.value);
      byId('notice').textContent = '';
      update();
    };
    const quote = element('span', text);
    quote.dir = 'auto';
    row.append(check, element('bdi', number), quote);
    list.append(row);
  }
  container.append(list);
}

function renderItem(item, container) {
  container.className = 'reading';
  if (item.context) {
    section(container, copy.perspectives, ...item.context.map(text => paragraph(text)));
  }
  const prompt = element('h2', item.question);
  prompt.dir = 'auto';
  container.append(prompt);
  if (item.answers) {
    citeAnswers(item, container);
  } else if (item.follow_up) {
    section(container, copy.second, paragraph(item.follow_up));
    section(container, copy.level, paragraph(copy.sensitivity[item.sensitivity]));
    section(container, copy.reason, paragraph(item.rationale, 'en'));
    // Keep references visible as text. Opening the form never contacts a source.
    section(container, copy.reference, paragraph(item.source, 'en'), paragraph(item.scope, 'en'),
      paragraph(item.url, 'en'));
  }
}
