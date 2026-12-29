import type { Language } from 'src/sections/auth/firebase/registration/copy';

import { alertCopy } from './copy';

export type Period = { days: number[]; start: number; end: number };

type Props = {
  language: Language;
  value: Period[];
  change: (hours: Period[]) => void;
};

export function DeliveryHours({ language, value, change }: Props) {
  const t = alertCopy[language];
  const time = new Intl.DateTimeFormat(language, { timeZone: 'UTC', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' });
  const weekday = new Intl.DateTimeFormat(language, { timeZone: 'UTC', weekday: 'short' });
  return (
    <section className="jm-hours">
      <h2>{t.hours}</h2>
      <p>{t.zone}</p>
      {value.map((period, index) => {
        function patch(fields: Partial<Period>) {
          change(value.map((current, i) => (i === index ? { ...current, ...fields } : current)));
        }
        return (
          <fieldset key={index}>
            <legend>{t.days}</legend>
            <div>
              {[1, 2, 3, 4, 5, 6, 0].map(day => {
                const checked = period.days.includes(day);
                const days = checked ? period.days.filter(d => d !== day) : [...period.days, day];
                return (
                  <label key={day}>
                    <input type="checkbox" checked={checked} onChange={() => patch({ days })} />
                    {weekday.format(Date.UTC(2024, 0, 7 + day))}
                  </label>
                );
              })}
            </div>
            <div>
              {(['start', 'end'] as const).map(key => (
                <label key={key}>
                  {t[key]}
                  <select value={period[key]} onChange={event => patch({ [key]: Number(event.target.value) })}>
                    {Array.from({ length: 24 }, (_, hour) => (
                      <option value={hour} key={hour}>{time.format(Date.UTC(2024, 0, 1, hour))}</option>
                    ))}
                  </select>
                </label>
              ))}
              <button type="button" onClick={() => change(value.filter((_, i) => i !== index))}>{t.remove}</button>
            </div>
          </fieldset>
        );
      })}
      <button type="button" disabled={value.length >= 7}
        onClick={() => change([...value, { days: [1, 2, 3, 4, 5], start: 9, end: 18 }])}>{t.add}</button>
    </section>
  );
}
