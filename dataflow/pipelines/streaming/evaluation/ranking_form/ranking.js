const people = document.documentElement.lang === 'ar' ? ['أ', 'ب'] : ['A', 'B'];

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

function renderItem({ source, candidate }, container) {
  const a = blocks(source, people[0]);
  const b = blocks(candidate, people[1]);
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    const row = document.createElement('div');
    if (a[i]) row.append(a[i]);
    if (b[i]) row.append(b[i]);
    container.append(row);
  }
}
