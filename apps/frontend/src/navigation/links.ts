/**
 * Real anchors for in-app navigation.
 *
 * A React Native `Pressable` renders as a `<div>` on web, so a card or nav row
 * that navigates by calling `navigation.navigate(...)` has no URL in the markup:
 * right-click has no "Open link in new tab", ⌘/Ctrl-click and middle-click do
 * nothing, and the status bar shows no destination. Every in-app destination is
 * already URL-addressable (grounded-answers.md rule 5, "Anything linked to must
 * be URL-addressable"), so the URL just has to reach the DOM.
 *
 * `linkProps(href, onPress)` supplies it. On web react-native-web renders any
 * View/Text/Pressable carrying an `href` as an `<a href>`, which is what gives
 * the browser its native link behaviour. A plain left-click is still handled
 * in-app (preventDefault + navigate) so navigation stays a client-side
 * transition with no full page reload; every modified click is left to the
 * browser so it opens a new tab or window exactly as it would on any site.
 *
 * `routePath` builds the href from the same route → path switch the address bar
 * uses (`pathForRoute` in navigation/webRoutes.ts), so a link's URL and the URL
 * the router lands on after navigating cannot drift apart.
 */
import { Platform, type GestureResponderEvent } from 'react-native';

import type { PieceTraits } from '../lib/research';
import type { RootStackParamList } from './types';
import { pathForRoute } from './webRoutes';
import { recordOfficialSourceOpen } from '../lib/siteMetricEvents';

const isWeb = Platform.OS === 'web';

/**
 * Paths for the destinations screens link to. Thin wrappers over `pathForRoute`
 * so a call site names the route and its params rather than hand-writing a URL
 * template that can fall out of step with the router.
 */
export const routePath = {
  home: () => pathForRoute({ name: 'Home' }),
  ask: (params?: RootStackParamList['Ask']) => pathForRoute({ name: 'Ask', params }),
  bills: (params?: RootStackParamList['Bills']) => pathForRoute({ name: 'Bills', params }),
  legislators: (params?: RootStackParamList['Legislators']) =>
    pathForRoute({ name: 'Legislators', params }),
  tracked: () => pathForRoute({ name: 'Tracked' }),
  bill: (billId: string, params?: Omit<RootStackParamList['BillDetail'], 'billId'>) =>
    pathForRoute({ name: 'BillDetail', params: { billId, ...params } }),
  legislator: (
    legislatorId: string,
    params?: Omit<RootStackParamList['LegislatorProfile'], 'legislatorId'>,
  ) => pathForRoute({ name: 'LegislatorProfile', params: { legislatorId, ...params } }),
  vote: (billId: string, voteEventId: string) =>
    pathForRoute({ name: 'VoteDetail', params: { billId, voteEventId } }),
  findMyLegislator: () => pathForRoute({ name: 'FindMyLegislator' }),
  money: () => pathForRoute({ name: 'MoneyLanding' }),
  emailPreferences: () => pathForRoute({ name: 'EmailPreferences' }),
  unsubscribe: () => pathForRoute({ name: 'Unsubscribe' }),
  lobbying: (params?: RootStackParamList['LobbyingLanding']) =>
    pathForRoute({ name: 'LobbyingLanding', params }),
  lobbyingPrincipals: (params?: RootStackParamList['LobbyingPrincipals']) =>
    pathForRoute({ name: 'LobbyingPrincipals', params }),
  lobbyingLobbyists: (params?: RootStackParamList['LobbyingLobbyists']) =>
    pathForRoute({ name: 'LobbyingLobbyists', params }),
  lobbyingPrincipal: (slug: string, year?: string) =>
    pathForRoute({ name: 'LobbyingPrincipal', params: { slug, year } }),
  lobbyingLobbyist: (slug: string, year?: string) =>
    pathForRoute({ name: 'LobbyingLobbyist', params: { slug, year } }),
  read: () => pathForRoute({ name: 'Read' }),
  research: (slug: string) => pathForRoute({ name: 'Research', params: { slug } }),
  guide: (slug: string) => pathForRoute({ name: 'Guide', params: { slug } }),
  /** A piece's own address, whichever kind it is. One place decides the folder. */
  piece: (piece: { slug: string; traits: PieceTraits }) => {
    return piece.traits.research ? routePath.research(piece.slug) : routePath.guide(piece.slug);
  },
  moneyCommittees: (params?: RootStackParamList['CommitteeList']) =>
    pathForRoute({ name: 'CommitteeList', params }),
  moneyRaces: (params?: RootStackParamList['MoneyByRace']) =>
    pathForRoute({ name: 'MoneyByRace', params }),
  moneySearch: (params?: RootStackParamList['MoneySearch']) =>
    pathForRoute({ name: 'MoneySearch', params }),
  /** Every payment filed under one printed name. Both the spelling and the role
   *  ride in the address, so the page a reader opened is one they can send. */
  moneyPaymentsUnderName: (name: string, role: string, q?: string) =>
    pathForRoute({ name: 'PaymentsUnderName', params: { name, role, q } }),
  /** The outside-spending record: the whole file, or one subject's view. */
  moneyOutsideSpending: (params?: RootStackParamList['OutsideSpending']) =>
    pathForRoute({ name: 'OutsideSpending', params }),
  moneyCommittee: (slug: string, params?: Omit<RootStackParamList['CommitteeMoney'], 'slug'>) =>
    pathForRoute({ name: 'CommitteeMoney', params: { slug, ...params } }),
  moneyCommitteePayments: (
    slug: string,
    params?: Omit<RootStackParamList['CommitteePayments'], 'slug'>,
  ) => pathForRoute({ name: 'CommitteePayments', params: { slug, ...params } }),
  privacy: () => pathForRoute({ name: 'Privacy' }),
  adminUsers: () => pathForRoute({ name: 'AdminUsers' }),
  adminSiteMetrics: () => pathForRoute({ name: 'AdminSiteMetrics' }),
  siteMetrics: () => pathForRoute({ name: 'SiteMetrics' }),
  terms: () => pathForRoute({ name: 'Terms' }),
  aboutUs: () => pathForRoute({ name: 'AboutUs' }),
  services: () => pathForRoute({ name: 'Services' }),
  mailUpload: () => pathForRoute({ name: 'MailUpload' }),
  placement: (number: number | string) =>
    pathForRoute({ name: 'PlacementRecord', params: { number: String(number) } }),
  contactUs: (params?: RootStackParamList['ContactUs']) =>
    pathForRoute({ name: 'ContactUs', params }),
};

/**
 * The click a browser is expected to handle itself rather than the app: ⌘-click
 * and Ctrl-click (new tab), Shift-click (new window), Alt-click (download), and
 * any non-primary mouse button. Middle-click fires `auxclick` rather than
 * `click` in current browsers, so it never reaches here at all — the button
 * check is belt-and-braces for anything that does dispatch one.
 *
 * react-native-web hands `onPress` the underlying click event, so these fields
 * are the real DOM ones (see PressResponder's `onClick`).
 */
type WebClickFields = {
  metaKey?: boolean;
  ctrlKey?: boolean;
  shiftKey?: boolean;
  altKey?: boolean;
  button?: number;
  preventDefault?: () => void;
};

function browserHandlesClick(event: GestureResponderEvent | undefined) {
  const click = event as unknown as WebClickFields | undefined;
  if (!click) {
    return false;
  }
  return Boolean(
    click.metaKey ||
    click.ctrlKey ||
    click.shiftKey ||
    click.altKey ||
    (typeof click.button === 'number' && click.button !== 0),
  );
}

/**
 * Props that make a Pressable/Text a genuine link to an in-app page. Spread them
 * and drop the separate `onPress`/`accessibilityRole` — for example:
 *
 *     <Pressable {...linkProps(routePath.bill(bill.id), onOpen)} style={...}>
 *
 * On native there is no `href` to add, so this collapses to the role and the
 * original handler.
 *
 * Only apply it to an element that isn't already inside another link: nesting
 * one `<a>` in another is invalid markup and reads as a single confused control
 * to a screen reader.
 */
export function linkProps(
  href: string,
  onPress?: (event: GestureResponderEvent) => void,
): {
  accessibilityRole: 'link';
  href?: string;
  onPress?: (event: GestureResponderEvent) => void;
} {
  if (!isWeb) {
    return { accessibilityRole: 'link', onPress };
  }

  // A real href without an in-app destination belongs to the browser.
  if (!onPress) return { accessibilityRole: 'link', href };

  return {
    accessibilityRole: 'link',
    href,
    onPress: (event: GestureResponderEvent) => {
      if (browserHandlesClick(event)) {
        return;
      }
      // Without this the browser would follow the href itself and reload the
      // whole app instead of transitioning to the next screen in place.
      (event as unknown as WebClickFields)?.preventDefault?.();
      onPress(event);
    },
  };
}

type BackHistory = {
  hasBack: () => boolean;
  goBack: () => void;
};

const browserBackHistory: BackHistory = {
  hasBack: () => false,
  goBack: () => window.history.back(),
};

/**
 * Props for a resolved named return. Historical restoration must be explicitly
 * proven to match the advertised href; an unspecified history follows that href.
 * Modified clicks remain native browser actions.
 */
export function backLinkProps(
  href: string,
  onNativePress: (event: GestureResponderEvent) => void,
  history: BackHistory = browserBackHistory,
  /** With no prior entry, move inside the app instead of loading the href afresh, where a
   * page holds answers in memory that a fresh load would lose. Off by default. */
  inAppWhenNoBack = false,
): {
  accessibilityRole: 'link';
  href?: string;
  onPress: (event: GestureResponderEvent) => void;
} {
  if (!isWeb) {
    return { accessibilityRole: 'link', onPress: onNativePress };
  }

  return {
    accessibilityRole: 'link',
    href,
    onPress: (event: GestureResponderEvent) => {
      if (browserHandlesClick(event)) return;
      if (!history.hasBack()) {
        if (!inAppWhenNoBack) return;
        (event as unknown as WebClickFields)?.preventDefault?.();
        onNativePress(event);
        return;
      }
      (event as unknown as WebClickFields)?.preventDefault?.();
      history.goBack();
    },
  };
}

/**
 * Wraps the `onPress` of a control that sits INSIDE a link — the author name, the
 * roll-calls chip and the Track button inside a bill card — so the surrounding
 * link doesn't fire on top of it.
 *
 * Such a control can't be a link of its own (an `<a>` inside an `<a>` is invalid
 * markup), and `stopPropagation` alone is not enough: it stops the card's own
 * handler, but the browser still performs the click's default action, which for
 * anything inside an anchor means following that anchor's URL. The result would
 * be the control doing its job and the page reloading onto the card's
 * destination. Cancelling the click as well is what keeps the two apart.
 *
 * A ⌘/Ctrl/Shift-click gets the same treatment on purpose: the browser would open
 * the surrounding card's URL, which is not the URL the person clicked. Sending
 * them to the right place in the current tab beats sending them to the wrong
 * place in a new one. Giving these controls real new-tab behaviour needs the card
 * markup restructured — issue #760.
 */
export function pressInsideLink(onPress?: (event: GestureResponderEvent) => void) {
  return (event: GestureResponderEvent) => {
    (event as unknown as WebClickFields)?.preventDefault?.();
    event?.stopPropagation?.();
    onPress?.(event);
  };
}

/**
 * Props for a link out to an official source (revisor.mn.gov, house.mn.gov, a
 * roll-call record). On web these become a plain `<a href target="_blank">`, so
 * the browser opens the new tab itself — right-click, ⌘-click and "Copy link
 * address" all work, and the URL shows in the status bar before the click. The
 * `onPress` is kept for native only, where there is no anchor and the URL has to
 * be handed to the OS (`Linking.openURL`).
 *
 * On web the handler is deliberately dropped: leaving a `window.open` call
 * alongside the href would open the destination twice on a single click.
 */
export function externalLinkProps(
  url: string,
  onPress?: (event: GestureResponderEvent) => void,
): {
  accessibilityRole: 'link';
  href?: string;
  hrefAttrs?: { target: '_blank'; rel: string };
  onPress?: (event: GestureResponderEvent) => void;
} {
  if (!isWeb) {
    return {
      accessibilityRole: 'link',
      onPress: (event: GestureResponderEvent) => {
        recordOfficialSourceOpen(url);
        onPress?.(event);
      },
    };
  }

  return {
    accessibilityRole: 'link',
    href: url,
    hrefAttrs: { target: '_blank', rel: 'noopener noreferrer' },
    onPress: () => recordOfficialSourceOpen(url),
  };
}
