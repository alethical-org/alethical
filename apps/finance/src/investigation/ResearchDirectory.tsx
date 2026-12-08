import { Link } from '../router';
import { withFrom } from '../returnContext';
import { Arrow } from '../ui/parts';
import './investigation.css';

import type { Topic } from './researchTopics';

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
