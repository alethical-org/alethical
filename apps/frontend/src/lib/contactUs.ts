import type { PageSnapshot } from './pageSnapshot';
import { PUBLISHED_PIECE_INDEX, piecePath } from './researchIndex';
import { PUBLISHED_EVENT_INDEX } from './eventsIndex';
import { SOCIAL_ACCOUNTS } from './socialLinks';
import { contactPurpose, type ContactPurpose } from './contactPurposes';
import { profileContentDate } from './profileContent';

export const CONTACT_PAGE_HEADING = 'Contact us';
export const CONTACT_PAGE_SUBTITLE =
  "Questions about a bill, corrections to something we've published, or anything else";
export const CONTACT_EMAIL = 'ask@alethical.com';
export const CONTACT_SOCIALS = SOCIAL_ACCOUNTS;

export function contactPageSnapshot(): PageSnapshot {
  return {
    heading: CONTACT_PAGE_HEADING,
    subheading: CONTACT_PAGE_SUBTITLE,
    bodyHeading: '',
    body: [],
    facts: [],
    bodyIsList: false,
    links: [
      { label: CONTACT_EMAIL, href: `mailto:${CONTACT_EMAIL}` },
      ...CONTACT_SOCIALS.flatMap((social) =>
        social.url ? [{ label: social.label, href: social.url }] : [],
      ),
    ],
  };
}

export const CONTACT_FIELD_ORDER = ['name', 'email', 'phone', 'subject', 'message'] as const;

export type ContactField = (typeof CONTACT_FIELD_ORDER)[number];
export type ContactValues = Record<ContactField, string>;
export type ContactErrors = Partial<Record<ContactField, string>>;
export type ContactAccountEmail = { id: string; email: string };

export type ContactFormState = {
  values: ContactValues;
  errors: ContactErrors;
  status: 'editing' | 'sending' | 'sent';
  sendFailed: boolean;
};

export const initialContactFormState: ContactFormState = {
  values: { name: '', email: '', phone: '', subject: '', message: '' },
  errors: {},
  status: 'editing',
  sendFailed: false,
};

/** A query carries an identity only. Titles and addresses come from the public registry. */
export function correctionContactValues(article?: string): ContactValues {
  const blank = { ...initialContactFormState.values };
  if (!article) return blank;
  const published = [
    ...PUBLISHED_PIECE_INDEX.map((piece) => ({ ...piece, path: piecePath(piece) })),
    ...PUBLISHED_EVENT_INDEX.map((event) => ({ ...event, path: `/blog/events/${event.slug}` })),
  ];
  const matches = published.filter((piece) => (piece.articleId ?? piece.slug) === article);
  if (matches.length !== 1) return blank;
  const piece = matches[0];
  const subject = `Possible correction: ${piece.title}`;
  const longTitle = subject.length > 200;
  const message = `I’d like to report a possible error in this article:\n${longTitle ? `${piece.title}\n` : ''}https://alethical.com${piece.path}\n\nWhat may be wrong:\n`;
  // Do not silently clip a title, URL or the reader's message to fit the API.
  if (message.length > 5000) return blank;
  return { ...blank, subject: longTitle ? 'Possible correction' : subject, message };
}

/** The purposes whose words name a record the form reads after it opens. */
type RecordPurpose = 'legislator-profile' | 'report-position' | 'profile-ad' | 'bill-ad';

/** Only known purposes choose trusted local copy; query text never becomes form content. */
const PURPOSE_PREFILL: Record<
  Exclude<ContactPurpose, RecordPurpose>,
  Pick<ContactValues, 'subject' | 'message'>
> = {
  'host-debate': {
    subject: 'Host a debate',
    message: 'I’d like Alethical to host a debate in my community.\n\nCommunity:\n',
  },
  correction: {
    subject: 'Possible correction',
    message: 'Where I saw it:\n\nWhat may be wrong:\n',
  },
  'alethical-ai': {
    subject: 'Alethical.AI inquiry',
    message: 'What would you like to research or try with Alethical.AI?\n\n',
  },
};

/**
 * The page a record purpose names, as the form reads it from the public record: the
 * name that page prints (a profile's title name, or a bill's number such as
 * "HF 5162") and its address. For `report-position` it also holds the position, or
 * null when that position could not be read. The form's Back link uses the same
 * name and address when there is no earlier page to return to.
 */
export type ContactProfile = {
  titleName: string;
  path: string;
  position?: { body: string; issue: string; publishedAt: string | null } | null;
};

/** A legislator's office asking to claim or update the profile, from the profile's card. */
export function legislatorProfileContactValues(
  profile: ContactProfile,
): Pick<ContactValues, 'subject' | 'message'> {
  return {
    subject: `Claim or update ${profile.titleName}’s profile`,
    message: `I’m writing from ${profile.titleName}’s official legislative email address about this profile: https://alethical.com${profile.path}. I’d like to:`,
  };
}

/** Anyone asking to place a paid ad on a legislator or candidate profile. */
export function profileAdContactValues(
  profile: ContactProfile,
): Pick<ContactValues, 'subject' | 'message'> {
  return {
    subject: `Paid ad on ${profile.titleName}’s profile`,
    message: `I’d like to place a paid ad on ${profile.titleName}’s profile: https://alethical.com${profile.path}.`,
  };
}

/** Anyone asking to place a paid ad on a bill page; `titleName` is the bill's number. */
export function billAdContactValues(
  bill: ContactProfile,
): Pick<ContactValues, 'subject' | 'message'> {
  return {
    subject: `Paid ad on ${bill.titleName}`,
    message: `I’d like to place a paid ad on the ${bill.titleName} page: https://alethical.com${bill.path}.`,
  };
}

/** A position's opening words: all of it when short, else cut at a word near 80 characters. */
export function positionOpening(body: string, limit = 80): string {
  const text = body.replace(/\s+/g, ' ').trim();
  if (text.length <= limit) return text;
  const cut = text.lastIndexOf(' ', limit);
  return `${text.slice(0, cut > 0 ? cut : limit).replace(/[\s,;:.]+$/, '')}…`;
}

/** A reader reporting 1 published position, from that position's Report this. */
export function reportPositionContactValues(
  profile: ContactProfile,
): Pick<ContactValues, 'subject' | 'message'> | null {
  const position = profile.position;
  const published = profileContentDate(position?.publishedAt);
  if (!position || !position.body.trim() || !position.issue.trim() || !published) return null;
  const opening = positionOpening(position.body);
  return {
    subject: `Report a position on ${profile.titleName}’s profile`,
    message: `I’m reporting this position on ${profile.titleName}’s profile (https://alethical.com${profile.path}): “${opening}” under ${position.issue.trim()}, published ${published}. What’s wrong: `,
  };
}

export function contactPrefillValues(
  article?: string,
  purpose?: string,
  profile?: ContactProfile,
): ContactValues {
  const known = contactPurpose(purpose);
  const blank = { ...initialContactFormState.values };
  // The records are read after the form opens. Until they arrive, or when they cannot
  // be read, the fields stay blank rather than guess.
  if (known === 'legislator-profile')
    return profile ? { ...blank, ...legislatorProfileContactValues(profile) } : blank;
  if (known === 'profile-ad')
    return profile ? { ...blank, ...profileAdContactValues(profile) } : blank;
  if (known === 'bill-ad') return profile ? { ...blank, ...billAdContactValues(profile) } : blank;
  if (known === 'report-position') {
    const words = profile ? reportPositionContactValues(profile) : null;
    return words ? { ...blank, ...words } : blank;
  }
  if (known) return { ...blank, ...PURPOSE_PREFILL[known] };
  return purpose ? blank : correctionContactValues(article);
}

/**
 * One in-memory draft survives screen unmounts and pending sends. Nothing is
 * written to browser storage; closing/reloading the app discards the draft.
 */
export function createContactDraft(
  article?: string,
  purpose?: string,
  profile?: ContactProfile,
  context?: string,
) {
  let state: ContactFormState = {
    ...initialContactFormState,
    values: contactPrefillValues(article, purpose, profile),
  };
  // Which action's words the form holds, so another action's words can replace them
  // while the reader has not written in Subject or Message.
  let prefillContext = context;
  let currentAccount: ContactAccountEmail | null = null;
  let automaticEmailAccountId: string | null = null;
  let accountGeneration = 0;
  const editedFields = new Set<ContactField>();
  const listeners = new Set<() => void>();
  const notify = () => listeners.forEach((listener) => listener());
  const draft = {
    requestId: null as string | null,
    getSnapshot: () => state,
    getAccountGeneration: () => accountGeneration,
    hasDraft() {
      return CONTACT_FIELD_ORDER.some(
        (field) => state.values[field].length > 0 && (field !== 'email' || editedFields.has(field)),
      );
    },
    subscribe(listener: () => void) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    prefill(article?: string, purpose?: string, profile?: ContactProfile, context?: string) {
      const values = contactPrefillValues(article, purpose, profile);
      if (state.status !== 'editing' || editedFields.has('subject') || editedFields.has('message'))
        return;
      if (context !== undefined && context !== prefillContext) {
        // Opened from another action with nothing written in Subject or Message: that
        // action's words (or a blank start, until its record is read) replace the old ones.
        prefillContext = context;
        if (state.values.subject === values.subject && state.values.message === values.message)
          return;
        state = {
          ...state,
          values: { ...state.values, subject: values.subject, message: values.message },
        };
        notify();
        return;
      }
      const additions = (['subject', 'message'] as const).filter(
        (field) => !state.values[field] && values[field],
      );
      if (additions.length === 0) return;
      state = {
        ...state,
        values: {
          ...state.values,
          ...Object.fromEntries(additions.map((field) => [field, values[field]])),
        },
      };
      notify();
    },
    setAccount(account: ContactAccountEmail | null | undefined) {
      // Undefined means account loading is unfinished, so it must not change the form.
      if (account === undefined) return;
      const nextAccount = account?.email ? account : null;
      const boundary = currentAccount !== null && currentAccount.id !== nextAccount?.id;
      currentAccount = nextAccount;
      if (boundary) {
        accountGeneration += 1;
        state = { ...initialContactFormState, values: { ...initialContactFormState.values } };
        editedFields.clear();
        automaticEmailAccountId = null;
        draft.requestId = null;
      }
      if (editedFields.has('email')) return;
      const email = currentAccount?.email ?? '';
      const accountId = currentAccount?.id ?? null;
      if (state.values.email === email && automaticEmailAccountId === accountId) {
        if (boundary) notify();
        return;
      }
      const errors = { ...state.errors };
      delete errors.email;
      state = { ...state, values: { ...state.values, email }, errors };
      automaticEmailAccountId = accountId;
      draft.requestId = null;
      notify();
    },
    dispatch(action: ContactFormAction) {
      if (action.type === 'change') {
        editedFields.add(action.field);
        if (action.field === 'email') automaticEmailAccountId = null;
      }
      if (action.type === 'reset') {
        editedFields.clear();
        automaticEmailAccountId = currentAccount?.id ?? null;
      }
      state = contactFormReducer(state, action);
      if (action.type === 'reset' && currentAccount) {
        state = { ...state, values: { ...state.values, email: currentAccount.email } };
      }
      notify();
    },
  };
  return draft;
}

export function validateContactForm(values: ContactValues): ContactErrors {
  const errors: ContactErrors = {};
  if (!/^\S+@\S+\.\S+$/.test(values.email.trim())) {
    errors.email = 'Enter an email address so we can reply';
  }
  if (!values.subject.trim()) {
    errors.subject = 'Add a subject';
  } else if (values.subject.length > 200) {
    errors.subject = 'Keep your subject to 200 characters or fewer';
  }
  if (!values.message.trim()) {
    errors.message = 'Write your message';
  } else if (values.message.length > 5000) {
    errors.message = 'Keep your message to 5000 characters or fewer';
  }
  return errors;
}

type ContactFormAction =
  | { type: 'change'; field: ContactField; value: string }
  | { type: 'validate'; errors: ContactErrors }
  | { type: 'submit' }
  | { type: 'failed' }
  | { type: 'sent' }
  | { type: 'reset' };

export function contactFormReducer(
  state: ContactFormState,
  action: ContactFormAction,
): ContactFormState {
  switch (action.type) {
    case 'change': {
      const errors = { ...state.errors };
      delete errors[action.field];
      return {
        ...state,
        values: { ...state.values, [action.field]: action.value },
        errors,
        sendFailed: false,
      };
    }
    case 'validate':
      return { ...state, errors: action.errors, sendFailed: false };
    case 'submit':
      return { ...state, status: 'sending', errors: {}, sendFailed: false };
    case 'failed':
      return { ...state, status: 'editing', sendFailed: true };
    case 'sent':
      return { ...state, status: 'sent', errors: {}, sendFailed: false };
    case 'reset':
      return initialContactFormState;
  }
}
