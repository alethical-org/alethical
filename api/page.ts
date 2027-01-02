import {
  BILL_DETAIL_INCLUDE,
  billReadWithinCacheWindow,
  type ApiBillVotePayload,
} from "../apps/frontend/src/lib/billRecordReads";
import { billHistorySnapshot } from "../apps/frontend/src/lib/billHistorySnapshot";
import type { ApiBillDetailPayload } from "../apps/frontend/src/data/api";
import {
  renderEventArticle,
  publishedEventMetadata,
} from "../apps/frontend/src/lib/eventArticle";
import { eventBySlug, eventPath } from "../apps/frontend/src/lib/events";
import { eventReplayBySlug } from "../apps/frontend/src/lib/eventReplayContent";
import { eventsPageMetadata } from "../apps/frontend/src/lib/eventMetadata";
import { renderEventsCollection } from "../apps/frontend/src/lib/eventMarkup";
import { legalPageSnapshot } from "../apps/frontend/src/lib/legalPageSnapshot";
import {
  candidateLookupPageSnapshot,
  candidateProfilePageSnapshot,
  validCandidateProfileRecord,
} from "../apps/frontend/src/lib/candidatePageSnapshot";
import { candidateProfileMetadata } from "../apps/frontend/src/lib/candidateMetadata";
import { personPageMetadata } from "../apps/frontend/src/lib/personMetadata";
import {
  personPageSnapshot,
  validPersonRecord,
  validPublicPersonLink,
} from "../apps/frontend/src/lib/personPageSnapshot";
import { PERSON_RECORD_COPY } from "../apps/frontend/src/lib/personRecords";
import type { PersonRecord } from "../apps/frontend/src/data/personRecords";
import type { CandidateProfileRecord } from "../apps/frontend/src/components/candidates/types";
import { matchesLobbyingPage } from "../apps/frontend/src/lib/lobbyingPageMatch";
import { lobbyingPageMetadata } from "../apps/frontend/src/lib/lobbyingMetadata";
import {
  lobbyingLandingSnapshot,
  lobbyingDirectorySnapshot,
  lobbyingPrincipalSnapshot,
  lobbyingLobbyistSnapshot,
} from "../apps/frontend/src/lib/lobbyingPageSnapshot";
import {
  lobbyingFilterNotice,
  lobbyingSummaryQueryKey,
  lobbyingDonationYear,
  lobbyingDonationSort,
  lobbyingSpendingSort,
  lobbyingSpendingYear,
  lobbyingRecordDonationYear,
  lobbyingPrincipalQueryKey,
  lobbyingLobbyistQueryKey,
  lobbyingPrincipalsQueryKey,
  lobbyingLobbyistsQueryKey,
  type LobbyingSummary,
  type LobbyingPrincipalsPage,
  type LobbyingLobbyistsPage,
  type LobbyingPrincipal,
  type LobbyingLobbyist,
} from "../apps/frontend/src/lib/lobbyingTypes";
import { billDescriptionLines } from "../apps/frontend/src/lib/billSummaryText";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { aboutPageSnapshot } from "../apps/frontend/src/lib/aboutUs";
import { servicesPageSnapshot } from "../apps/frontend/src/lib/servicesPageSnapshot";
import { contactPageSnapshot } from "../apps/frontend/src/lib/contactUs";

import {
  currentDistrictLine,
  legislatorDisplayName,
  legislatorRecordQueryKey,
} from "../apps/frontend/src/lib/legislatorProfile";
import { rosterPhotoUrl } from "../apps/frontend/src/lib/legislatorContact";
import {
  billDirectoryPageSnapshot,
  billPageSnapshot,
  committeeDirectoryPageSnapshot,
  committeeMetadataRecord,
  committeePageSnapshot,
  committeePaymentsPageSnapshot,
  committeeSnapshotName,
  committeeSnapshotPath,
  findMyLegislatorPageSnapshot,
  injectPageSnapshot,
  legislatorDirectoryPageSnapshot,
  legislatorPageSnapshot,
  moneyByRacePageSnapshot,
  moneyLandingPageSnapshot,
  moneySearchPageSnapshot,
  outsideSpendingPageSnapshot,
  researchPageSnapshot,
  shortPostPageSnapshot,
  shortPostsPageSnapshot,
  readTopicPageSnapshot,
  readCollectionPageSnapshot,
  readPageSnapshot,
  renderPageSnapshot,
  renderEventPageSnapshot,
  type BillDirectorySnapshotSource,
  type CommitteeDirectorySnapshotSource,
  type CommitteeMoneySnapshotSource,
  type LegislatorDirectorySnapshotSource,
  type LegislatorSnapshotSource,
  paymentsUnderNamePageSnapshot,
} from "../apps/frontend/src/lib/pageSnapshot";
import {
  COMMITTEE_PAGE_SIZE,
  committeeRegisterQueryKey,
} from "../apps/frontend/src/lib/committeeList";
import {
  injectPageData,
  renderPageData,
  type PageDataEntry,
} from "../apps/frontend/src/lib/pageData";
import { servedClaimAgeMs } from "../apps/frontend/src/lib/currentClaimFreshness";
import { committeeNoticesFromPayload } from "../apps/frontend/src/lib/committeeNotices";
import { unlinkedStatementsFromPayload } from "../apps/frontend/src/lib/disclosureStatementCopy";
import {
  committeeConfirmationFromPayload,
  committeeConfirmationQueryKey,
  type ApiCommitteeConfirmationPayload,
} from "../apps/frontend/src/lib/committeeConfirmation";
import {
  campaignFinanceFilingsQueryKey,
  campaignFinanceFilingsFromPayload,
  campaignFinanceSummaryQueryKey,
  type ApiCampaignFinanceFilingsPayload,
} from "../apps/frontend/src/lib/moneyLanding";
import {
  outsideSpendingRecordPageFromPayload,
  outsideSpendingRecordQueryKey,
  type ApiOutsideSpendingRecordPagePayload,
} from "../apps/frontend/src/lib/outsideSpending";
import {
  FIRST_PAYMENTS_LIMIT,
  committeeMoneyQueryKey,
  committeeNoticesQueryKey,
  committeePaymentsListQueryKey,
  unlinkedStatementsQueryKey,
  paymentsTabFromParam,
  registrationNumberFromSlug,
  committeeSlug,
} from "../apps/frontend/src/lib/committeeMoneyShared";
import {
  paymentsUnavailable,
  madePaymentRow,
  paymentsDirection,
  receivedPaymentRow,
} from "../apps/frontend/src/lib/committeePaymentsPage";
import {
  campaignMoneyYear,
  legislatorCampaignMoneyQueryKey,
} from "../apps/frontend/src/lib/legislatorCampaignMoney";
import {
  paymentNameRole,
  paymentsUnderNameQueryKey,
  paymentUnderName,
  PAYMENTS_UNDER_NAME_PAGE_SIZE,
} from "../apps/frontend/src/lib/paymentNameRoute";
import { paymentUnderNameRow } from "../apps/frontend/src/lib/paymentsUnderName";
import {
  BILL_DIRECTORY_PAGE_SIZE,
  compareLegislatorNames,
  directoryPageNumber,
  directoryTotalPages,
  isDefaultBillDirectoryParams,
  LEGISLATOR_DIRECTORY_PAGE_SIZE,
  LEGISLATOR_ROSTER_LIMIT,
} from "../apps/frontend/src/lib/directoryPagination";
import {
  askPageMetadata,
  billListPageMetadata,
  billPageMetadata,
  homePageMetadata,
  legislatorListPageMetadata,
  committeeListPageMetadata,
  moneyByRacePageMetadata,
  NOT_FOUND_DESCRIPTION,
  NOT_FOUND_HEADING,
  notFoundPageMetadata,
  placementPageMetadata,
  publicPageUrl,
  type PageMetadata,
} from "../apps/frontend/src/lib/share";
import {
  STATIC_PAGE_METADATA,
  candidateFeaturesPageMetadata,
} from "../apps/frontend/src/lib/staticPageMetadata";
import { candidateFeaturesPageSnapshot } from "../apps/frontend/src/lib/candidateFeatures";
import { researchPageMetadata } from "../apps/frontend/src/lib/researchMetadata";
import {
  shortPostsPageMetadata,
  readTopicPageMetadata,
  readingCollectionMetadata,
} from "../apps/frontend/src/lib/readCollectionMetadata";
import {
  legislatorPageMetadata,
  committeeMoneyPageMetadata,
  moneySearchPageMetadata,
  outsideSpendingPageMetadata,
  paymentsUnderNamePageMetadata,
} from "../apps/frontend/src/lib/screenPageMetadata";
import {
  injectPageHead,
  legislatorSearchDescription,
  raceGroupSearchDescription,
} from "../apps/frontend/src/lib/pageHead";
import {
  publishedResearch,
  researchBySlug,
} from "../apps/frontend/src/lib/research";
import {
  shortPostsPage,
  topicPage,
} from "../apps/frontend/src/lib/shortPostSelection";
import {
  contestSeatLabel,
  getCampaignFinanceRacesFromApiPayload,
  moneyByRaceQueryKey,
  type ApiMoneyByRacePayload,
} from "../apps/frontend/src/lib/moneyByRace";
import {
  META_READ_PATH,
  metaQueryKey,
  policyAreasQueryKey,
  policyAreasReadPath,
  SESSIONS_READ_PATH,
  sessionsQueryKey,
  type PolicyAreaRead,
} from "../apps/frontend/src/lib/searchPageReads";
import { targetFromPathname } from "../apps/frontend/src/navigation/webRoutes";

/**
 * Puts each address's own title, description, canonical URL, preview tags and
 * machine-readable block into the FIRST server response. Bill and legislator
 * records carry a factual snapshot (#1325); Home and the unfiltered public
 * directories carry a crawlable path through those records (#1396).
 *
 * Before this, every one of ~10,700 addresses returned the same nameless page,
 * so search engines saw one page repeated and folded them together. The fix is
 * deliberately not a robot-only page: this takes the same built `index.html` the
 * site already serves, rewrites the marked block in its head, and returns it with
 * the app body untouched — so a crawler and a person receive identical HTML and
 * the app still loads and behaves exactly as it did.
 *
 * Release 2 adds the body text, because correct tags alone are not the win: a
 * search engine often ignores a supplied description and writes its result text
 * from what is visible on the page. Every word of that snapshot is a word the app
 * itself then draws — see apps/frontend/src/lib/pageSnapshot.ts.
 *
 * Decisions, with the alternatives that lost:
 * docs/architecture/page-metadata-for-search-and-sharing-decisions.md §8.
 */

type QueryValue = string | string[] | undefined;
type RequestLike = {
  query?: Record<string, QueryValue>;
};
type ResponseLike = {
  status: (code: number) => ResponseLike;
  setHeader: (name: string, value: string) => void;
  send: (body: string) => void;
};

const API_ORIGIN = (
  process.env.EXPO_PUBLIC_API_URL || "https://api.alethical.com"
).replace(/\/$/, "");

// The address a reader's browser reports itself from when it asks the API. Every
// API read below sends it, because Cloudflare's default cache identity includes
// the Origin header and the API answers it with `Vary: Origin`: a copy saved
// without it is a copy no browser on the site is ever handed. Measured 8 Sep
// 2026 on one address: MISS then HIT with no Origin, then MISS again WITH it, so
// this function had been warming a copy nobody reads
// (https://github.com/alethical-org/alethical/issues/2120).
const SITE_ORIGIN = "https://www.alethical.com";

// Long enough for a cold backend, short enough that a hung API can never hold the
// function open to its own timeout. A slow read becomes a 503, not a stall.
const API_TIMEOUT_MS = 5000;

// Set from how often ingestion changes these records rather than from a guess.
// Every snapshot on this page is built from records that change only when a
// human-triggered ingestion run lands: production's campaign-finance snapshot was
// dated 2026-08-12 when this was measured on 4 Sep 2026, 23 days old. Gaps between
// changes are weeks, so a 600s shared window sent a reader to a cold function for
// no gain.
//
// `max-age=0` is unchanged, so a browser still revalidates and no reader holds a
// private stale copy. A deployment resets this cache whatever the header says,
// which is why .github/workflows/warm-money-pages.yml re-reads the money addresses
// after each production release (#1966, acceptance criterion 4).
//
// Every other window is 5 minutes, and the reason is a change this file itself
// made. Since #1966 criterion 2 this response carries the RECORDS it read, not only
// the markup, so a held copy freezes the records with it. Before that, an hour of
// held markup was harmless because the app fetched fresh records anyway; now an
// hour of held page is an hour of held records. Anyone lengthening any of these is
// lengthening how long a reader can be shown records a person has already
// corrected.
//
// The case that decides it is a committee-to-legislator link being WITHDRAWN. A
// person withdraws one exactly when money was attached to the wrong named member,
// and it is a designed path with its own state, stored reason and review script
// (`docs/architecture/campaign-finance-system-design.md` §5.1, issue #1902). That is
// an identity error rather than a figure going out of date, and
// `.claude/rules/grounded-answers.md` rule 3 is what it breaks: the page keeps
// asserting a relationship between a named person and money that nobody stands
// behind. It is live rather than theoretical -- all 200 sitting members had a
// confirmed committee on 4 Sep 2026, and `/committees/{number}/confirmation` returns
// that person in `confirmed_for`, which `committeePageSnapshot` prints.
//
// All 3 windows are 5 minutes, and each had to come down for its own reason:
//
//  * `s-maxage` is the floor, and the only one that matters on its own. Inside it
//    Vercel answers from what it holds and does not call this function at all, so
//    shortening a stale window while leaving an hour here shortens nothing a reader
//    experiences.
//  * `stale-while-revalidate` is served while a refresh runs behind the reader.
//  * `stale-if-error` is served when this function cannot answer. The harm does not
//    care WHY an old copy is handed out: a week-old page attaches money to the wrong
//    person exactly as wrongly during an outage as outside one. The design's own
//    permission to keep "older and labelled" figures through a failure
//    (`docs/architecture/campaign-finance-system-design.md`, "keep the last accepted
//    figures and their existing date") is real, and it covers a response of dated
//    figures. A money page is not only that: it carries an identity too, and a mixed
//    response takes the shorter rule.
//
// So the worst a reader can be shown is a copy generated 10 minutes ago, on every
// path including an outage. The cost, named rather than buried: outside these
// windows a reader waits for this function, and past them an outage returns the
// handler's own 503 instead of a dated page.
//
// Successful source updates clear tagged public copies after clearing API copies.
// A failed clear remains owed; these windows still bound a missed retry. Private
// and no-store responses are never tagged, and immutable assets are unaffected.
const PUBLIC_RECORDS_CACHE_TAG = "alethical-public-records";
const OK_CACHE =
  "public, max-age=0, s-maxage=300, stale-while-revalidate=300, stale-if-error=300";
// A record that does not exist today may exist after the next ingestion run, so a
// 404 is cached briefly rather than for the whole day.
const NOT_FOUND_CACHE = "public, max-age=0, s-maxage=300";

/** The record is genuinely absent — safe to tell a search engine the page is gone. */
class RecordNotFound extends Error {}
/** The address itself has no page, so the generic useful screen is the right body. */
class UnknownAddress extends RecordNotFound {}
/** We could not tell. Never a 404: a hiccup must not unlist a real page. */
type FailureKind =
  "timeout" | "network" | "http" | "json" | "payload" | "unknown";
type SourceFamily =
  | "committee-finance"
  | "committee-confirmation"
  | "committee-notices"
  | "committee-disclosures"
  | "committee-payments"
  | "bills"
  | "legislators"
  | "campaign-finance"
  | "lobbying"
  | "candidates"
  | "public-api"
  | "shell"
  | "none";
type FailureDetails = {
  kind: FailureKind;
  source: SourceFamily;
  elapsedMs: number;
  attemptCount: number;
  upstreamStatus?: number;
};

class DataUnavailable extends Error {
  constructor(
    message: string,
    readonly details?: FailureDetails,
  ) {
    super(message);
  }
}

function sourceFamily(path: string): SourceFamily {
  const bare = path.split("?", 1)[0];
  const committee =
    /^\/committees\/[^/]+\/(finance|confirmation|notices|disclosure-statements|payments)$/.exec(
      bare,
    );
  if (committee) {
    return {
      finance: "committee-finance",
      confirmation: "committee-confirmation",
      notices: "committee-notices",
      "disclosure-statements": "committee-disclosures",
      payments: "committee-payments",
    }[committee[1]] as SourceFamily;
  }
  if (/^\/bills(?:\/|$)/.test(bare)) return "bills";
  if (/^\/legislators(?:\/|$)/.test(bare)) return "legislators";
  if (/^\/campaign-finance(?:\/|$)/.test(bare)) return "campaign-finance";
  if (/^\/lobbying(?:\/|$)/.test(bare)) return "lobbying";
  if (/^\/candidates(?:\/|$)/.test(bare)) return "candidates";
  return "public-api";
}

function elapsedMs(started: number): number {
  return Math.max(0, Math.round(performance.now() - started));
}

function failurePageFamily(
  path: string,
): ReturnType<typeof targetFromPathname>["kind"] | "unknown" {
  try {
    return targetFromPathname(path).kind;
  } catch {
    // Reporting a routing error must not try the same failing parser again.
    return "unknown";
  }
}

/** Exactly one fixed-shape log per 503, never an error object or request value. */
function reportPageFailure(
  phase: "content" | "shell",
  pageFamily: ReturnType<typeof failurePageFamily>,
  error: unknown,
  started: number,
) {
  const details = error instanceof DataUnavailable ? error.details : undefined;
  console.error(
    JSON.stringify({
      event: "page_response_failure",
      phase,
      page_family: pageFamily,
      source_family: details?.source ?? (phase === "shell" ? "shell" : "none"),
      failure_kind: details?.kind ?? "unknown",
      elapsed_ms: details?.elapsedMs ?? elapsedMs(started),
      attempt_count: details?.attemptCount ?? 0,
      ...(details?.upstreamStatus !== undefined
        ? { upstream_status: details.upstreamStatus }
        : {}),
    }),
  );
}

function one(value: QueryValue): string {
  return Array.isArray(value) ? (value[0] ?? "") : (value ?? "");
}

function titleCase(value: string): string {
  const normalized = value.trim().toLowerCase();
  return normalized
    ? normalized.charAt(0).toUpperCase() + normalized.slice(1)
    : "";
}

async function getApiRead<T>(
  path: string,
  validateForRecovery?: (body: T) => boolean,
): Promise<{ body: T; ageSeconds: number | null; elapsedMs: number }> {
  if (validateForRecovery)
    return getRecoverableApiRead(path, validateForRecovery);
  const started = performance.now();
  const signal = AbortSignal.timeout(API_TIMEOUT_MS);
  const failure = (kind: FailureKind, upstreamStatus?: number) =>
    new DataUnavailable("public API read failed", {
      kind,
      source: sourceFamily(path),
      elapsedMs: elapsedMs(started),
      attemptCount: 1,
      upstreamStatus,
    });
  let response: Response;
  try {
    response = await fetch(`${API_ORIGIN}/api/v1${path}`, {
      headers: { Accept: "application/json", Origin: SITE_ORIGIN },
      signal,
    });
  } catch {
    throw failure(signal.aborted ? "timeout" : "network");
  }
  if (response.status === 404) throw new RecordNotFound(path);
  if (!response.ok) throw failure("http", response.status);
  const rawAge = response.headers.get("age");
  const ageSeconds = rawAge === null ? null : Number.parseInt(rawAge, 10);
  try {
    return {
      body: (await response.json()) as T,
      ageSeconds:
        ageSeconds !== null && Number.isFinite(ageSeconds) ? ageSeconds : null,
      elapsedMs: elapsedMs(started),
    };
  } catch {
    throw failure(signal.aborted ? "timeout" : "json", response.status);
  }
}

/** Required committee money only: at most 2 identical reads under one deadline. */
function getRecoverableApiRead<T>(
  path: string,
  validate: (body: T) => boolean,
): Promise<{ body: T; ageSeconds: number | null; elapsedMs: number }> {
  const started = performance.now();
  const controllers: AbortController[] = [];
  const responses: (Response | undefined)[] = [];
  const cancelledResponses = new Set<Response>();
  let attempts = 0;
  let pending = 0;
  let settled = false;
  let originalFailed = false;
  let originalError: unknown;
  let trigger: "slow" | "network" | "http" = "slow";
  let hedgeTimer: ReturnType<typeof setTimeout>;
  let deadlineTimer: ReturnType<typeof setTimeout>;
  const failure = (kind: FailureKind, upstreamStatus?: number) =>
    new DataUnavailable("public API read failed", {
      kind,
      source: "committee-finance",
      elapsedMs: elapsedMs(started),
      attemptCount: attempts,
      upstreamStatus,
    });
  const cancelBody = (response?: Response) => {
    if (!response || cancelledResponses.has(response)) return;
    cancelledResponses.add(response);
    // A JSON reader may already hold the stream lock; abort also stops that read.
    try {
      void response?.body?.cancel().catch(() => {});
    } catch {
      // Cancellation must not replace the read's result.
    }
  };
  const cleanup = (winner?: number) => {
    clearTimeout(hedgeTimer);
    clearTimeout(deadlineTimer);
    controllers.forEach((controller, index) => {
      if (index !== winner) {
        controller.abort();
        cancelBody(responses[index]);
      }
    });
  };
  return new Promise((resolve, reject) => {
    const finishFailure = (error: unknown) => {
      if (settled) return;
      settled = true;
      cleanup();
      reject(
        error instanceof DataUnavailable && error.details
          ? new DataUnavailable("public API read failed", {
              ...error.details,
              elapsedMs: elapsedMs(started),
              attemptCount: attempts,
            })
          : error,
      );
    };
    const deadlineFailure = () => {
      finishFailure(
        originalFailed
          ? originalError
          : failure("timeout", responses[0]?.status),
      );
    };
    const startAttempt = () => {
      const index = attempts++;
      const controller = new AbortController();
      controllers.push(controller);
      pending++;
      const read = async () => {
        let response: Response;
        try {
          response = await fetch(`${API_ORIGIN}/api/v1${path}`, {
            headers: { Accept: "application/json", Origin: SITE_ORIGIN },
            signal: controller.signal,
          });
        } catch {
          throw failure("network");
        }
        responses[index] = response;
        if (settled) {
          cancelBody(response);
          return;
        }
        if (response.status === 404) throw new RecordNotFound(path);
        if (!response.ok) throw failure("http", response.status);
        let body: T;
        try {
          body = (await response.json()) as T;
        } catch {
          throw failure("json", response.status);
        }
        if (!validate(body)) throw failure("payload", response.status);
        const rawAge = response.headers.get("age");
        const age = rawAge === null ? null : Number.parseInt(rawAge, 10);
        return {
          body,
          ageSeconds: age !== null && Number.isFinite(age) ? age : null,
          elapsedMs: elapsedMs(started),
        };
      };
      void read().then(
        (result) => {
          if (settled || !result) return;
          if (performance.now() - started >= API_TIMEOUT_MS) {
            deadlineFailure();
            return;
          }
          settled = true;
          cleanup(index);
          if (attempts === 2) {
            console.info(
              JSON.stringify({
                event: "page_read_recovery",
                source_family: "committee-finance",
                attempt_count: 2,
                winner_attempt: index + 1,
                trigger,
                elapsed_ms: elapsedMs(started),
              }),
            );
          }
          resolve(result);
        },
        (error: unknown) => {
          if (settled) return;
          if (performance.now() - started >= API_TIMEOUT_MS) {
            deadlineFailure();
            return;
          }
          pending--;
          controller.abort();
          cancelBody(responses[index]);
          if (index === 0) {
            originalFailed = true;
            originalError = error;
          }
          const details =
            error instanceof DataUnavailable ? error.details : undefined;
          const retryable =
            details?.kind === "network" ||
            (details?.kind === "http" &&
              [502, 503, 504].includes(details.upstreamStatus ?? 0));
          if (attempts === 1) {
            // A terminal original result does not create a backup request.
            if (!retryable) {
              finishFailure(error);
              return;
            }
            trigger = details?.kind === "network" ? "network" : "http";
            clearTimeout(hedgeTimer);
            startAttempt();
          }
          // Either validated answer can still win. If both fail, the original
          // error determines whether the page is missing or temporarily unavailable.
          if (pending === 0) finishFailure(originalError);
        },
      );
    };
    deadlineTimer = setTimeout(deadlineFailure, API_TIMEOUT_MS);
    hedgeTimer = setTimeout(() => {
      if (settled) return;
      if (performance.now() - started >= API_TIMEOUT_MS) deadlineFailure();
      else if (attempts === 1 && pending > 0) startAttempt();
    }, API_TIMEOUT_MS / 2);
    startAttempt();
  });
}

async function getApiResponse<T>(path: string): Promise<T> {
  return (await getApiRead<T>(path)).body;
}

async function getApiData<T>(path: string): Promise<T> {
  return (await getApiResponse<{ data: T }>(path)).data;
}

/**
 * A read whose answer claims something about the state of the world right now,
 * with how old that claim already was when this function got it.
 *
 * The age comes from the response's own `Age` header, which every shared cache
 * raises by the time it held the answer. It travels on the seeded entry so the
 * app measures the claim's real age instead of assuming the worst its window
 * allows, which is what an entry without one falls back to
 * (`apps/frontend/src/lib/currentClaimFreshness.ts`, issue 2023).
 */
async function getCurrentClaimRead<T>(
  path: string,
): Promise<{ data: T; validatedAgeMs: number }> {
  const read = await getApiRead<{ data: T }>(path);
  return {
    data: read.body.data,
    validatedAgeMs: servedClaimAgeMs(read.ageSeconds),
  };
}

/** A list endpoint's 404 means its current-data selection failed, not that the public page is gone. */
async function getDirectoryApiResponse<T>(path: string): Promise<T> {
  try {
    return await getApiResponse<T>(path);
  } catch (error) {
    if (error instanceof RecordNotFound) {
      throw new DataUnavailable(`directory data not found for ${path}`);
    }
    throw error;
  }
}

type LegislatorPayload = LegislatorSnapshotSource & { slug?: string };

/** What `/campaign-finance/payments-under-name` serves, as far as this file reads it. */
type PaymentsUnderNamePayload = CommitteePaymentsPayload & {
  name?: string;
  role?: string;
  release_id?: string;
};

type CollectionPayload<T> = {
  data: T[];
  page?: {
    limit?: number | null;
    offset?: number | null;
    has_more?: boolean | null;
    total?: number | null;
  } | null;
};

/**
 * What one address contributes to the response: its head tags and the factual
 * snapshot that goes in the body. Detail records use the release-2 snapshot;
 * Home and unfiltered public directories use the crawlable paths in issue #1396.
 *
 * Whether an address serves a body and what a search engine is told about it are
 * 2 separate decisions. Private and answer pages send no snapshot. A filtered view
 * sends none either, with 2 exceptions that carry their page's own explanation
 * rather than any filtered result: `/money/search` and a `noindex` money address
 * that would otherwise show nothing at all until the program arrives (#1966).
 * Serving a body never changes an address's `noindex` or its canonical address —
 * see §22 of
 * docs/architecture/page-metadata-for-search-and-sharing-decisions.md.
 */
type PageContent = {
  metadata: PageMetadata;
  snapshot: string;
  /**
   * The reads this function already made, labelled with the query keys the app
   * will ask for, so the app draws them without a second request (issue #1966).
   * Only ever the data service's own JSON, unchanged: nothing here reshapes a
   * figure, and a whole payload is seeded rather than a figure lifted out of one,
   * so a figure and the freshness date beside it always come from one read.
   */
  data?: PageDataEntry[];
  /** A partial read failure must be retried, not held as a successful page. */
  noStore?: boolean;
  /** Keep a directory-specific recovery view on stale numbered links. */
  status?: 404;
  /**
   * The one address this record answers on, for the addresses that also resolve
   * under another spelling: a committee or lobbying slug whose name part is old
   * or mistyped, a legislator's UUID. When the requested path differs, the
   * handler answers with a permanent redirect to this path (query string kept)
   * instead of serving a second copy under a canonical link. A redirect
   * consolidates the 2 addresses in a search index outright, where a canonical
   * link is a hint Google may set aside; Search Console reported legislator UUID
   * addresses as "duplicate without user-selected canonical" while every one of
   * them carried the link (decisions doc §28).
   */
  canonicalRecordPath?: string;
  /**
   * Query parameters to leave behind when forwarding to `canonicalRecordPath`,
   * because the new address already says what they said. A seat reached as
   * `/money/races?group=house-34a&office=House` forwards to `/money/races/house-34a`,
   * and carrying `group` and `office` along would land a reader on the right page
   * under an address that repeats itself.
   */
  canonicalRecordDropParams?: readonly string[];
};

function headOnly(metadata: PageMetadata): PageContent {
  return { metadata, snapshot: "" };
}

async function billContent(id: string): Promise<PageContent> {
  const encoded = encodeURIComponent(id);
  const [detailRead, votesRead] = await Promise.all([
    getApiRead<{ data: ApiBillDetailPayload }>(
      `/bills/${encoded}?include=${BILL_DETAIL_INCLUDE}`,
    ),
    getApiRead<{ data: ApiBillVotePayload[]; page?: { has_more?: boolean } }>(
      `/bills/${encoded}/votes`,
    ).catch(() => null),
  ]);
  if (!billReadWithinCacheWindow(detailRead.ageSeconds)) {
    throw new DataUnavailable("bill detail exceeds its cache window");
  }
  const bill = detailRead.body.data;
  const billId = bill.id || id;
  const votes =
    votesRead &&
    billReadWithinCacheWindow(votesRead.ageSeconds) &&
    Array.isArray(votesRead.body.data) &&
    !votesRead.body.page?.has_more
      ? votesRead.body.data
      : null;
  const snapshot = billPageSnapshot({ ...bill, id: billId });
  snapshot.sections = [
    ...(snapshot.sections ?? []),
    ...billHistorySnapshot({ ...bill, id: billId }, votes),
  ];
  return {
    metadata: billPageMetadata({
      billId,
      // Only the plain-language short title. A bill with none is titled by its
      // number and year — never by its statutory title, which is a paragraph of
      // legal cross-references (.claude/rules/grounded-answers.md rule 10).
      shortTitle: bill.ai_analysis?.short_title,
      // Decided here rather than inside the wording file, which loads with every
      // page in the browser (apps/frontend/src/lib/billSummaryText.ts).
      lines: billDescriptionLines(
        bill.ai_analysis?.short_title,
        bill.ai_analysis?.summary,
      ),
    }),
    snapshot: renderPageSnapshot(snapshot),
    noStore: votes === null,
    data: [
      {
        key: ["bill", id],
        payload: bill,
        validatedAgeMs: servedClaimAgeMs(detailRead.ageSeconds),
      },
      ...(votes === null
        ? []
        : [
            {
              key: ["bill-votes", id],
              payload: votes,
              validatedAgeMs: servedClaimAgeMs(votesRead?.ageSeconds),
            },
          ]),
    ],
  };
}

/**
 * The fields the profile screen asks for (`getLegislatorFromApi` in
 * `apps/frontend/src/data/api.ts`). Read here with exactly that list, so the
 * record this function reads to write the page is the record the app draws from,
 * handed on in the same response rather than fetched a second time.
 */
// `campaign_committees` is the committees a person has confirmed as the member's,
// so the served profile can link each one's own page (§28). It is a short list
// off one indexed table, not the per-year money read.
const LEGISLATOR_RECORD_INCLUDE =
  "include=current_service,committees,stats,service_history,campaign_committees";

async function legislatorContent(
  id: string,
  view: { tab?: string; year?: string } = {},
): Promise<PageContent> {
  const encodedId = encodeURIComponent(id);
  // The money tab's own answer, read alongside the record when the address names
  // that tab, so the committee card draws its figures in the app's first frame
  // instead of "Loading campaign money…" until the identical request returns.
  // Whose committee this is expires (`link_state`), so the read carries its age.
  const moneyYear = view.tab === "money" ? campaignMoneyYear(view.year) : null;
  const [legislator, chiefBills, moneyRead] = await Promise.all([
    getApiData<LegislatorPayload>(
      `/legislators/${encodedId}?${LEGISLATOR_RECORD_INCLUDE}`,
    ),
    // The loaded profile shows these same 2 current-session chief-authored bills.
    // Keep their links in the first response too. An unavailable bill list must
    // not hide a valid member's identity, biography or contact information.
    getApiData<BillDirectorySnapshotSource[]>(
      `/legislators/${encodedId}/bills?limit=2&offset=0&role=chief_author`,
    ).catch(() => null),
    moneyYear === null
      ? Promise.resolve(null)
      : getCurrentClaimRead<{ legislator_id?: string; year?: number }>(
          `/legislators/${encodedId}/campaign-finance?year=${moneyYear}`,
        ).catch(() => null),
  ]);
  const chamber = titleCase(legislator.current_service?.chamber || "");
  // A UUID address canonicalises to the readable slug the profile links use.
  const slug = legislator.slug || id;
  // The server checks the reviewed identity link using the resolved slug. A
  // missing or unavailable connection must not hide this legislator's record.
  const person = await getApiResponse<unknown>(
    `/people/for-legislator/${encodeURIComponent(slug)}`,
  ).catch(() => null);
  const incoming = Boolean(legislator.incoming_service);
  // Someone who left having chief-authored nothing shows what they co-authored,
  // as the loaded profile does.
  const coBills =
    !chamber && !incoming && Array.isArray(chiefBills) && !chiefBills.length
      ? await getApiData<BillDirectorySnapshotSource[]>(
          `/legislators/${encodedId}/bills?limit=2&offset=0&role=co_author`,
        ).catch(() => null)
      : null;
  const snapshot = legislatorPageSnapshot(
    legislator,
    Array.isArray(chiefBills) ? chiefBills : null,
    confirmedCommitteeLinks(legislator),
    Array.isArray(coBills) ? coBills : null,
  );
  if (validPublicPersonLink(person)) {
    snapshot.sections = [
      {
        heading: "",
        body: [PERSON_RECORD_COPY.introduction],
        items: [
          {
            label: PERSON_RECORD_COPY.link,
            href: `${person.profileUrl}?legislator=${encodeURIComponent(slug)}`,
          },
        ],
      },
      ...(snapshot.sections ?? []),
    ];
  }
  const data: PageDataEntry[] = [
    { key: legislatorRecordQueryKey(id), payload: legislator },
  ];
  // Handed on only when the answer names the year the address asked for; a
  // failed or mismatched read leaves the app to make its own, as it always did.
  if (moneyRead && moneyYear !== null && moneyRead.data?.year === moneyYear) {
    data.push({
      key: legislatorCampaignMoneyQueryKey(id, moneyYear),
      payload: moneyRead.data,
      validatedAgeMs: moneyRead.validatedAgeMs,
    });
  }
  return {
    data,
    canonicalRecordPath: `/legislators/${encodeURIComponent(slug)}`,
    metadata: legislatorPageMetadata({
      slug,
      displayName: legislatorDisplayName(
        legislator.full_name || "Minnesota legislator",
        chamber,
      ),
      // Empty for a member with no current service period, through the same
      // gate the snapshot below and the loaded screen use, so a record naming a
      // district but no chamber cannot print a bare `District 21B` either.
      districtLine: currentDistrictLine({
        chamber,
        district: legislator.current_service?.district?.code,
      }),
      // This member's own search-result sentence, built here because the wording
      // file it lives beside is one the browser does not download to draw a page.
      searchDescription: legislatorSearchDescription(
        legislatorDisplayName(
          legislator.full_name || "Minnesota legislator",
          chamber,
        ),
        currentDistrictLine({
          chamber,
          district: legislator.current_service?.district?.code,
        }),
        incoming,
      ),
      incoming,
      // The portrait the profile draws: a sitting member's own, else the archive's.
      photoUrl: chamber
        ? legislator.current_service?.photo_url
        : rosterPhotoUrl(
            legislator.incoming_service?.photo_url ??
              legislator.last_service_photo_url,
          ),
    }),
    snapshot: renderPageSnapshot(snapshot),
  };
}

/**
 * The committees a person has confirmed as this member's, as links to their own
 * pages, off the record itself. Only a confirmed review puts a committee here:
 * the 2 ordinary states, unconfirmed and reviewed with none confirmed, arrive
 * as an empty list and name nobody's money
 * (`docs/architecture/campaign-finance-system-design.md` §5.1). A record served
 * without the field names none either, so the profile stays complete without
 * the section.
 */
function confirmedCommitteeLinks(
  legislator: LegislatorPayload,
): Array<{ name: string; registrationNumber: string }> {
  return (legislator.campaign_committees ?? []).flatMap((committee) => {
    const registrationNumber = committee.registration_number ?? "";
    const name = committee.committee_name ?? "";
    return registrationNumber && name ? [{ name, registrationNumber }] : [];
  });
}

/**
 * The reads a search page makes for its own controls, made here so the page draws
 * them complete at its first paint (issue #1996).
 *
 * Three of them, about 2 KB together: the issue buttons on `/bills`, the session
 * dropdown's list, and the date under the result count. They are read alongside
 * the list rather than after it, so handing them on costs the response no extra
 * wait, and each one is separately optional — a read that fails leaves the app
 * to make it, exactly as every one of them was made until now.
 *
 * The list of bills itself is deliberately NOT handed on. The app's list needs
 * the full card records, which are 243 KB and a much slower read than the 3.8 KB
 * this function reads for the snapshot, so seeding it would trade a page that
 * settles for a page that starts later. The placeholder rows already hold the
 * list's space, so the list arriving moves nothing.
 */
async function searchControlSeeds(
  policyAreas: PolicyAreaRead | null,
): Promise<PageDataEntry[]> {
  const [issues, sessions, meta] = await Promise.all([
    policyAreas
      ? getApiResponse<unknown>(policyAreasReadPath(policyAreas)).catch(
          () => null,
        )
      : Promise.resolve(null),
    getApiResponse<unknown>(SESSIONS_READ_PATH).catch(() => null),
    getApiResponse<unknown>(META_READ_PATH).catch(() => null),
  ]);
  const seeds: PageDataEntry[] = [];
  if (policyAreas && issues) {
    seeds.push({ key: policyAreasQueryKey(policyAreas), payload: issues });
  }
  if (sessions) seeds.push({ key: sessionsQueryKey(), payload: sessions });
  if (meta) seeds.push({ key: metaQueryKey(), payload: meta });
  return seeds;
}

/** What the resting `/bills` view asks for: the whole current Legislature, which
 *  is what its own screen reads when no session is chosen. */
const BILL_LIST_POLICY_AREA_READ: PolicyAreaRead = { scope: "legislature" };

async function billListContent(page: number): Promise<PageContent> {
  const offset = (page - 1) * BILL_DIRECTORY_PAGE_SIZE;
  const params = new URLSearchParams({
    scope: "legislature",
    sort: "progress",
    view: "directory",
    limit: String(BILL_DIRECTORY_PAGE_SIZE),
    offset: String(offset),
  });
  const [collection, seeds] = await Promise.all([
    getDirectoryApiResponse<CollectionPayload<BillDirectorySnapshotSource>>(
      `/bills?${params.toString()}`,
    ),
    searchControlSeeds(BILL_LIST_POLICY_AREA_READ),
  ]);
  const total = collection.page?.total;
  if (typeof total !== "number") {
    throw new DataUnavailable("bill directory response has no total");
  }
  if (page > directoryTotalPages(total, BILL_DIRECTORY_PAGE_SIZE)) {
    throw new UnknownAddress(`bill directory page ${page} does not exist`);
  }
  const expectedRecords = Math.min(
    BILL_DIRECTORY_PAGE_SIZE,
    Math.max(0, total - offset),
  );
  if (collection.data.length !== expectedRecords) {
    throw new DataUnavailable("bill directory response is incomplete");
  }
  return {
    metadata: billListPageMetadata(page),
    snapshot: renderPageSnapshot(
      billDirectoryPageSnapshot(
        collection.data,
        total,
        page,
        BILL_DIRECTORY_PAGE_SIZE,
      ),
    ),
    data: seeds,
  };
}

async function legislatorListContent(
  page: number,
  profileTab?: "money",
): Promise<PageContent> {
  // No issue buttons on this page, so it reads 2 of the 3 rather than all 3.
  const [collection, seeds] = await Promise.all([
    getDirectoryApiResponse<
      CollectionPayload<LegislatorDirectorySnapshotSource> & {
        verification_pending?: boolean;
      }
    >(`/legislators?limit=${LEGISLATOR_ROSTER_LIMIT}&offset=0`),
    searchControlSeeds(null),
  ]);
  if (collection.verification_pending) {
    // The app renders the pending message. Never cache an empty or expired roster.
    return {
      ...headOnly(legislatorListPageMetadata(page, { noindex: true })),
      noStore: true,
    };
  }
  const total = collection.page?.total;
  if (
    typeof total !== "number" ||
    collection.page?.has_more ||
    total !== collection.data.length
  ) {
    throw new DataUnavailable("legislator directory response is incomplete");
  }
  const totalPages = directoryTotalPages(total, LEGISLATOR_DIRECTORY_PAGE_SIZE);
  if (page > totalPages) {
    throw new UnknownAddress(
      `legislator directory page ${page} does not exist`,
    );
  }
  const start = (page - 1) * LEGISLATOR_DIRECTORY_PAGE_SIZE;
  const legislators = collection.data
    .slice()
    .sort(compareLegislatorNames)
    .slice(start, start + LEGISLATOR_DIRECTORY_PAGE_SIZE);
  return {
    // The money view is a second address for the same list, so it stays out of the
    // index exactly as it did when it was served head only.
    metadata: legislatorListPageMetadata(page, {
      noindex: profileTab !== undefined,
    }),
    snapshot: renderPageSnapshot(
      legislatorDirectoryPageSnapshot(
        legislators,
        total,
        page,
        LEGISLATOR_DIRECTORY_PAGE_SIZE,
        { profileTab },
      ),
    ),
    data: seeds,
  };
}

// --- The campaign money section (#1812) ---

/** The 3 money payloads this file reads, each only as far as it prints. */
type MoneySummaryPayload = {
  register?: { state?: string | null; filer_count?: number | null } | null;
  freshness?: {
    downloads_fetched_at?: string | null;
    payment_copied_at?: {
      contributions?: string | null;
      expenditures?: string | null;
      independent_expenditures?: string | null;
    } | null;
    register_fetched_at?: string | null;
  } | null;
};

type CommitteeRegisterPayload = {
  state?: string | null;
  committees?: CommitteeDirectorySnapshotSource[] | null;
  page?: { total?: number | null } | null;
  register_total?: number | null;
  as_of?: string | null;
};

/**
 * One page of a committee's named payments, in either direction. The service
 * answers `direction=received` with contributor fields and `direction=made` with
 * vendor fields, so a row carries one set or the other and each shaper reads only
 * the set its own direction fills.
 */
type CommitteePaymentsPayload = {
  state?: string | null;
  fetched_at?: string | null;
  payments?:
    | {
        contributor?: string | null;
        contributor_registration_number?: string | null;
        contributor_type?: string | null;
        amount?: string | null;
        received_on?: string | null;
        receipt_type?: string | null;
        in_kind?: string | null;
        vendor_name?: string | null;
        vendor_city?: string | null;
        vendor_state?: string | null;
        affected_committee_name?: string | null;
        affected_committee_registration_number?: string | null;
        paid_on?: string | null;
        expenditure_type?: string | null;
        purpose?: string | null;
      }[]
    | null;
  page?: { total_payments?: number | null; has_more?: boolean } | null;
  linkable_registration_numbers?: string[] | null;
};

//
// The landing, the register, one committee's record and its full payments list
// all sent a title and an empty body until now, so 1,603 committee records had
// no sentence and no link anything could read before a script ran. §22 of
// docs/architecture/page-metadata-for-search-and-sharing-decisions.md records
// which of these addresses are records and which are filtered views.

/** The number of filed reports the landing asks for, as its own screen does. */
const MONEY_LANDING_FILINGS_LIMIT = 5;

/**
 * The bare outside-spending address, exactly as the loaded screen reads it: the
 * whole record, every year, newest first, page 1. The screen's own readers
 * (`outsideSpendingYear`, `outsideSpendingSort`, `outsideSpendingPageNumber`)
 * give those 4 answers for an address with no parameters.
 */
const OUTSIDE_SPENDING_RECORD_READ = {
  about: undefined,
  spender: undefined,
  year: null,
  sort: "newest",
  page: 1,
} as const;

async function moneyLandingContent(): Promise<PageContent> {
  // The register's size and the copy date are read live, never pasted — a pasted
  // count is how this page once said 1,336 on a day the register held 1,603
  // (.claude/rules/grounded-answers.md rule 12). A count that cannot be read is
  // left out; the landing is still a real page without it, so this never 503s.
  //
  // The 2 reads the loaded landing makes, made once here and handed on, so the
  // page draws its counts and its newest filed reports with no request of its own
  // (#1966). Both are read together rather than one after the other, so seeding
  // the second one costs the response no extra wait. `MoneySummaryPayload` names
  // only the fields the snapshot prints; the object seeded is everything the
  // service sent, which is what the app then shapes.
  const [summaryRead, filings, lobbying] = await Promise.all([
    // Read with its age, because this answer counts who sits right now and how
    // many committee-to-member links are live, so it expires (issue 2023). The
    // filings beside it are dated records and carry no such clock.
    getCurrentClaimRead<MoneySummaryPayload>("/campaign-finance/summary").catch(
      () => null,
    ),
    getApiData<ApiCampaignFinanceFilingsPayload>(
      `/campaign-finance/filings?limit=${MONEY_LANDING_FILINGS_LIMIT}`,
    ).catch(() => null),
    getApiData<LobbyingSummary>("/lobbying/summary").catch(() => null),
  ]);
  const summary = summaryRead?.data ?? null;
  const data: PageDataEntry[] = [];
  if (summaryRead) {
    data.push({
      key: campaignFinanceSummaryQueryKey(),
      payload: summaryRead.data,
      validatedAgeMs: summaryRead.validatedAgeMs,
    });
  }
  if (filings) {
    data.push({
      key: campaignFinanceFilingsQueryKey(MONEY_LANDING_FILINGS_LIMIT),
      payload: filings,
    });
  }
  if (lobbying && lobbying.state !== "unavailable") {
    data.push({ key: lobbyingSummaryQueryKey(), payload: { data: lobbying } });
  }
  return {
    metadata: STATIC_PAGE_METADATA["/money"],
    snapshot: renderPageSnapshot(
      moneyLandingPageSnapshot({
        registerFilerCount:
          summary?.register?.state === "reported"
            ? (summary.register.filer_count ?? null)
            : null,
        filesLastCopiedAt: summary?.freshness?.downloads_fetched_at ?? null,
        paymentCopiedAt: {
          contributions:
            summary?.freshness?.payment_copied_at?.contributions ?? null,
          expenditures:
            summary?.freshness?.payment_copied_at?.expenditures ?? null,
          independentExpenditures:
            summary?.freshness?.payment_copied_at?.independent_expenditures ??
            null,
        },
        registerLastCopiedAt: summary?.freshness?.register_fetched_at ?? null,
        lobbyingFilesLastCopiedAt:
          lobbying?.state === "reported" ? lobbying.copied_at : null,
        filings: filings ? campaignFinanceFilingsFromPayload(filings) : null,
        registeredLobbyists:
          lobbying?.state === "reported" ? lobbying.registered_lobbyists : null,
      }),
    ),
    data,
  };
}

async function moneyByRaceContent(
  params: Record<string, string> = {},
  seatFromPath?: string,
): Promise<PageContent> {
  // The same shaping the app applies to the same read, so the first response
  // carries the page a reader gets: counts, never sums; the served order; every
  // figure with its own dates (issue #1954).
  const year = campaignMoneyYear(params.year);
  const payload = await getApiResponse<{ data: unknown }>(
    `/campaign-finance/races?year=${year}`,
  );
  const page = getCampaignFinanceRacesFromApiPayload(
    payload.data as ApiMoneyByRacePayload,
    year,
  );
  if (page.state !== "reported") {
    throw new DataUnavailable("races response has no contests to serve");
  }
  // Search uses every office. Reuse this payload when the app starts instead of
  // downloading the same complete response again (#1966).
  const data = [{ key: moneyByRaceQueryKey({ year }), payload: payload.data }];
  const requested = seatFromPath ?? params.group;
  const contest = requested
    ? page.contests.find((entry) => entry.anchor === requested)
    : undefined;

  // A seat reached at its own address. This is a record, not a filtered view of
  // the directory: 222 seats each have their own name, their own candidates and
  // their own filed figures, and a reader searching for one is searching for the
  // seat (decisions doc §28.6).
  if (seatFromPath) {
    if (!contest) throw new RecordNotFound(`/money/races/${seatFromPath}`);
    const seatLabel = contestSeatLabel(contest);
    return {
      metadata: moneyByRacePageMetadata({
        selectedLabel: seatLabel,
        group: contest.anchor,
        searchDescription: raceGroupSearchDescription(seatLabel),
      }),
      snapshot: renderPageSnapshot(
        moneyByRacePageSnapshot(page, { group: contest.anchor }),
      ),
      data,
    };
  }

  // The `?group=` form the seat address replaces. It forwards, so the 2 addresses
  // are consolidated outright rather than by a canonical link Google may set
  // aside; `group` and `office` are left behind because the new path says both.
  // A seat we cannot find in the register forwards nowhere: this response cannot
  // vouch for a name it could not read (§28.2).
  if (contest) {
    return {
      metadata: moneyByRacePageMetadata({ noindex: true }),
      snapshot: renderPageSnapshot(moneyByRacePageSnapshot(page, params)),
      canonicalRecordPath: `/money/races/${encodeURIComponent(contest.anchor)}`,
      canonicalRecordDropParams: ["group", "office", "q"],
      data,
    };
  }

  return {
    metadata: moneyByRacePageMetadata({
      noindex: Object.keys(params).length > 0,
    }),
    snapshot: renderPageSnapshot(moneyByRacePageSnapshot(page, params)),
    data,
  };
}

async function committeeListContent(page: number): Promise<PageContent> {
  const offset = (page - 1) * COMMITTEE_PAGE_SIZE;
  const params = new URLSearchParams({
    limit: String(COMMITTEE_PAGE_SIZE),
    offset: String(offset),
  });
  const payload = await getDirectoryApiResponse<{
    data: CommitteeRegisterPayload;
  }>(`/campaign-finance/committees?${params.toString()}`);
  const register = payload.data;
  const total = register.page?.total;
  if (register.state !== "reported" || typeof total !== "number") {
    throw new DataUnavailable(
      "committee register response has no rows to serve",
    );
  }
  if (page > directoryTotalPages(total, COMMITTEE_PAGE_SIZE)) {
    throw new UnknownAddress(`committee register page ${page} does not exist`);
  }
  const expectedRecords = Math.min(
    COMMITTEE_PAGE_SIZE,
    Math.max(0, total - offset),
  );
  if ((register.committees ?? []).length !== expectedRecords) {
    throw new DataUnavailable("committee register response is incomplete");
  }
  return {
    metadata: committeeListPageMetadata(page),
    snapshot: renderPageSnapshot(
      committeeDirectoryPageSnapshot(
        register.committees ?? [],
        {
          listTotal: total,
          registerTotal: register.register_total ?? null,
          asOf: register.as_of ?? null,
        },
        page,
        COMMITTEE_PAGE_SIZE,
      ),
    ),
    // The same rows, for the same numbered page, so the list is drawn in the
    // app's first paint rather than 518 ms later (#1966).
    data: [
      {
        key: committeeRegisterQueryKey({
          page,
          pageSize: COMMITTEE_PAGE_SIZE,
        }),
        payload: register,
      },
    ],
  };
}

/**
 * One committee's money for the year the ADDRESS asks for, resolved exactly as the
 * loaded screen resolves it (`campaignMoneyYear`), so the served figures are the
 * ones the app then draws and the year it names is the year that was requested.
 *
 * A shared `?year=2025` link used to be served the default year's figures and have
 * them replaced moments later, so a reader briefly read one year's money as the
 * answer about another (#2021). A preferred address for a search engine is a
 * reason to set the canonical link, which is untouched here, and never a reason to
 * show a reader a different year. The resolved year is returned because the
 * payments list has to ask for the same one.
 */
function committeeRead(
  slug: string,
  requestedYear: string | undefined,
): { registrationNumber: string; year: number } {
  const registrationNumber = registrationNumberFromSlug(slug);
  // The route reader already refuses an address with no number, so this is the
  // belt-and-braces case rather than the ordinary one.
  if (!registrationNumber) throw new UnknownAddress(`no committee in ${slug}`);
  return { registrationNumber, year: campaignMoneyYear(requestedYear) };
}

/**
 * Dated records only. Drop legacy relationship fields as well, so an older
 * backend during deployment cannot put a current claim into the financial seed.
 */
async function committeeFinance(
  registrationNumber: string,
  year: number,
): Promise<CommitteeMoneySnapshotSource> {
  const read = await getApiRead<{ data?: CommitteeMoneySnapshotSource }>(
    `/committees/${encodeURIComponent(registrationNumber)}/finance?year=${year}&include_confirmation=false`,
    (body) => {
      const payload = body?.data;
      return (
        !!payload &&
        typeof payload === "object" &&
        !Array.isArray(payload) &&
        payload.registration_number === registrationNumber &&
        payload.year === year
      );
    },
  );
  const {
    confirmed_for: _confirmedFor,
    current_claim_validated_at: _currentClaimValidatedAt,
    ...money
  } = read.body.data as CommitteeMoneySnapshotSource & {
    confirmed_for?: unknown;
    current_claim_validated_at?: unknown;
  };
  return money;
}

/** A failed ownership read leaves the dated record available without a claim. */
async function committeeConfirmation(registrationNumber: string) {
  try {
    const read = await getCurrentClaimRead<ApiCommitteeConfirmationPayload>(
      `/committees/${encodeURIComponent(registrationNumber)}/confirmation`,
    );
    if (read.data?.registration_number !== registrationNumber) return null;
    const confirmation = committeeConfirmationFromPayload(read.data, {
      servedAgeMs: read.validatedAgeMs,
    });
    return { ...read, confirmation };
  } catch {
    return null;
  }
}

/** One committee's large-contribution notices for one year, or `null` on any failure,
 *  including an answer the card could not read: that is never seeded or served. */
async function committeeNotices(
  registrationNumber: string,
  year: number,
): Promise<unknown> {
  try {
    const payload = await getApiData<unknown>(
      `/committees/${encodeURIComponent(registrationNumber)}/notices?year=${year}`,
    );
    const notices = committeeNoticesFromPayload(payload);
    return notices &&
      notices.registrationNumber === registrationNumber &&
      notices.year === year
      ? payload
      : null;
  } catch {
    return null;
  }
}

/** One committee-year's statements linked to no payment, or `null` on any failure or
 *  unreadable answer: a failed read is never served as an empty list. */
async function committeeUnlinkedStatements(
  registrationNumber: string,
  year: number,
): Promise<unknown> {
  try {
    const payload = await getApiData<unknown>(
      `/committees/${encodeURIComponent(registrationNumber)}/disclosure-statements?year=${year}`,
    );
    const listed = unlinkedStatementsFromPayload(payload);
    return listed &&
      listed.registrationNumber === registrationNumber &&
      listed.year === year
      ? payload
      : null;
  } catch {
    return null;
  }
}

/** The caller handles report and payment failures separately, retaining either
 * successful answer and declaring a missing committee only after both return 404. */
async function committeePayments(
  registrationNumber: string,
  options: { direction: "received" | "made"; year: number; limit: number },
): Promise<CommitteePaymentsPayload | null> {
  const params = new URLSearchParams({
    direction: options.direction,
    year: String(options.year),
    sort: "amount",
    limit: String(options.limit),
    offset: "0",
  });
  return getApiData<CommitteePaymentsPayload>(
    `/committees/${encodeURIComponent(registrationNumber)}/payments?${params.toString()}`,
  );
}

async function committeeContent(
  slug: string,
  requestedYear: string | undefined,
  view: { tab?: string; category?: string; sort?: string },
): Promise<PageContent> {
  const { registrationNumber, year } = committeeRead(slug, requestedYear);
  // Neither read needs the other's answer. Payment lists use their own complete
  // selected-year reads in the app, so a short payment seed would not be consumed.
  // The notices card's read rides beside the money (#2347). It is optional: a failed
  // or missing answer serves no notices section and the app loads the card itself.
  // Filed reports and Independent spending cover all years and draw no notices card.
  const withNotices = view.tab !== "filings" && view.tab !== "by";
  const [money, confirmationRead, notices, unlinkedStatements] =
    await Promise.all([
      committeeFinance(registrationNumber, year),
      committeeConfirmation(registrationNumber),
      withNotices
        ? committeeNotices(registrationNumber, year)
        : Promise.resolve(null),
      withNotices
        ? committeeUnlinkedStatements(registrationNumber, year)
        : Promise.resolve(null),
    ]);
  const data: PageDataEntry[] = [
    {
      key: committeeMoneyQueryKey(registrationNumber, year),
      payload: money,
    },
  ];
  if (notices !== null) {
    data.push({
      key: committeeNoticesQueryKey(registrationNumber, year),
      payload: notices,
    });
  }
  if (unlinkedStatements !== null) {
    data.push({
      key: unlinkedStatementsQueryKey(registrationNumber, year),
      payload: unlinkedStatements,
    });
  }
  if (confirmationRead) {
    data.push({
      key: committeeConfirmationQueryKey(registrationNumber),
      payload: confirmationRead.data,
      validatedAgeMs: confirmationRead.validatedAgeMs,
    });
  }
  const snapshot = committeePageSnapshot(money, registrationNumber, {
    ...view,
    groupByYear: requestedYear === "all",
    confirmedFor: confirmationRead?.confirmation.confirmedFor,
    ...(notices !== null ? { notices } : {}),
    ...(unlinkedStatements !== null ? { unlinkedStatements } : {}),
  });
  return {
    noStore: confirmationRead === null,
    canonicalRecordPath: committeeSnapshotPath(money, registrationNumber),
    // The head is built from the same register facts as the body, so the title
    // and description can never describe a committee the served text does not.
    metadata: committeeMoneyPageMetadata(
      slug,
      "page",
      committeeMetadataRecord(money, registrationNumber),
    ),
    snapshot: renderPageSnapshot(snapshot),
    data,
  };
}

/**
 * The full payments list for the year AND the direction the address asks for.
 *
 * The direction used to be written in as `received`, so `?tab=spent` was served
 * the money that came IN under a heading about the money that went out (#2038) --
 * the same defect as the wrong year (#2021) on a different parameter. `tab` is
 * read with `paymentsTabFromParam`, the reader the screen itself uses, and the
 * rows are shaped by the same 2 shapers the screen calls, so a served line is a
 * drawn line rather than a second wording of it.
 *
 * The canonical address is the bare payments address in both directions: a
 * direction is a view of one record, not a record of its own.
 */
async function committeePaymentsContent(
  slug: string,
  requestedYear: string | undefined,
  requestedTab: string | undefined,
): Promise<PageContent> {
  const { registrationNumber, year } = committeeRead(slug, requestedYear);
  const tab = paymentsTabFromParam(requestedTab);
  const direction = paymentsDirection(tab);
  // Neither read needs the other's answer, so they run together. This address
  // used to wait for the figures before asking for the rows, which added the
  // whole payments round trip to the first response for nothing (issue 2024).
  const [reportRead, paymentsRead] = await Promise.allSettled([
    committeeFinance(registrationNumber, year),
    committeePayments(registrationNumber, {
      direction,
      year,
      limit: FIRST_PAYMENTS_LIMIT,
    }),
  ]);
  if (
    reportRead.status === "rejected" &&
    reportRead.reason instanceof RecordNotFound &&
    paymentsRead.status === "rejected" &&
    paymentsRead.reason instanceof RecordNotFound
  ) {
    throw reportRead.reason;
  }
  const reportUnavailable = reportRead.status === "rejected";
  const money =
    reportRead.status === "fulfilled"
      ? reportRead.value
      : {
          registration_number: registrationNumber,
          year,
        };
  const payments =
    paymentsRead.status === "fulfilled" ? paymentsRead.value : null;
  const linkable = new Set<string>(
    payments?.linkable_registration_numbers ?? [],
  );
  const data: PageDataEntry[] = reportUnavailable
    ? []
    : [
        {
          key: committeeMoneyQueryKey(registrationNumber, year),
          payload: money,
        },
      ];
  const failedPayments = paymentsUnavailable(payments?.state);
  if (payments && !failedPayments) {
    data.push({
      key: committeePaymentsListQueryKey({
        registrationNumber,
        direction,
        year,
      }),
      payload: payments,
    });
  }
  return {
    noStore: failedPayments || reportUnavailable,
    data,
    // A payments address whose report could not be read keeps the spelling it
    // arrived on rather than forwarding to a name this response cannot vouch for.
    ...(reportUnavailable
      ? {}
      : {
          canonicalRecordPath: committeeSnapshotPath(
            money,
            registrationNumber,
            "payments",
          ),
        }),
    metadata: committeeMoneyPageMetadata(slug, "payments", {
      ...committeeMetadataRecord(money, registrationNumber),
      ...(reportUnavailable ? { canonicalSlug: slug } : {}),
    }),
    snapshot: renderPageSnapshot(
      committeePaymentsPageSnapshot(
        money,
        registrationNumber,
        {
          state: payments?.state ?? null,
          rows:
            payments?.state === "reported"
              ? (payments.payments ?? []).map((row) =>
                  tab === "gave"
                    ? receivedPaymentRow(
                        {
                          contributor: row.contributor ?? null,
                          contributorRegistrationNumber:
                            row.contributor_registration_number ?? null,
                          contributorType: row.contributor_type ?? null,
                          amount: row.amount ?? null,
                          receivedOn: row.received_on ?? null,
                          receiptType: row.receipt_type ?? null,
                          inKind: row.in_kind ?? null,
                        },
                        linkable,
                      )
                    : madePaymentRow(
                        {
                          vendorName: row.vendor_name ?? null,
                          vendorCity: row.vendor_city ?? null,
                          vendorState: row.vendor_state ?? null,
                          affectedCommitteeName:
                            row.affected_committee_name ?? null,
                          affectedCommitteeRegistrationNumber:
                            row.affected_committee_registration_number ?? null,
                          amount: row.amount ?? null,
                          paidOn: row.paid_on ?? null,
                          expenditureType: row.expenditure_type ?? null,
                          purpose: row.purpose ?? null,
                          inKind: row.in_kind ?? null,
                        },
                        linkable,
                      ),
                )
              : [],
          totalPayments: payments?.page?.total_payments ?? null,
          hasMore: payments?.page?.has_more,
          fetchedAt: payments?.fetched_at,
        },
        tab,
        reportUnavailable,
        requestedYear === "all",
      ),
    ),
  };
}

/**
 * Every payment filed under one printed name (`/money/payments?name=…&role=…`).
 *
 * The first page of rows, exactly the page the app's own list asks for first
 * (`usePaymentsUnderName`: 250 rows from offset 0), read here and handed on under
 * that hook's key, with the same rows written out as text. A read that fails or
 * answers for a different name leaves the head-only page this address always
 * served, and the app fetches the list itself as it did before.
 */
async function paymentsUnderNameContent(
  name: string,
  role: string,
): Promise<PageContent> {
  const metadata = paymentsUnderNamePageMetadata(name, role);
  const validRole = paymentNameRole(role);
  if (!validRole) return headOnly(metadata);
  const params = new URLSearchParams({
    name,
    role: validRole,
    limit: String(PAYMENTS_UNDER_NAME_PAGE_SIZE),
    offset: "0",
  });
  let payload: PaymentsUnderNamePayload | null = null;
  try {
    payload = await getApiData<PaymentsUnderNamePayload>(
      `/campaign-finance/payments-under-name?${params.toString()}`,
    );
  } catch {
    payload = null;
  }
  const answersThisName =
    payload !== null &&
    payload.name === name &&
    payload.role === validRole &&
    typeof payload.release_id === "string" &&
    payload.release_id.length > 0;
  if (!payload || !answersThisName) {
    return { ...headOnly(metadata), noStore: true };
  }
  const failed = paymentsUnavailable(payload.state);
  const linkable = new Set<string>(payload.linkable_registration_numbers ?? []);
  return {
    // A partial answer is not cached as if it were the page (issue 2068).
    noStore: failed,
    metadata,
    data: failed
      ? []
      : [{ key: paymentsUnderNameQueryKey(name, validRole), payload }],
    snapshot: renderPageSnapshot(
      paymentsUnderNamePageSnapshot(name, validRole, {
        state: payload.state ?? null,
        rows:
          payload.state === "reported"
            ? (payload.payments ?? []).map((row) =>
                paymentUnderNameRow(
                  paymentUnderName(row, validRole),
                  validRole,
                  linkable,
                ),
              )
            : [],
        hasMore: payload.page?.has_more ?? false,
        fetchedAt: payload.fetched_at ?? null,
      }),
    ),
  };
}

/**
 * The outside-spending record's own page (#1945), which returned a title and an
 * empty body until now. On a cold Cloudflare cache this read is 2,975 ms, so the
 * address was the money section's slowest first load and showed nothing at all
 * while it waited (#1966).
 *
 * `sort=newest` is in the path because the app's own read sends it, and the
 * seeded payload must answer the very URL the app would have asked for.
 */
async function outsideSpendingContent(): Promise<PageContent> {
  const payload = await getDirectoryApiResponse<{
    data: ApiOutsideSpendingRecordPagePayload;
  }>("/campaign-finance/outside-spending?sort=newest");
  const record = payload.data;
  const page = outsideSpendingRecordPageFromPayload(record);
  return {
    metadata: outsideSpendingPageMetadata({}),
    snapshot: renderPageSnapshot(outsideSpendingPageSnapshot(page)),
    data: [
      {
        key: outsideSpendingRecordQueryKey(OUTSIDE_SPENDING_RECORD_READ),
        payload: record,
      },
    ],
  };
}

function pathWithQuery(query: Record<string, QueryValue>): string {
  const path = one(query.path) || "/";
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (key === "path" || value === undefined) continue;
    for (const item of Array.isArray(value) ? value : [value]) {
      params.append(key, item);
    }
  }
  const suffix = params.toString();
  return suffix ? `${path}?${suffix}` : path;
}

function isUnfilteredDirectory(params: Record<string, string>): boolean {
  return Object.keys(params).every((key) => key === "page");
}

/**
 * `/legislators?tab=money` is the same roster reached from the money section: the
 * list is identical and only the member links change, opening Campaign money
 * instead of Overview (#2264). So it is served whole like the plain directory --
 * its own text, its list and its seeds -- rather than head only, which left the
 * money section's reader a blank list until the app's own read answered.
 */
function isLegislatorDirectoryView(params: Record<string, string>): boolean {
  return Object.keys(params).every(
    (key) => key === "page" || (key === "tab" && params[key] === "money"),
  );
}

function legislatorDirectoryProfileTab(
  params: Record<string, string>,
): "money" | undefined {
  return params.tab === "money" ? "money" : undefined;
}

async function lobbyingLandingContent(): Promise<PageContent> {
  const payload = await getApiData<LobbyingSummary>("/lobbying/summary");
  if (payload.state === "unavailable")
    throw new DataUnavailable("lobbying sources unavailable");
  return {
    metadata: lobbyingPageMetadata("/money/lobbying", "Lobbying"),
    snapshot: renderPageSnapshot(lobbyingLandingSnapshot(payload)),
    data: [{ key: lobbyingSummaryQueryKey(), payload: { data: payload } }],
  };
}

async function lobbyingDirectoryContent(
  kind: "principals" | "lobbyists",
  params: Record<string, string>,
): Promise<PageContent> {
  const page = directoryPageNumber(params.page);
  const path = `/money/lobbying/${kind}`;
  const name = kind === "principals" ? "Principals" : "Lobbyists";
  const noindex = !isUnfilteredDirectory(params);
  if (
    noindex &&
    Object.keys(params).some((key) => !["page", "year", "sort"].includes(key))
  )
    return headOnly(
      lobbyingPageMetadata(path, name, {
        kind: "directory",
        page,
        noindex: true,
      }),
    );
  const year =
    kind === "lobbyists"
      ? lobbyingDonationYear(params.year)
      : lobbyingSpendingYear(params.year);
  const sort =
    kind === "lobbyists"
      ? lobbyingDonationSort(params.sort)
      : lobbyingSpendingSort(params.sort);
  const apiParams = new URLSearchParams({
    limit: "50",
    offset: String((page - 1) * 50),
  });
  if (year) apiParams.set("year", String(year));
  // Stated rather than inferred: this function and the API deploy separately.
  if (kind === "principals" && !year) apiParams.set("scope", "all");
  apiParams.set("sort", sort);
  if (kind === "lobbyists") apiParams.set("scope", "filing");
  const payload = await getApiData<
    LobbyingPrincipalsPage | LobbyingLobbyistsPage
  >(`/lobbying/${kind}?${apiParams}`);
  if (
    !matchesLobbyingPage(kind, payload, { page, year, sort }) ||
    payload.state === "unavailable" ||
    payload.total === null
  )
    throw new DataUnavailable("lobbying directory unavailable");
  const pastEnd = page > directoryTotalPages(payload.total, 50);
  return {
    ...(pastEnd ? { status: 404 as const, noStore: true } : {}),
    metadata: lobbyingPageMetadata(
      page > 1 ? `${path}?page=${page}` : path,
      name,
      { kind: "directory", page, noindex: noindex || pastEnd },
    ),
    snapshot: renderPageSnapshot(
      lobbyingDirectorySnapshot(
        payload,
        kind,
        page,
        lobbyingFilterNotice(kind, params),
      ),
    ),
    data: [
      {
        key:
          kind === "principals"
            ? lobbyingPrincipalsQueryKey({ page, year, sort })
            : lobbyingLobbyistsQueryKey({ page, year, sort }),
        payload: { data: payload },
      },
    ],
  };
}

async function lobbyingRecordContent(
  kind: "principals" | "lobbyists",
  slug: string,
  rawYear?: string,
): Promise<PageContent> {
  const id = registrationNumberFromSlug(slug);
  if (!id || Number(id) <= 0 || !Number.isSafeInteger(Number(id)))
    throw new UnknownAddress("invalid lobbying identifier");
  const payload = await getApiData<LobbyingPrincipal | LobbyingLobbyist>(
    `/lobbying/${kind}/${id}${kind === "lobbyists" ? "?scope=filing" : ""}`,
  );
  if (payload.state === "unavailable")
    throw new DataUnavailable("lobbying record unavailable");
  if ("entity_id" in payload && payload.state === "no_spending_rows")
    throw new UnknownAddress("no principal spending record");
  const name = payload.name ?? `Registration ${id}`;
  const path = `/money/lobbying/${kind}/${encodeURIComponent(committeeSlug(name, id))}`;
  const notice = lobbyingFilterNotice(kind, { year: rawYear });
  const snapshot =
    "entity_id" in payload
      ? lobbyingPrincipalSnapshot(payload, lobbyingSpendingYear(rawYear))
      : lobbyingLobbyistSnapshot(payload, lobbyingRecordDonationYear(rawYear));
  if (notice) snapshot.body.unshift(notice);
  return {
    // A record absent from the copied list carries no canonical address, so it
    // forwards nowhere either (its own body says what it is).
    ...(payload.state === "not_registered_today"
      ? {}
      : { canonicalRecordPath: path }),
    metadata: lobbyingPageMetadata(path, name, {
      kind: "entity_id" in payload ? "principal" : "lobbyist",
      noindex: payload.state === "not_registered_today",
    }),
    snapshot: renderPageSnapshot(snapshot),
    data: [
      {
        key:
          kind === "principals"
            ? lobbyingPrincipalQueryKey(id)
            : lobbyingLobbyistQueryKey(id),
        payload: { data: payload },
      },
    ],
  };
}

async function contentFor(
  query: Record<string, QueryValue>,
): Promise<PageContent> {
  const path = one(query.path) || "/";
  const target = targetFromPathname(pathWithQuery(query));

  switch (target.kind) {
    case "adminSiteMetrics":
      return headOnly(STATIC_PAGE_METADATA["/admin/operations"]);
    case "candidateClaim":
      return headOnly({
        ...STATIC_PAGE_METADATA["/admin/candidate-claims"],
        title: "Claim this profile | Alethical",
        socialTitle: "Claim this profile",
        canonicalPath: `/candidates/${target.candidateId}/claim`,
      });
    case "candidateManage":
      return headOnly({
        ...STATIC_PAGE_METADATA["/admin/candidate-claims"],
        title: "Manage campaign content | Alethical",
        socialTitle: "Manage campaign content",
        canonicalPath: `/candidates/${target.candidateId}/manage`,
      });
    case "adminCandidateClaims":
      return headOnly(STATIC_PAGE_METADATA["/admin/candidate-claims"]);
    case "adminUsers":
      return headOnly(STATIC_PAGE_METADATA["/admin/users"]);
    case "bill":
      return billContent(target.billId);
    case "legislator":
      return legislatorContent(target.legislatorId, {
        tab: target.tab,
        year: target.year,
      });
    case "bills":
      return isDefaultBillDirectoryParams(target.params)
        ? billListContent(directoryPageNumber(target.params.page))
        : headOnly(billListPageMetadata(1, { noindex: true }));
    case "legislators":
      return isLegislatorDirectoryView(target.params)
        ? legislatorListContent(
            directoryPageNumber(target.params.page),
            legislatorDirectoryProfileTab(target.params),
          )
        : headOnly(legislatorListPageMetadata(1, { noindex: true }));
    case "ask":
      return headOnly(askPageMetadata(target.params.q));
    case "tab":
      return target.screen === "Tracked"
        ? headOnly(STATIC_PAGE_METADATA["/tracked"])
        : headOnly(homePageMetadata());
    case "findMyLegislator":
      return {
        metadata: STATIC_PAGE_METADATA["/find-my-legislator"],
        snapshot: renderPageSnapshot(findMyLegislatorPageSnapshot()),
      };
    case "moneyLanding":
      return moneyLandingContent();
    case "emailPreferences":
      return headOnly(STATIC_PAGE_METADATA["/email-preferences"]);
    case "commentEmails":
      return headOnly(STATIC_PAGE_METADATA["/comment-emails"]);
    case "unsubscribe":
      return headOnly(STATIC_PAGE_METADATA["/unsubscribe"]);
    case "lobbyingLanding":
      return lobbyingLandingContent();
    case "lobbyingPrincipals":
      return lobbyingDirectoryContent("principals", target.params);
    case "lobbyingLobbyists":
      return lobbyingDirectoryContent("lobbyists", target.params);
    case "lobbyingPrincipal":
      return lobbyingRecordContent("principals", target.slug, target.year);
    case "lobbyingLobbyist":
      return lobbyingRecordContent("lobbyists", target.slug, target.year);
    case "read":
      // The /blog page's own list, so the route to every posted piece exists before
      // any program runs (#1760). The registry is on the server already, so
      // this asks the data service for nothing.
      return {
        metadata: STATIC_PAGE_METADATA["/blog"],
        snapshot: renderPageSnapshot(readPageSnapshot(publishedResearch())),
      };
    case "events":
      return {
        metadata: eventsPageMetadata(),
        snapshot: renderEventPageSnapshot(renderEventsCollection()),
      };
    case "event": {
      const event = eventBySlug(target.slug);
      if (!event) throw new UnknownAddress(`no event ${target.slug}`);
      const now = Date.now();
      return {
        metadata: publishedEventMetadata(event, now),
        snapshot: renderEventPageSnapshot(
          renderEventArticle(event, now, {
            origin: "https://www.alethical.com",
            search: pathWithQuery(query).split("?")[1] ?? "",
          }),
          eventReplayBySlug(event.slug)?.video ? eventPath(event) : undefined,
        ),
      };
    }
    case "readResearch":
    case "readGuides":
    case "readSet": {
      const kind =
        target.kind === "readResearch"
          ? "research"
          : target.kind === "readGuides"
            ? "guides"
            : "set";
      const page = target.kind === "readSet" ? 1 : Number(target.page ?? 1);
      return {
        metadata: readingCollectionMetadata(
          kind,
          page,
          target.kind === "readSet" ? target.slug : undefined,
        ),
        snapshot: renderPageSnapshot(
          readCollectionPageSnapshot(
            kind,
            page,
            target.kind === "readSet" ? target.slug : undefined,
          ),
        ),
      };
    }
    case "shortPosts": {
      const page = Number(target.page ?? 1);
      const selection = shortPostsPage(page);
      return {
        metadata: shortPostsPageMetadata(page, selection.total > 0),
        snapshot: renderPageSnapshot(shortPostsPageSnapshot(page)),
      };
    }
    case "readTopic": {
      const page = Number(target.page ?? 1);
      const selection = topicPage(
        target.topic as Parameters<typeof topicPage>[0],
        page,
      );
      return {
        metadata: readTopicPageMetadata(
          target.topic as Parameters<typeof topicPage>[0],
          page,
          selection.total > 0,
        ),
        snapshot: renderPageSnapshot(
          readTopicPageSnapshot(
            target.topic as Parameters<typeof topicPage>[0],
            page,
          ),
        ),
      };
    }
    case "guide":
    case "research": {
      // Rule 13 separates subject-only search wording from dates-only sharing;
      // an unpublished or unknown slug, or a known piece asked for under the
      // wrong folder, is a genuinely absent page. The piece's own writing goes in
      // the body instead, where the loaded page puts it (#1760) — the `indexed`
      // flag still decides listing on its own. A guide and a research piece are
      // the same document shape, so one branch serves both.
      const piece = researchBySlug(target.slug);
      if (!piece) throw new UnknownAddress(`no piece ${target.slug}`);
      return {
        metadata: researchPageMetadata(piece, piece.searchDescription),
        snapshot: renderPageSnapshot(
          piece.format === "short-post"
            ? shortPostPageSnapshot(piece, target.from)
            : researchPageSnapshot(piece, target.from),
        ),
      };
    }
    case "moneyCommitteeList":
      // Only the plain register is a page worth listing, one numbered page at a
      // time; a typed name or a kind chip is one of effectively unlimited
      // query-string combinations and gets no body and no canonical address.
      return isUnfilteredDirectory(target.params)
        ? committeeListContent(directoryPageNumber(target.params.page))
        : headOnly(committeeListPageMetadata(1, { noindex: true }));
    case "moneyByRace":
      // Filtered/shared views keep their noindex policy, but readers still receive
      // the selected content and the same unfiltered data the app uses for search.
      return moneyByRaceContent(target.params);
    case "moneyRaceGroup":
      return moneyByRaceContent(
        target.year ? { year: target.year } : {},
        target.group,
      );
    case "moneySearch":
      // Still `noindex`: the address is whatever somebody typed, so it is a
      // filtered view rather than a record. A body is not an instruction to a
      // search engine — it is what a reader sees before the program arrives, and
      // this page showed nothing for about 2 seconds (#1966). The results belong
      // to the app; what the first response carries is the page's own explanation
      // and the sentence saying what these records do not cover.
      return {
        metadata: moneySearchPageMetadata(target.params.q),
        snapshot: renderPageSnapshot(moneySearchPageSnapshot(target.params.q)),
      };
    // A filtered view of one free-text spelling, not a record, so `noindex` and no
    // canonical — see §22's table of which money addresses are which. A body is
    // not an instruction to a search engine: it is what a reader sees before the
    // program arrives, and this page drew placeholder rows for about a second
    // while it fetched the page this function can read in the same breath.
    case "paymentsUnderName":
      return paymentsUnderNameContent(target.name, target.role);
    // The whole record is indexable on its bare address; a subject's or a
    // filtered view is head only with noindex (#1945).
    case "outsideSpending":
      return Object.keys(target.params).length === 0
        ? outsideSpendingContent()
        : headOnly(outsideSpendingPageMetadata(target.params));
    case "moneyCommittee":
      return committeeContent(target.slug, target.year, target);
    case "moneyCommitteePayments":
      return committeePaymentsContent(target.slug, target.year, target.tab);
    case "privacy":
      return {
        metadata: STATIC_PAGE_METADATA["/privacy"],
        snapshot: renderPageSnapshot(legalPageSnapshot("/privacy")),
      };
    case "siteMetrics":
      return headOnly(STATIC_PAGE_METADATA["/admin/site-metrics"]);
    case "terms":
      return {
        metadata: STATIC_PAGE_METADATA["/terms"],
        snapshot: renderPageSnapshot(legalPageSnapshot("/terms")),
      };
    case "aboutUs":
      return {
        metadata: STATIC_PAGE_METADATA["/about"],
        snapshot: renderPageSnapshot(aboutPageSnapshot()),
      };
    case "services":
      return {
        metadata: STATIC_PAGE_METADATA["/services"],
        snapshot: renderPageSnapshot(servicesPageSnapshot()),
      };
    case "mailUpload":
      return headOnly(STATIC_PAGE_METADATA["/mail-upload"]);
    case "placement":
      // Head only and noindex: the record's facts load in the browser, and its
      // metadata names the record without any amount, payer or claim.
      return headOnly(placementPageMetadata(target.number));
    case "contactUs":
      return {
        metadata: STATIC_PAGE_METADATA["/about/contact"],
        snapshot: renderPageSnapshot(contactPageSnapshot()),
      };
    case "confirmEmail":
      return headOnly(STATIC_PAGE_METADATA["/confirm"]);
    case "resetPassword":
      return headOnly(STATIC_PAGE_METADATA["/reset"]);
    case "chatSession":
      return headOnly(homePageMetadata());
    case "candidates":
      return {
        metadata: STATIC_PAGE_METADATA["/candidates"],
        snapshot: renderPageSnapshot(candidateLookupPageSnapshot()),
      };
    case "candidateFeatures":
      // Public words only: no candidate name, claim state or account context. Any
      // `candidate` parameter, valid or not, makes this a context view kept out of search.
      return {
        metadata: candidateFeaturesPageMetadata({
          candidateContext: new URLSearchParams(
            pathWithQuery(query).split("?")[1] ?? "",
          ).has("candidate"),
        }),
        snapshot: renderPageSnapshot(candidateFeaturesPageSnapshot()),
      };
    case "personOverview": {
      const record = await getApiResponse<PersonRecord>(
        `/people/${target.personId}`,
      );
      if (!validPersonRecord(record, target.personId))
        throw new DataUnavailable("invalid person record");
      return {
        metadata: personPageMetadata(record),
        snapshot: renderPageSnapshot(personPageSnapshot(record)),
        noStore: true,
      };
    }
    case "candidateProfile": {
      // Only public election records enter this page response. Never call address lookup.
      const record = await getApiResponse<CandidateProfileRecord>(
        `/candidates/${target.candidateId}`,
      );
      if (!validCandidateProfileRecord(record, target.candidateId))
        throw new DataUnavailable("invalid candidate record");
      return {
        metadata: candidateProfileMetadata(record),
        snapshot: renderPageSnapshot(candidateProfilePageSnapshot(record)),
        noStore: true,
      };
    }
    case "notFound":
      throw new UnknownAddress(`unknown address ${path}`);
  }
}

/**
 * The built `index.html`, bundled into this function by the root `vercel.json`.
 * Reading the deployed file avoids a request through the preview login gate. The
 * shell changes only at deploy time, so it is read once per warm instance and held.
 */
let cachedShell: string | null = null;
const PAGE_SHELL_PATH = resolve(process.cwd(), "apps/frontend/dist/index.html");

async function pageShell(): Promise<string> {
  if (cachedShell) return cachedShell;
  const started = performance.now();
  let html: string;
  try {
    html = await readFile(PAGE_SHELL_PATH, "utf8");
  } catch {
    throw new DataUnavailable("could not read the page shell", {
      kind: "unknown",
      source: "shell",
      elapsedMs: elapsedMs(started),
      attemptCount: 0,
    });
  }
  // Proves the bundled file is the real shell rather than an unrelated build file.
  if (!html.includes("alethical:page-head")) {
    throw new DataUnavailable("page shell is missing its head markers", {
      kind: "payload",
      source: "shell",
      elapsedMs: elapsedMs(started),
      attemptCount: 0,
    });
  }
  cachedShell = html;
  return html;
}

const EMAIL_LINK_BOOTSTRAP = `<meta name="referrer" content="no-referrer" />
<meta name="robots" content="noindex,nofollow" />
<script id="alethical-email-link-bootstrap">(function(){var keys=['token_hash','token','type','code','code_verifier','access_token','refresh_token','provider_token','provider_refresh_token','error','error_code','error_description','error_uri','expires_in','expires_at','token_type','state','pending','redirect_to','auth_action','signup'];var search=new URLSearchParams(window.location.search);var rawHash=window.location.hash.replace(/^#/,'');var hash=new URLSearchParams(rawHash);var question=rawHash.indexOf('?');var unusualHash=question===-1?null:new URLSearchParams(rawHash.slice(question+1));var read=function(name){return hash.get(name)};window.__alethicalEmailLink=Object.freeze({tokenHash:read('token_hash'),type:read('type'),pendingReference:read('pending'),signupLink:read('signup')==='link'});var hashHasProtectedValue=keys.some(function(name){return hash.has(name)||(unusualHash&&unusualHash.has(name))});keys.forEach(function(name){search.delete(name);hash.delete(name)});var cleanHash=hashHasProtectedValue?(question!==-1?'':(hash.toString()?'#'+hash.toString():'')):window.location.hash;var clean=window.location.pathname+(search.toString()?'?'+search.toString():'')+cleanHash;window.history.replaceState(null,'',clean)})();</script>`;

const FORGOT_PASSWORD_BOOTSTRAP = `<meta name="robots" content="noindex,nofollow" />
<script id="alethical-forgot-password-bootstrap">(function(){try{window.sessionStorage.setItem('alethical.openSignIn','forgot')}catch(_error){}window.location.replace('/#auth_screen=forgot')})();</script>`;

/**
 * Email-link pages remove their one-use secrets before the app or an outside
 * resource can start. The link data lives only in this page's memory.
 */
function protectedEmailLinkShell(html: string): string {
  const withoutExternalResources = html
    .replace(/<link\b[^>]*\bhref=["']https:\/\/[^>]+>\s*/gi, "")
    .replace(/<script\b[^>]*\bsrc=["']https:\/\/[^>]*><\/script>\s*/gi, "");
  return withoutExternalResources.replace(
    "<head>",
    `<head>\n${EMAIL_LINK_BOOTSTRAP}`,
  );
}

function forgotPasswordBridgeShell(html: string): string {
  return html.replace("<head>", `<head>\n${FORGOT_PASSWORD_BOOTSTRAP}`);
}

const NOT_FOUND_SNAPSHOT = renderPageSnapshot({
  heading: NOT_FOUND_HEADING,
  subheading: "",
  bodyHeading: "What happened",
  body: [NOT_FOUND_DESCRIPTION],
  facts: [],
  bodyIsList: false,
  links: [
    { label: "Home", href: "/" },
    { label: "Browse bills", href: "/bills" },
    { label: "Find legislators", href: "/legislators" },
  ],
});

/**
 * The absolute address to forward to when a record was reached under a spelling
 * other than its own, or null when the requested path already is that address.
 * Every query parameter but the rewrite's own `path` travels with it, so a
 * `?year=2024` or `?tab=money` view of the record is kept. Compared decoded, so
 * an address that differs only in percent-encoding never forwards to itself.
 */
function canonicalRedirect(
  requestedPath: string,
  query: Record<string, QueryValue>,
  content: PageContent,
): string | null {
  const target = content.canonicalRecordPath;
  if (!target) return null;
  const same = (left: string, right: string) => {
    try {
      return decodeURIComponent(left) === decodeURIComponent(right);
    } catch {
      return left === right;
    }
  };
  if (same(requestedPath, target)) return null;
  const drop = new Set(content.canonicalRecordDropParams ?? []);
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (key === "path" || drop.has(key)) continue;
    for (const item of Array.isArray(value) ? value : [value]) {
      if (item !== undefined) params.append(key, item);
    }
  }
  const suffix = params.toString();
  return publicPageUrl(suffix ? `${target}?${suffix}` : target);
}

export default async function handler(
  request: RequestLike,
  response: ResponseLike,
) {
  const started = performance.now();
  const query = request.query ?? {};
  const requestedPath = one(query.path) || "/";
  const pageFamily = failurePageFamily(requestedPath);
  const isEmailLinkPage =
    requestedPath === "/confirm" || requestedPath === "/reset";
  const isForgotPasswordBridge = requestedPath === "/forgot-password";
  const isMailUploadPage = pageFamily === "mailUpload";
  const isPrivateEmailPage =
    requestedPath === "/email-preferences" ||
    requestedPath === "/unsubscribe" ||
    requestedPath === "/comment-emails";
  const isAdminPage = [
    "candidateClaim",
    "candidateManage",
    "adminCandidateClaims",
    "adminUsers",
    "adminSiteMetrics",
    "siteMetrics",
  ].includes(pageFamily);

  let content: PageContent;
  let status = 200;
  try {
    content = isForgotPasswordBridge
      ? headOnly(STATIC_PAGE_METADATA["/reset"])
      : await contentFor(query);
    status = content.status ?? 200;
  } catch (error) {
    if (error instanceof RecordNotFound) {
      content = {
        metadata: notFoundPageMetadata(),
        snapshot: error instanceof UnknownAddress ? NOT_FOUND_SNAPSHOT : "",
      };
      status = 404;
    } else {
      reportPageFailure("content", pageFamily, error, started);
      // A brief outage must never tell a search engine our pages are gone.
      response.setHeader("Content-Type", "text/plain; charset=utf-8");
      response.setHeader("Cache-Control", "no-store");
      if (isPrivateEmailPage || isMailUploadPage)
        response.setHeader("Referrer-Policy", "no-referrer");
      response.setHeader("Retry-After", "120");
      response.status(503).send("This page is temporarily unavailable.");
      return;
    }
  }

  const redirect = canonicalRedirect(requestedPath, query, content);
  if (redirect) {
    response.setHeader("Location", redirect);
    response.setHeader("Cache-Control", OK_CACHE);
    response.setHeader("Vercel-Cache-Tag", PUBLIC_RECORDS_CACHE_TAG);
    response.setHeader("Content-Type", "text/plain; charset=utf-8");
    response.status(301).send(`Moved permanently to ${redirect}`);
    return;
  }

  let html: string;
  try {
    html = injectPageHead(await pageShell(), content.metadata);
    if (isAdminPage || isPrivateEmailPage || isMailUploadPage) {
      html = html.replace(
        /<script\b[^>]*src=["']https:\/\/static\.cloudflareinsights\.com\/beacon\.min\.js["'][^>]*>[\s\S]*?<\/script>/gi,
        "",
      );
    }
    if (isMailUploadPage) {
      html = html.replace(
        "<head>",
        '<head><meta name="referrer" content="no-referrer" /><script src="/mail-upload-bootstrap.js"></script>',
      );
    } else if (isEmailLinkPage) {
      html = protectedEmailLinkShell(html);
    } else if (isForgotPasswordBridge) {
      html = forgotPasswordBridgeShell(html);
    }
  } catch (error) {
    reportPageFailure("shell", pageFamily, error, started);
    response.setHeader("Content-Type", "text/plain; charset=utf-8");
    response.setHeader("Cache-Control", "no-store");
    if (isPrivateEmailPage || isMailUploadPage)
      response.setHeader("Referrer-Policy", "no-referrer");
    response.setHeader("Retry-After", "120");
    response.status(503).send("This page is temporarily unavailable.");
    return;
  }

  // The body text is an improvement to a page that already works, so losing its
  // slot in the shell must not take the page down with it. A missing head marker
  // is the opposite — the page would be nameless — and is still a 503 above. If
  // the slot ever does go missing, `pageSnapshot.test.tsx` fails on the shipped
  // `public/index.html` before a release reaches anyone.
  try {
    // The shipped shell carries Home's snapshot because `/` is served directly
    // from the filesystem. Replacing the slot even with an empty string keeps
    // that Home text off static and filtered pages reached through this handler.
    html = injectPageSnapshot(html, content.snapshot);
  } catch {
    // Serve the page as release 1 did: correct tags, whatever body the shell has.
  }

  // Same reasoning: a page whose records could not be handed on still works, it
  // just fetches them itself as it did before (#1966).
  try {
    html = injectPageData(html, renderPageData(content.data ?? []));
  } catch {
    // Nothing to do — the app's own read is the fallback, and it is the only path
    // every address took until now.
  }

  response.setHeader("Content-Type", "text/html; charset=utf-8");
  if (
    isEmailLinkPage ||
    isForgotPasswordBridge ||
    isAdminPage ||
    isPrivateEmailPage ||
    isMailUploadPage
  ) {
    response.setHeader(
      "Cache-Control",
      isAdminPage || isPrivateEmailPage || isMailUploadPage
        ? "private, no-store"
        : "no-store",
    );
    response.setHeader("Referrer-Policy", "no-referrer");
    response.setHeader("X-Robots-Tag", "noindex, nofollow");
    response.status(status).send(html);
    return;
  }
  response.setHeader(
    "Cache-Control",
    isAdminPage
      ? "private, no-store"
      : content.noStore
        ? "no-store"
        : status === 404
          ? NOT_FOUND_CACHE
          : OK_CACHE,
  );
  if (!content.noStore)
    response.setHeader("Vercel-Cache-Tag", PUBLIC_RECORDS_CACHE_TAG);
  if (content.metadata.noindex) response.setHeader("X-Robots-Tag", "noindex");
  response.status(status).send(html);
}
