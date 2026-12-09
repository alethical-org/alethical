import { useEffect, useRef, type FormEvent } from 'react';
import { navigate, useLocation } from '../router';
import { hrefFor } from '../routes';
import { returnTarget, withFrom } from '../returnContext';
import { Tabs } from '../ui/controls';
import { BackLink } from '../ui/parts';
import { sections } from './researchSections';
import { topicBySlug } from './researchTopics';
import './researchTopic.css';

/** Keep a just-typed search when a reader changes tabs before the debounce fires. */
export function useAreaSearch(applied: string, section: string) {
  const location = useLocation();
  const key = location.pathname + location.search + ':' + section;
  const pending = useRef<{ key: string; text: string } | null>(null);
  function capture(event: FormEvent<HTMLElement>) {
    const field = event.target;
    if (field instanceof HTMLInputElement && field.type === 'search') {
      pending.current = { key, text: field.value };
    }
  }
  const query = () => (pending.current?.key === key ? pending.current.text.trim() : applied);
  return { capture, query };
}

/** A fresh sibling address intentionally carries only the search and the return trail. */
export function sectionHref(topic: string, tab: string, query: string, from: string | null) {
  const external = sections[topic]?.find((section) => section.value === tab)?.path;
  const address = external
    ? new URL(external, 'https://research.invalid')
    : new URL(hrefFor('research-topic', { topic }, { tab }), 'https://research.invalid');
  if (topic === 'donors' && tab === 'individuals') address.searchParams.set('gifts_only', 'true');
  if (query) address.searchParams.set('q', query);
  return withFrom(address.pathname + address.search, from);
}

export function ResearchAreaHeader({
  topic,
  active,
  query,
  onChange,
  backOverride,
  fallback,
}: {
  topic: string;
  active: string;
  query: () => string;
  onChange?: () => void;
  backOverride?: { name: string; to: string };
  fallback?: { name: string; to: string };
}) {
  const location = useLocation();
  const area = topicBySlug[topic];
  const tabRow = useRef<HTMLDivElement>(null);
  // Arriving through a tab keeps keyboard focus on that tab, on this page or the next.
  useEffect(() => {
    if (!window.history.state?.focusTab) return;
    const focused = document.activeElement;
    if (focused && focused !== document.body) return;
    tabRow.current
      ?.querySelector<HTMLElement>('[role="tab"][aria-selected="true"]')
      ?.focus({ preventScroll: true });
  }, [active]);
  const back = backOverride ??
    returnTarget(location.search) ??
    fallback ?? { to: hrefFor('home'), name: 'Dashboard' };
  return (
    <div className="inv-area-nav">
      <BackLink {...back} />
      <header className="inv-topic-heading">
        <h1 className="f-page-title" tabIndex={-1}>
          {area.name}
        </h1>
        <p>{area.description}</p>
      </header>
      <div ref={tabRow}>
        <Tabs
          manualActivation
          label={area.name + ' sections'}
          value={active === 'authors' ? 'bills' : active}
          tabs={sections[topic]}
          onChange={(tab) => {
            onChange?.();
            const external = sections[topic].find((section) => section.value === tab)?.path;
            // Legislation tabs carry the page the reader entered from, once, never
            // the previous tab, so Back names that page on every tab (eug-165).
            const from =
              external && topic !== 'bills'
                ? location.pathname + location.search
                : location.searchParams.get('from');
            navigate(sectionHref(topic, tab, query(), from), {
              state: { focusTab: true },
            });
          }}
        />
      </div>
    </div>
  );
}
