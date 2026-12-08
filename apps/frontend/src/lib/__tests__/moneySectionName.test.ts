import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

import { IA } from '../../navigation/ia';
import { HOME_FINANCE_TASK } from '../homepage';
import { MONEY_LANDING_HEADING } from '../moneyLanding';
import { BACK_TO_MONEY_SECTION, MONEY_SECTION_NAME } from '../moneySectionName';
import { STATIC_PAGE_METADATA } from '../staticPageMetadata';
import { LOBBYING_DIRECTORY_COPY } from '../lobbyingDirectoryCopy';

describe('one name for the /money destination', () => {
  it('uses the short nav label while keeping the full destination name elsewhere', () => {
    expect(MONEY_SECTION_NAME).toBe('Campaign finance and lobbying');
    expect(BACK_TO_MONEY_SECTION).toBe('Back to Campaign finance and lobbying');
    expect(IA.find((item) => item.path === '/money')?.label).toBe('Money');
    expect(MONEY_LANDING_HEADING).toBe(MONEY_SECTION_NAME);
    expect(STATIC_PAGE_METADATA['/money'].title).toBe(
      'Campaign finance and lobbying in Minnesota | Alethical',
    );
    expect(STATIC_PAGE_METADATA['/money'].socialTitle).toBe(MONEY_SECTION_NAME);
    expect(LOBBYING_DIRECTORY_COPY.landingLabel).toBe('CAMPAIGN FINANCE AND LOBBYING');
  });

  it('names the homepage finance card after the destination', () => {
    expect(HOME_FINANCE_TASK.title).toBe(MONEY_SECTION_NAME);
    expect(HOME_FINANCE_TASK.href).toBe('/money');
  });

  it.each([
    'CommitteeListScreen',
    'MoneyByRaceScreen',
    'MoneySearchScreen',
    'CommitteeMoneyScreen',
    'LobbyingLandingScreen',
    'OutsideSpendingScreen',
  ])('uses the shared name on %s return links', (screen) => {
    const source = readFileSync(
      new URL(`../../screens/redesign/${screen}.tsx`, import.meta.url),
      'utf8',
    );
    expect(source).toMatch(/style=\{styles\.back(?:Label|Text)\}>\{BACK_TO_MONEY_SECTION\}/);
    expect(source).not.toContain('Follow the money');
  });

  it('names the committee empty-state exit without changing campaign-money tabs', () => {
    const source = readFileSync(
      new URL('../../screens/redesign/CommitteeMoneyScreen.tsx', import.meta.url),
      'utf8',
    );
    expect(source).toContain('style={styles.primaryButtonLabel}>{MONEY_SECTION_NAME}');
    const tabs = readFileSync(
      new URL('../../components/campaignMoney/LegislatorProfileTabs.tsx', import.meta.url),
      'utf8',
    );
    expect(tabs).toContain("{ key: 'money', label: 'Campaign money' }");
  });
});
