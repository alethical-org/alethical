import type { ContactPurpose, ContactRecordIds } from '../lib/contactPurposes';
import { CompositeScreenProps, NavigatorScreenParams } from '@react-navigation/native';
import { BottomTabScreenProps } from '@react-navigation/bottom-tabs';
import { NativeStackScreenProps } from '@react-navigation/native-stack';

import type { HomeLocationFailure } from '../lib/homeLegislatorFinder';

export type RootStackParamList = {
  Tabs: NavigatorScreenParams<MainTabParamList>;
  Ask: {
    q?: string;
    sort?: string;
    billId?: string;
    legislatorId?: string;
    /** Position of a public question in this bill's saved suggestion list. */
    suggestionIndex?: number;
  };
  // Filter state lives in the URL query (issue #135) so a filtered Search Bills
  // view is shareable / bookmarkable / reload-safe. All optional; absent = default.
  Bills:
    | {
        q?: string;
        topic?: string;
        scope?: 'legislature';
        chamber?: string;
        status?: string;
        session?: string;
        issue?: string;
        omnibus?: string;
        sort?: string;
        page?: string;
      }
    | undefined;
  Legislators:
    | {
        roster?: 'incoming' | 'past';
        /** The Campaign finance and lobbying route opens a chosen member on Campaign money. */
        tab?: 'money';
        q?: string;
        chamber?: string;
        party?: string;
        session?: string;
        page?: string;
      }
    | undefined;
  BillDetail: {
    billId: string;
    // 'fulltext' is the retired name for 'text', still accepted so links shared
    // before the Bill Text tab was renamed keep resolving (BillDetailWebScreen's
    // LEGACY_TAB_PARAMS maps it).
    tab?: 'summary' | 'actions' | 'votes' | 'text' | 'versions' | 'fulltext';
    // Backward compatibility for old sign-in return links. New Track requests
    // return to their exact source page and no longer create this parameter.
    track?: boolean;
  };
  // `tab` is absent for the profile a reader lands on and only ever carries
  // 'money', so the ordinary URL stays /legislators/<slug> with no query string.
  // `year` rides in the URL for the same reason the tab does: a figure someone
  // sends to somebody else has to arrive showing the year they were looking at
  // (grounded-answers.md rule 5, "Anything linked to must be URL-addressable").
  LegislatorProfile: {
    legislatorId: string;
    tab?: 'money';
    year?: string;
    contributionDetails?: string;
  };
  // Only the matched districts ride in the URL query, so a shared or reopened
  // link shows those districts' legislators (grounded-answers.md rule 5). A
  // street address never does: the home page's Find field hands it over in
  // memory, and the tab's own memory restores it on reload, Back and Forward.
  FindMyLegislator:
    | {
        /** In-memory handoff, or an old `?address=` link read once. Never serialized. */
        address?: string;
        /** Matched House district, such as `64A`. Serialized as `?house=`. */
        house?: string;
        /** The Senate district that holds it, such as `64`. Serialized as `?senate=`. */
        senate?: string;
        /** One-time homepage lookup request. webRoutes deliberately never serializes it. */
        lookupAddress?: boolean;
        /** One-time homepage handoff. webRoutes deliberately never serializes it. */
        coordinate?: { latitude: number; longitude: number };
        /** One-time browser refusal/unavailability handoff, also never serialized. */
        locationFailure?: HomeLocationFailure;
      }
    | undefined;
  // Candidate addresses stay in memory, never in route parameters or URLs.
  Candidates: undefined;
  CandidateFeatures: { candidateId?: string } | undefined;
  CandidateProfile: { candidateId: string };
  CandidateClaim: { candidateId: string };
  CandidateManage: { candidateId: string };
  PersonOverview: { personId: string; fromCandidateId?: string; fromLegislatorSlug?: string };
  AdminCandidateClaims:
    { candidateId?: string; claimId?: string; fromProfile?: boolean } | undefined;
  // Campaign money section (campaign money IA handoff, Aug 2026). All public —
  // the section has no sign-in gate.
  MoneyLanding: undefined;
  EmailPreferences: undefined;
  Unsubscribe: undefined;
  CommentEmails: undefined;
  LobbyingLanding: { q?: string } | undefined;
  LobbyingPrincipals: { q?: string; page?: string; year?: string; sort?: string } | undefined;
  LobbyingLobbyists: { q?: string; page?: string; year?: string; sort?: string } | undefined;
  LobbyingPrincipal: { slug: string; year?: string };
  LobbyingLobbyist: { slug: string; year?: string };
  Read: undefined;
  ReadResearch: { page?: string; post?: string } | undefined;
  Events: undefined;
  Event: { slug: string };
  ReadGuides: { page?: string; post?: string } | undefined;
  ReadSet: { slug: string; post?: string };
  ShortPosts: { page?: string; post?: string } | undefined;
  ReadTopic: { topic: string; page?: string; post?: string };
  // One published piece of our own writing. Both names draw the same screen and
  // differ only in the address they write: a piece carrying the research trait
  // lives at /blog/research/{slug}, one carrying only the guide trait at
  // /blog/guides/{slug} (docs/architecture/published-writing-decisions.md
  // §2.1). The slug resolves against the piece registry (lib/research.ts); an
  // unknown slug, or the wrong folder for the piece, lands on NotFound.
  Research: { slug: string; returnContext?: import('../lib/articleReturn').ArticleReturnContext };
  Guide: { slug: string; returnContext?: import('../lib/articleReturn').ArticleReturnContext };
  // One committee's money page and its full-payments view. The slug's trailing
  // registration number is the identity and the only part that resolves — names
  // collide, numbers do not — so an old or misspelled name part still lands on
  // the page. `tab` and `year` ride in the address so a shared link carries what
  // the sender saw.
  CommitteeMoney: {
    slug: string;
    tab?: string;
    year?: string;
    category?: string;
    sort?: string;
    contributionDetails?: string;
    evidence?: string;
    earlierYears?: string;
    spendingSort?: string;
  };
  CommitteePayments: { slug: string; tab?: string; year?: string };
  // The register of filers, A to Z. The name box, the kind filter and the
  // numbered page all ride in the address, so a narrowed or paged list is
  // shareable and survives Back (grounded-answers.md rule 5).
  CommitteeList: { q?: string; kind?: string; page?: string } | undefined;
  // Money by race (issue #1954): every candidate committee grouped by the seat it
  // registered for. The office chip and the year ride in the address so a
  // narrowed list is shareable; a contest is linked by its #anchor.
  MoneyByRace: { office?: string; year?: string; group?: string; q?: string } | undefined;
  // One typed name matched across the 5 kinds of record. The query is the whole
  // state, so a results page is a link somebody can send.
  MoneySearch: { q?: string } | undefined;
  // Every payment filed under exactly one printed name (issue #1780). The name is
  // free text and is the whole of the key — a payee carries no identifier in
  // Minnesota's data — so it rides in the query string rather than the path, where
  // a slash, a hash or an ampersand in a filed name would have to survive path
  // encoding. `role` names which of the 3 downloads is being read and is the
  // server's own value, verbatim; a role we do not answer for lands on NotFound.
  PaymentsUnderName: { name: string; role: string; q?: string };
  // The outside-spending record (issue #1945): the whole file, one group that
  // spent (`spender`), or one committee spent about (`about`), plus the filing
  // year, the sort and the page, all in the address so a view is a link.
  OutsideSpending:
    | {
        spender?: string;
        about?: string;
        year?: string;
        sort?: string;
        page?: string;
        browse?: string;
        q?: string;
        /** Navigation-only return address; shared subject URLs use a safe fallback. */
        returnTo?: string;
        returnContext?: { href: string; depth: number; sessionId: string; subject: string };
      }
    | undefined;
  Privacy: undefined;
  AdminUsers: undefined;
  AdminSiteMetrics: undefined;
  SiteMetrics: undefined;
  Terms: undefined;
  AboutUs: undefined;
  Services: undefined;
  MailUpload: undefined;
  PlacementRecord: { number: string };
  ContactUs: ({ article?: string; purpose?: ContactPurpose } & ContactRecordIds) | undefined;
  ConfirmEmail: undefined;
  ResetPassword: undefined;
  NotFound: { path: string };
  VoteDetail: { billId: string; voteEventId: string };
  ChatSession: {
    sessionId?: string;
    seedPrompt?: string;
    subjectType?: 'bill';
    subjectId?: string;
    subjectLabel?: string;
    title?: string;
  };
};

export type MainTabParamList = {
  Home: undefined;
  Tracked: undefined;
  Chat: undefined;
  Account: undefined;
};

export type RootScreenProps<T extends keyof RootStackParamList> = NativeStackScreenProps<
  RootStackParamList,
  T
>;

export type MainTabScreenProps<T extends keyof MainTabParamList> = CompositeScreenProps<
  BottomTabScreenProps<MainTabParamList, T>,
  NativeStackScreenProps<RootStackParamList>
>;
