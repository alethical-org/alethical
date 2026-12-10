import { useEffect, type ReactNode } from 'react';

import { useResearchSession } from './auth/session';
import { InvestigationEntry } from './investigation/answerRequest';
import { Investors } from './landing/Investors';
import { Landing } from './landing/Landing';
import './landing/fonts.css';
import { AuthReturn } from './pages/AuthReturn';
import { Dashboard } from './pages/Dashboard';
import { NoAccess } from './pages/NoAccess';
import { SignIn } from './pages/SignIn';
import { Checking, NotFound, Unavailable } from './pages/Status';
import { useAdminAccess } from './pages/policyAds/admin';
import { navigate, useLocation } from './router';
import { DeferredScreen, lazyScreen, ScreenReady, useScreenFocus } from './routeLoading';
import { isBuilt, matchRoute, safeReturnPath, type RouteMatch, type RouteName } from './routes';
import { AppShell } from './shell/AppShell';
import './ui/finance.css';

const OfficerRecords = lazyScreen(() =>
  import('./pages/roles/OfficerRecords').then((m) => ({
    default: m.OfficerRecords,
  })),
);
const RaceWatch = lazyScreen(() =>
  import('./investigation/RaceWatch').then((m) => ({ default: m.RaceWatch })),
);
const VendorNames = lazyScreen(() =>
  import('./investigation/VendorNames').then((m) => ({
    default: m.VendorNames,
  })),
);
const ResearchTopic = lazyScreen(() =>
  import('./investigation/ResearchTopic').then((m) => ({
    default: m.ResearchTopic,
  })),
);
const Investigation = lazyScreen(() =>
  import('./investigation/Investigation').then((m) => ({
    default: m.Investigation,
  })),
);
const SourceDocument = lazyScreen(() =>
  import('./investigation/SourceDocument').then((m) => ({
    default: m.SourceDocument,
  })),
);
const WorkspacePage = lazyScreen(() =>
  import('./workspace/WorkspacePage').then((m) => ({
    default: m.WorkspacePage,
  })),
);

const ElectionSource = lazyScreen(() =>
  import('./pages/elections/Source').then((module) => ({
    default: module.ElectionSource,
  })),
);
const PaymentsUnderName = lazyScreen(() =>
  import('./pages/PaymentsUnderName').then((module) => ({
    default: module.PaymentsUnderName,
  })),
);
const MoneyByRace = lazyScreen(() =>
  import('./pages/MoneyByRace').then((module) => ({
    default: module.MoneyByRace,
  })),
);
const LegacyVendors = lazyScreen(() =>
  import('./investigation/LegacyVendors').then((m) => ({
    default: m.LegacyVendors,
  })),
);
const Lobbying = lazyScreen(() =>
  import('./pages/Lobbying').then((module) => ({
    default: module.LobbyingEntry,
  })),
);
const Lobbyist = lazyScreen(() =>
  import('./pages/Lobbyist').then((module) => ({ default: module.Lobbyist })),
);
const Principal = lazyScreen(() =>
  import('./pages/Principal').then((module) => ({ default: module.Principal })),
);
const Organization = lazyScreen(() =>
  import('./pages/Organization').then((module) => ({
    default: module.Organization,
  })),
);
const DonorsByEmployer = lazyScreen(() =>
  import('./pages/DonorsByEmployer').then((module) => ({
    default: module.DonorsByEmployer,
  })),
);
const SearchResults = lazyScreen(() =>
  import('./search/RecordLookup').then((module) => ({
    default: module.LookupPage,
  })),
);
const MediaBuys = lazyScreen(() =>
  import('./pages/MediaBuys').then((module) => ({ default: module.MediaBuys })),
);
const PolicyAdStudio = lazyScreen(() =>
  import('./pages/PolicyAds').then((module) => ({
    default: module.PolicyAdStudio,
  })),
);
const PolicyAdRequest = lazyScreen(() =>
  import('./pages/PolicyAds').then((module) => ({
    default: module.PolicyAdRequest,
  })),
);
const PolicyAdForm = lazyScreen(() =>
  import('./pages/PolicyAdForm').then((module) => ({
    default: module.PolicyAdForm,
  })),
);
const PolicyAdReviews = lazyScreen(() =>
  import('./pages/PolicyAdReviews').then((module) => ({
    default: module.PolicyAdReviews,
  })),
);
const CheckStationFiles = lazyScreen(() =>
  import('./pages/CheckStationFiles').then((module) => ({
    default: module.CheckStationFiles,
  })),
);
const StationFile = lazyScreen(() =>
  import('./pages/StationFile').then((module) => ({
    default: module.StationFile,
  })),
);
const StationFolder = lazyScreen(() =>
  import('./pages/StationRecords').then((module) => ({
    default: module.StationFolder,
  })),
);
const TVStation = lazyScreen(() =>
  import('./pages/StationRecords').then((module) => ({
    default: module.TVStation,
  })),
);
const PrintedAgency = lazyScreen(() =>
  import('./pages/StationRecords').then((module) => ({
    default: module.PrintedAgency,
  })),
);
const People = lazyScreen(() =>
  import('./pages/People').then((module) => ({ default: module.PeopleEntry })),
);
const Person = lazyScreen(() =>
  import('./pages/Person').then((module) => ({ default: module.Person })),
);
const MoneyConnections = lazyScreen(() =>
  import('./pages/MoneyConnections').then((module) => ({
    default: module.MoneyConnections,
  })),
);
const CandidateProfile = lazyScreen(() =>
  import('./pages/Candidate').then((module) => ({
    default: module.CandidateProfile,
  })),
);
const LegislatorProfile = lazyScreen(() =>
  import('./pages/Legislator').then((module) => ({
    default: module.LegislatorProfile,
  })),
);
const CampaignMoney = lazyScreen(() =>
  import('./pages/CampaignMoney').then((module) => ({
    default: module.CampaignMoney,
  })),
);
const Committee = lazyScreen(() =>
  import('./pages/Committee').then((module) => ({ default: module.Committee })),
);
const CommitteeMembers = lazyScreen(() =>
  import('./pages/CommitteeMembers').then((module) => ({
    default: module.CommitteeMembers,
  })),
);
const Legislation = lazyScreen(() =>
  import('./pages/Legislation').then((module) => ({
    default: module.LegislationEntry,
  })),
);
const Bill = lazyScreen(() => import('./pages/Bill').then((module) => ({ default: module.Bill })));
const RollCall = lazyScreen(() =>
  import('./pages/RollCall').then((module) => ({ default: module.RollCall })),
);

/** Each built signed-in screen. A route missing here answers "not found". */
const Following = lazyScreen(() =>
  import('./following/FollowingPage').then((module) => ({
    default: module.FollowingPage,
  })),
);

const SCREENS: Partial<Record<RouteName, (match: RouteMatch) => ReactNode>> = {
  following: () => <Following />,
  home: () => <Dashboard />,
  'race-watch': () => <RaceWatch />,
  'vendor-names': () => <VendorNames />,
  'research-topic': (match) => <ResearchTopic topic={match.params.topic} />,
  research: () => <Dashboard />,
  'public-copy': (match) => <SourceDocument id={match.params.id} publicCopy />,
  'source-document': (match) => <SourceDocument id={match.params.id} />,
  reports: (match) => <WorkspacePage page="reports" id={match.params.id} />,
  report: (match) => <WorkspacePage page="report" id={match.params.id} />,
  'saved-searches': (match) => <WorkspacePage page="saved-searches" id={match.params.id} />,
  matters: (match) => <WorkspacePage page="matters" id={match.params.id} />,
  matter: (match) => <WorkspacePage page="matter" id={match.params.id} />,
  watchlists: (match) => <WorkspacePage page="watchlists" id={match.params.id} />,
  watchlist: (match) => <WorkspacePage page="watchlist" id={match.params.id} />,
  'election-source': (match) => <ElectionSource match={match} />,
  'media-buys': () => <MediaBuys />,
  'check-station-files': () => <CheckStationFiles />,
  'policy-ads': () => <PolicyAdStudio />,
  'policy-ad': (match) => <PolicyAdRequest match={match} />,
  'policy-ad-new': () => <PolicyAdForm />,
  'policy-ad-reviews': () => <PolicyAdReviews />,
  'station-file': (match) => <StationFile match={match} />,
  'station-folder': (match) => <StationFolder match={match} />,
  station: (match) => <TVStation match={match} />,
  'printed-agency-name': (match) => <PrintedAgency match={match} />,
  'payments-under-name': (match) => <PaymentsUnderName match={match} />,
  'payments-name-search': (match) => <PaymentsUnderName match={match} />,
  'money-by-race': (match) => <MoneyByRace match={match} />,
  recipients: () => <LegacyVendors />,
  lobbying: (match) => <Lobbying match={match} />,
  lobbyist: (match) => <Lobbyist match={match} />,
  principal: (match) => <Principal match={match} />,
  organization: (match) => <Organization match={match} />,
  employers: (match) => <DonorsByEmployer match={match} />,
  employer: (match) => <DonorsByEmployer match={match} />,
  search: () => <SearchResults />,
  officers: (match) => <OfficerRecords match={match} />,
  officer: (match) => <OfficerRecords match={match} />,
  legislators: (match) => <People match={match} />,
  candidates: (match) => <People match={match} />,
  people: (match) => <People match={match} />,
  person: (match) => <Person match={match} />,
  'money-connections': () => <MoneyConnections />,
  candidate: (match) => <CandidateProfile match={match} />,
  legislator: (match) => <LegislatorProfile match={match} />,
  'campaign-money': (match) => <CampaignMoney match={match} />,
  committee: (match) => <Committee match={match} />,
  'committee-members': (match) => <CommitteeMembers match={match} />,
  legislation: (match) => <Legislation match={match} />,
  bill: (match) => <Bill match={match} />,
  'roll-call': (match) => <RollCall match={match} />,
};

/** The whole Alethical.AI site while its signed-in screens are on. */
export function App() {
  const location = useLocation();
  const { status, accessToken, canEdit, userId } = useResearchSession();
  const found = matchRoute(location.pathname);
  // An address whose screen is not built answers exactly as an unknown one.
  const editorOnly =
    found?.route.name === 'check-station-files' ||
    found?.route.name === 'station-file' ||
    found?.route.name === 'identities';
  // Policy ad reviews is for Alethical admins only; any other account gets the
  // same Page not found as an unknown address.
  const adminOnly = found?.route.name === 'policy-ad-reviews';
  const isAdmin = useAdminAccess(adminOnly && status === 'granted');
  const match =
    found &&
    isBuilt(found.route.name) &&
    (!editorOnly || canEdit) &&
    (!adminOnly || isAdmin !== false)
      ? found
      : null;
  const signedOutRoute = match?.route.signedOut === true || match?.route.name === 'following';
  const retiredInvestorRoute = match?.route.name === 'investor-access';

  // A page's own title only once the reader can see that page.
  const pageVisible = signedOutRoute || status === 'granted';
  useEffect(() => {
    if (match?.route.name === 'landing') document.title = 'Alethical.AI';
    else if (match?.route.name === 'investors') document.title = 'Alethical.AI for investors';
    else if (!pageVisible) document.title = 'Alethical.AI';
    else if (match?.route.name === 'search') document.title = 'Search · Alethical.AI';
    else if (match?.route.name === 'investigate') {
      const params = new URLSearchParams(location.search);
      const title = params.has('cat') ? 'Search' : params.get('q')?.trim() || 'Search';
      document.title = title + ' · Alethical.AI';
    } else if (match) document.title = `${match.route.title} · Alethical.AI`;
    else document.title = 'Page not found · Alethical.AI';
  }, [match, pageVisible, location.search]);

  useEffect(() => {
    if (retiredInvestorRoute) {
      const next = new URLSearchParams(location.search).get('next');
      navigate(
        next ? '/sign-in?' + new URLSearchParams({ next: safeReturnPath(next, true) }) : '/sign-in',
        { replace: true },
      );
    } else if (location.pathname === '/research' && status === 'granted') {
      navigate('/home' + location.search + location.hash, { replace: true });
    } else if (!signedOutRoute && status === 'signed-out') {
      const next = safeReturnPath(location.pathname + location.search + window.location.hash, true);
      navigate(`/sign-in?next=${encodeURIComponent(next)}`, {
        replace: true,
      });
    }
  }, [location, signedOutRoute, status, retiredInvestorRoute]);

  // When the screen changes after the first one, focus its heading so keyboard
  // and screen-reader users start at the new content. The first screen keeps
  // the browser's own starting point.
  const signInShowsUnavailable =
    match?.route.name === 'sign-in' && accessToken !== null && status === 'unavailable';
  const screen = signedOutRoute
    ? `${location.pathname}|${signInShowsUnavailable ? 'unavailable' : 'page'}`
    : `${location.pathname}|${status === 'granted' ? 'page' : status}`;
  const ready = useScreenFocus(screen);
  const eager = (content: ReactNode) => <ScreenReady onReady={ready}>{content}</ScreenReady>;

  // The landing page is for everyone, signed in or not (Design decision D20).
  if (match?.route.name === 'landing')
    return eager(status === 'no-access' ? <NoAccess /> : <Landing />);
  if (retiredInvestorRoute) return eager(<Checking />);
  if (match?.route.name === 'sign-in') return eager(<SignIn />);
  if (match?.route.name === 'investors') return eager(<Investors />);
  if (match?.route.name === 'following' && status === 'signed-out')
    return (
      <DeferredScreen resetKey="following-signed-out" onReady={ready}>
        <Following />
      </DeferredScreen>
    );
  if (match?.route.name === 'auth-return') return eager(<AuthReturn />);
  if (status === 'loading' || status === 'checking' || status === 'signed-out')
    return eager(<Checking />);
  if (status === 'no-access') return eager(<NoAccess />);
  if (status === 'unavailable') return eager(<Unavailable />);
  const render = match ? SCREENS[match.route.name] : undefined;
  // These address pairs render the same page and retain its in-place search state.
  const family =
    match?.route.name === 'payments-name-search'
      ? 'payments-under-name'
      : match?.route.name === 'employer'
        ? 'employers'
        : match?.route.name;
  const showScreen = (children: ReactNode) => (
    <DeferredScreen
      key={family ?? 'not-found'}
      resetKey={location.pathname + location.search}
      onReady={ready}
    >
      {children}
    </DeferredScreen>
  );
  return (
    <AppShell
      key={userId + ':' + canEdit}
      section={
        match?.route.name === 'home'
          ? 'dashboard'
          : match?.route.name === 'matters' || match?.route.name === 'matter'
            ? 'clients'
            : match?.route.name === 'watchlists' || match?.route.name === 'watchlist'
              ? 'watchlists'
              : [
                    'report',
                    'reports',
                    'saved-searches',
                    'policy-ads',
                    'policy-ad-new',
                    'policy-ad',
                    'policy-ad-reviews',
                  ].includes(match?.route.name ?? '')
                ? undefined
                : 'research'
      }
    >
      {match?.route.name === 'investigate' ? (
        <InvestigationEntry>
          {(request) => showScreen(<Investigation request={request} />)}
        </InvestigationEntry>
      ) : (
        showScreen(render && match ? render(match) : <NotFound />)
      )}
    </AppShell>
  );
}
