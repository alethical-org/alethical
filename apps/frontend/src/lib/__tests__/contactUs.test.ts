import { afterEach, describe, expect, it } from 'vitest';

import {
  CONTACT_FIELD_ORDER,
  contactFormReducer,
  contactPrefillValues,
  correctionContactValues,
  createContactDraft,
  initialContactFormState,
  positionOpening,
  validateContactForm,
} from '../contactUs';
import { contactRecordIds } from '../contactPurposes';
import { pathForRoute } from '../../navigation/webRoutes';

it('uses trusted hosting copy without filling personal information or accepting query text', () => {
  expect(contactPrefillValues(undefined, 'host-debate')).toEqual({
    name: '',
    email: '',
    phone: '',
    subject: 'Host a debate',
    message: 'I’d like Alethical to host a debate in my community.\n\nCommunity:\n',
  });
  expect(contactPrefillValues(undefined, 'arbitrary message')).toEqual(
    initialContactFormState.values,
  );
});

it('starts an Alethical.AI inquiry with editable trusted words and nothing personal', () => {
  expect(contactPrefillValues(undefined, 'alethical-ai')).toEqual({
    name: '',
    email: '',
    phone: '',
    subject: 'Alethical.AI inquiry',
    message: 'What would you like to research or try with Alethical.AI?\n\n',
  });
  const draft = createContactDraft(undefined, 'alethical-ai');
  draft.dispatch({ type: 'change', field: 'subject', value: '' });
  draft.dispatch({ type: 'change', field: 'message', value: 'My own words' });
  draft.prefill(undefined, 'alethical-ai');
  expect(draft.getSnapshot().values.subject).toBe('');
  expect(draft.getSnapshot().values.message).toBe('My own words');
  expect(contactPrefillValues(undefined, 'alethical-ai-extra')).toEqual(
    initialContactFormState.values,
  );
});

it('keeps existing and deliberately cleared draft fields across contact purposes', () => {
  const draft = createContactDraft(undefined, 'host-debate');
  draft.dispatch({ type: 'change', field: 'subject', value: '' });
  draft.dispatch({ type: 'change', field: 'message', value: 'My community request' });
  draft.prefill(PUBLISHED_PIECE_INDEX[0].slug);
  draft.prefill(undefined, 'host-debate');
  expect(draft.getSnapshot().values.subject).toBe('');
  expect(draft.getSnapshot().values.message).toBe('My community request');
  const correction = createContactDraft(
    PUBLISHED_PIECE_INDEX[0].articleId ?? PUBLISHED_PIECE_INDEX[0].slug,
  );
  const original = correction.getSnapshot().values;
  correction.prefill(undefined, 'host-debate');
  expect(correction.getSnapshot().values).toEqual(original);
});

import { PUBLISHED_PIECE_INDEX, piecePath, type PieceIndexEntry } from '../researchIndex';
import { ARTICLE_AI_NOTE, ARTICLE_SOURCE_NOTE, articleDisclosureRuns } from '../articleDisclosure';
import { EVENT_INDEX } from '../eventsIndex';

const originalPieces = [...PUBLISHED_PIECE_INDEX];
afterEach(() => PUBLISHED_PIECE_INDEX.splice(0, PUBLISHED_PIECE_INDEX.length, ...originalPieces));

const filled = {
  name: 'Ada Lovelace',
  email: 'ada@example.com',
  phone: '612-555-0199',
  subject: 'A correction',
  message: 'Please check the source link.',
};

describe('Contact us form rules', () => {
  it('keeps the accepted field order', () => {
    expect(CONTACT_FIELD_ORDER).toEqual(['name', 'email', 'phone', 'subject', 'message']);
  });

  it('shows the approved inline messages only after submit', () => {
    expect(initialContactFormState.errors).toEqual({});
    expect(validateContactForm(initialContactFormState.values)).toEqual({
      email: 'Enter an email address so we can reply',
      subject: 'Add a subject',
      message: 'Write your message',
    });
  });

  it('treats a malformed email as the missing reply path', () => {
    expect(validateContactForm({ ...filled, email: 'ada at example dot com' })).toEqual({
      email: 'Enter an email address so we can reply',
    });
  });

  it('never loses what the reader typed after delivery fails', () => {
    const ready = { ...initialContactFormState, values: filled };
    const sending = contactFormReducer(ready, { type: 'submit' });
    const failed = contactFormReducer(sending, { type: 'failed' });

    expect(sending.status).toBe('sending');
    expect(failed.status).toBe('editing');
    expect(failed.sendFailed).toBe(true);
    expect(failed.values).toEqual(filled);
  });

  it('replaces a successful form, then starts a clean message', () => {
    const ready = { ...initialContactFormState, values: filled };
    const sent = contactFormReducer(contactFormReducer(ready, { type: 'submit' }), {
      type: 'sent',
    });
    const reset = contactFormReducer(sent, { type: 'reset' });

    expect(sent.status).toBe('sent');
    expect(reset).toEqual(initialContactFormState);
  });
});

describe('article correction links', () => {
  it('opens a correction message for the published event', () => {
    const values = correctionContactValues(EVENT_INDEX[0].articleId);
    expect(values.subject).toBe(`Possible correction: ${EVENT_INDEX[0].title}`);
    expect(values.message).toContain('https://alethical.com/blog/events/forward-debate-2026');
  });
  it('resolves the approved title and canonical address from a published legacy slug', () => {
    const piece = { ...PUBLISHED_PIECE_INDEX[0], articleId: undefined, slug: 'legacy-slug' };
    PUBLISHED_PIECE_INDEX.push(piece);
    expect(correctionContactValues(piece.slug)).toEqual({
      name: '',
      email: '',
      phone: '',
      subject: `Possible correction: ${piece.title}`,
      message: `I’d like to report a possible error in this article:\nhttps://alethical.com${piecePath(piece)}\n\nWhat may be wrong:\n`,
    });
  });

  it('uses a stable article identity rather than a replaceable slug when available', () => {
    PUBLISHED_PIECE_INDEX.push({
      ...PUBLISHED_PIECE_INDEX[0],
      articleId: 'stable-article',
      slug: 'renamed-article',
    });
    expect(correctionContactValues('stable-article').subject).toContain('Possible correction:');
    expect(correctionContactValues('renamed-article')).toEqual(initialContactFormState.values);
  });

  it.each([
    undefined,
    '',
    'unknown',
    'unpublished-private-post',
    '/private/draft',
    'http://127.0.0.1:8766/',
    'https://evil.example/article',
  ])('leaves the form blank for an absent, unknown or private identity: %s', (identity) => {
    expect(correctionContactValues(identity)).toEqual(initialContactFormState.values);
  });

  it('rejects an ambiguous identity rather than choosing the wrong article', () => {
    PUBLISHED_PIECE_INDEX.push({ ...PUBLISHED_PIECE_INDEX[0] });
    expect(
      correctionContactValues(PUBLISHED_PIECE_INDEX[0].articleId ?? PUBLISHED_PIECE_INDEX[0].slug),
    ).toEqual(initialContactFormState.values);
  });

  it('keeps a long title complete in the message and never exceeds either field limit', () => {
    const piece: PieceIndexEntry = {
      ...PUBLISHED_PIECE_INDEX[0],
      articleId: 'long-title',
      title: 'Long title '.repeat(30),
    };
    PUBLISHED_PIECE_INDEX.push(piece);
    const values = correctionContactValues('long-title');
    expect(values.subject).toBe('Possible correction');
    expect(values.message).toContain(piece.title);
    expect(validateContactForm({ ...values, email: 'reader@example.com' })).toEqual({});
    piece.title = 'x'.repeat(5000);
    expect(correctionContactValues('long-title')).toEqual(initialContactFormState.values);
  });

  it('enforces the subject and message limits on submission without clipping input', () => {
    expect(
      validateContactForm({ ...filled, subject: 'x'.repeat(201), message: 'y'.repeat(5001) }),
    ).toEqual({
      subject: 'Keep your subject to 200 characters or fewer',
      message: 'Keep your message to 5000 characters or fewer',
    });
  });

  it('adds only encoded identity to the shared note link and leaves ordinary links plain', () => {
    for (const text of [ARTICLE_AI_NOTE, ARTICLE_SOURCE_NOTE]) {
      expect(articleDisclosureRuns(text)[1]).toEqual({
        kind: 'internalLink',
        text: 'Contact us',
        href: '/about/contact',
      });
      expect(articleDisclosureRuns(text, 'article & title')[1]).toEqual({
        kind: 'internalLink',
        text: 'Contact us',
        href: '/about/contact?article=article%20%26%20title',
      });
      expect(
        articleDisclosureRuns(text, 'stable')
          .map((run) => run.text)
          .join(''),
      ).toBe(text);
    }
  });

  it('keeps a pending draft and retry identity in memory when the screen unsubscribes', () => {
    const draft = createContactDraft(PUBLISHED_PIECE_INDEX[0].slug);
    let notifications = 0;
    const unsubscribe = draft.subscribe(() => notifications++);
    draft.dispatch({ type: 'change', field: 'message', value: 'My own words' });
    draft.requestId = 'same-retry-id';
    draft.dispatch({ type: 'submit' });
    unsubscribe();
    draft.dispatch({ type: 'failed' });
    expect(notifications).toBe(2);
    expect(draft.getSnapshot().values.message).toBe('My own words');
    expect(draft.getSnapshot().sendFailed).toBe(true);
    expect(draft.requestId).toBe('same-retry-id');
  });

  it('fills account email independently from article text and protects reader changes', () => {
    const draft = createContactDraft();
    draft.setAccount({ id: 'account-a', email: 'account-a@example.test' });
    draft.prefill(PUBLISHED_PIECE_INDEX[0].articleId ?? PUBLISHED_PIECE_INDEX[0].slug);
    expect(draft.getSnapshot().values.email).toBe('account-a@example.test');
    expect(draft.getSnapshot().values.subject).toContain('Possible correction:');

    draft.dispatch({ type: 'change', field: 'email', value: '' });
    draft.setAccount({ id: 'account-a', email: 'account-a@example.test' });
    expect(draft.getSnapshot().values.email).toBe('');
  });

  it('removes a missing-email message when the account fills the email', () => {
    const draft = createContactDraft();
    draft.dispatch({
      type: 'validate',
      errors: validateContactForm(initialContactFormState.values),
    });
    expect(draft.getSnapshot().errors.email).toBe('Enter an email address so we can reply');

    draft.setAccount({ id: 'account-a', email: 'account-a@example.test' });
    expect(draft.getSnapshot().values.email).toBe('account-a@example.test');
    expect(draft.getSnapshot().errors.email).toBeUndefined();
  });

  it('removes a previous account default and restores the current default on reset', () => {
    const draft = createContactDraft();
    draft.setAccount({ id: 'account-a', email: 'account-a@example.test' });
    expect(draft.hasDraft()).toBe(false);
    draft.setAccount({ id: 'account-b', email: 'account-b@example.test' });
    expect(draft.getSnapshot().values.email).toBe('account-b@example.test');
    draft.setAccount(null);
    expect(draft.getSnapshot().values.email).toBe('');

    draft.setAccount({ id: 'account-b', email: 'account-b@example.test' });
    draft.dispatch({ type: 'change', field: 'email', value: 'reader@example.test' });
    expect(draft.hasDraft()).toBe(true);
    draft.dispatch({ type: 'reset' });
    expect(draft.getSnapshot().values).toEqual({
      ...initialContactFormState.values,
      email: 'account-b@example.test',
    });
    expect(draft.hasDraft()).toBe(false);
  });
});

// A confirmed identity change is a privacy boundary for every field, not only auto email.
it.each([null, { id: 'account-b', email: 'b@example.test' }])(
  'clears all private draft state on account boundary %j',
  (next) => {
    const draft = createContactDraft();
    draft.setAccount({ id: 'account-a', email: 'a@example.test' });
    for (const field of ['name', 'email', 'phone', 'subject', 'message'] as const)
      draft.dispatch({ type: 'change', field, value: 'private-a' });
    draft.dispatch({ type: 'validate', errors: { email: 'private error' } });
    draft.requestId = 'a-request';
    draft.dispatch({ type: 'submit' });
    draft.setAccount(undefined);
    expect(draft.requestId).toBe('a-request');
    draft.setAccount(next);
    expect(draft.getSnapshot()).toEqual({
      ...initialContactFormState,
      values: { ...initialContactFormState.values, email: next?.email ?? '' },
    });
    expect(draft.requestId).toBeNull();
    draft.setAccount({ id: 'account-a', email: 'a@example.test' });
    expect(draft.getSnapshot().values.message).toBe('');
  },
);

describe('profile contact purposes', () => {
  const legislator = {
    titleName: 'Representative Example Member A',
    path: '/legislators/example-member-a',
  };
  const longBody =
    'Rural hospitals need a steady state payment so emergency rooms stay open through the winter months and beyond.';
  const position = { body: longBody, issue: 'Health care', publishedAt: '2026-10-20T15:00:00Z' };

  it('starts a legislator’s request with editable words naming their profile', () => {
    expect(contactPrefillValues(undefined, 'legislator-profile', legislator)).toEqual({
      ...initialContactFormState.values,
      subject: 'Claim or update Representative Example Member A’s profile',
      message:
        'I’m writing from Representative Example Member A’s official legislative email address about this profile: https://alethical.com/legislators/example-member-a. I’d like to:',
    });
    // Until the profile is read, or when it cannot be, the form stays blank.
    expect(contactPrefillValues(undefined, 'legislator-profile')).toEqual(
      initialContactFormState.values,
    );
  });

  it('starts a report naming the position, its issue and its published date', () => {
    expect(contactPrefillValues(undefined, 'report-position', { ...legislator, position })).toEqual(
      {
        ...initialContactFormState.values,
        subject: 'Report a position on Representative Example Member A’s profile',
        message:
          'I’m reporting this position on Representative Example Member A’s profile (https://alethical.com/legislators/example-member-a): “Rural hospitals need a steady state payment so emergency rooms stay open through…” under Health care, published October 20, 2026. What’s wrong: ',
      },
    );
  });

  it('cuts the opening words at a word near 80 characters and keeps a short position whole', () => {
    const opening = positionOpening(longBody);
    expect(opening).toBe(
      'Rural hospitals need a steady state payment so emergency rooms stay open through…',
    );
    expect(opening.length - 1).toBeLessThanOrEqual(80);
    expect(longBody.startsWith(opening.slice(0, -1))).toBe(true);
    expect(positionOpening('Fund rural hospitals.')).toBe('Fund rural hospitals.');
    expect(positionOpening('  Fund\n rural   hospitals. ')).toBe('Fund rural hospitals.');
  });

  it('leaves a report blank when the profile or the position cannot be read', () => {
    const blank = initialContactFormState.values;
    expect(contactPrefillValues(undefined, 'report-position')).toEqual(blank);
    expect(
      contactPrefillValues(undefined, 'report-position', { ...legislator, position: null }),
    ).toEqual(blank);
    expect(contactPrefillValues(undefined, 'report-position', legislator)).toEqual(blank);
    expect(
      contactPrefillValues(undefined, 'report-position', {
        ...legislator,
        position: { ...position, publishedAt: null },
      }),
    ).toEqual(blank);
  });

  it('never overwrites an unfinished message, keeps text after a failed send and the account email', () => {
    const draft = createContactDraft();
    draft.setAccount({ id: 'account-a', email: 'account-a@example.test' });
    draft.prefill(undefined, 'report-position', { ...legislator, position });
    expect(draft.getSnapshot().values.subject).toBe(
      'Report a position on Representative Example Member A’s profile',
    );
    expect(draft.getSnapshot().values.email).toBe('account-a@example.test');
    draft.dispatch({ type: 'change', field: 'message', value: 'My own words' });
    draft.dispatch({ type: 'submit' });
    draft.dispatch({ type: 'failed' });
    // A new purpose, or the same one read again, leaves the reader's words alone.
    draft.prefill(undefined, 'legislator-profile', legislator);
    draft.prefill(undefined, 'report-position', { ...legislator, position });
    expect(draft.getSnapshot().values.message).toBe('My own words');
    expect(draft.getSnapshot().values.subject).toBe(
      'Report a position on Representative Example Member A’s profile',
    );
    expect(draft.getSnapshot().values.email).toBe('account-a@example.test');
  });

  it('starts a paid ad request naming the profile or the bill page', () => {
    expect(contactPrefillValues(undefined, 'profile-ad', legislator)).toEqual({
      ...initialContactFormState.values,
      subject: 'Paid ad on Representative Example Member A’s profile',
      message:
        'I’d like to place a paid ad on Representative Example Member A’s profile: https://alethical.com/legislators/example-member-a.',
    });
    expect(
      contactPrefillValues(undefined, 'bill-ad', {
        titleName: 'HF 5162',
        path: '/bills/94-2026-HF5162',
      }),
    ).toEqual({
      ...initialContactFormState.values,
      subject: 'Paid ad on HF 5162',
      message:
        'I’d like to place a paid ad on the HF 5162 page: https://alethical.com/bills/94-2026-HF5162.',
    });
    // Until the record is read, or when it cannot be, the form stays blank.
    expect(contactPrefillValues(undefined, 'profile-ad')).toEqual(initialContactFormState.values);
    expect(contactPrefillValues(undefined, 'bill-ad')).toEqual(initialContactFormState.values);
  });

  it('swaps in another action’s words only while Subject and Message are untouched', () => {
    const bill = { titleName: 'HF 5162', path: '/bills/94-2026-HF5162' };
    const draft = createContactDraft(undefined, 'bill-ad', bill, 'bill-ad|94-2026-HF5162');
    expect(draft.getSnapshot().values.subject).toBe('Paid ad on HF 5162');
    // Opened again from a profile's action, with nothing written: the new words replace
    // the old ones, blank first while the profile is read.
    draft.prefill(undefined, 'profile-ad', undefined, 'profile-ad|example-member-a');
    expect(draft.getSnapshot().values.subject).toBe('');
    draft.prefill(undefined, 'profile-ad', legislator, 'profile-ad|example-member-a');
    expect(draft.getSnapshot().values.subject).toBe(
      'Paid ad on Representative Example Member A’s profile',
    );
    // A cleared Subject stays cleared, and written words stay, whatever opens next.
    draft.dispatch({ type: 'change', field: 'subject', value: '' });
    draft.dispatch({ type: 'change', field: 'name', value: 'Sam Reader' });
    draft.prefill(undefined, 'bill-ad', bill, 'bill-ad|94-2026-HF5162');
    expect(draft.getSnapshot().values.subject).toBe('');
    expect(draft.getSnapshot().values.message).toBe(
      'I’d like to place a paid ad on Representative Example Member A’s profile: https://alethical.com/legislators/example-member-a.',
    );
    expect(draft.getSnapshot().values.name).toBe('Sam Reader');
    // Name and Phone never start filled.
    const fresh = createContactDraft(undefined, 'bill-ad', bill, 'bill-ad|94-2026-HF5162');
    expect(fresh.getSnapshot().values.name).toBe('');
    expect(fresh.getSnapshot().values.phone).toBe('');
  });

  it('carries a paid ad request’s purpose and record id, and drops anything else', () => {
    expect(
      pathForRoute({ name: 'ContactUs', params: { purpose: 'bill-ad', bill: '94-2026-HF5162' } }),
    ).toBe('/about/contact?purpose=bill-ad&bill=94-2026-HF5162');
    expect(
      pathForRoute({
        name: 'ContactUs',
        params: { purpose: 'profile-ad', candidate: 'naomi-brekke' },
      }),
    ).toBe('/about/contact?purpose=profile-ad&candidate=naomi-brekke');
    const ids: Record<string, string> = { bill: '94-2026-HF5162', legislator: 'example-member-a' };
    expect(contactRecordIds('bill-ad', (name) => ids[name])).toEqual({ bill: '94-2026-HF5162' });
    expect(contactRecordIds('profile-ad', (name) => ids[name])).toEqual({
      legislator: 'example-member-a',
    });
    expect(
      contactRecordIds('profile-ad', (name) => (name === 'candidate' ? 'naomi-brekke' : undefined)),
    ).toEqual({
      candidate: 'naomi-brekke',
    });
    // A bill id on a profile purpose, or words in place of an id, never travel.
    expect(contactRecordIds('profile-ad', (name) => (name === 'bill' ? 'x' : undefined))).toEqual(
      {},
    );
    expect(contactRecordIds('bill-ad', () => 'HF 5162 <b>')).toEqual({});
    expect(contactRecordIds('host-debate', (name) => ids[name])).toEqual({});
  });

  it('carries only the trusted purpose and public record ids in the address', () => {
    const candidate = 'a'.repeat(64);
    expect(
      pathForRoute({
        name: 'ContactUs',
        params: { purpose: 'report-position', candidate, position: 'pos-1' },
      }),
    ).toBe(`/about/contact?purpose=report-position&candidate=${candidate}&position=pos-1`);
    const ids: Record<string, string> = { legislator: 'example-member-a', position: 'pos-1' };
    expect(contactRecordIds('report-position', (name) => ids[name])).toEqual(ids);
    // Words, a missing position, or ids on another purpose are dropped.
    expect(
      contactRecordIds('report-position', (name) => (name === 'legislator' ? 'x' : 'a b')),
    ).toEqual({});
    expect(contactRecordIds('correction', () => 'example-member-a')).toEqual({});
    expect(contactRecordIds('legislator-profile', () => 'Representative <b>')).toEqual({});
  });
});
