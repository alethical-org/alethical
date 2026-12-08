import { useState } from 'react';
import { formatDay } from '../../ui/money';
import type { FilingAbout } from './types';
import './filings.css';

const FILE_NOTE =
  'Filename or folder matches do not prove a purchase, buyer, order number, document type or price';
const ADVERTISER_NOTE =
  'Only checked facts establish an advertiser. Folder names are listed separately so they are not read as checked.';
const GUIDE = {
  label: 'What can a filing show?',
  items: [
    {
      lead: 'Who requested the ad.',
      rest: 'A request can name the sponsor, buyer or agency, identify the candidate, election or issue, and show whether the request was accepted in full, accepted in part or turned down.',
    },
    {
      lead: 'What was booked and what aired.',
      rest: 'An order can show where ads were booked, their number and length, and the agreed price. An airing record can show when each ad ran and whether any were missed or replaced.',
    },
    {
      lead: 'What was billed or paid.',
      rest: 'An invoice can show the price per ad, total charges, agency commission and balance due. Some also show payments received.',
    },
    {
      lead: 'How filings fit together.',
      rest: 'One ad buy can have several filings. Order and contract numbers can help trace the same buy from request to invoice. Other filings cover station rates, free airtime or requests for equal airtime.',
    },
  ],
} as const;

export function FilingMatchNote({ tab }: { tab: string }) {
  const note = tab === 'all-filings' ? FILE_NOTE : tab === 'advertisers' ? ADVERTISER_NOTE : '';
  if (!note) return null;
  return (
    <div className="mbf-note">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <circle cx="12" cy="12" r="9" stroke="#0E6A82" strokeWidth="2" />
        <path
          d="M12 11 V16.5 M12 7.5 V8"
          stroke="#0E6A82"
          strokeWidth="2.2"
          strokeLinecap="round"
        />
      </svg>
      <span>{note}</span>
    </div>
  );
}

export function FilingGuide({ about }: { about?: FilingAbout }) {
  const [guideOpen, setGuideOpen] = useState(false);
  if (!about) return null;
  return (
    <section aria-labelledby="about-h" className="mbf-about">
      <h2 id="about-h">About these records</h2>
      <ul>
        <li>
          {about.filings.toLocaleString('en-US')} searchable filings ·{' '}
          <a href="https://publicfiles.fcc.gov/" target="_blank" rel="noopener noreferrer">
            FCC Public Inspection Files
            <span className="f-visually-hidden"> (opens in a new tab)</span>
          </a>{' '}
          through {formatDay(about.index_through) ?? 'Unavailable'}
        </li>
        <li>
          {about.saved.toLocaleString('en-US')} filings with a saved PDF of the original paperwork a
          station or provider filed with the FCC · Updated{' '}
          {formatDay(about.saved_updated) ?? 'Unavailable'}
        </li>
      </ul>
      <div className="mbf-guide">
        <h3>
          <button
            type="button"
            id="mbf-guide-button"
            aria-expanded={guideOpen}
            aria-controls={guideOpen ? 'mbf-guide' : undefined}
            onClick={() => setGuideOpen((open) => !open)}
          >
            {GUIDE.label}
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path
                d="M9 5 L16 12 L9 19"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </button>
        </h3>
        {guideOpen && (
          <div id="mbf-guide" role="region" aria-labelledby="mbf-guide-button">
            {GUIDE.items.map((item) => (
              <p key={item.lead}>
                <strong>{item.lead}</strong> {item.rest}
              </p>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
