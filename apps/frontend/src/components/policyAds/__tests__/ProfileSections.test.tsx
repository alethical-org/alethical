// @vitest-environment jsdom

import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.hoisted(() => {
  (globalThis as { __DEV__?: boolean }).__DEV__ = false;
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
});
const mocks = vi.hoisted(() => ({
  navigate: vi.fn(),
  getProfileOwnContent: vi.fn(),
  getProfilePolicyAds: vi.fn(),
  useBillPolicyAds: vi.fn(),
}));
vi.mock('@react-navigation/native', async () => {
  const { createContext } = await import('react');
  // Outside a navigator the players have no screen to follow, as on a plain page.
  return {
    useNavigation: () => ({ navigate: mocks.navigate }),
    NavigationContext: createContext(undefined),
    NavigationRouteContext: createContext(undefined),
  };
});
vi.mock('../../../data/profileContent', () => ({
  getProfileOwnContent: mocks.getProfileOwnContent,
  getProfilePolicyAds: mocks.getProfilePolicyAds,
}));
vi.mock('../../../data/api', () => ({
  apiMediaUrl: (path: string) => `https://api.example.test${path}`,
}));
vi.mock('../../../data/policyAds', () => ({
  countPlacementOnce: vi.fn(),
  pageViews: { current: () => 0, subscribe: () => () => {} },
}));
vi.mock('../../../hooks/usePolicyAds', () => ({ useBillPolicyAds: mocks.useBillPolicyAds }));

import { LEGISLATOR_SOURCE_LINE, legislatorSourceLine } from '../../../lib/profileContent';
import {
  BILL_AD_REQUEST_LINE,
  CANDIDATE_AD_REQUEST_LINE,
  LEGISLATOR_AD_REQUEST_LINE,
  LEGISLATOR_CLAIM_BODY,
  profileAdContactParams,
} from '../../../lib/paidAdRequests';
import { BillPolicyAdsBand } from '../BillPolicyAdsBand';
import { BillExplainers } from '../BillExplainers';
import { ProfileOwnSections, ProfilePolicyAdsSection } from '../ProfileSections';
import { AdRequestBox, LegislatorClaimCard } from '../RequestPaidAd';

let host: HTMLElement;
let root: Root;

beforeEach(() => {
  host = document.createElement('div');
  document.body.append(host);
  root = createRoot(host);
  mocks.getProfileOwnContent.mockReset();
});

afterEach(() => {
  act(() => root.unmount());
  host.remove();
});

async function render(node: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  await act(async () => {
    root.render(<QueryClientProvider client={client}>{node}</QueryClientProvider>);
  });
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 0));
  });
}

const POSITION = {
  id: 'p1',
  issue: 'Consumer credit',
  body: 'A position in the legislator’s own words.',
  bill: { bill_key: '94-2026-HF5162', title: 'Credit card interest cap' },
  published_at: '2026-10-20T15:00:00Z',
  edited_at: null,
  version: 1,
};

const VIDEO = {
  filename: 'video.mp4',
  posted_at: '2026-11-02T15:00:00Z',
  transcript: 'Hello from the Capitol.',
  has_captions: false,
  video_path: '/api/v1/profiles/legislator/abc/own-video/media',
  captions_path: null,
  version: 1,
};

const LEGISLATOR = {
  kind: 'legislator' as const,
  id: 'abc',
  titleName: 'Representative Example Member A',
  shortName: 'Rep. Example Member A',
};

describe('staff-posted legislator content', () => {
  it('keeps the source line in 1 template', () => {
    expect(LEGISLATOR_SOURCE_LINE).toContain('{name}');
    expect(legislatorSourceLine('Senator Example')).toBe(
      'Confirmed as sent from Senator Example’s official legislative email. Its accuracy was not checked.',
    );
  });

  it('prints the source line once under Positions and once under the video', async () => {
    mocks.getProfileOwnContent.mockResolvedValue({
      profile: { kind: 'legislator', id: 'abc' },
      positions: [POSITION, { ...POSITION, id: 'p2', bill: null }],
      own_video: VIDEO,
    });
    await render(<ProfileOwnSections profile={LEGISLATOR} />);
    const line = legislatorSourceLine(LEGISLATOR.titleName);
    const text = (selector: string) =>
      [...host.querySelectorAll(selector)].map((node) => node.textContent);
    const sectionText = (id: string) =>
      host.querySelector(`#${id}`)?.closest('section')?.textContent ?? '';
    expect(sectionText('positions').split(line).length - 1).toBe(1);
    expect(sectionText('own-video').split(line).length - 1).toBe(1);
    expect(text('#positions ~ div .ps-item p').filter((value) => value === line)).toEqual([]);
    expect(host.textContent?.split(line).length).toBe(3);
    expect(host.textContent).not.toContain('Managed by');
    expect(host.textContent).not.toContain('authority to represent');
    expect(host.querySelector('#positions')?.textContent).toBe('Positions');
    expect(host.querySelector('#own-video')?.textContent).toBe(
      'Video from Representative Example Member A',
    );
    expect(host.querySelector('.ps-bill')?.textContent).toBe('HF 5162');
    expect(host.textContent).toContain('Published October 20, 2026');
  });

  it('shows nothing when the legislator has no own content', async () => {
    mocks.getProfileOwnContent.mockResolvedValue({
      profile: { kind: 'legislator', id: 'abc' },
      positions: [],
      own_video: null,
    });
    await render(<ProfileOwnSections profile={LEGISLATOR} />);
    expect(host.textContent).toBe('');
  });

  it('offers a retry when positions fail to load', async () => {
    mocks.getProfileOwnContent.mockRejectedValue(new Error('down'));
    await render(<ProfileOwnSections profile={LEGISLATOR} />);
    expect(host.querySelector('[role="alert"]')?.textContent).toContain(
      'Positions are unavailable',
    );
  });
});

describe('candidate owner content', () => {
  it('keeps the authority line and never the legislator source line', async () => {
    mocks.getProfileOwnContent.mockResolvedValue({
      profile: { kind: 'candidate', id: 'c1' },
      positions: [{ ...POSITION, bill: null }],
      own_video: VIDEO,
    });
    await render(
      <ProfileOwnSections
        profile={{
          kind: 'candidate',
          id: 'c1',
          titleName: 'Naomi Brekke',
          shortName: 'Naomi Brekke',
        }}
      />,
    );
    expect(host.querySelector('.ps-foot p')?.textContent).toBe(
      'Alethical verified this account’s authority to represent Naomi Brekke, not the accuracy of what it writes',
    );
    expect(host.textContent).not.toContain('official legislative email');
    expect(host.textContent).toContain('Proposal, no bill');
    // Candidates do not get the free video.
    expect(host.querySelector('#own-video')).toBeNull();
  });
});

describe('the legislator card and the paid ad requests', () => {
  it('the legislator card asks the office to claim or update, and offers a paid ad', async () => {
    await render(
      <LegislatorClaimCard
        holdsSeat
        legislatorId="example-member-a"
        titleName="Representative Example Member A"
      />,
    );
    const card = host.querySelector('[data-legislator-claim]')!;
    expect(card.querySelector('h2')?.textContent).toBe(
      'Are you Representative Example Member A or on the office staff?',
    );
    expect(card.querySelector('.rq-body')?.textContent).toBe(LEGISLATOR_CLAIM_BODY);
    expect(card.querySelector('.rq-line')?.textContent).toBe(LEGISLATOR_AD_REQUEST_LINE);
    // Only the trusted purpose and the profile's public id travel in the address.
    const links = [...card.querySelectorAll('a')];
    expect(links.map((link) => [link.textContent, link.getAttribute('href')])).toEqual([
      [
        'Request to claim or update',
        '/about/contact?purpose=legislator-profile&legislator=example-member-a',
      ],
      ['Request a paid ad', '/about/contact?purpose=profile-ad&legislator=example-member-a'],
    ]);
    // The card is a plain container: just the 2 links act.
    expect(card.querySelectorAll('a, button, [role="button"], [tabindex]')).toHaveLength(2);
  });

  it('a plain click opens the form in the app; a modified click is left to the browser', async () => {
    mocks.navigate.mockReset();
    await render(
      <AdRequestBox
        layout="profile"
        line={CANDIDATE_AD_REQUEST_LINE}
        params={profileAdContactParams('candidate', 'naomi-brekke')}
        returnName="Naomi Brekke"
      />,
    );
    const link = host.querySelector('a')!;
    expect(link.getAttribute('href')).toBe(
      '/about/contact?purpose=profile-ad&candidate=naomi-brekke',
    );
    const plain = new MouseEvent('click', { bubbles: true, cancelable: true, button: 0 });
    act(() => {
      link.dispatchEvent(plain);
    });
    expect(plain.defaultPrevented).toBe(true);
    expect(mocks.navigate).toHaveBeenCalledWith('ContactUs', {
      purpose: 'profile-ad',
      candidate: 'naomi-brekke',
    });
    mocks.navigate.mockReset();
    const newTab = new MouseEvent('click', {
      bubbles: true,
      cancelable: true,
      button: 0,
      metaKey: true,
    });
    act(() => {
      link.dispatchEvent(newTab);
    });
    expect(newTab.defaultPrevented).toBe(false);
    expect(mocks.navigate).not.toHaveBeenCalled();
  });

  it('every bill page offers a paid ad, even with no ads and while the list loads', async () => {
    mocks.useBillPolicyAds.mockReturnValue({ isSuccess: false, data: undefined });
    await render(<BillPolicyAdsBand billId="94-2026-HF1" billNumber="HF 1" />);
    const box = host.querySelector('[data-paid-ad-request]')!;
    expect(box.querySelector('.rq-line')?.textContent).toBe(BILL_AD_REQUEST_LINE);
    expect(box.querySelector('a')?.getAttribute('href')).toBe(
      '/about/contact?purpose=bill-ad&bill=94-2026-HF1',
    );
    expect(host.querySelector('h2')).toBeNull();
  });
});

describe('the HF 5162 explainers near the top of the bill page', () => {
  it('names the sponsor once, and each row keeps its title, length and transcript', async () => {
    await render(<BillExplainers billId="94-2026-HF5162" />);
    expect(host.querySelector('h2')?.id).toBe('two-things-to-consider');
    expect(host.textContent?.match(/Sponsored by Alethical/g)).toHaveLength(1);
    expect(host.querySelectorAll('.bx-sponsor a')).toHaveLength(1);
    const rows = [...host.querySelectorAll('.bx-item')];
    expect(rows.map((row) => row.querySelector('h3')?.textContent)).toEqual([
      'Borrowing costs',
      'Access to credit',
    ]);
    expect(rows.map((row) => row.querySelector('.bx-length')?.textContent)).toEqual([
      'Length 0:30',
      'Length 0:30',
    ]);
    expect(
      [...host.querySelectorAll('.bx-play')].map((button) => button.getAttribute('aria-label')),
    ).toEqual(['Play Borrowing costs', 'Play Access to credit']);
    // The full-screen copy of each video stays out of the tab order.
    host.querySelectorAll('video').forEach((video) => {
      expect(video.getAttribute('tabindex')).toBe('-1');
      expect(video.getAttribute('aria-hidden')).toBe('true');
    });
    const toggle = rows[0].querySelector<HTMLButtonElement>('.bx-transcript')!;
    const panel = host.querySelector<HTMLElement>(`#${toggle.getAttribute('aria-controls')}`)!;
    expect(toggle.getAttribute('aria-expanded')).toBe('false');
    expect(panel.hidden).toBe(true);
    act(() => toggle.click());
    expect(toggle.getAttribute('aria-expanded')).toBe('true');
    expect(panel.hidden).toBe(false);
  });

  it('pauses a playing explainer when the page is hidden, and never restarts it', async () => {
    await render(<BillExplainers billId="94-2026-HF5162" />);
    const videos = [...host.querySelectorAll('video')];
    const pause = videos.map((video) => vi.spyOn(video, 'pause').mockImplementation(() => {}));
    const play = videos.map((video) => vi.spyOn(video, 'play'));
    const setVisibility = (state: 'hidden' | 'visible') => {
      Object.defineProperty(document, 'visibilityState', { configurable: true, value: state });
      act(() => {
        document.dispatchEvent(new Event('visibilitychange'));
      });
    };
    try {
      setVisibility('hidden');
      pause.forEach((spy) => expect(spy).toHaveBeenCalledTimes(1));
      setVisibility('visible');
      pause.forEach((spy) => expect(spy).toHaveBeenCalledTimes(1));
      play.forEach((spy) => expect(spy).not.toHaveBeenCalled());
    } finally {
      Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'visible' });
    }
  });

  it('draws nothing on any other bill', async () => {
    await render(<BillExplainers billId="94-2026-SF5162" />);
    expect(host.innerHTML).toBe('');
  });
});

describe('how a stance reads on each page', () => {
  const ad = (number: number, position: 'support' | 'oppose', requestType = 'bill_video') => ({
    placement_number: number,
    record_path: requestType === 'bill_written' ? null : `/placements/${number}`,
    request_type: requestType,
    position,
    message: 'Words of the ad.',
    payer_name: 'Sample Payer',
    author: requestType === 'bill_written' ? { name: 'A Writer', organization: null } : null,
    bill: { bill_key: '94-2026-HF5162' },
    video_path: null,
    captions_path: null,
  });

  it('a profile ad card reads "Ad supports HF 5162" or "Ad opposes HF 5162"', async () => {
    mocks.getProfilePolicyAds.mockResolvedValue({
      profile: { kind: 'legislator', id: 'example-member-a' },
      policy_ads: [ad(1001, 'support'), ad(1002, 'oppose')],
    });
    await render(<ProfilePolicyAdsSection kind="legislator" id="example-member-a" />);
    expect([...host.querySelectorAll('.ps-ad-subject')].map((node) => node.textContent)).toEqual([
      'Ad supports HF 5162',
      'Ad opposes HF 5162',
    ]);
  });

  it('bill page cards keep their wording, with no "Ad supports" line', async () => {
    mocks.useBillPolicyAds.mockReturnValue({
      isSuccess: true,
      data: {
        bill_key: '94-2026-HF1',
        support: [ad(1001, 'support')],
        oppose: [ad(1002, 'oppose')],
        written_positions: [
          ad(1004, 'support', 'bill_written'),
          ad(1005, 'oppose', 'bill_written'),
        ],
      },
    });
    await render(<BillPolicyAdsBand billId="94-2026-HF1" />);
    const headings = [...host.querySelectorAll('h2, h3')].map((node) => node.textContent);
    expect(headings).toEqual(
      expect.arrayContaining(['Ads that support this bill', 'Ads that oppose this bill']),
    );
    expect(
      [...host.querySelectorAll('.pa-written .pa-pill')].map((node) => node.textContent),
    ).toEqual(['Supports', 'Opposes']);
    expect(host.textContent).not.toContain('Ad supports');
    expect(host.textContent).not.toContain('Ad opposes');
    // Request a paid ad follows the paid ads and comes before Written positions.
    const order = [
      ...host.querySelectorAll('#ads-support, [data-paid-ad-request], #written-positions'),
    ];
    expect(order.map((node) => node.id || 'request')).toEqual([
      'ads-support',
      'request',
      'written-positions',
    ]);
  });

  it('prints an address in a written position as plain text, never a link', async () => {
    const written = {
      ...ad(1006, 'support', 'bill_written'),
      message: 'Read more at https://example.com/rates or www.example.org today.',
    };
    mocks.useBillPolicyAds.mockReturnValue({
      isSuccess: true,
      data: { bill_key: '94-2026-HF1', support: [], oppose: [], written_positions: [written] },
    });
    await render(<BillPolicyAdsBand billId="94-2026-HF1" />);
    const box = host.querySelector('.pa-written')!;
    expect(box.querySelector('.pa-message')?.textContent).toBe(written.message);
    expect(box.querySelectorAll('a')).toHaveLength(0);
  });
});
