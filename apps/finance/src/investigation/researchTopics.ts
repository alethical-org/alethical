export type Topic = { name: string; description: string; url: string };
export const topics: Topic[] = [
  {
    name: 'Campaign finance',
    description:
      'Registered committees, funds and party units; their official report figures and itemized payments',
    url: '/research/campaign-finance',
  },
  {
    name: 'Chairs and Treasurers',
    description: 'Who served on which committees and when',
    url: '/money/officers',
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
export const media: Topic = {
  name: 'Media buys',
  description:
    'FCC political ad filings from TV and radio stations, cable systems and satellite providers across the U.S.',
  url: '/research/media-buys',
};

export const topicBySlug = Object.fromEntries(
  [...topics, media].map((topic) => [topic.url.split('/').pop()!, topic]),
);
