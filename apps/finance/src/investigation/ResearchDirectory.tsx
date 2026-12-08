import { Link, useLocation } from '../router';
import { withFrom } from '../returnContext';
import { Arrow, SourcesAndUpdates } from '../ui/parts';
import './investigation.css';

import { topics, media, type Topic } from './researchTopics';

export function ResearchCards({ items, from }: { items: Topic[]; from: string }) {
  return (
    <div className="inv-research-grid">
      {items.map((t) => (
        <Link key={t.name} to={withFrom(t.url, from)} className="inv-card">
          <strong>{t.name}</strong>
          <p>{t.description}</p>
          <Arrow />
        </Link>
      ))}
    </div>
  );
}
export function ResearchDirectory() {
  const loc = useLocation(),
    from = loc.pathname + loc.search;
  return (
    <main id="main" className="f-page inv-research-directory">
      <div className="inv-research-body">
        <h1 tabIndex={-1}>Research</h1>
        <section className="inv-research-region" aria-labelledby="research-mn">
          <h2 id="research-mn">Minnesota</h2>
          <ResearchCards items={topics} from={from} />
        </section>
        <section className="inv-research-region" aria-labelledby="research-us">
          <h2 id="research-us">United States</h2>
          <ResearchCards items={[media]} from={from} />
        </section>
      </div>
      <SourcesAndUpdates
        groups={[
          {
            source: 'Minnesota Campaign Finance and Public Disclosure Board',
            items: ['Campaign finance, donors, lobbying, vendors and PCR program'],
          },
          { source: 'Minnesota Secretary of State', items: ['Elections'] },
          { source: 'Minnesota Legislature', items: ['Legislation'] },
          { source: 'FCC Public Inspection Files', items: ['Media buys'] },
        ]}
      />
    </main>
  );
}
