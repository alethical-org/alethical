/** Exact signed-out Home introduction used before and after the app starts. */
export const HOME_PUBLIC_INTRO =
  'We turn scattered public records into clear information you can use. Understand what’s happening, check the evidence, and get practical support to act on what you learn.';

export type HomeTaskKey = 'candidates' | 'money' | 'bills';

/** 1 public Home task: a title, an optional supporting line and 1 green button. */
export type HomeTask = {
  key: HomeTaskKey;
  title: string;
  body?: string;
  cta: string;
  href: string;
};

/** The 3 public tasks, in the approved order, each 1 link with 1 green button. */
export const HOME_TASKS: readonly HomeTask[] = [
  {
    key: 'candidates',
    // Not "running": after an election the finder shows the most recent past one.
    title: 'See the candidates where you live',
    // No supporting line: the title and button already say what the card does, and
    // the address lookup is the only search /candidates answers (grounded-answers.md
    // rule 2), so the card promises nothing more.
    cta: 'Find candidates',
    href: '/candidates',
  },
  {
    key: 'money',
    title: 'Campaign finance and lobbying',
    body: 'See who gives to Minnesota campaigns, who gets paid, and who spends money on lobbying',
    cta: 'Explore records',
    href: '/money',
  },
  {
    key: 'bills',
    title: 'Explore bills',
    body: 'Read bill summaries, check their status, and see how legislators voted',
    cta: 'Search bills',
    href: '/bills',
  },
];

/** The finance task, also drawn as its own card on signed-in Home. */
export const HOME_FINANCE_TASK = HOME_TASKS[1];

/** The mail card under the task panel (signed out) and the finance card (signed in). */
export const HOME_MAIL_TITLE = 'Upload political mail';
export const HOME_MAIL_BODY =
  'See who paid for your mailer and what public records show about them';
export const HOME_MAIL_HREF = '/mail-upload';

export const HOME_RESEARCH_HEADING = 'Research & reports';

/**
 * The 3 featured pieces beside the debate. Their minutes and dates are written
 * here, not computed, because the full article text is too heavy for Home's
 * first load; `homepage.test.ts` recomputes each from `lib/research.ts`.
 */
export const HOME_FEATURED_READING = [
  {
    kind: 'Articles',
    title: 'Who keeps the books, and who gets paid?',
    href: '/blog/research/committee-officers-and-the-firms-they-pay',
    route: { name: 'Research', params: { slug: 'committee-officers-and-the-firms-they-pay' } },
    meta: ['4 min ·', 'Published Oct 8, 2026'],
  },
  {
    kind: 'Research',
    title: 'The Money Only Goes One Way',
    href: '/blog/research/the-money-only-goes-one-way',
    route: { name: 'Research', params: { slug: 'the-money-only-goes-one-way' } },
    meta: ['8 min ·', 'Published Aug 20, 2026'],
  },
  {
    kind: 'Guides',
    title: 'How the Money Works',
    href: '/blog/sets/how-the-money-works',
    route: { name: 'ReadSet', params: { slug: 'how-the-money-works' } },
    meta: ['5 guides ·', '25 min'],
  },
] as const;

export const HOME_PUBLIC_SERVICES_HEADING = 'Campaign services';
export const HOME_PUBLIC_SERVICES_BODY =
  'Political intelligence and practical support for candidates and organizations, including campaign-finance research, websites, content, tools and hosted debates';
export const HOME_PUBLIC_SERVICES_CTA = 'Explore our services';

/** The 2 bill-group exits and the exact Bill Search state they promise. */
export const HOME_BILL_GROUP_CONTINUATIONS = {
  passed: {
    label: 'See more recently passed',
    params: { status: 'signed_into_law', sort: 'action' },
  },
  introduced: {
    label: 'See more recently introduced',
    params: { sort: 'introduced' },
  },
} as const;
