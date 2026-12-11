import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

import {
  FIND_MY_LEGISLATOR_INSTRUCTIONS,
  addressSuggestionInput,
  addressSuggestionResultsAreCurrent,
  addressChoiceKey,
  confirmedAddressForLookup,
  contactEmail,
  districtOnlyResult,
  districtsOfResult,
  findMyLegislatorLinkDistricts,
  legislatureLabel,
  recallFoundLookup,
  rememberFoundLookup,
  retryWaitSeconds,
  senateProfileUrl,
  viewStateForLookup,
} from '../findMyLegislator';
import type { Legislator, RepresentativeLookupResult } from '../../data/types';

describe('Find My Legislator state and copy helpers', () => {
  it('labels the shared field and opens the foot notes with the legislator hint', () => {
    const source = readFileSync(
      join(__dirname, '..', '..', 'screens', 'FindMyLegislatorScreen.tsx'),
      'utf8',
    );
    expect(source).toContain('Find my legislators');
    expect(source.match(/A city or ZIP code alone cannot identify your legislators/g)).toHaveLength(
      1,
    );
    const label = source.indexOf('Full street address');
    const field = source.indexOf('<AddressSuggestionField');
    expect(source.slice(label, field)).not.toContain('ADDRESS_HELP');
    expect(source).toContain('leadNote={{ id: ADDRESS_HELP_ID, text: ADDRESS_HELP }}');
    expect(source).toMatch(
      /describedBy=\{\s*addressError \? `\$\{ADDRESS_HELP_ID\} \$\{ADDRESS_ERROR_ID\}` : ADDRESS_HELP_ID\s*\}/,
    );
    expect(source).not.toContain('{FIND_MY_LEGISLATOR_INSTRUCTIONS}');
  });
  it('keeps all 10 page states distinct', () => {
    expect([
      viewStateForLookup({}),
      viewStateForLookup({ pending: true }),
      viewStateForLookup({ found: true }),
      viewStateForLookup({ choices: 2 }),
      viewStateForLookup({ error: 'not-found' }),
      viewStateForLookup({ error: 'ambiguous-location' }),
      viewStateForLookup({ error: 'outside-minnesota' }),
      viewStateForLookup({ error: 'location' }),
      viewStateForLookup({ found: true, vacant: true }),
      viewStateForLookup({ error: 'rate-limited' }),
      viewStateForLookup({ error: 'service-down' }),
    ]).toEqual([
      'empty',
      'looking',
      'found',
      'choice',
      'not-found',
      'ambiguous-location',
      'outside-minnesota',
      'location-error',
      'vacant',
      'rate-limited',
      'service-down',
    ]);
  });

  it('uses a safe 60-second maximum for the lookup wait', () => {
    expect(retryWaitSeconds()).toBe(60);
    expect(retryWaitSeconds(7)).toBe(7);
    expect(retryWaitSeconds(0)).toBe(1);
    expect(retryWaitSeconds(99)).toBe(60);
  });

  it('moves, selects, and closes address choices from the keyboard', () => {
    expect(addressChoiceKey('ArrowDown', 0, 4)).toEqual({ index: 1, action: 'move' });
    expect(addressChoiceKey('ArrowUp', 0, 4)).toEqual({ index: 3, action: 'move' });
    expect(addressChoiceKey('Enter', 2, 4)).toEqual({ index: 2, action: 'choose' });
    expect(addressChoiceKey('Escape', 2, 4)).toEqual({ index: 2, action: 'close' });
  });

  it('starts suggestions only after a house number and two street letters', () => {
    expect(addressSuggestionInput('3040 Ex')).toBe('3040 Ex');
    expect(addressSuggestionInput('3040 E Ex')).toBe('3040 E Ex');
    expect(addressSuggestionInput('350 S 5')).toBe('350 S 5');
    expect(addressSuggestionInput('350 Su')).toBe('350 Su');
    expect(addressSuggestionInput('350 S')).toBeUndefined();
    expect(addressSuggestionInput('3040 E')).toBeUndefined();
    expect(addressSuggestionInput('3040 X')).toBeUndefined();
    expect(addressSuggestionInput('Excelsior')).toBeUndefined();
  });

  it('never shows an older suggestion reply after the address changes', () => {
    expect(addressSuggestionResultsAreCurrent('3040 Ex', '3040 Ex')).toBe(true);
    expect(addressSuggestionResultsAreCurrent('3040 Exc', '3040 Ex')).toBe(false);
    expect(addressSuggestionResultsAreCurrent('', '3040 Ex')).toBe(false);
  });

  it('shares suggestions while retaining submitted ambiguous choices', () => {
    const source = readFileSync(
      join(__dirname, '..', '..', 'screens', 'FindMyLegislatorScreen.tsx'),
      'utf8',
    );
    expect(source).toContain('<AddressSuggestionField');
    expect(source).toContain('suggestRepresentativeAddressesFromApi(value, signal)');
    expect(source).toContain('onKeyDownCapture: onChoiceListKey');
    expect(source).toContain('Choose your address');
    expect(source).not.toContain('useAddressSuggestions(');
  });
  it('uses singular and plural headings in the shared suggestion field', () => {
    const source = readFileSync(
      join(__dirname, '..', '..', 'components', 'address', 'AddressSuggestionField.tsx'),
      'utf8',
    );
    expect(source).toContain('options.length === 1');
    expect(source).toContain("'Suggested address'");
    expect(source).toContain("'Suggested addresses'");
  });
  it('replaces only a successful typed address with the confirmed address', () => {
    const confirmedResult = {
      status: 'found' as const,
      address: '350 ST PETER ST, SAINT PAUL, MN, 55102',
    };

    expect(
      confirmedAddressForLookup(
        '350 St Peer St, St. Paul, MN 55102',
        confirmedResult,
        '350 St Peer St, St. Paul, MN 55102',
      ),
    ).toBe('350 ST PETER ST, SAINT PAUL, MN, 55102');
    expect(
      confirmedAddressForLookup({ latitude: 44.94493, longitude: -93.09528 }, confirmedResult, ''),
    ).toBeUndefined();
    expect(
      confirmedAddressForLookup(
        '350 St Peer St, St. Paul, MN 55102',
        {
          status: 'address-choice',
          address: '350 St Peer St, St. Paul, MN 55102',
        },
        '350 St Peer St, St. Paul, MN 55102',
      ),
    ).toBeUndefined();
    expect(
      confirmedAddressForLookup(
        '350 St Peer St, St. Paul, MN 55102',
        confirmedResult,
        '700 W 7th St, St. Paul, MN 55102',
      ),
    ).toBeUndefined();

    const source = readFileSync(
      join(__dirname, '..', '..', 'screens', 'FindMyLegislatorScreen.tsx'),
      'utf8',
    );
    expect(source).toContain('confirmedAddressForLookup(lookup.variables, settledResult, address)');
    expect(source).toContain('setAddress(confirmedAddress)');
    expect(source).toContain('autoRanFor.current = confirmedAddress');
    // The confirmed address fills the box, never the page address.
    expect(source).not.toMatch(/navigation\.setParams\(\{[^}]*address: (?!undefined)/);
  });

  it('uses the shared short Legislature range', () => {
    expect(legislatureLabel('94th Legislature (2025–2026) Regular Session')).toBe(
      '94TH LEGISLATURE (2025–26)',
    );
    expect(legislatureLabel('94th Legislature (2025 - 2026) Regular Session')).toBe(
      '94TH LEGISLATURE (2025–26)',
    );
  });

  it('normalizes official email and old Senate links without inventing contact details', () => {
    expect(contactEmail('mailto:rep.esther.agbaje@house.mn.gov')).toBe(
      'rep.esther.agbaje@house.mn.gov',
    );
    expect(contactEmail('https://www.senate.mn/members/email-form/123')).toBeUndefined();
    expect(
      senateProfileUrl('http://www.senate.leg.state.mn.us/members/member_bio.php?leg_id=15245'),
    ).toBe('https://www.senate.mn/members/member_bio.html?leg_id=15245');
  });

  it('keeps the accepted result panel and lookup-control treatment together', () => {
    const source = readFileSync(
      join(__dirname, '..', '..', 'screens', 'FindMyLegislatorScreen.tsx'),
      'utf8',
    );

    expect(source).toContain('linear-gradient(180deg,#f2f9f5 0%,#ffffff 100%)');
    expect(source).toContain('<Search size={17} color="#06231a" aria-hidden />');
    expect(source).toMatch(/<Crosshair\s+size=\{mobile \? 18 : 19\}/);
    expect(source).toContain('const locationLabel = findingLocation');
    expect(source).toContain('Finding your location…');
    expect(source).toContain("backgroundColor: '#2ed47e'");
    expect(source).toContain("color: '#06231a'");
    expect(source).not.toContain('disabled={!address.trim()');
    expect(source).not.toContain('Minnesota district shapes are provided by Minnesota GIS.');
    expect(source).not.toContain('This product uses the Census Bureau Data API');
    expect(source).not.toContain('styles.notices');
    expect(source).not.toContain('Every address has one House district and one Senate district');
    expect(source).not.toContain('<Text style={styles.sourceText}>Source: </Text>');
    expect(source).not.toContain('https://www.leg.mn.gov/');
    expect(source).not.toContain('https://www.revisor.mn.gov/');
    expect(source).not.toContain('formatSourceDate');
    expect(source).toContain('Looking up districts');
    expect(source).not.toContain('Looking up your districts');
    expect(source).toContain('setShimmerEnabled(true)');
    expect(source).toContain('<AddressSuggestionField');
    expect(source).toContain("role: 'listbox'");
    expect(source).toContain("role: 'option'");
    expect(source).toContain('onKeyDownCapture: onChoiceListKey');
    expect(source).toMatch(/const runCoordinate[\s\S]*setChoiceClosed\(true\)/);
    expect(source).toContain(
      'Enter a house number and street name, like 350 S 5th St, Minneapolis 55415',
    );
    expect(source).not.toContain(
      'Enter a house number and street name, like 350 S 5th St, Minneapolis 55415.',
    );
    expect(source).toContain('LOCATION_ERROR_ID');
    expect(source).toContain('onOutsideMinnesota');
    expect(source).toContain("alignItems: 'flex-start'");
    expect(source).toContain('addressInputRef.current?.focus()');
    expect(source).toContain("field: 'Too many lookups'");
    expect(source).toContain("answer: 'Try again in up to 60 seconds'");
    expect(source).not.toContain("answer: 'Try again in up to 60 seconds.'");
    expect(source).toContain('disabled={lookupDisabled}');
    expect(source).toContain('disabled={locationDisabled}');
    expect(source).toContain('Try again in ${rateLimitSeconds}s');
    expect(source).not.toContain('Your Minnesota legislators will appear here.');
    expect(source).not.toContain('Matching it to Minnesota districts…');
    expect(source).not.toContain('neighborhood');
    expect(source).not.toContain('borderLeftWidth: 4');
  });

  it('gives phone member cards a definite full width for their primary action', () => {
    const source = readFileSync(
      join(__dirname, '..', '..', 'screens', 'FindMyLegislatorScreen.tsx'),
      'utf8',
    );

    expect(source).toMatch(/cards:\s*\{[^}]*alignItems: 'flex-start'/);
    expect(source).toMatch(
      /cardsMobile:\s*\{[^}]*flexDirection: 'column'[^}]*alignItems: 'stretch'[^}]*gap: 12/,
    );
    expect(source.match(/<VacantSeatCard[\s\S]*?mobile=\{isMobile\}/g)).toHaveLength(2);
  });

  it('shares matching row heights between the 2 desktop member cards only', () => {
    const source = readFileSync(
      join(__dirname, '..', '..', 'screens', 'FindMyLegislatorScreen.tsx'),
      'utf8',
    );

    expect(source).toContain("gridTemplateColumns: 'repeat(2, minmax(0, 1fr))'");
    expect(source).toContain('const alignRepresentativeSections = Boolean(');
    expect(source.match(/alignSections=\{alignRepresentativeSections\}/g)).toHaveLength(2);
  });

  it('matches the accepted result summary on desktop and phone', () => {
    const source = readFileSync(
      join(__dirname, '..', '..', 'screens', 'FindMyLegislatorScreen.tsx'),
      'utf8',
    );
    const summaryHeading = source.indexOf('Your Minnesota legislators');
    const mobileDistrictChips = source.indexOf('{isMobile &&', summaryHeading);
    const nestingSentence = source.indexOf('<Text style={styles.nesting}>', summaryHeading);

    expect(source).toContain('<View aria-hidden style={styles.foundHeaderPin}>');
    expect(source).toContain(
      'd="M12 21 C 12 21 5 14.5 5 9.5 A7 7 0 0 1 19 9.5 C 19 14.5 12 21 12 21 Z"',
    );
    expect(source).toMatch(/!isMobile \? \([\s\S]*styles\.foundHeaderPin/);
    expect(source).toMatch(/isMobile &&[\s\S]*<DistrictChips[\s\S]*mobile/);
    expect(source).toMatch(/!isMobile &&[\s\S]*<DistrictChips[\s\S]*mobile=\{false\}/);
    expect(summaryHeading).toBeLessThan(mobileDistrictChips);
    expect(mobileDistrictChips).toBeLessThan(nestingSentence);
    expect(source).toContain("backgroundColor: '#ffffff'");
    expect(source).toContain("senateDistrictChip: { borderColor: '#d8c9f7', color: '#5b30d6' }");
    expect(source).toContain("houseDistrictChip: { borderColor: '#bfeacf', color: '#0f7a45' }");
    expect(source).toContain('districtArrowMobile: { fontSize: 11 }');
  });

  it('keeps the accepted result mounted while a map-selected lookup is pending', () => {
    const source = readFileSync(
      join(__dirname, '..', '..', 'screens', 'FindMyLegislatorScreen.tsx'),
      'utf8',
    );

    expect(source).toContain(
      'const retainedMapResult = retainLastFoundResult ? lastFoundResult.current : undefined',
    );
    expect(source).toContain('const displayedResult = retainedMapResult ?? settledResult');
    expect(source).toContain("state === 'looking' && !retainedMapResult");
    expect(source).toContain('Updating legislators: showing the previous results');
    expect(source).toContain('accessibilityLabel={mapUpdateLabel}');
    expect(source).toContain('styles.mapUpdatingBadge');
  });

  it('keeps the accepted result mounted when a map-selected lookup fails', () => {
    const source = readFileSync(
      join(__dirname, '..', '..', 'screens', 'FindMyLegislatorScreen.tsx'),
      'utf8',
    );

    expect(source).toMatch(
      /const retainLastFoundResult =[\s\S]*lookup\.isPending[\s\S]*lookupError[\s\S]*clientError/,
    );
    expect(source).toContain('activeError && !retainedMapResult');
    expect(source).toContain('Couldn’t update legislators: showing the previous results');
  });

  it('keeps the reader at the same page position while lookup content appears', () => {
    const source = readFileSync(
      join(__dirname, '..', '..', 'screens', 'FindMyLegislatorScreen.tsx'),
      'utf8',
    );

    expect(source).toContain('const preserveLookupScrollStyle = isWeb');
    expect(source).toContain("overflowAnchor: 'none'");
    expect(source).toContain('style={[styles.scroll, preserveLookupScrollStyle]}');
  });

  it('keeps optional suggestion failures quiet and places progress in Find', () => {
    const source = readFileSync(
      join(__dirname, '..', '..', 'screens', 'FindMyLegislatorScreen.tsx'),
      'utf8',
    );
    expect(source).not.toContain('Finding matching addresses');
    expect(source).not.toContain('suggestionStatus ||');
    expect(source).toContain("'Finding…'");
    expect(source).not.toContain('<Text style={[styles.lookingTitle');
  });
});

// The page address may carry the matched districts and nothing else: a street
// address in a link lands in browser history, in any copied link and in the
// hosting company's request log. The typed text and result live in tab memory.
describe('Find My Legislator link districts and tab memory', () => {
  const legislator = (name: string, chamber: 'House' | 'Senate', district: string) =>
    ({ id: name, name, shortName: name, chamber, district }) as Legislator;
  const found = {
    status: 'found',
    address: '75 REV DR MARTIN LUTHER KING JR BLVD, SAINT PAUL, MN 55155',
    districtSummary: 'Senate 64, House 64A',
    legislators: [],
    houseDistrict: '64A',
    senateDistrict: '64',
    coordinate: { latitude: 44.95, longitude: -93.1 },
  } as RepresentativeLookupResult;
  function memoryStorage() {
    const values = new Map<string, string>();
    return {
      getItem: (key: string) => values.get(key) ?? null,
      setItem: (key: string, value: string) => void values.set(key, value),
      values,
    };
  }

  it('accepts only a House district and the Senate district that holds it', () => {
    expect(findMyLegislatorLinkDistricts('64A', '64')).toEqual({ house: '64A', senate: '64' });
    expect(findMyLegislatorLinkDistricts('02b', '02')).toEqual({ house: '02B', senate: '02' });
    expect(findMyLegislatorLinkDistricts('64A', '10')).toBeUndefined();
    expect(findMyLegislatorLinkDistricts('68A', '68')).toBeUndefined();
    expect(findMyLegislatorLinkDistricts('64C', '64')).toBeUndefined();
    expect(findMyLegislatorLinkDistricts('350 S 5th St', '64')).toBeUndefined();
    expect(findMyLegislatorLinkDistricts(undefined, '64')).toBeUndefined();
  });

  it('reads the districts a found result matched, never its address or point', () => {
    expect(districtsOfResult(found)).toEqual({ house: '64A', senate: '64' });
    expect(districtsOfResult({ ...found, status: 'address-choice' })).toBeUndefined();
  });

  it('remembers a found lookup per district pair in tab memory and reads it back', () => {
    const storage = memoryStorage();
    rememberFoundLookup(
      {
        house: '64A',
        senate: '64',
        address: '75 Rev Dr',
        shownAddress: found.address,
        result: found,
      },
      storage,
    );
    expect(recallFoundLookup({ house: '64A', senate: '64' }, storage)).toEqual({
      house: '64A',
      senate: '64',
      address: '75 Rev Dr',
      shownAddress: found.address,
      result: found,
    });
    expect(recallFoundLookup({ house: '10B', senate: '10' }, storage)).toBeUndefined();
  });

  it('keeps the newest lookup for a district pair and ignores unreadable memory', () => {
    const storage = memoryStorage();
    rememberFoundLookup({ house: '64A', senate: '64', address: 'first', result: found }, storage);
    rememberFoundLookup({ house: '64A', senate: '64', address: 'second', result: found }, storage);
    expect(recallFoundLookup({ house: '64A', senate: '64' }, storage)?.address).toBe('second');
    const key = [...storage.values.keys()][0];
    for (const raw of ['not json', '{"nope":1}', '[{"house":"64A","senate":"64"}]']) {
      storage.values.set(key, raw);
      expect(recallFoundLookup({ house: '64A', senate: '64' }, storage)).toBeUndefined();
    }
    const throwing = {
      getItem: () => {
        throw new Error('blocked');
      },
      setItem: () => {
        throw new Error('blocked');
      },
    };
    expect(() =>
      rememberFoundLookup({ house: '64A', senate: '64', address: 'x', result: found }, throwing),
    ).not.toThrow();
    expect(recallFoundLookup({ house: '64A', senate: '64' }, throwing)).toBeUndefined();
  });

  it('builds a district-only result from the roster without any address', () => {
    const roster = [
      legislator('Senator', 'Senate', '64'),
      legislator('Representative', 'House', '64A'),
      legislator('Neighbor', 'House', '64B'),
    ];
    const result = districtOnlyResult({ house: '64A', senate: '64' }, roster);
    expect(result).toMatchObject({
      status: 'found',
      address: '',
      houseDistrict: '64A',
      senateDistrict: '64',
      houseLegislator: { name: 'Representative' },
      senateLegislator: { name: 'Senator' },
    });
    expect(result?.coordinate).toBeUndefined();
    expect(result?.congressionalDistrict).toBeUndefined();
    // Zero-padded and plain codes name the same district.
    expect(
      districtOnlyResult({ house: '2A', senate: '2' }, [legislator('Rep', 'House', '02A')])
        ?.houseLegislator?.name,
    ).toBe('Rep');
    // A roster holding neither seat is a data gap, never 2 vacant seats.
    expect(districtOnlyResult({ house: '10B', senate: '10' }, roster)).toBeUndefined();
  });
});
