import type { FormEvent } from 'react';
import type { Language } from './copy';

import { useState } from 'react';
import { getFunctions, httpsCallable } from 'firebase/functions';

import { AUTH, firebaseApp } from 'src/lib/firebase';

import { copy } from './copy';
import { preferencesCopy } from './preferences-copy';

type City = 'uppsala' | 'stockholm';
export type Preferences = {
  revision: string;
  ageRange: { min: number; max: number };
  geography: { home: City; maxDistanceKm: number; relocateTo: City[]; acceptIncoming: boolean };
};

type Props = { uid: string; language: Language; initial?: Preferences };

export function PartnerPreferences({ uid, language, initial }: Props) {
  const text = preferencesCopy[language];
  const cities = language === 'ar'
    ? { uppsala: 'أوبسالا', stockholm: 'ستوكهولم' }
    : { uppsala: 'Uppsala', stockholm: 'Stockholm' };
  const [revision, setRevision] = useState(initial?.revision ?? null);
  const [home, setHome] = useState<City | ''>(initial?.geography?.home ?? '');
  const [min, setMin] = useState(String(initial?.ageRange?.min ?? ''));
  const [status, setStatus] = useState<'idle' | 'pending' | 'saved' | 'error' | 'changed'>('idle');
  const [requestId, setRequestId] = useState(() => crypto.randomUUID());
  const other = home === 'stockholm' ? 'uppsala' : 'stockholm';

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!home || status === 'pending' || AUTH.currentUser?.uid !== uid) return;
    const form = new FormData(event.currentTarget);
    setStatus('pending');
    try {
      const change = httpsCallable(getFunctions(firebaseApp), 'userFunctions-setPartnerPreferences');
      await change({
        requestId, expectedRevision: revision,
        ageRange: { min: Number(min), max: Number(form.get('maximumAge')) },
        geography: {
          home, maxDistanceKm: Number(form.get('distance')),
          relocateTo: form.has('relocate') ? [other] : [],
          acceptIncoming: form.has('incoming'),
        },
      });
      setRevision(requestId);
      setRequestId(crypto.randomUUID());
      setStatus('saved');
    } catch (error) {
      setStatus((error as { code?: string }).code === 'functions/aborted' ? 'changed' : 'error');
    }
  }

  return (
    <section className="jm-preferences">
      <h2>{text.heading}</h2>
      <p>{text.detail}</p>
      <form onSubmit={save} onChange={() => { setStatus('idle'); setRequestId(crypto.randomUUID()); }}>
        <fieldset disabled={status === 'pending'}>
          <div className="jm-names">
            <label>{text.youngest}
              <input required type="number" name="minimumAge" min={18} max={119} value={min}
                onChange={(event) => setMin(event.target.value)} />
            </label>
            <label>{text.oldest}
              <input required type="number" name="maximumAge" min={Math.max(18, Number(min))} max={119}
                defaultValue={initial?.ageRange?.max} />
            </label>
          </div>
          <div className="jm-names">
            <label>{text.city}
              <select required name="home" value={home} onChange={(event) => setHome(event.target.value as City)}>
                <option disabled value="">{text.choose}</option>
                <option value="uppsala">{cities.uppsala}</option>
                <option value="stockholm">{cities.stockholm}</option>
              </select>
            </label>
            <label>{text.distance}
              <input required name="distance" type="number" min={0} max={1000}
                defaultValue={initial?.geography?.maxDistanceKm} />
            </label>
          </div>
          <small>{text.radius}</small>
          {home && (
            <fieldset key={home}>
              <small>{text.moves}</small>
              <label className="jm-consent">
                <input type="checkbox" name="relocate" defaultChecked={initial?.geography?.relocateTo?.includes(other)} />
                {text.move} {cities[other]}
              </label>
              <label className="jm-consent">
                <input type="checkbox" name="incoming"
                  defaultChecked={initial?.geography?.home === home && initial.geography.acceptIncoming} />
                {text.incoming}
              </label>
            </fieldset>
          )}
          <button type="submit" className="jm-action">{status === 'pending' ? copy[language].busy : text.save}</button>
        </fieldset>
        {status === 'saved' && <p role="status">{text.saved}</p>}
        {status === 'changed' && <p role="alert">{text.changed}</p>}
        {status === 'error' && <p role="alert">{copy[language].error}</p>}
      </form>
    </section>
  );
}
