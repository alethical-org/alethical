import { Link, useLocation } from '../router';
import { withFrom } from '../returnContext';
import './investigation.css';

type Topic = { name: string; description: string; url: string };
const topics: Topic[] = [
  {
    name: 'Campaign finance',
    description:
      'Registered committees, funds and party units; their official report figures and itemized payments',
    url: '/research/campaign-finance',
  },
  {
    name: 'Donors',
    description: 'Reported contributors, recipients and giving history',
    url: '/research/donors',
  },
  {
    name: 'Lobbying',
    description: 'Who is registered to lobby, who they represent, and what is reported spent',
    url: '/research/lobbying',
  },
  {
    name: 'Vendors',
    description: 'Vendors, payments and paying committees',
    url: '/research/vendors',
  },
  {
    name: 'PCR program',
    description: 'Participation, reported contributions and published refund summaries',
    url: '/research/pcr',
  },
  {
    name: 'Elections',
    description: 'Races, candidates, results and districts',
    url: '/research/elections',
  },
  {
    name: 'Legislation',
    description: 'Bills, versions, actions, authors, committees and recorded roll calls',
    url: '/research/bills',
  },
];
const media: Topic = {
  name: 'Media buys',
  description:
    'FCC political ad filings from TV and radio stations, cable systems and satellite providers across the U.S.',
  url: '/research/media-buys',
};
function Cards({ items, from }: { items: Topic[]; from: string }) {
  return (
    <div className="inv-topic-grid">
      {items.map((t) => (
        <Link key={t.name} to={withFrom(t.url, from)} className="inv-card">
          <strong>{t.name}</strong>
          <p>{t.description}</p>
        </Link>
      ))}
    </div>
  );
}
export function ResearchDirectory() {
  const loc = useLocation(),
    from = loc.pathname + loc.search;
  return (
    <main id="main" className="f-page inv-main">
      <div className="inv-content">
        <h1 tabIndex={-1}>Research</h1>
        <section aria-labelledby="research-mn">
          <h2 id="research-mn">Minnesota</h2>
          <Cards items={topics} from={from} />
        </section>
        <section aria-labelledby="research-us">
          <h2 id="research-us">United States</h2>
          <Cards items={[media]} from={from} />
        </section>
        <section className="inv-card">
          <h2>Sources and updates</h2>
          <p>
            Minnesota Campaign Finance and Public Disclosure Board · Minnesota Secretary of State ·
            Minnesota Legislature · FCC Public Inspection Files
          </p>
        </section>
      </div>
    </main>
  );
}
