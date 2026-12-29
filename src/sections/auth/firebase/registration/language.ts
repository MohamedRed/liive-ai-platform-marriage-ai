import { languages, type Language } from './copy';

export function entryLanguage(): Language {
  const lang = new URLSearchParams(window.location.search).get('lang');
  return lang && Object.prototype.hasOwnProperty.call(languages, lang) ? lang as Language : 'en';
}

export function localLink(path: string, language: Language) {
  return language === 'en' ? path : path + (path.includes('?') ? '&' : '?') + 'lang=' + language;
}

export function selectLanguage(language: Language) {
  const url = new URL(window.location.href);
  if (language === 'en') url.searchParams.delete('lang');
  else url.searchParams.set('lang', language);
  window.history.replaceState(window.history.state, '', url);
}
