import { useEffect, useState } from 'react';

import { useSuggestionBox } from '../search/SuggestionBox';
import type { Band } from '../ui/band';

export function SearchIcon() {
  return (
    <svg
      aria-hidden="true"
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
    >
      <circle cx="10" cy="10" r="7" />
      <path d="m15.5 15.5 5 5" />
    </svg>
  );
}

export function HeaderSearch({ band, from }: { band: Band; from: string }) {
  const box = useSuggestionBox('nav-search', from);
  const [long, setLong] = useState(false);
  const compact = band !== 'computer';
  useEffect(() => {
    if (!window.matchMedia) return;
    const media = window.matchMedia('(min-width: 1260px)');
    const update = () => setLong(media.matches);
    update();
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, []);
  const ref = box.inputProps.ref;
  useEffect(() => {
    if (compact) ref.current?.focus();
  }, [compact, ref]);
  return (
    <form
      ref={box.rootRef}
      role="search"
      aria-label="Search records"
      onSubmit={box.submit}
      className="f-header-search"
      id="nav-search-row"
    >
      <div className="f-header-search-field">
        <SearchIcon />
        <input
          {...box.inputProps}
          aria-label="Search records"
          placeholder={
            long || band === 'tablet'
              ? 'Find a person, organization, committee or bill'
              : 'Name or bill number'
          }
        />
      </div>
      {compact && (
        <button className="f-header-submit" type="submit">
          Search
        </button>
      )}
      {box.panel && <div className="f-header-matches">{box.panel}</div>}
    </form>
  );
}
