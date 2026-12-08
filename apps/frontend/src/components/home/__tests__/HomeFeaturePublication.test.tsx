// @vitest-environment jsdom
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';

vi.mock('@react-navigation/native', () => ({ useNavigation: () => ({ navigate: vi.fn() }) }));
vi.mock('../../../hooks/useResponsive', () => ({
  useResponsive: () => ({ width: 1600, isMobile: false, isTablet: false, isDesktop: true }),
}));
vi.mock('../../../lib/eventsIndex', () => ({
  EVENT_INDEX: [],
  PUBLISHED_EVENT_INDEX: [],
  eventIndexBySlug: () => undefined,
}));
vi.mock('react-native-svg', () => ({ default: () => null, Path: () => null }));
vi.mock('../../../theme/primitives', () => ({ UploadIconPaths: () => null }));

import { HomeResearchSection, HomeServicesCard } from '../HomeFeatureCards';
import { homePageSnapshot, renderPageSnapshot } from '../../../lib/pageSnapshot';

describe('homepage respects event publication', () => {
  it('omits an unavailable debate while keeping the pieces and services usable', () => {
    const html = renderToStaticMarkup(
      <>
        <HomeResearchSection />
        <HomeServicesCard />
      </>,
    );
    expect(html).not.toContain('/blog/events/forward-debate-2026');
    expect(html).toContain('href="/blog"');
    expect(html).toContain('href="/blog/research/the-money-only-goes-one-way"');
    expect(html).toContain('href="/services"');
  });

  it('uses the same omission in the first response', () => {
    const html = renderPageSnapshot(homePageSnapshot());
    expect(html).not.toContain('/blog/events/forward-debate-2026');
    expect(html).toContain('href="/blog"');
    expect(html).toContain('href="/blog/research/the-money-only-goes-one-way"');
    expect(html).toContain('href="/services"');
  });
});
