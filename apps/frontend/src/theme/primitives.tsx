import { ReactNode, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useNavigation, useRoute } from '@react-navigation/native';
import {
  ActivityIndicator,
  Modal,
  Platform,
  Pressable,
  ScrollView,
  StyleProp,
  StyleSheet,
  Text,
  View,
  ViewProps,
  ViewStyle,
} from 'react-native';
import Svg, { Circle, G, Path, Rect } from 'react-native-svg';
import { ArrowRight, ChevronDown, ChevronUp, Menu, X } from '../components/icons';

import { theme } from './tokens';
import { getPageBackgroundStyle } from './pageBackground';
import { useUnavailableControl } from '../components/billDetail/interactions';
import {
  IaItem,
  MenuKey,
  NAV_BAR,
  mobileNavRoadmapLabels,
  navDropdownItems,
} from '../navigation/ia';
import { linkProps, routePath } from '../navigation/links';
import { loadOnDemand } from '../lib/loadOnDemand';
import { SOCIAL_ACCOUNTS } from '../lib/socialLinks';
import { pathForRoute } from '../navigation/webRoutes';
import { NAV_ITEM_HREFS, currentNavItemId, navigateTopNavItem } from '../navigation/topNavRoutes';
import { useReducedMotion } from '../hooks/useReducedMotion';
import { useResponsive } from '../hooks/useResponsive';
import { useAuth } from '../providers/AuthProvider';
import { useSignInModal } from '../providers/signInModalContext';
import {
  AccountAvatarButton,
  AccountDrawerRow,
  AccountNavButton,
} from '../components/auth/accountControls';

// Reusable primitives for the redesign, built on the green token system
// (see theme/tokens.ts and docs/design/design-principles.md). Web-first.

const isWeb = Platform.OS === 'web';
const t = theme;
const FooterSocialIconLink = loadOnDemand(
  () =>
    import('../components/SocialIconLink').then(({ SocialIconLink }) => ({
      default: SocialIconLink,
    })),
  { kind: 'optional' },
);

function useHover(): [boolean, { onHoverIn: () => void; onHoverOut: () => void }] {
  const [hovered, setHovered] = useState(false);
  return [hovered, { onHoverIn: () => setHovered(true), onHoverOut: () => setHovered(false) }];
}

/** Link props for one nav row — a real anchor when the row has somewhere to go. */
function navRowLinkProps(item: IaItem, onPress?: (item: IaItem) => void) {
  const press = () => onPress?.(item);
  const href = NAV_ITEM_HREFS[item.id];
  return href ? linkProps(href, press) : { accessibilityRole: 'link' as const, onPress: press };
}

/**
 * The id of the nav row that points at the page being viewed, so the bar and the
 * phone drawer can mark it `aria-current="page"` — the same mark the bill header,
 * the section rail, the profile tabs and the search dropdowns already put on
 * their own current thing, and the one thing the nav never did.
 *
 * Read off the live route rather than `window.location`: the address bar is
 * written in an effect after the screen renders, so reading it here would leave
 * the mark one navigation behind. Every row that can be marked calls this
 * itself, which keeps the id out of 3 layers of props.
 */
function useCurrentNavItemId(): string | null {
  const route = useRoute();
  return currentNavItemId(
    pathForRoute({
      name: route.name as Parameters<typeof pathForRoute>[0]['name'],
      params: route.params as Record<string, unknown> | undefined,
    }),
  );
}

// --- Neutral page background. Phone widths use the plain base color. ---
export function PageBackground({
  children,
  flat = false,
  candidateSurface = false,
}: {
  children: ReactNode;
  flat?: boolean;
  candidateSurface?: boolean;
}) {
  const { isMobile } = useResponsive();
  const backgroundStyle = candidateSurface
    ? { backgroundColor: '#fbfcfd' }
    : flat
      ? { backgroundColor: '#f2f4f3' }
      : getPageBackgroundStyle(isMobile);
  // Dots are drawn page-relative inside the scroll content (see PageDots), not here,
  // so they scroll with the page and fade near the top and bottom like the mockup.
  return <View style={[styles.pageBg, backgroundStyle]}>{children}</View>;
}

// Page-relative dot grid: place as the first child of the scroll content (which
// must be position: relative). Scrolls with the page and fades near the top and
// just above the footer, so the white cards below sit on plainer background.
function PageDots() {
  if (!isWeb) {
    return null;
  }
  const mask =
    'linear-gradient(to bottom, transparent 0px, transparent 150px, #000 280px, #000 calc(100% - 180px), transparent 100%)';
  const dots: any = {
    position: 'absolute',
    top: 0,
    left: 0,
    right: 0,
    bottom: 0,
    backgroundImage: 'radial-gradient(rgba(17,21,15,0.07) 1.4px, transparent 1.5px)',
    backgroundSize: '30px 30px',
    maskImage: mask,
    WebkitMaskImage: mask,
  };
  return <View pointerEvents="none" style={dots} />;
}

export function Container({
  children,
  style,
  testID,
}: {
  children: ReactNode;
  style?: StyleProp<ViewStyle>;
  testID?: string;
}) {
  const { isMobile } = useResponsive();
  return (
    <View testID={testID} style={[styles.container, isMobile && styles.containerMobile, style]}>
      {children}
    </View>
  );
}

// --- Brand logo: twin-peak mark (two sharp triangles) + the ALETHICAL wordmark
//     as live Space Grotesk text (weight 500, letter-spacing 0.16em, vertically
//     centered on the mark) — matching the brand lockup SVG. `variant`: 'nav'
//     renders mark + wordmark in the top bar (a touch smaller on phones so the
//     wordmark still fits beside Sign in + menu); 'menu' renders the mark alone
//     for the drawer header. tone sets the fill for dark vs light surfaces. ---
const MARK_ASPECT = 84 / 82; // near-square twin-peak mark
const MARK_PATH = 'M0 82 L38 0 L38 82 Z M84 82 L46 0 L46 82 Z';

function LogoMark({ height, fill }: { height: number; fill: string }) {
  return (
    <Svg width={height * MARK_ASPECT} height={height} viewBox="0 0 84 82" fill="none">
      <Path d={MARK_PATH} fill={fill} />
    </Svg>
  );
}

function Logo({
  tone = 'dark',
  variant = 'nav',
}: {
  tone?: 'dark' | 'light';
  variant?: 'nav' | 'menu';
}) {
  const { isMobile, isDesktop } = useResponsive();
  const light = tone === 'light';
  const fill = light ? t.colors.white : t.colors.ink;

  // Drawer header: mark alone.
  if (variant === 'menu') {
    return (
      <View accessibilityRole="image" accessibilityLabel="Alethical">
        <LogoMark height={26} fill={fill} />
      </View>
    );
  }

  // Match the accepted shared header at each layout band.
  const markH = isMobile ? 26 : isDesktop ? 40 : 34;
  const fontSize = isMobile ? 19 : isDesktop ? 25 : 30;
  return (
    <View
      style={{ flexDirection: 'row', alignItems: 'center', gap: Math.round(markH * 0.4) }}
      accessibilityRole="image"
      accessibilityLabel="Alethical"
    >
      <LogoMark height={markH} fill={fill} />
      <Text
        style={{
          fontFamily: t.typography.wordmark,
          fontWeight: '600',
          fontSize,
          lineHeight: fontSize,
          letterSpacing: fontSize * 0.16,
          color: fill,
        }}
      >
        ALETHICAL
      </Text>
    </View>
  );
}

// --- Shared navigation dropdowns (docs/product-onboarding/site-navigation-guide.md) ---

/** Dropdown-row icon tiles — inline SVGs lifted from the DC source. */
/** The upload arrow shared by the More menu's mail row and the homepage mail card. */
export function UploadIconPaths({ color }: { color: string }) {
  return (
    <>
      <Path
        d="M12 15.5V4.5 M7.5 9 12 4.5 16.5 9"
        stroke={color}
        strokeWidth={2}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <Path
        d="M4.5 14v4a1.5 1.5 0 0 0 1.5 1.5h12a1.5 1.5 0 0 0 1.5-1.5v-4"
        stroke={color}
        strokeWidth={2}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </>
  );
}

function MenuRowIcon({ itemId, disabled }: { itemId: string; disabled?: boolean }) {
  const c = disabled ? '#a4aba5' : t.colors.brand.graphics;
  return (
    <View style={[styles.menuRowIconTile, disabled && styles.menuRowIconTileDisabled]}>
      <Svg width={22} height={22} viewBox="0 0 24 24" fill="none" aria-hidden>
        {itemId === 'search-bills' || itemId === 'track-bills' ? (
          <>
            <Path
              d="M8 3h6l4 4v13a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z"
              stroke={c}
              strokeWidth={2}
              strokeLinejoin="round"
            />
            <Path
              d="M14 3v4h4M10 12h5M10 16h4"
              stroke={c}
              strokeWidth={2}
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </>
        ) : null}
        {itemId === 'search-legislators' ||
        itemId === 'track-legislators' ||
        itemId === 'track-candidates' ? (
          <>
            <Circle cx={12} cy={8} r={3.4} stroke={c} strokeWidth={2} />
            <Path
              d="M5.5 20c0-3.6 2.9-6.5 6.5-6.5s6.5 2.9 6.5 6.5"
              stroke={c}
              strokeWidth={2}
              strokeLinecap="round"
            />
          </>
        ) : null}
        {itemId === 'search-candidates' ? (
          <>
            <Rect x={4} y={4} width={16} height={16} rx={2.5} stroke={c} strokeWidth={2} />
            <Path
              d="M8.5 12.2 L11 14.7 L15.8 9.6"
              stroke={c}
              strokeWidth={2}
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </>
        ) : null}
        {itemId === 'search-find-my-legislator' ? (
          <>
            <Path
              d="M12 21 C 12 21 5 14.5 5 9.5 A7 7 0 0 1 19 9.5 C 19 14.5 12 21 12 21 Z"
              stroke={c}
              strokeWidth={2}
              strokeLinejoin="round"
            />
            <Circle cx={12} cy={9.5} r={2.4} stroke={c} strokeWidth={2} />
          </>
        ) : null}
        {itemId === 'search-issues' || itemId === 'track-issues' ? (
          <>
            <Path
              d="M4 13l7-7a2 2 0 0 1 1.4-.6H18a2 2 0 0 1 2 2v5.6a2 2 0 0 1-.6 1.4l-7 7a2 2 0 0 1-2.8 0l-5.6-5.6a2 2 0 0 1 0-2.8Z"
              stroke={c}
              strokeWidth={2}
              strokeLinejoin="round"
            />
            <Circle cx={15.5} cy={8.5} r={1.3} fill={c} />
          </>
        ) : null}
        {itemId === 'read' ? (
          <>
            <Path
              d="M12 6.5C10.3 5.2 7.9 4.6 4.5 4.6v13.6c3.4 0 5.8.6 7.5 1.9 1.7-1.3 4.1-1.9 7.5-1.9V4.6c-3.4 0-5.8.6-7.5 1.9Z"
              stroke={c}
              strokeWidth={2}
              strokeLinejoin="round"
            />
            <Path d="M12 6.5v13.6" stroke={c} strokeWidth={2} />
          </>
        ) : null}
        {itemId === 'about-mail-upload' ? <UploadIconPaths color={c} /> : null}
        {itemId === 'about-us' ? (
          <>
            <Circle cx={9.5} cy={8} r={3.2} stroke={c} strokeWidth={2} />
            <Path
              d="M3.5 19.5c0-3.3 2.7-6 6-6s6 2.7 6 6"
              stroke={c}
              strokeWidth={2}
              strokeLinecap="round"
            />
            <Path
              d="M16.5 5.2a3.2 3.2 0 0 1 0 5.9"
              stroke={c}
              strokeWidth={2}
              strokeLinecap="round"
            />
            <Path d="M18 13.9c2.4.5 4 2.7 4 5.6" stroke={c} strokeWidth={2} strokeLinecap="round" />
          </>
        ) : null}
        {itemId === 'about-services' ? (
          <>
            <Rect x={3.5} y={7} width={17} height={12.5} rx={2} stroke={c} strokeWidth={2} />
            <Path
              d="M9 7V5.5a1.5 1.5 0 0 1 1.5-1.5h3A1.5 1.5 0 0 1 15 5.5V7M3.5 12.5h17"
              stroke={c}
              strokeWidth={2}
              strokeLinejoin="round"
            />
          </>
        ) : null}
        {itemId === 'about-contact' ? (
          <>
            <Rect x={3.5} y={5.5} width={17} height={13} rx={2} stroke={c} strokeWidth={2} />
            <Path
              d="M4.5 7l7.5 5.5L19.5 7"
              stroke={c}
              strokeWidth={2}
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </>
        ) : null}
      </Svg>
    </View>
  );
}

/** Web-only ~0.15s ease fade for the dropdown row hover highlight (no-op on native). */
const rowHoverTransition = isWeb
  ? ({
      transitionProperty: 'background-color',
      transitionDuration: '0.15s',
      transitionTimingFunction: 'ease',
    } as object)
  : null;

function MenuPanelRow({
  item,
  current,
  onPress,
}: {
  item: IaItem;
  current: boolean;
  onPress?: (item: IaItem) => void;
}) {
  const [hovered, hoverProps] = useHover();
  const disabled = item.availability === 'roadmap';
  const compact = item.menu === 'about';
  const body = (
    <>
      <MenuRowIcon itemId={item.id} disabled={disabled} />
      <View style={[styles.menuRowBody, compact && styles.menuRowBodyCompact]}>
        <View style={styles.menuRowTitleRow}>
          <Text
            style={[
              styles.menuRowTitle,
              compact && styles.menuRowTitleCompact,
              disabled && styles.menuRowTitleDisabled,
            ]}
          >
            {item.label}
          </Text>
          {item.isNew ? <NavNewBadge /> : null}
        </View>
        {item.description ? (
          <Text style={[styles.menuRowDesc, disabled && styles.menuRowDescDisabled]}>
            {item.description}
          </Text>
        ) : null}
      </View>
    </>
  );
  if (disabled) {
    return <View style={styles.menuPanelRow}>{body}</View>;
  }
  return (
    <Pressable
      {...navRowLinkProps(item, onPress)}
      aria-current={current ? 'page' : undefined}
      {...hoverProps}
      style={[
        styles.menuPanelRow,
        compact && styles.menuPanelRowCompact,
        rowHoverTransition,
        hovered && styles.menuPanelRowHover,
      ]}
    >
      {body}
    </Pressable>
  );
}

function NavNewBadge({ large = false }: { large?: boolean }) {
  return (
    <View style={styles.navNewBadge}>
      <Text style={[styles.navNewBadgeText, large && styles.navNewBadgeTextLarge]}>NEW</Text>
    </View>
  );
}

/** Muted, non-interactive "coming soon" pill for the ON THE ROADMAP group. `large` = mobile size. */
function RoadmapPill({ label, large }: { label: string; large?: boolean }) {
  return (
    <View style={[styles.roadmapPill, large && styles.roadmapPillLarge]}>
      <Text style={[styles.roadmapPillText, large && styles.roadmapPillTextLarge]}>{label}</Text>
    </View>
  );
}

const SEARCH_PANEL_WIDTH = 452;

function MenuPanel({ menu, onNavigate }: { menu: MenuKey; onNavigate?: (item: IaItem) => void }) {
  const { live, roadmap } = navDropdownItems(menu);
  const currentItemId = useCurrentNavItemId();
  const compact = menu === 'about';
  const panelRef = useRef<View>(null);
  const [maxHeight, setMaxHeight] = useState<number>();
  useLayoutEffect(() => {
    if (!isWeb) return;
    const panel = panelRef.current as unknown as HTMLElement | null;
    if (!panel) return;
    const fitWindow = () =>
      setMaxHeight(Math.max(0, window.innerHeight - panel.getBoundingClientRect().top - 8));
    // Firefox can leave a focused row partly clipped in a transformed scroller.
    // Scroll only this panel, with space for the keyboard-focus outline.
    const revealFocus = (event: FocusEvent) => {
      const target = event.target as HTMLElement;
      if (target === panel) return;
      const row = target.getBoundingClientRect();
      const box = panel.getBoundingClientRect();
      const top = box.top + panel.clientTop + 4;
      const bottom = box.top + panel.clientTop + panel.clientHeight - 4;
      if (row.top < top || row.height > bottom - top) panel.scrollTop += row.top - top;
      else if (row.bottom > bottom) panel.scrollTop += row.bottom - bottom;
    };
    fitWindow();
    panel.addEventListener('focusin', revealFocus);
    window.addEventListener('resize', fitWindow);
    window.addEventListener('scroll', fitWindow, true);
    return () => {
      panel.removeEventListener('focusin', revealFocus);
      window.removeEventListener('resize', fitWindow);
      window.removeEventListener('scroll', fitWindow, true);
    };
  }, []);
  return (
    <View
      ref={panelRef}
      style={[
        styles.menuPanel,
        compact ? styles.menuPanelCompact : { width: SEARCH_PANEL_WIDTH },
        t.shadows.panel as ViewStyle,
        isWeb && ({ maxHeight, overflowY: 'auto', overscrollBehaviorY: 'contain' } as ViewStyle),
      ]}
    >
      <View style={[styles.menuPanelList, compact && styles.menuPanelListCompact]}>
        {live.map((item) => (
          <MenuPanelRow
            key={item.id}
            item={item}
            current={item.id === currentItemId}
            onPress={onNavigate}
          />
        ))}
        {roadmap.length > 0 ? (
          <>
            <View style={styles.roadmapLabelRow}>
              <Text style={styles.roadmapLabel}>ON THE ROADMAP</Text>
              <View style={styles.roadmapRule} />
            </View>
            <View style={styles.roadmapPillRow}>
              {roadmap.map((item) => (
                <RoadmapPill key={item.id} label={item.label} />
              ))}
            </View>
          </>
        ) : null}
      </View>
    </View>
  );
}

/** Briefly tolerate pointer movement outside the continuous trigger+panel
 *  hover region. The transparent bridge handles the visible gap itself. */
const HOVER_CLOSE_DELAY_MS = 140;

/** Only pointers that can genuinely hover get hover-to-open — on a touch screen
 *  the emulated mouseenter would open the menu and the tap would close it again. */
function pointerCanHover() {
  if (!isWeb || typeof window === 'undefined' || !window.matchMedia) return false;
  return window.matchMedia('(hover: hover)').matches;
}

function finePointerCanHover() {
  return pointerCanHover() && window.matchMedia('(pointer: fine)').matches;
}

/** react-native-web forwards DOM mouse events on a View, but the React Native
 *  prop types don't declare them — cast once, here. Enter/leave count the
 *  absolutely-positioned panel too, since it's a DOM child of the trigger wrap. */
function hoverRegionProps(onEnter: () => void, onLeave: () => void): ViewProps {
  if (!isWeb) return {};
  return { onMouseEnter: onEnter, onMouseLeave: onLeave } as unknown as ViewProps;
}

function NavDropdownTrigger({
  menu,
  label,
  open,
  onToggle,
  onHoverOpen,
  onHoverClose,
  onNavigate,
}: {
  menu: MenuKey;
  label: string;
  open: boolean;
  onToggle: () => void;
  onHoverOpen: () => void;
  onHoverClose: () => void;
  onNavigate?: (item: IaItem) => void;
}) {
  const [hovered, hoverProps] = useHover();
  const [triggerLayout, setTriggerLayout] = useState({ width: 0, height: 0 });
  const color = !open && hovered ? t.colors.text.primary : '#4b524b';
  const Caret = open ? ChevronUp : ChevronDown;
  return (
    <View style={styles.navTriggerWrap} {...hoverRegionProps(onHoverOpen, onHoverClose)}>
      <Pressable
        accessibilityRole="button"
        aria-expanded={open}
        onPress={onToggle}
        {...hoverProps}
        onLayout={(e) => setTriggerLayout(e.nativeEvent.layout)}
        style={styles.navTrigger}
      >
        <Text style={[styles.navTriggerText, { color }]}>{label}</Text>
        <Caret size={14} color={open ? '#0f7a45' : color} strokeWidth={2.2} />
      </Pressable>
      {open ? (
        <View
          style={[
            styles.menuPanelAnchor,
            {
              // Keep the visible gap inside the hover region, so slow pointer
              // travel reaches the panel without racing the close timer.
              top: triggerLayout.height,
              paddingTop: 26,
              left: triggerLayout.width / 2,
              ...(isWeb
                ? ({ transform: 'translateX(-50%)' } as unknown as ViewStyle)
                : { marginLeft: -SEARCH_PANEL_WIDTH / 2 }),
            },
          ]}
        >
          <MenuPanel menu={menu} onNavigate={onNavigate} />
        </View>
      ) : null}
    </View>
  );
}

/**
 * Direct destinations use the same resting and hover treatment as menu triggers,
 * without a caret. The current page is marked for assistive readers only.
 */
function NavBarLink({
  item,
  current,
  onNavigate,
}: {
  item: IaItem;
  current: boolean;
  onNavigate?: (item: IaItem) => void;
}) {
  const [hovered, hoverProps] = useHover();
  return (
    <Pressable
      {...navRowLinkProps(item, onNavigate)}
      aria-current={current ? 'page' : undefined}
      {...hoverProps}
      style={styles.navTrigger}
    >
      <Text style={[styles.navTriggerText, { color: hovered ? t.colors.text.primary : '#4b524b' }]}>
        {item.label}
      </Text>
    </Pressable>
  );
}

/** One row under a group heading in the phone drawer (Search's and More's rows). */
function MenuDrawerRow({
  item,
  current,
  onNavigate,
}: {
  item: IaItem;
  current: boolean;
  onNavigate?: (item: IaItem) => void;
}) {
  return (
    <Pressable
      {...navRowLinkProps(item, onNavigate)}
      aria-current={current ? 'page' : undefined}
      style={styles.menuSubRow}
    >
      <Text style={styles.menuSubRowText}>{item.label}</Text>
      {item.isNew ? <NavNewBadge large /> : null}
    </Pressable>
  );
}

/**
 * Money uses the existing top-level phone row: taller than menu children,
 * with rules above and below and a decorative right arrow.
 */
function MenuDrawerBarRow({
  item,
  current,
  onNavigate,
}: {
  item: IaItem;
  current: boolean;
  onNavigate?: (item: IaItem) => void;
}) {
  return (
    <Pressable
      {...navRowLinkProps(item, onNavigate)}
      aria-current={current ? 'page' : undefined}
      style={styles.menuBarRow}
    >
      <View style={styles.menuBarRowLabel}>
        <Text style={styles.menuSubRowText}>{item.label}</Text>
      </View>
      {/* Decoration only, so it is hidden from a screen reader: the row's own
          words already say where it goes, and `aria-current` already says
          whether you are there. */}
      <ArrowRight size={21} color="#656c66" strokeWidth={2} aria-hidden />
    </Pressable>
  );
}

/** Navigation uses one bar treatment and a separate full-width drawer action. */
function NavSignInButton({
  drawer = false,
  candidateCompact = false,
  onPress,
}: {
  drawer?: boolean;
  candidateCompact?: boolean;
  onPress: () => void;
}) {
  const { isMobile } = useResponsive();
  const [hovered, hoverProps] = useHover();
  const showHover = hovered && !isMobile && finePointerCanHover();
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onPress}
      {...hoverProps}
      style={({ pressed }) => [
        styles.navSignIn,
        drawer && styles.drawerSignIn,
        showHover && (drawer ? styles.drawerSignInHover : styles.navSignInHover),
        candidateCompact && {
          minHeight: 44,
          paddingVertical: 0,
          paddingHorizontal: 16,
          borderRadius: 10,
          backgroundColor: pressed ? '#23ad66' : showHover ? '#28bf71' : '#2ed47e',
          borderColor: '#2ed47e',
        },
      ]}
    >
      <Text
        style={[
          styles.navSignInText,
          drawer && styles.drawerSignInText,
          candidateCompact && { fontSize: 15, fontWeight: '700', color: '#06231a' },
        ]}
      >
        Sign in
      </Text>
    </Pressable>
  );
}

export function PrimaryButton({
  label,
  onPress,
  size = 'md',
  appearance = 'primary',
}: {
  label: string;
  onPress?: () => void;
  size?: 'md' | 'lg';
  appearance?: 'primary' | 'outline';
}) {
  const [hovered, hoverProps] = useHover();
  return (
    <Pressable
      accessibilityRole="button"
      onPress={onPress}
      {...hoverProps}
      style={({ pressed }) => [
        styles.primaryBtn,
        size === 'lg' && styles.primaryBtnLg,
        { backgroundColor: hovered ? t.colors.brand.hover : t.colors.brand.base },
        appearance === 'outline' && {
          backgroundColor: hovered && finePointerCanHover() ? '#f7f8fa' : '#ffffff',
          borderWidth: 1,
          borderColor:
            hovered && finePointerCanHover() ? 'rgba(17,21,15,0.3)' : 'rgba(17,21,15,0.16)',
          paddingVertical: size === 'lg' ? 13 : 11,
          paddingHorizontal: size === 'lg' ? 29 : 21,
        },
        pressed && { transform: [{ scale: 0.98 }] },
      ]}
    >
      <Text
        style={[
          styles.primaryBtnText,
          size === 'lg' && styles.primaryBtnTextLg,
          appearance === 'outline' && { color: '#11150f' },
        ]}
      >
        {label}
      </Text>
    </Pressable>
  );
}

// --- Top navigation: v2 dropdowns on desktop, drawer on mobile. Every page uses
//     the same Ask-free menu. Dropdown state can be controlled by the host screen
//     (it drives the answer-card blur overlay).
//     Outside-click close is handled here on web via a document listener — NOT a
//     full-screen overlay, which stacked above the panel and swallowed row
//     hover/clicks. A panel opens on hover as well as on click (hover-capable
//     pointers only). Rows render from the ia.ts registry. ---
export function TopNav({
  openMenu: openMenuProp,
  onOpenMenuChange,
  onNavigate,
  onHome,
  candidateSurface = false,
}: {
  openMenu?: MenuKey | null;
  onOpenMenuChange?: (menu: MenuKey | null) => void;
  onNavigate?: (item: IaItem) => void;
  onHome?: () => void;
  candidateSurface?: boolean;
}) {
  const { isDesktop, isMobile } = useResponsive();
  const navigation = useNavigation<any>();
  // Sign-in is opened from here rather than handed down from every screen: the
  // nav is the same on all of them, and a per-screen callback was how the button
  // ended up inert on every one at once.
  const { isSignedIn } = useAuth();
  const { openSignIn } = useSignInModal();
  const [openMenuState, setOpenMenuState] = useState<MenuKey | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const signInAfterDrawer = useRef(false);
  const closeDrawer = () => setDrawerOpen(false);
  const openNavSignIn = () => openSignIn({ intent: 'nav' });
  const openMenu = openMenuProp !== undefined ? openMenuProp : openMenuState;
  const setOpenMenu = (menu: MenuKey | null) => {
    setOpenMenuState(menu);
    onOpenMenuChange?.(menu);
  };
  // Close an open dropdown on any click outside the trigger+panel cluster (web).
  // Replaces a full-screen click-away overlay that stacked above the panel and
  // blocked its row hover/clicks. No-op on native (dropdowns are web/desktop only).
  const navTriggerGroupRef = useRef<unknown>(null);
  useEffect(() => {
    if (!isWeb || openMenu === null) return;
    const handlePointerDown = (event: Event) => {
      const node = navTriggerGroupRef.current as HTMLElement | null;
      const target = event.target as Node | null;
      if (node && target && node.contains(target)) return;
      setOpenMenu(null);
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return;
      const node = navTriggerGroupRef.current as HTMLElement | null;
      const trigger = node?.querySelector<HTMLElement>('[aria-expanded="true"]');
      setOpenMenu(null);
      trigger?.focus();
    };
    document.addEventListener('pointerdown', handlePointerDown, true);
    document.addEventListener('keydown', handleKeyDown, true);
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown, true);
      document.removeEventListener('keydown', handleKeyDown, true);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openMenu]);
  // Hover-to-open, alongside click: pointing at a trigger opens its panel, and
  // sliding across to the next trigger swaps panels. The hover region bridges
  // the visible gap; delayed closing tolerates brief departures at its edges.
  const hoverCloseTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pointerOverTrigger = useRef(false);
  const cancelHoverClose = () => {
    if (hoverCloseTimer.current !== null) {
      clearTimeout(hoverCloseTimer.current);
      hoverCloseTimer.current = null;
    }
  };
  useEffect(() => cancelHoverClose, []);
  const handleHoverOpen = (menu: MenuKey) => {
    if (!pointerCanHover()) return;
    cancelHoverClose();
    pointerOverTrigger.current = true;
    if (openMenu !== menu) setOpenMenu(menu);
  };
  const handleHoverClose = () => {
    if (!pointerCanHover()) return;
    cancelHoverClose();
    pointerOverTrigger.current = false;
    hoverCloseTimer.current = setTimeout(() => {
      hoverCloseTimer.current = null;
      setOpenMenu(null);
    }, HOVER_CLOSE_DELAY_MS);
  };
  const toggleMenu = (menu: MenuKey) => {
    if (openMenu !== menu) {
      setOpenMenu(menu);
      return;
    }
    // Hover already opened this panel, so a click on the trigger leaves it open
    // rather than snapping it shut under the cursor. Keyboard and touch, which
    // never hover, keep the plain open/close toggle.
    if (pointerOverTrigger.current) return;
    setOpenMenu(null);
  };
  const currentItemId = useCurrentNavItemId();
  // Mobile flattens Search's roadmap into one compact pill row, Ask AI last.
  const mobileRoadmapPills = mobileNavRoadmapLabels();
  const navigate = (item: IaItem) => {
    setOpenMenu(null);
    setDrawerOpen(false);
    // Live dropdown routes belong to the shared nav, not to each host page.
    // In particular, Tracked is nested under Tabs and cannot be reached by a
    // root-stack screen with a bare `navigate('Tracked')` call.
    if (navigateTopNavItem(navigation, item)) {
      return;
    }
    onNavigate?.(item);
  };
  const drawerButtonStyle = (state: { pressed: boolean }) => [
    styles.hamburger,
    !isMobile &&
      finePointerCanHover() &&
      (state as { hovered?: boolean }).hovered &&
      styles.hamburgerHover,
  ];
  const navSignInButton = (
    <NavSignInButton candidateCompact={candidateSurface && !isDesktop} onPress={openNavSignIn} />
  );

  return (
    <Container
      style={[
        styles.navRow,
        candidateSurface && {
          paddingHorizontal: isMobile ? 20 : isDesktop ? 40 : 32,
          paddingTop: isDesktop ? 22 : 14,
          paddingBottom: 0,
        },
      ]}
    >
      <View style={[styles.navBar, isDesktop && styles.navBarDesktop]}>
        {onHome ? (
          <Pressable
            accessibilityLabel="Alethical home"
            {...linkProps(routePath.home(), onHome)}
            style={({ pressed }) => [
              styles.logoLink,
              candidateSurface && { minHeight: 44, justifyContent: 'center' },
              pressed && styles.logoLinkPressed,
            ]}
          >
            <Logo />
          </Pressable>
        ) : (
          <Logo />
        )}
        {isDesktop ? (
          <View style={styles.navLinks}>
            <View ref={navTriggerGroupRef as never} style={styles.navTriggerGroup}>
              {NAV_BAR.map((entry) =>
                entry.kind === 'menu' ? (
                  <NavDropdownTrigger
                    key={entry.key}
                    menu={entry.key}
                    label={entry.label}
                    open={openMenu === entry.key}
                    onToggle={() => toggleMenu(entry.key)}
                    onHoverOpen={() => handleHoverOpen(entry.key)}
                    onHoverClose={handleHoverClose}
                    onNavigate={navigate}
                  />
                ) : (
                  <NavBarLink
                    key={entry.item.id}
                    item={entry.item}
                    current={entry.item.id === currentItemId}
                    onNavigate={navigate}
                  />
                ),
              )}
            </View>
            {isSignedIn ? <AccountNavButton compact /> : navSignInButton}
          </View>
        ) : (
          <View style={styles.navMobileRight}>
            {isMobile && !candidateSurface ? null : isSignedIn ? (
              <AccountAvatarButton />
            ) : (
              navSignInButton
            )}
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={drawerOpen ? 'Close menu' : 'Open menu'}
              onPress={() => setDrawerOpen((v) => !v)}
              style={drawerButtonStyle}
            >
              {drawerOpen ? (
                <X size={22} color={t.colors.ink} />
              ) : (
                <Menu size={20} color={t.colors.ink} />
              )}
            </Pressable>
          </View>
        )}
      </View>
      <Modal
        visible={!isDesktop && drawerOpen}
        transparent
        animationType="fade"
        onRequestClose={closeDrawer}
        onDismiss={() => {
          if (!signInAfterDrawer.current) return;
          signInAfterDrawer.current = false;
          openNavSignIn();
        }}
      >
        <View style={styles.menuScrim}>
          {/* Tapping the dimmed area beside the sheet closes the drawer, matching
              the X in the sheet header. Sits behind the sheet (earlier sibling), so
              the sheet's own rows still receive their taps. */}
          <Pressable
            accessibilityRole="button"
            accessibilityLabel="Close menu"
            onPress={closeDrawer}
            style={StyleSheet.absoluteFill}
          />
          <View style={[styles.menuSheet, isMobile && styles.menuSheetPhone]}>
            <View
              pointerEvents={isMobile ? 'box-none' : 'auto'}
              style={[styles.menuSheetHeader, isMobile && styles.menuSheetHeaderPhone]}
            >
              {isMobile ? (
                <Pressable
                  testID="menu-header-close-area"
                  accessible={false}
                  focusable={false}
                  tabIndex={-1}
                  onPress={closeDrawer}
                  style={StyleSheet.absoluteFill}
                />
              ) : null}
              <View pointerEvents={isMobile ? 'none' : 'auto'}>
                <Logo variant="menu" />
              </View>
              <Pressable
                accessibilityRole="button"
                accessibilityLabel="Close menu"
                onPress={closeDrawer}
                style={drawerButtonStyle}
              >
                <X size={20} color={t.colors.ink} strokeWidth={2.2} />
              </Pressable>
            </View>
            <ScrollView
              style={styles.menuList}
              contentContainerStyle={[
                styles.menuListContent,
                isMobile && styles.menuListContentPhone,
              ]}
            >
              {/* The shared menu is Ask-free on every screen and at every width.
                  A bar item with no dropdown gets one row and no heading, drawn
                  at top level so it does not read as a 5th Search row
                  (MenuDrawerBarRow above). */}
              {NAV_BAR.map((entry) => {
                if (entry.kind === 'link') {
                  return (
                    <View key={entry.item.id} style={styles.menuGroup}>
                      <MenuDrawerBarRow
                        item={entry.item}
                        current={entry.item.id === currentItemId}
                        onNavigate={navigate}
                      />
                    </View>
                  );
                }
                const { live } = navDropdownItems(entry.key);
                if (live.length === 0) return null;
                return (
                  <View key={entry.key} style={styles.menuGroup}>
                    <Text style={styles.menuGroupLabel}>{entry.label.toUpperCase()}</Text>
                    {live.map((item) => (
                      <MenuDrawerRow
                        key={item.id}
                        item={item}
                        current={item.id === currentItemId}
                        onNavigate={navigate}
                      />
                    ))}
                  </View>
                );
              })}
              <View style={styles.mobileRoadmapBlock}>
                <View style={styles.mobileRoadmapLabelRow}>
                  <Text style={[styles.roadmapLabel, styles.mobileRoadmapLabel]}>
                    ON THE ROADMAP
                  </Text>
                  <View style={[styles.roadmapRule, styles.mobileRoadmapRule]} />
                </View>
                <View style={styles.mobileRoadmapPillRow}>
                  {mobileRoadmapPills.map((label) => (
                    <RoadmapPill key={label} label={label} large />
                  ))}
                </View>
              </View>
            </ScrollView>
            <View style={styles.menuFooter}>
              {isSignedIn ? (
                <AccountDrawerRow onNavigate={closeDrawer} />
              ) : (
                <NavSignInButton
                  drawer
                  onPress={() => {
                    // Let the drawer restore focus to its opener before the
                    // sign-in dialog remembers where to return on dismissal.
                    signInAfterDrawer.current = isWeb;
                    setDrawerOpen(false);
                    if (!isWeb) openNavSignIn();
                  }}
                />
              )}
            </View>
          </View>
        </View>
      </Modal>
    </Container>
  );
}

// --- Info card ("What you can do") — icon SVGs lifted from the mockup ---
type IconName = 'search' | 'map' | 'bookmark' | 'chat';
function CardIcon({ name }: { name: IconName }) {
  const c = t.colors.brand.graphics;
  return (
    <Svg width={22} height={22} viewBox="0 0 24 24" fill="none">
      {name === 'search' ? (
        <>
          <Circle cx={11} cy={11} r={7} stroke={c} strokeWidth={2} />
          <Path d="M16.5 16.5 L21 21" stroke={c} strokeWidth={2} strokeLinecap="round" />
        </>
      ) : null}
      {name === 'map' ? (
        <>
          <Path
            d="M12 21 C 12 21 5 14.5 5 9.5 A7 7 0 0 1 19 9.5 C 19 14.5 12 21 12 21 Z"
            stroke={c}
            strokeWidth={2}
            strokeLinejoin="round"
          />
          <Circle cx={12} cy={9.5} r={2.6} stroke={c} strokeWidth={2} />
        </>
      ) : null}
      {name === 'bookmark' ? (
        <Path d="M7 4 h10 v16 l-5 -4 l-5 4 Z" stroke={c} strokeWidth={2} strokeLinejoin="round" />
      ) : null}
      {name === 'chat' ? (
        <Path
          d="M4 5 h16 v11 h-9 l-5 4 v-4 h-2 Z"
          stroke={c}
          strokeWidth={2}
          strokeLinejoin="round"
        />
      ) : null}
    </Svg>
  );
}

// --- Google "G" mark + button ---
function GoogleG({ size = 20 }: { size?: number }) {
  return (
    <Svg width={size} height={size} viewBox="0 0 18 18">
      <Path
        fill="#4285F4"
        d="M17.64 9.205c0-.639-.057-1.252-.164-1.841H9v3.481h4.844c-.209 1.125-.843 2.078-1.796 2.717v2.258h2.909c1.702-1.567 2.682-3.874 2.682-6.615z"
      />
      <Path
        fill="#34A853"
        d="M9 18c2.43 0 4.467-.806 5.956-2.18l-2.909-2.259c-.806.54-1.837.859-3.048.859-2.344 0-4.328-1.583-5.036-3.71H.957v2.332C2.438 15.983 5.482 18 9 18z"
      />
      <Path
        fill="#FBBC05"
        d="M3.964 10.71c-.18-.54-.282-1.117-.282-1.71s.102-1.17.282-1.71V4.958H.957C.348 6.173 0 7.548 0 9s.348 2.827.957 4.042l3.007-2.332z"
      />
      <Path
        fill="#EA4335"
        d="M9 3.58c1.321 0 2.508.454 3.44 1.346l2.582-2.581C13.463.892 11.426 0 9 0 5.482 0 2.438 2.017.957 4.958L3.964 7.29C4.672 5.163 6.656 3.58 9 3.58z"
      />
    </Svg>
  );
}

/**
 * The one "Continue with Google" button. `label` carries the sign-in dialog's
 * "Try again" state; `busy` is the redirect in progress — the button goes inert
 * and shows a spinner beside its visible busy words. The accessible name is
 * those same visible words, never a diverging label, so the two cannot drift
 * apart again; under reduced motion the spinner is hidden entirely and the
 * words carry the state alone (rev 17 sign-in bundle, #1533).
 */
export function GoogleButton({
  onPress,
  label = 'Continue with Google',
  busy = false,
  disabled = false,
  busyLabel = 'Continuing with Google…',
  size = 'md',
}: {
  onPress?: () => void;
  label?: string;
  busy?: boolean;
  disabled?: boolean;
  busyLabel?: string;
  size?: 'md' | 'lg' | 'compact';
}) {
  const [hovered, hoverProps] = useHover();
  const reduceMotion = useReducedMotion();
  const unavailable = busy || disabled;
  // accessibilityState alone renders NOTHING on RN-Web, and this button has no
  // `disabled` prop to fall back on — it gates by swapping onPress for undefined. So
  // until #1025 the connecting state announced as an ordinary pressable button and
  // stayed a tab stop: someone on a screen reader pressed "Continue with Google" and
  // heard nothing to say it was working, on the only path into an account. The state
  // prop stays for native, where it is the real mechanism.
  const busyRef = useUnavailableControl(unavailable, { busy });
  return (
    <Pressable
      ref={busyRef}
      accessibilityRole="button"
      accessibilityLabel={busy ? busyLabel : label}
      accessibilityState={{ busy, disabled: unavailable }}
      onPress={unavailable ? undefined : onPress}
      {...hoverProps}
      style={[
        styles.googleBtn,
        size === 'lg' && styles.googleBtnLg,
        size === 'compact' && styles.googleBtnCompact,
        hovered && pointerCanHover() && !unavailable && styles.googleBtnHover,
        unavailable && styles.googleBtnBusy,
      ]}
    >
      {busy ? (
        <>
          {!reduceMotion ? (
            <View
              aria-hidden
              accessibilityElementsHidden
              importantForAccessibility="no-hide-descendants"
            >
              <ActivityIndicator size="small" color={t.colors.brand.graphics} />
            </View>
          ) : null}
          <Text style={styles.googleBtnText}>{busyLabel}</Text>
        </>
      ) : (
        <>
          <GoogleG size={22} />
          <Text style={styles.googleBtnText}>{label}</Text>
        </>
      )}
    </Pressable>
  );
}

// A `CityChip` and an `AddressField` used to live here — an early shared pair for
// the Find My Legislator band. Neither was ever imported anywhere: the band that
// shipped builds its own field and button inside HomeSignedOutScreen.tsx. They
// were removed with #873, which wired that band up and dropped its city chips.
// Both were carrying the two bugs that issue fixed, into the shipped bundle: a
// "Find" button with no `onPress` (PrimaryButton renders that as disabled), and
// the placeholder "Enter an address, city, or area", which offers a city and an
// area the lookup cannot resolve (grounded-answers.md rule 2).

// --- Minnesota map graphic (accurate outline; interior white, brand-green stroke) ---
// The interior is filled from the outer-boundary subpath only; the full two-subpath
// outline is stroked on top. Coordinates live in the flipped source space, so the
// group transform maps them into the 599x658 viewBox.
const MN_INTERIOR_PATH =
  'M1930 5699 l0 -179 -598 0 c-692 0 -639 8 -622 -94 5 -33 23 -88 40 -123 33 -71 36 -93 18 -126 -18 -34 -20 -455 -1 -484 7 -13 22 -62 34 -110 11 -49 41 -140 66 -203 46 -115 46 -115 48 -260 1 -144 26 -376 49 -454 6 -23 9 -54 5 -71 -25 -111 -2 -263 58 -380 40 -80 72 -274 73 -441 0 -91 0 -91 -80 -177 -44 -47 -80 -92 -80 -101 0 -9 19 -52 42 -96 35 -67 46 -80 72 -86 17 -3 48 -13 69 -21 37 -15 37 -15 37 -788 0 -606 3 -775 13 -782 17 -13 3082 -8 3127 5 19 5 30 10 23 11 -18 2 -24 69 -14 151 10 75 10 75 -26 128 -51 75 -138 152 -171 152 -19 0 -36 11 -55 35 -16 20 -46 47 -68 62 -28 19 -47 44 -70 92 -44 95 -44 94 -60 102 -8 4 -40 14 -71 23 -55 16 -78 35 -128 106 -11 15 -30 23 -75 28 -59 7 -62 9 -133 83 -73 77 -73 77 -63 149 6 49 6 91 0 128 -7 37 -7 63 0 81 15 39 71 279 71 307 0 29 -68 101 -105 110 -22 5 -25 11 -25 53 0 36 5 49 21 59 19 12 79 124 79 148 0 12 72 54 177 104 60 28 62 30 70 77 4 26 7 146 5 265 -3 217 -3 217 20 220 17 2 24 11 26 33 2 22 11 34 35 45 18 8 33 24 35 35 2 12 37 45 84 80 257 188 453 367 497 453 32 62 68 99 134 138 34 20 87 55 117 78 78 61 118 79 291 132 167 50 246 85 309 135 80 64 34 125 -63 84 -63 -26 -85 -20 -103 25 -9 22 -25 45 -35 50 -10 6 -111 10 -226 10 -209 0 -209 0 -234 52 -38 81 -43 81 -151 10 -149 -98 -287 -133 -308 -77 -7 18 -17 25 -35 25 -18 0 -31 11 -50 40 -28 44 -45 54 -116 64 -44 6 -48 10 -63 50 -28 73 -52 89 -117 74 -81 -17 -88 -27 -63 -92 9 -23 -38 -21 -60 3 -9 10 -22 49 -29 87 -13 69 -13 69 -80 72 -71 3 -81 12 -45 41 33 28 17 47 -51 60 -42 8 -72 21 -95 42 -28 24 -42 29 -84 29 -28 0 -63 5 -78 10 -33 13 -130 -25 -175 -67 -22 -20 -40 -25 -112 -30 -87 -6 -87 -6 -87 19 0 59 -67 87 -209 88 -31 0 -51 7 -73 25 -20 17 -42 25 -67 25 -60 0 -143 19 -163 37 -13 12 -18 31 -18 74 0 40 -12 97 -40 184 -29 93 -40 143 -40 190 0 79 -9 87 -140 120 l-90 23 0 -179z';
const MN_OUTLINE_PATH =
  'M1930 5699 l0 -179 -598 0 c-692 0 -639 8 -622 -94 5 -33 23 -88 40 -123 33 -71 36 -93 18 -126 -18 -34 -20 -455 -1 -484 7 -13 22 -62 34 -110 11 -49 41 -140 66 -203 46 -115 46 -115 48 -260 1 -144 26 -376 49 -454 6 -23 9 -54 5 -71 -25 -111 -2 -263 58 -380 40 -80 72 -274 73 -441 0 -91 0 -91 -80 -177 -44 -47 -80 -92 -80 -101 0 -9 19 -52 42 -96 35 -67 46 -80 72 -86 17 -3 48 -13 69 -21 37 -15 37 -15 37 -788 0 -606 3 -775 13 -782 17 -13 3082 -8 3127 5 19 5 30 10 23 11 -18 2 -24 69 -14 151 10 75 10 75 -26 128 -51 75 -138 152 -171 152 -19 0 -36 11 -55 35 -16 20 -46 47 -68 62 -28 19 -47 44 -70 92 -44 95 -44 94 -60 102 -8 4 -40 14 -71 23 -55 16 -78 35 -128 106 -11 15 -30 23 -75 28 -59 7 -62 9 -133 83 -73 77 -73 77 -63 149 6 49 6 91 0 128 -7 37 -7 63 0 81 15 39 71 279 71 307 0 29 -68 101 -105 110 -22 5 -25 11 -25 53 0 36 5 49 21 59 19 12 79 124 79 148 0 12 72 54 177 104 60 28 62 30 70 77 4 26 7 146 5 265 -3 217 -3 217 20 220 17 2 24 11 26 33 2 22 11 34 35 45 18 8 33 24 35 35 2 12 37 45 84 80 257 188 453 367 497 453 32 62 68 99 134 138 34 20 87 55 117 78 78 61 118 79 291 132 167 50 246 85 309 135 80 64 34 125 -63 84 -63 -26 -85 -20 -103 25 -9 22 -25 45 -35 50 -10 6 -111 10 -226 10 -209 0 -209 0 -234 52 -38 81 -43 81 -151 10 -149 -98 -287 -133 -308 -77 -7 18 -17 25 -35 25 -18 0 -31 11 -50 40 -28 44 -45 54 -116 64 -44 6 -48 10 -63 50 -28 73 -52 89 -117 74 -81 -17 -88 -27 -63 -92 9 -23 -38 -21 -60 3 -9 10 -22 49 -29 87 -13 69 -13 69 -80 72 -71 3 -81 12 -45 41 33 28 17 47 -51 60 -42 8 -72 21 -95 42 -28 24 -42 29 -84 29 -28 0 -63 5 -78 10 -33 13 -130 -25 -175 -67 -22 -20 -40 -25 -112 -30 -87 -6 -87 -6 -87 19 0 59 -67 87 -209 88 -31 0 -51 7 -73 25 -20 17 -42 25 -67 25 -60 0 -143 19 -163 37 -13 12 -18 31 -18 74 0 40 -12 97 -40 184 -29 93 -40 143 -40 190 0 79 -9 87 -140 120 l-90 23 0 -179z m105 142 c113 -29 115 -31 115 -106 0 -47 11 -97 40 -190 28 -87 40 -144 40 -184 0 -47 4 -61 23 -79 24 -23 102 -42 168 -42 25 0 47 -8 66 -24 23 -19 44 -24 121 -30 115 -8 140 -17 148 -53 12 -59 8 -56 101 -50 72 5 90 10 112 30 45 42 142 80 175 67 15 -5 50 -10 78 -10 42 0 56 -5 84 -29 23 -20 53 -34 94 -42 64 -12 75 -27 38 -51 -41 -27 -17 -48 55 -48 63 0 63 0 74 -66 13 -77 43 -117 83 -112 20 2 24 8 21 28 -9 63 -9 62 53 77 71 16 79 11 112 -63 23 -52 23 -52 86 -63 63 -11 67 -14 111 -76 10 -14 28 -25 40 -25 13 0 26 -9 32 -22 25 -57 164 -24 312 73 55 37 99 59 108 55 8 -3 26 -30 39 -61 25 -55 25 -55 238 -55 117 0 218 -4 224 -8 7 -4 20 -25 30 -47 23 -48 47 -54 110 -30 58 22 88 17 92 -15 6 -53 -110 -116 -337 -184 -173 -53 -213 -71 -291 -132 -30 -23 -83 -58 -116 -78 -68 -39 -113 -85 -144 -147 -45 -87 -217 -244 -487 -444 -60 -44 -93 -75 -93 -87 0 -12 -13 -24 -35 -34 -29 -12 -35 -20 -35 -43 0 -23 -5 -30 -22 -33 -23 -3 -23 -3 -23 -233 -1 -294 -1 -295 -73 -328 -99 -45 -174 -89 -179 -106 -19 -58 -64 -141 -82 -151 -17 -9 -21 -20 -21 -59 0 -48 1 -50 45 -71 48 -23 85 -66 85 -98 0 -25 -57 -268 -71 -303 -7 -18 -7 -44 0 -81 6 -37 6 -79 0 -127 -10 -72 -10 -72 68 -154 77 -81 79 -82 138 -89 41 -5 63 -13 70 -24 42 -73 78 -96 203 -130 7 -2 15 -12 18 -21 25 -75 69 -145 109 -173 25 -17 56 -46 71 -65 19 -25 34 -35 54 -35 35 0 112 -68 163 -142 36 -53 36 -53 26 -128 -5 -41 -7 -92 -3 -112 5 -34 4 -38 -23 -45 -15 -4 -719 -8 -1563 -8 l-1535 1 -3 777 c-2 777 -2 777 -31 791 -15 8 -48 20 -72 27 -42 11 -46 15 -82 88 -21 42 -38 82 -37 89 0 8 36 52 80 99 80 86 80 86 80 177 -1 167 -33 361 -73 441 -60 117 -83 269 -58 380 4 17 1 48 -5 71 -23 78 -48 310 -49 454 -2 145 -2 145 -48 260 -25 63 -55 154 -66 203 -12 48 -27 97 -34 110 -19 29 -17 450 1 484 18 33 15 55 -18 126 -36 75 -55 174 -39 194 9 10 130 13 613 15 l601 3 3 173 c2 128 6 172 15 172 6 0 44 -9 82 -19z';
export function MNMap({ size = 330 }: { size?: number }) {
  return (
    <Svg
      width={size}
      height={(size * 658) / 599}
      viewBox="0 0 599 658"
      accessibilityRole="image"
      aria-label="Map of Minnesota"
    >
      <G transform="translate(0,658) scale(0.1,-0.1)">
        <Path d={MN_INTERIOR_PATH} fill={t.colors.white} stroke="none" />
        <Path
          d={MN_OUTLINE_PATH}
          fill="none"
          stroke={t.colors.brand.graphics}
          strokeWidth={40}
          strokeLinejoin="round"
          strokeLinecap="round"
        />
      </G>
    </Svg>
  );
}

// --- Footer (dark, v2): sovereignty tagline left, utility stack right ---
function FooterLink({
  label,
  href,
  onPress,
  mobile,
  minimumTarget = false,
}: {
  label: string;
  href: string;
  onPress?: () => void;
  mobile?: boolean;
  minimumTarget?: boolean;
}) {
  const [hovered, hoverProps] = useHover();
  const [focused, setFocused] = useState(false);
  return (
    <Pressable
      {...linkProps(href, onPress)}
      {...hoverProps}
      onFocus={() => setFocused(true)}
      onBlur={() => setFocused(false)}
      style={mobile || minimumTarget ? styles.footerLinkTargetMobile : undefined}
    >
      {({ pressed }) => (
        <Text
          style={[styles.footerLink, (hovered || focused || pressed) && { color: t.colors.white }]}
        >
          {label}
        </Text>
      )}
    </Pressable>
  );
}

export function Footer({
  onContact,
  onPrivacy,
  onTerms,
  layout,
  candidateSurface = false,
}: {
  onContact?: () => void;
  onPrivacy?: () => void;
  onTerms?: () => void;
  layout?: Partial<Record<'container' | 'top' | 'utility' | 'social', ViewStyle>>;
  /** Candidate drawings use the compact utility footer at all three bands. */
  candidateSurface?: boolean;
}) {
  const { isMobile } = useResponsive();
  const navigation = useNavigation<any>();
  return (
    <View style={[styles.footer, isMobile && styles.footerMobile]}>
      <Container
        style={[
          isMobile ? styles.footerContainerMobile : styles.footerContainer,
          layout?.container,
        ]}
      >
        <View style={[styles.footerTop, isMobile && styles.footerTopMobile, layout?.top]}>
          <View style={styles.footerBrand}>
            <Text style={[styles.footerTagline, isMobile && styles.footerTaglineMobile]}>
              We hold these truths to be self-evident.{'\n'}
              <Text style={styles.footerTaglineAccent}>Alethical makes them accessible.</Text>
            </Text>
          </View>
          <View
            style={[styles.footerUtility, isMobile && styles.footerUtilityMobile, layout?.utility]}
          >
            {!candidateSurface ? (
              <View
                style={[
                  styles.footerSocialLinks,
                  isMobile && styles.footerSocialLinksMobile,
                  layout?.social,
                ]}
              >
                {SOCIAL_ACCOUNTS.map((social) => (
                  <FooterSocialIconLink
                    key={social.platform}
                    social={social}
                    surface="footer"
                    mobile={isMobile}
                  />
                ))}
              </View>
            ) : null}
            <View style={[styles.footerLinks, isMobile && styles.footerLinksMobile]}>
              {!candidateSurface ? (
                <FooterLink
                  label="Contact Us"
                  href={routePath.contactUs()}
                  onPress={onContact ?? (() => navigation.navigate('ContactUs'))}
                  mobile={isMobile}
                  minimumTarget={candidateSurface}
                />
              ) : null}
              <FooterLink
                label="Privacy Policy"
                href={routePath.privacy()}
                onPress={onPrivacy}
                mobile={isMobile}
                minimumTarget={candidateSurface}
              />
              <FooterLink
                label="Terms of Use"
                href={routePath.terms()}
                onPress={onTerms}
                mobile={isMobile}
                minimumTarget={candidateSurface}
              />
              {candidateSurface ? (
                <FooterLink
                  label="Contact us"
                  href={routePath.contactUs()}
                  onPress={onContact ?? (() => navigation.navigate('ContactUs'))}
                  mobile={isMobile}
                  minimumTarget={candidateSurface}
                />
              ) : null}
            </View>
          </View>
        </View>
        <View style={[styles.footerDivider, isMobile && styles.footerDividerMobile]} />
        <View style={[styles.footerBottom, isMobile && styles.footerBottomMobile]}>
          <Text style={[styles.footerMeta, isMobile && styles.footerMetaMobile]}>
            {candidateSurface && isMobile ? '© ALETHICAL' : '© ALETHICAL · BUILT IN MINNESOTA'}
          </Text>
          <Text style={[styles.footerMetaGreen, isMobile && styles.footerMetaMobile]}>
            TRUTH, UNCONCEALED
          </Text>
        </View>
      </Container>
    </View>
  );
}

const styles = StyleSheet.create({
  pageBg: { flex: 1 },
  container: { width: '100%', paddingHorizontal: 56 },
  containerMobile: { paddingHorizontal: 24 },
  logoLink: { alignSelf: 'center' },
  logoLinkPressed: { opacity: 0.72 },
  navRow: { paddingTop: 26, paddingBottom: 8, zIndex: 60 },
  navBar: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    rowGap: 12,
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  navBarDesktop: { columnGap: 56 },
  navLinks: { flexDirection: 'row', alignItems: 'center', gap: 30 },
  navTriggerGroup: { flexDirection: 'row', alignItems: 'center', gap: 40 },
  navMobileRight: { flexDirection: 'row', alignItems: 'center', gap: 12, marginLeft: 'auto' },
  // v2 dropdown triggers + panels
  navTriggerWrap: { position: 'relative', zIndex: 60 },
  navTrigger: { flexDirection: 'row', alignItems: 'center', gap: 5, paddingVertical: 4 },
  navTriggerText: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.subhead,
    fontWeight: t.fontWeights.medium,
  },
  menuPanelAnchor: { position: 'absolute', zIndex: 60 },
  menuPanel: {
    backgroundColor: t.colors.surfaces.base,
    borderWidth: 1,
    borderColor: t.colors.alpha.ink14,
    borderRadius: 16,
    padding: 10,
  },
  menuPanelCompact: isWeb ? { width: 'max-content' as unknown as number } : { minWidth: 267 },
  menuPanelListCompact: { gap: 2 },
  menuPanelList: { gap: 6 },
  navNewBadge: {
    paddingVertical: 3,
    paddingHorizontal: 8,
    borderRadius: 8,
    backgroundColor: '#2ed47e',
  },
  navNewBadgeText: {
    fontFamily: t.typography.mono,
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 1.1,
    color: '#06231a',
  },
  navNewBadgeTextLarge: { fontSize: 12, letterSpacing: 1.2 },
  menuPanelRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 14,
    paddingVertical: 12,
    paddingHorizontal: 14,
    borderRadius: 12,
  },
  menuPanelRowCompact: { paddingRight: 22, borderRadius: 11, minHeight: 44 },
  menuPanelRowHover: { backgroundColor: '#f5f6f7' },
  menuRowBodyCompact: { flexGrow: 1, flexShrink: 0, flexBasis: 'auto' },
  menuRowTitleCompact: { fontSize: 17 },
  menuRowIconTile: {
    width: 40,
    height: 40,
    borderRadius: 10,
    backgroundColor: t.colors.tint.t150,
    alignItems: 'center',
    justifyContent: 'center',
  },
  menuRowIconTileDisabled: { backgroundColor: t.colors.surfaces.s300 },
  menuRowBody: { flex: 1, minWidth: 0 },
  menuRowTitleRow: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 9 },
  menuRowTitle: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.subhead,
    fontWeight: t.fontWeights.bold,
    color: t.colors.text.primary,
  },
  menuRowTitleDisabled: { fontWeight: t.fontWeights.semibold, color: t.colors.text.faint },
  menuRowDesc: {
    marginTop: 3,
    fontFamily: t.typography.body,
    fontSize: t.fontSizes.small,
    lineHeight: 19,
    color: t.colors.text.muted,
  },
  menuRowDescDisabled: { color: '#b3b9b4' },
  roadmapLabelRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    paddingTop: 16,
    paddingHorizontal: 14,
    paddingBottom: 10,
  },
  roadmapLabel: {
    fontFamily: t.typography.mono,
    fontSize: 11,
    fontWeight: t.fontWeights.bold,
    letterSpacing: 1.21,
    color: '#6f756f',
  },
  roadmapRule: { flex: 1, height: 1, backgroundColor: t.colors.alpha.ink07 },
  roadmapPillRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    paddingHorizontal: 14,
    paddingBottom: 8,
  },
  roadmapPill: {
    backgroundColor: t.colors.surfaces.s300,
    borderWidth: 1,
    borderColor: t.colors.alpha.ink08,
    borderRadius: 999,
    paddingVertical: 6,
    paddingHorizontal: 13,
  },
  roadmapPillLarge: { paddingVertical: 8, paddingHorizontal: 15 },
  roadmapPillText: {
    fontFamily: t.typography.title,
    fontSize: 13,
    fontWeight: t.fontWeights.semibold,
    color: '#6f756f',
  },
  roadmapPillTextLarge: { fontSize: 15 },
  mobileRoadmapBlock: { gap: 14 },
  mobileRoadmapLabel: { fontSize: 13, letterSpacing: 1.82 },
  mobileRoadmapRule: { backgroundColor: t.colors.alpha.ink10 },
  mobileRoadmapLabelRow: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  mobileRoadmapPillRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 9 },
  // Group headings sit 14px above rows; groups remain 24px apart.
  menuGroup: { gap: 6 },
  menuGroupLabel: {
    fontFamily: t.typography.mono,
    fontSize: 13,
    fontWeight: t.fontWeights.bold,
    letterSpacing: 2.08,
    color: '#0f7a45',
    marginBottom: 8,
  },
  menuSubRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    flexWrap: 'wrap',
    minHeight: 44,
  },
  menuSubRowText: {
    fontFamily: t.typography.title,
    fontSize: 25,
    fontWeight: t.fontWeights.semibold,
    letterSpacing: -0.25,
    color: t.colors.text.primary,
  },
  // Direct destinations keep the same type as the grouped rows, with dividing
  // lines and a taller target to show their place in the navigation.
  menuBarRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
    minHeight: 60,
    paddingVertical: 8,
    borderTopWidth: 1,
    borderBottomWidth: 1,
    borderColor: t.colors.alpha.ink10,
  },
  // Keep long labels beside their arrow when the drawer narrows.
  menuBarRowLabel: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    flexShrink: 1,
    flexWrap: 'wrap',
  },
  hamburger: {
    width: 44,
    height: 44,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: 11,
    backgroundColor: t.colors.surfaces.base,
    borderWidth: 1,
    borderColor: t.colors.borders.base,
  },
  hamburgerHover: {
    backgroundColor: '#f1f3f2',
    borderColor: 'rgba(17,21,15,0.3)',
  },
  // Right-side drawer: page stays dimmed on the left, sheet covers ~84% of the width.
  menuScrim: {
    flex: 1,
    backgroundColor: 'rgba(6,35,26,0.45)',
    flexDirection: 'row',
    justifyContent: 'flex-end',
  },
  menuSheet: {
    width: 366,
    height: '100%',
    backgroundColor: t.colors.surfaces.base,
    borderTopLeftRadius: 24,
    borderBottomLeftRadius: 24,
  },
  menuSheetPhone: {
    width: '100%',
    borderTopLeftRadius: 0,
    borderBottomLeftRadius: 0,
  },
  menuSheetHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: 22,
  },
  // Move the existing 10px gap into the header's hit area without moving Money.
  menuSheetHeaderPhone: { paddingBottom: 32 },
  menuList: { flex: 1 },
  menuListContent: { paddingVertical: 10, paddingHorizontal: 24, gap: 24 },
  menuListContentPhone: { paddingTop: 0 },
  menuFooter: {
    backgroundColor: t.colors.surfaces.base,
    paddingTop: 14,
    paddingHorizontal: 24,
    paddingBottom: 24,
  },
  navSignIn: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 13,
    paddingHorizontal: 26,
    backgroundColor: '#ffffff',
    borderWidth: 1,
    borderColor: 'rgba(17,21,15,0.16)',
    borderRadius: 12,
  },
  navSignInHover: { backgroundColor: '#f7f8fa', borderColor: 'rgba(17,21,15,0.3)' },
  navSignInText: { fontFamily: t.typography.ui, fontSize: 18, fontWeight: '600', color: '#11150f' },
  drawerSignIn: {
    minHeight: 56,
    paddingVertical: 16,
    paddingHorizontal: 16,
    borderWidth: 0,
    borderRadius: 14,
    backgroundColor: '#2ed47e',
  },
  drawerSignInHover: { backgroundColor: '#28bf71' },
  drawerSignInText: { fontSize: 20, fontWeight: '700', color: '#06231a' },
  primaryBtn: {
    borderRadius: t.radii.md,
    paddingVertical: 12,
    paddingHorizontal: 22,
    alignItems: 'center',
    justifyContent: 'center',
  },
  primaryBtnLg: { paddingVertical: 14, paddingHorizontal: 30 },
  primaryBtnText: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.subhead,
    fontWeight: t.fontWeights.semibold,
    color: t.colors.text.onGreen,
  },
  primaryBtnTextLg: { fontSize: t.fontSizes.h4, fontWeight: t.fontWeights.bold },
  googleBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 12,
    backgroundColor: t.colors.surfaces.base,
    borderWidth: 1,
    borderColor: t.colors.borders.base,
    borderRadius: t.radii.md,
    paddingVertical: 16,
    paddingHorizontal: 28,
    ...(t.shadows.sm as object),
  },
  googleBtnLg: { paddingVertical: 17, minHeight: 56 },
  googleBtnCompact: { minHeight: 54, paddingVertical: 14 },
  googleBtnHover: { backgroundColor: '#f7f8fa', borderColor: 'rgba(17,21,15,0.3)' },
  googleBtnBusy: { opacity: 0.75, borderColor: t.colors.alpha.ink14 },
  googleBtnText: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.bodyLg,
    fontWeight: t.fontWeights.semibold,
    color: t.colors.text.primary,
  },
  // marginTop: 'auto' keeps the footer at the bottom of the window on any page
  // whose content is shorter than the viewport (a not-found bill, an empty
  // result set), so the leftover space opens up ABOVE the footer instead of
  // showing as a bare band below it. Costs nothing on a page that already
  // scrolls: there is no free space for the auto margin to absorb. Needs the
  // scroll container to grow to full height — every ScrollView that renders a
  // Footer sets contentContainerStyle flexGrow: 1 for exactly this.
  footer: {
    backgroundColor: t.colors.footerBg,
    paddingTop: 56,
    paddingBottom: 44,
    marginTop: 'auto',
  },
  footerMobile: { paddingTop: 34, paddingBottom: 40 },
  footerContainer: { paddingHorizontal: 44 },
  footerContainerMobile: { paddingHorizontal: 22 },
  footerTop: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: 48,
  },
  footerTopMobile: { flexDirection: 'column', gap: 32 },
  footerBrand: { maxWidth: 480 },
  footerTagline: {
    fontFamily: t.typography.body,
    fontSize: 21,
    lineHeight: 29,
    fontWeight: '300' as const,
    letterSpacing: -0.2,
    color: '#eef1ef',
  },
  footerTaglineMobile: { fontSize: 18, lineHeight: 25 },
  footerMetaMobile: { fontSize: 12 },
  footerTaglineAccent: { color: t.colors.brand.bright },
  footerUtility: { alignItems: 'flex-end', gap: 28 },
  footerUtilityMobile: { alignItems: 'flex-start', gap: 20, maxWidth: '100%' },
  footerSocialLinks: { flexDirection: 'row', gap: 10 },
  // Phone: 4 circles on the first line and 3 on the second at every width.
  footerSocialLinksMobile: { gap: 8, flexWrap: 'wrap', width: 4 * 44 + 3 * 8, maxWidth: '100%' },
  footerLinks: { flexDirection: 'row', alignItems: 'center', gap: 34 },
  footerLinksMobile: { flexDirection: 'column', alignItems: 'flex-start', gap: 2 },
  footerLinkTargetMobile: { minHeight: 44, justifyContent: 'center' },
  footerLink: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.bodyLg,
    fontWeight: t.fontWeights.medium,
    color: '#cfd6d2',
  },
  footerDivider: {
    height: 1,
    backgroundColor: t.colors.alpha.white12,
    marginTop: 40,
    marginBottom: 24,
  },
  footerDividerMobile: { marginTop: 22, marginBottom: 20 },
  footerBottom: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    flexWrap: 'wrap',
    gap: 24,
  },
  footerBottomMobile: { flexDirection: 'column', gap: 8 },
  footerMeta: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.meta,
    letterSpacing: 1.3,
    color: '#7c847f',
  },
  footerMetaGreen: {
    fontFamily: t.typography.ui,
    fontSize: t.fontSizes.meta,
    letterSpacing: 1.8,
    color: t.colors.brand.bright,
  },
});
