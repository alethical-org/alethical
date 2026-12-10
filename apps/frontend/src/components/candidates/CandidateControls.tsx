import { useEffect, useRef, useState, type ReactNode, type RefObject } from 'react';
import {
  Linking,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  View,
  type StyleProp,
  type ViewStyle,
  type TextStyle,
} from 'react-native';
import Svg, { Circle, Path } from 'react-native-svg';
import { externalLinkProps, linkProps } from '../../navigation/links';
import { theme as t } from '../../theme/tokens';
import { LinkArrow } from '../LinkArrow';
import type { CandidateSource } from './types';

import {
  candidateRecordsSourceLabel,
  CANDIDATE_PROFILE_COPY,
  safeCandidateUrl,
} from '../../lib/candidatePublicCopy';
import { ballotCheckedLabel } from '../../lib/personRecords';
export { candidateDate, safeCandidateUrl, sampleBallotUrl } from '../../lib/candidatePublicCopy';

/**
 * The outer column of the candidate pages: the finder's entry form, a candidate
 * profile and a person's page share 1 edge at every band, with each page's own
 * gutters outside it.
 */
export const CANDIDATE_PAGE_MAX_WIDTH = 840;
/** A readable measure (about 70 to 80 characters) for long text inside that column. */
export const CANDIDATE_PROSE_MAX_WIDTH = 620;

export const candidateColors = {
  ink: '#11150f',
  muted: '#4f5651',
  link: '#0f7a45',
  focus: '#7c5cff',
};
function canHover() {
  return (
    Platform.OS === 'web' &&
    typeof window !== 'undefined' &&
    Boolean(window.matchMedia?.('(hover: hover) and (pointer: fine)').matches)
  );
}
/** Marks focus a pointer press moved onto a button, which keeps its ring hidden. */
export const CANDIDATE_POINTER_FOCUS_ATTRIBUTE = 'data-candidate-pointer-focus';

export function CandidateButton({
  label,
  onPress,
  busy = false,
  disabled = false,
  icon = 'search',
  kind = 'green',
  style,
  href,
  keepFieldFocus = false,
  busyLabel,
  reserveBusyLabel = false,
  pressedStyle,
  textStyle,
  buttonRef,
  describedBy,
  accessibilityLabel,
  fontSize,
}: {
  label: string;
  onPress(): void;
  busy?: boolean;
  disabled?: boolean;
  icon?: 'search' | 'none' | 'location';
  kind?: 'green' | 'black' | 'outline' | 'text';
  /** Label size in px; the line height follows it. */
  fontSize?: number;
  style?: StyleProp<ViewStyle>;
  href?: string;
  keepFieldFocus?: boolean;
  busyLabel?: string;
  reserveBusyLabel?: boolean;
  pressedStyle?: StyleProp<ViewStyle>;
  textStyle?: StyleProp<TextStyle>;
  buttonRef?: RefObject<View | null>;
  describedBy?: string;
  accessibilityLabel?: string;
}) {
  const [hovered, setHovered] = useState(false);
  const localRef = useRef<View>(null);
  const control = buttonRef ?? localRef;
  useEffect(() => {
    if (Platform.OS !== 'web' || document.getElementById('alethical-candidate-controls')) return;
    const sheet = document.createElement('style');
    sheet.id = 'alethical-candidate-controls';
    sheet.textContent =
      '@keyframes alethical-candidate-spin{to{transform:rotate(360deg)}}[data-candidate-spinner="true"]{animation:alethical-candidate-spin .8s linear infinite}@media(prefers-reduced-motion:reduce){[data-candidate-spinner="true"]{animation:none}}' +
      // Outranks the sitewide keyboard ring, whose [tabindex] branch is very
      // specific, only while the pointer marker is set. The :not(#…) adds rank.
      `button[${CANDIDATE_POINTER_FOCUS_ATTRIBUTE}="true"]:not(#candidate-pointer-focus):focus-visible{outline:none !important}`;
    document.head.append(sheet);
  }, []);
  useEffect(() => {
    if (Platform.OS !== 'web') return;
    const element = control.current as unknown as HTMLElement | null;
    if (busy || disabled) element?.setAttribute('aria-disabled', 'true');
    else element?.removeAttribute('aria-disabled');
  }, [busy, disabled, control]);
  const ink = kind === 'green' ? '#06231a' : candidateColors.ink;
  const buttonIcon = (spinning: boolean) => {
    if (spinning && (kind === 'green' || icon === 'location'))
      return (
        <View
          aria-hidden
          {...({ dataSet: { candidateSpinner: 'true' } } as object)}
          style={{ width: 17, height: 17 }}
        >
          <Svg width={17} height={17} viewBox="0 0 24 24" fill="none" aria-hidden>
            <Circle
              cx={12}
              cy={12}
              r={9}
              stroke={
                kind === 'green'
                  ? busyLabel
                    ? 'rgba(6,35,26,0.25)'
                    : '#6a8478'
                  : 'rgba(17,21,15,0.18)'
              }
              strokeWidth={busyLabel ? 2.4 : 2}
            />
            <Path
              d="M21 12a9 9 0 0 0-9-9"
              stroke={ink}
              strokeWidth={busyLabel ? 2.4 : 2}
              strokeLinecap="round"
            />
          </Svg>
        </View>
      );
    if (icon === 'location')
      return (
        <Svg width={19} height={19} viewBox="0 0 24 24" fill="none" aria-hidden>
          <Circle cx={12} cy={12} r={3.4} stroke={ink} strokeWidth={2} />
          <Path
            d="M12 2 V5 M12 19 V22 M22 12 H19 M5 12 H2"
            stroke={ink}
            strokeWidth={2}
            strokeLinecap="round"
          />
          <Circle cx={12} cy={12} r={8.5} stroke={ink} strokeWidth={2} />
        </Svg>
      );
    if (kind === 'green' && icon === 'search')
      return (
        <View aria-hidden style={{ width: 17, height: 17 }}>
          <Svg width={17} height={17} viewBox="0 0 24 24" fill="none" aria-hidden>
            <Circle cx={11} cy={11} r={7} stroke={ink} strokeWidth={2} />
            <Path d="M16.5 16.5L21 21" stroke={ink} strokeWidth={2} strokeLinecap="round" />
          </Svg>
        </View>
      );
    return null;
  };
  const buttonLabel = (text: string, visible: boolean) => (
    <Text
      style={[
        styles.buttonText,
        { flexShrink: 1 },
        fontSize ? { fontSize, lineHeight: Math.round(fontSize * 1.4) } : null,
        textStyle,
        kind === 'green' && { color: '#06231a' },
        kind === 'black' && { color: '#ffffff' },
        kind === 'text' && { textDecorationLine: 'underline' },
        kind === 'text' &&
          visible &&
          Platform.OS === 'web' &&
          ({
            textDecorationThickness: hovered ? '3px' : '1px',
            textUnderlineOffset: '3px',
          } as object),
      ]}
    >
      {text}
    </Text>
  );
  return (
    <Pressable
      ref={control}
      accessibilityRole={href ? 'link' : 'button'}
      aria-describedby={describedBy}
      accessibilityLabel={accessibilityLabel}
      aria-busy={busy || undefined}
      disabled={disabled || (busy && !busyLabel)}
      accessibilityState={{ busy, disabled: busy || disabled }}
      {...(Platform.OS === 'web' && keepFieldFocus
        ? { onMouseDown: (event: React.MouseEvent) => event.preventDefault() }
        : {})}
      {...(href && !busy && !disabled
        ? linkProps(href, onPress)
        : {
            onPress: () => {
              if (!busy && !disabled) onPress();
            },
          })}
      onHoverIn={() => {
        if (canHover()) setHovered(true);
      }}
      onHoverOut={() => setHovered(false)}
      style={({ pressed }) => [
        styles.button,
        kind === 'green'
          ? styles.green
          : kind === 'black'
            ? styles.black
            : kind === 'text'
              ? styles.textButton
              : styles.outline,
        hovered &&
          !busy &&
          !disabled &&
          (kind === 'green'
            ? styles.greenHover
            : kind === 'black'
              ? styles.blackHover
              : kind === 'text'
                ? styles.textHover
                : styles.outlineHover),
        pressed &&
          !busy &&
          !disabled &&
          (kind === 'green'
            ? styles.greenPressed
            : kind === 'black'
              ? styles.blackPressed
              : kind === 'outline'
                ? styles.outlinePressed
                : null),
        pressed && !busy && !disabled && pressedStyle,
        disabled && { opacity: 0.5 },
        busy && busyLabel && Platform.OS === 'web' && ({ cursor: 'progress' } as object),
        style,
      ]}
    >
      {reserveBusyLabel && busyLabel ? (
        // The hidden busy group only reserves the box. The visible icon and word
        // stay 1 centred group above it, so the reserved width never separates them.
        <View style={styles.buttonLayers}>
          <View
            aria-hidden
            accessibilityElementsHidden
            importantForAccessibility="no-hide-descendants"
            style={[styles.buttonGroup, { opacity: 0 }]}
          >
            {buttonIcon(true)}
            {buttonLabel(busyLabel, false)}
          </View>
          <View pointerEvents="none" style={[StyleSheet.absoluteFill, styles.buttonGroup]}>
            {buttonIcon(busy)}
            {buttonLabel(busy ? busyLabel : label, true)}
          </View>
        </View>
      ) : (
        <>
          {buttonIcon(busy)}
          {buttonLabel(busy && busyLabel ? busyLabel : label, true)}
        </>
      )}
    </Pressable>
  );
}
export function CandidateLink({
  label,
  url,
  onPress,
  internal = false,
  accessibilityLabel,
  describedBy,
  direction,
  style,
  textSize,
}: {
  label: string;
  url: string;
  onPress?(): void;
  internal?: boolean;
  accessibilityLabel?: string;
  describedBy?: string;
  direction?: 'back';
  style?: StyleProp<ViewStyle>;
  /** Profile claim screens draw their links at 16px; others keep 15px. */
  textSize?: number;
}) {
  const [hovered, setHovered] = useState(false);
  if (!internal && !safeCandidateUrl(url)) return null;
  return (
    <Pressable
      {...(internal
        ? onPress
          ? linkProps(url, onPress)
          : { accessibilityRole: 'link' as const, href: url }
        : externalLinkProps(url, () => void Linking.openURL(url)))}
      accessibilityLabel={
        accessibilityLabel ?? `${label}${internal ? '' : ' (opens in a new tab)'}`
      }
      aria-describedby={describedBy}
      onHoverIn={() => {
        if (canHover()) setHovered(true);
      }}
      onHoverOut={() => setHovered(false)}
      style={[styles.link, style]}
    >
      <Text
        style={[
          styles.linkText,
          textSize ? { fontSize: textSize, lineHeight: Math.round(textSize * 1.45) } : null,
          hovered && { color: '#11832b' },
        ]}
      >
        {Platform.OS === 'web' ? (
          direction === 'back' || label.startsWith('Back to ') ? (
            <span>
              <span style={{ whiteSpace: 'nowrap' }}>
                <Svg
                  width={18}
                  height={18}
                  viewBox="0 0 24 24"
                  fill="none"
                  aria-hidden
                  style={{ marginRight: 9, verticalAlign: '-3px' } as object}
                >
                  <Path
                    d="M14.5 5.5L8 12l6.5 6.5"
                    stroke="#0f7a45"
                    strokeWidth={2}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                </Svg>
                <span style={{ textDecoration: hovered ? 'underline' : 'none' }}>
                  {label.split(' ')[0]}
                </span>
              </span>
              <span style={{ textDecoration: hovered ? 'underline' : 'none' }}>
                {label.slice(label.indexOf(' '))}
              </span>
            </span>
          ) : (
            <span>
              <span style={{ textDecoration: hovered ? 'underline' : 'none' }}>
                {label.slice(0, label.lastIndexOf(' ') + 1)}
              </span>
              <span style={{ display: 'inline-block', maxWidth: '100%', whiteSpace: 'normal' }}>
                <span style={{ textDecoration: hovered ? 'underline' : 'none' }}>
                  {label.slice(label.lastIndexOf(' ') + 1, -1)}
                </span>
                <span style={{ whiteSpace: 'nowrap' }}>
                  <span style={{ textDecoration: hovered ? 'underline' : 'none' }}>
                    {label.slice(-1)}
                  </span>
                  <LinkArrow color="#0f7a45" placement="candidate-inline" />
                </span>
              </span>
            </span>
          )
        ) : (
          label
        )}
      </Text>
    </Pressable>
  );
}
export function CandidateSourceLine({
  source,
  group = false,
  showChecked = true,
  checkedStyle,
  style,
}: {
  source: CandidateSource;
  group?: boolean;
  showChecked?: boolean;
  checkedStyle?: StyleProp<TextStyle>;
  style?: StyleProp<ViewStyle>;
}) {
  return (
    <View
      style={[
        styles.source,
        group && {
          borderTopWidth: 0,
          backgroundColor: 'transparent',
          paddingHorizontal: 14,
          paddingTop: 8,
          paddingBottom: 14,
          flexDirection: 'row',
          flexWrap: 'wrap',
          alignItems: 'center',
          columnGap: 18,
        },
        style,
      ]}
    >
      <CandidateLink url={source.url} label={candidateRecordsSourceLabel(source.authority)} />
      {showChecked ? (
        <Text style={[styles.small, checkedStyle]}>{ballotCheckedLabel(source)}</Text>
      ) : null}
      {source.stale && !source.retained ? (
        <View style={{ flexDirection: 'row', alignItems: 'center', gap: 6 }}>
          <Svg width={16} height={16} viewBox="0 0 24 24" fill="none" aria-hidden>
            <Circle cx={12} cy={12} r={9} stroke="#8f5a12" strokeWidth={1.8} />
            <Path d="M12 6v6l4 2" stroke="#8f5a12" strokeWidth={1.8} strokeLinecap="round" />
          </Svg>
          <Text style={[styles.small, { color: '#8f5a12', fontWeight: '700' }]}>
            {CANDIDATE_PROFILE_COPY.stale}
          </Text>
        </View>
      ) : null}
    </View>
  );
}
export function CandidateNotice({
  children,
  error = false,
}: {
  children: ReactNode;
  error?: boolean;
}) {
  return (
    <View
      accessibilityRole={error ? 'alert' : undefined}
      aria-live={error ? 'assertive' : 'polite'}
      style={[styles.notice, error && styles.errorNotice]}
    >
      {children}
    </View>
  );
}
export const candidateText = StyleSheet.create({
  body: {
    fontFamily: t.typography.body,
    fontSize: 16,
    lineHeight: 24,
    color: candidateColors.muted,
  },
  strong: {
    fontFamily: t.typography.body,
    fontSize: 16,
    lineHeight: 24,
    color: candidateColors.ink,
    fontWeight: '700',
  },
  title: {
    fontFamily: t.typography.title,
    fontWeight: '800',
    color: candidateColors.ink,
    letterSpacing: -0.8,
  },
  party: {
    fontFamily: t.typography.body,
    fontSize: 13,
    lineHeight: 20,
    color: candidateColors.muted,
    backgroundColor: '#f1f1f4',
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 8,
    alignSelf: 'flex-start',
  },
});
const styles = StyleSheet.create({
  button: {
    minHeight: 48,
    paddingHorizontal: 22,
    borderRadius: 12,
    borderWidth: 1,
    flexDirection: 'row',
    gap: 9,
    alignItems: 'center',
    justifyContent: 'center',
    alignSelf: 'flex-start',
  },
  green: { backgroundColor: '#2ed47e', borderColor: '#2ed47e' },
  greenHover: { backgroundColor: '#28bf71', borderColor: '#28bf71' },
  greenPressed: { backgroundColor: '#23ad66', borderColor: '#23ad66' },
  black: { backgroundColor: '#11150f', borderColor: '#11150f' },
  blackHover: { backgroundColor: '#2c322c', borderColor: '#2c322c' },
  blackPressed: { backgroundColor: '#000000', borderColor: '#000000' },
  outline: { backgroundColor: '#fff', borderColor: 'rgba(17,21,15,0.2)' },
  outlineHover: { backgroundColor: '#f7f8fa', borderColor: 'rgba(17,21,15,0.3)' },
  outlinePressed: { backgroundColor: '#eceff1' },
  textButton: {
    borderColor: 'transparent',
    paddingHorizontal: 0,
    backgroundColor: 'transparent',
    minHeight: 44,
  },
  textHover: { ...(Platform.OS === 'web' ? ({ textDecorationThickness: '3px' } as object) : {}) },
  buttonText: {
    fontFamily: t.typography.body,
    fontSize: 16,
    lineHeight: 24,
    fontWeight: '700',
    color: candidateColors.ink,
    textAlign: 'center',
  },
  buttonLayers: { position: 'relative', flexShrink: 1, minWidth: 0 },
  buttonGroup: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 9,
    minWidth: 0,
  },
  link: { minHeight: 44, justifyContent: 'center', alignSelf: 'flex-start', maxWidth: '100%' },
  linkText: {
    fontFamily: t.typography.body,
    fontSize: 15,
    lineHeight: 22,
    fontWeight: '700',
    color: candidateColors.link,
    ...(Platform.OS === 'web' ? ({ overflowWrap: 'anywhere' } as object) : {}),
  },
  source: {
    borderTopWidth: 1,
    borderTopColor: 'rgba(17,21,15,0.08)',
    paddingHorizontal: 18,
    paddingVertical: 10,
    backgroundColor: '#fff',
    flexDirection: 'column',
    alignItems: 'flex-start',
    gap: 0,
    borderBottomLeftRadius: 14,
    borderBottomRightRadius: 14,
  },
  small: {
    fontFamily: t.typography.body,
    fontSize: 14.5,
    lineHeight: 21,
    fontVariant: ['tabular-nums'],
    color: candidateColors.muted,
  },
  notice: {
    padding: 16,
    borderWidth: 1,
    borderColor: 'rgba(17,21,15,0.16)',
    borderRadius: 12,
    backgroundColor: '#fff',
    gap: 2,
  },
  errorNotice: { backgroundColor: '#fdf6e7', borderColor: '#efd9a8' },
});
