import { readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

import {
  HOME_BILL_GROUP_CONTINUATIONS,
  HOME_FEATURED_READING,
  HOME_FINANCE_TASK,
  HOME_MAIL_BODY,
  HOME_PUBLIC_INTRO,
  HOME_PUBLIC_SERVICES_BODY,
  HOME_TASKS,
} from '../homepage';
import {
  PUBLISHED_RESEARCH,
  piecePath,
  pieceReadingMinutes,
  publishedSets,
  setReadingMinutes,
} from '../research';

describe('signed-out Home copy', () => {
  it('keeps the broad introduction', () => {
    expect(HOME_PUBLIC_INTRO).toBe(
      'We turn scattered public records into clear information you can use. Understand what’s happening, check the evidence, and get practical support to act on what you learn.',
    );
    expect(HOME_PUBLIC_SERVICES_BODY).toContain('Political intelligence');
  });

  it('prints the 3 tasks in the approved order and wording', () => {
    expect(HOME_TASKS.map((task) => [task.title, task.cta, task.href])).toEqual([
      ['Find candidates', 'Search candidates', '/candidates'],
      ['Campaign finance and lobbying', 'Explore records', '/money'],
      ['Explore bills', 'Search bills', '/bills'],
    ]);
    expect(HOME_TASKS[1].body).toBe(
      'See who gives to Minnesota campaigns, who gets paid, and who spends money on lobbying',
    );
    expect(HOME_TASKS[2].body).toBe(
      'Read bill summaries, check their status, and see how legislators voted',
    );
    expect(HOME_FINANCE_TASK).toBe(HOME_TASKS[1]);
    expect(HOME_MAIL_BODY).toBe(
      'See who paid for your mailer and what public records show about them',
    );
  });

  it('promises only the candidate search /candidates answers today', () => {
    // Name and district search is the undesigned candidate finder (Step 2).
    expect(HOME_TASKS[0].body).toBe('Find your ballot by address');
    expect(HOME_TASKS[0].body).not.toMatch(/name|district/i);
  });
});

describe('featured reading matches the pieces it names', () => {
  const dateLabel = (iso: string) =>
    new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-US', {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
      timeZone: 'UTC',
    });

  it.each([0, 1])('prints piece %i’s own address, minutes and date', (index) => {
    const item = HOME_FEATURED_READING[index];
    const piece = PUBLISHED_RESEARCH.find((entry) => entry.title === item.title)!;
    expect(piece).toBeDefined();
    expect(item.href).toBe(piecePath(piece));
    expect(item.route.params.slug).toBe(piece.slug);
    expect(item.meta).toEqual([
      `${pieceReadingMinutes(piece)} min ·`,
      `Published ${dateLabel(piece.publishedOn)}`,
    ]);
  });

  it('prints the guide set’s own address, count and minutes', () => {
    const item = HOME_FEATURED_READING[2];
    const set = publishedSets().find((group) => group.name === item.title)!;
    expect(set).toBeDefined();
    expect(item.href).toBe(`/blog/sets/${set.slug}`);
    expect(item.route.params.slug).toBe(set.slug);
    expect(item.meta).toEqual([`${set.pieces.length} guides ·`, `${setReadingMinutes(set)} min`]);
  });
});

const cardSource = () =>
  readFileSync(
    resolve(
      dirname(fileURLToPath(import.meta.url)),
      '../../screens/redesign/HomeSignedOutScreen.tsx',
    ),
    'utf8',
  );

describe('the example answer names the law in the record’s own words', () => {
  // The string itself is held to the record by scripts/check_home_hero_card_literals.py,
  // which runs daily and on any PR touching this file. These cases guard the parts of
  // the decision that no record can check: that the name is not re-cased or tidied, that
  // it is typed rather than fetched, and that "Minnesota’s" stays dropped in front of a
  // string already carrying "Minors'".
  it('quotes the record’s short title character for character', () => {
    expect(cardSource()).toContain(
      "<Text style={styles.answerSummaryBold}>New Rules For Minors' Social Media Accounts</Text>",
    );
  });

  it('keeps the record’s straight apostrophe rather than the page’s curly one', () => {
    expect(cardSource()).not.toContain('New Rules For Minors\u2019 Social Media Accounts');
  });

  it('drops the possessive that used to sit in front of the name', () => {
    const [, summary = ''] = cardSource().split('<Text style={styles.answerSummary}>');
    expect(summary.slice(0, 200)).not.toContain('Minnesota');
  });

  it('reuses the sentence’s own weight-600 emphasis, with no link or new colour', () => {
    expect(cardSource()).toContain('answerSummaryBold: { fontWeight: t.fontWeights.semibold },');
  });

  it('starts the privacy promise on the second summary line', () => {
    expect(cardSource()).toContain(
      String.raw`ban addictive features,{'\n'}and default
        their accounts to the strictest privacy settings`,
    );
  });
});

describe('home bill groups continue into the matching Bill Search view', () => {
  it('uses unique names and preserves each group’s filter and order', () => {
    expect(HOME_BILL_GROUP_CONTINUATIONS).toEqual({
      passed: {
        label: 'See more recently passed',
        params: { status: 'signed_into_law', sort: 'action' },
      },
      introduced: {
        label: 'See more recently introduced',
        params: { sort: 'introduced' },
      },
    });
  });

  it('keeps the phone continuation buttons quieter than the primary search buttons', () => {
    const source = readFileSync(
      resolve(
        dirname(fileURLToPath(import.meta.url)),
        '../../screens/redesign/HomeSignedOutScreen.tsx',
      ),
      'utf8',
    );
    const [, mobileStyles = ''] = source.split('const m = StyleSheet.create({');

    expect(mobileStyles).toMatch(
      /billGroupContinuation:\s*{[\s\S]*?paddingVertical:\s*15,[\s\S]*?billGroupContinuationText:\s*{[\s\S]*?fontSize:\s*16,/,
    );
  });

  it('adds the 2 named group links to both desktop and mobile', () => {
    const source = readFileSync(
      resolve(
        dirname(fileURLToPath(import.meta.url)),
        '../../screens/redesign/HomeSignedOutScreen.tsx',
      ),
      'utf8',
    );
    const [desktopSource, mobileSource = ''] = source.split('// MOBILE HOME');
    expect(desktopSource.match(/<BillGroupContinuationLink/g) ?? []).toHaveLength(2);
    expect(mobileSource.match(/<BillGroupContinuationLink/g) ?? []).toHaveLength(2);
    expect(mobileSource).toContain('HOME_BILL_GROUP_CONTINUATIONS.passed');
    expect(mobileSource).toContain('HOME_BILL_GROUP_CONTINUATIONS.introduced');
    expect(mobileSource).not.toContain('accessibilityLabel="See more Legislative Bill Activity"');
  });

  it('attaches the mobile in-page jump to the top of bill activity while it loads and after it loads', () => {
    const source = readFileSync(
      resolve(
        dirname(fileURLToPath(import.meta.url)),
        '../../screens/redesign/HomeSignedOutScreen.tsx',
      ),
      'utf8',
    );
    const [, mobileSource = ''] = source.split('// MOBILE HOME');
    expect(
      mobileSource.match(/<Text ref=\{billActivityRef\} style=\{m\.eyebrow\}>/g) ?? [],
    ).toHaveLength(2);
  });

  it('keeps 1 main mobile heading and marks the section headings as level 2', () => {
    const source = readFileSync(
      resolve(
        dirname(fileURLToPath(import.meta.url)),
        '../../screens/redesign/HomeSignedOutScreen.tsx',
      ),
      'utf8',
    );
    const [, mobileSource = ''] = source.split('// MOBILE HOME');

    expect(mobileSource).toMatch(
      /accessibilityRole="header" aria-level=\{2\} style=\{m\.sectionH2\}>\s*Legislative Bill Activity/,
    );
    expect(mobileSource).toMatch(
      /accessibilityRole="header" aria-level=\{2\} style=\{m\.finderH2\}>\s*Find My Legislator/,
    );
  });

  it('keeps the 2 bill-group links distinct and removes the In the News continuation', () => {
    const source = readFileSync(
      resolve(
        dirname(fileURLToPath(import.meta.url)),
        '../../screens/redesign/HomeSignedOutScreen.tsx',
      ),
      'utf8',
    );
    const [, mobileSource = ''] = source.split('// MOBILE HOME');

    expect(mobileSource).not.toContain('accessibilityLabel="See more In the News bills"');
    expect(mobileSource).not.toContain('<SeeMore');
    const labels = [
      HOME_BILL_GROUP_CONTINUATIONS.passed.label,
      HOME_BILL_GROUP_CONTINUATIONS.introduced.label,
    ];
    expect(new Set(labels).size).toBe(2);
  });

  it('adds the signed-out phone search band between the news and bill activity sections', () => {
    const source = readFileSync(
      resolve(
        dirname(fileURLToPath(import.meta.url)),
        '../../screens/redesign/HomeSignedOutScreen.tsx',
      ),
      'utf8',
    );
    const [, mobileSource = ''] = source.split('// MOBILE HOME');
    const newsIndex = mobileSource.indexOf('IN THE NEWS');
    const bandIndex = mobileSource.indexOf('m.searchActionsBand');
    const activityIndex = mobileSource.indexOf('LEGISLATIVE BILL ACTIVITY');

    expect(newsIndex).toBeGreaterThan(-1);
    expect(bandIndex).toBeGreaterThan(newsIndex);
    expect(activityIndex).toBeGreaterThan(bandIndex);
    expect(mobileSource).toMatch(
      /\{!isSignedIn \? \(\s*<View style=\{\[m\.searchActionsBand, searchBandGradientWeb\]\}>/,
    );

    const bandSource = mobileSource.slice(bandIndex, activityIndex);
    expect(bandSource.match(/<HeroEntryButton/g) ?? []).toHaveLength(2);
    expect(bandSource).toContain('label="Search Bills"');
    expect(bandSource).toContain('href={routePath.bills()}');
    expect(bandSource).toContain('label="Search Legislators"');
    expect(bandSource).toContain('href={routePath.legislators()}');
    expect(mobileSource).toContain(
      'linear-gradient(180deg,#eaf6ef 0%,#edf6f1 30%,#f2f7f5 62%,#f6f8f8 84%,${t.colors.surfaces.s200} 100%)',
    );
    expect(mobileSource).toMatch(
      /searchActionsBand:\s*\{[\s\S]*?marginTop: 64,[\s\S]*?paddingTop: 40,[\s\S]*?paddingRight: 20,[\s\S]*?paddingBottom: 64,[\s\S]*?paddingLeft: 20,[\s\S]*?gap: 12,[\s\S]*?\}/,
    );
    expect(mobileSource).toMatch(
      /searchActionLink:\s*\{[\s\S]*?minHeight: 59,[\s\S]*?borderRadius: 14,[\s\S]*?\}/,
    );
  });

  it('uses the complete Find My Legislator description in both homepage layouts', () => {
    const source = readFileSync(
      resolve(
        dirname(fileURLToPath(import.meta.url)),
        '../../screens/redesign/HomeSignedOutScreen.tsx',
      ),
      'utf8',
    ).replace(/\s+/g, ' ');
    const description =
      'See who represents you in the Minnesota House and Senate. Learn about their work and how to contact them.';

    expect(source.split(description)).toHaveLength(3);
  });
});
