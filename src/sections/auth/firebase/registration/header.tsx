import type { Language } from './copy';

import { copy, languages } from './copy';

export function RegistrationHeader({ language, onChange }: {
  language: Language;
  onChange: (next: Language) => void;
}) {
  return (
    <header>
      <span dir="ltr">Just Married</span>
      <select value={language} aria-label={copy[language].language}
        onChange={(event) => onChange(event.target.value as Language)}>
        {Object.entries(languages).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
      </select>
    </header>
  );
}
