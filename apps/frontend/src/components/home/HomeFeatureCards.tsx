import { Pressable, StyleSheet, Text, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { useNavigation } from '@react-navigation/native';
import { useResponsive } from '../../hooks/useResponsive';
import { eventIndexBySlug } from '../../lib/eventsIndex';

import {
  HOME_FEATURED_READING,
  HOME_PUBLIC_SERVICES_HEADING,
  HOME_PUBLIC_SERVICES_BODY,
  HOME_PUBLIC_SERVICES_CTA,
  HOME_RESEARCH_HEADING,
} from '../../lib/homepage';
import { linkProps, routePath } from '../../navigation/links';
import { theme as t } from '../../theme/tokens';
import { useFineHover } from '../billDetail/interactions';
import { HomeTitleArrow, cardLinkHover } from './HomeTasks';

const event = eventIndexBySlug('forward-debate-2026');
const replayPath = event ? `/blog/events/${event.slug}` : '';

function Action({
  label,
  phone,
  hovered,
  play = false,
}: {
  label: string;
  phone: boolean;
  hovered: boolean;
  play?: boolean;
}) {
  return (
    <View
      style={[
        s.button,
        play && { paddingLeft: phone ? 9 : 21 },
        phone && s.buttonPhone,
        hovered && s.buttonHover,
      ]}
    >
      {play && (
        <Svg width={phone ? 17 : 16} height={phone ? 17 : 16} viewBox="0 0 24 24" aria-hidden>
          <Path d="M7 4.5v15l12.5-7.5z" fill="#0f7a45" />
        </Svg>
      )}
      <Text style={[s.buttonLabel, phone && { fontSize: 19 }]}>{label}</Text>
      {!play && (
        <Text aria-hidden style={[s.buttonArrow, phone && { fontSize: 19 }]}>
          →
        </Text>
      )}
    </View>
  );
}

function DebateCard() {
  const navigation = useNavigation<any>();
  const { isMobile: phone, isTablet: tablet, isDesktop: desktop } = useResponsive();
  const [hovered, hover] = useFineHover();
  if (!event) return null;
  const photo = (
    <View style={[s.photo, desktop ? s.photoDesktop : tablet ? s.photoTablet : s.photoPhone]}>
      {desktop ? (
        <View style={s.desktopCrop}>
          <img src={event.homePhotos.desktop} alt="" style={imageStyle} />
        </View>
      ) : (
        <img
          src={event.homePhotos.narrow}
          alt=""
          style={{ ...imageStyle, top: '50%', marginTop: '-48.28%' }}
        />
      )}
    </View>
  );
  const date = event.dateLabel.replace(/^\w+, /, '');
  const details = (
    <Text style={[s.details, phone && { fontSize: 21, lineHeight: 32 }]}>
      <Text style={inlineBlock}>
        {event.district}
        {desktop ? ' ·' : ''}
      </Text>
      {desktop ? ' ' : '\n'}
      {!desktop && <Text style={inlineBlock}>Hosted by Alethical ·</Text>}
      {!desktop && ' '}
      <Text style={inlineBlock}>{date}</Text>
    </Text>
  );
  const watch = (
    <View style={[s.action, phone && { paddingTop: 24 }]}>
      <Action label="Watch the debate" phone={phone} hovered={hovered} play />
    </View>
  );
  const title = (
    <Text
      accessibilityRole="header"
      aria-level={3}
      style={[
        s.heading,
        {
          fontSize: phone ? 28 : tablet ? 26 : 30,
          lineHeight: phone ? 31 : tablet ? 30 : 34,
        },
        desktop && (inlineBlock as object),
      ]}
    >
      {event.title}
    </Text>
  );
  return (
    <Pressable
      testID="home-debate"
      {...linkProps(replayPath, () => navigation.navigate('Event', { slug: event.slug }))}
      {...hover}
      style={[
        s.card,
        phone ? s.phone : tablet ? s.tablet : undefined,
        tablet && { flexDirection: 'row', gap: 28 },
        desktop && { flex: 2 },
        ...cardLinkHover(hovered),
      ]}
    >
      {tablet ? (
        <>
          <View style={{ flex: 48, minWidth: 0 }}>
            {title}
            {details}
            {watch}
          </View>
          {photo}
        </>
      ) : (
        <>
          <View style={s.titleRow}>
            {title}
            {desktop && <Text style={s.host}>Hosted by Alethical</Text>}
          </View>
          {photo}
          {details}
          {watch}
        </>
      )}
    </Pressable>
  );
}

function ReadingCard({ item }: { item: (typeof HOME_FEATURED_READING)[number] }) {
  const navigation = useNavigation<any>();
  const { isMobile: phone, isDesktop: desktop } = useResponsive();
  const [hovered, hover] = useFineHover();
  return (
    <Pressable
      testID="home-reading"
      {...linkProps(item.href, () => navigation.navigate(item.route.name, item.route.params))}
      {...hover}
      style={[
        s.reading,
        desktop ? s.readingDesktop : phone ? s.readingPhone : s.readingTablet,
        ...cardLinkHover(hovered),
      ]}
    >
      <Text style={s.kind}>{item.kind}</Text>
      <Text
        accessibilityRole="header"
        aria-level={3}
        style={[s.readingTitle, !desktop && { fontSize: 22, lineHeight: 26.5 }]}
      >
        {item.title}
      </Text>
      <Text style={[s.meta, phone && { fontSize: 17, lineHeight: 25 }]}>
        {item.meta[0]} <Text style={s.nowrap}>{item.meta[1]}</Text>
      </Text>
    </Pressable>
  );
}

/** Research & reports: the heading links to /blog; the debate and 3 pieces follow. */
export function HomeResearchSection() {
  const navigation = useNavigation<any>();
  const { isMobile: phone, isTablet: tablet, isDesktop: desktop } = useResponsive();
  const [headHovered, headHover] = useFineHover();
  return (
    <View testID="home-research">
      <Text accessibilityRole="header" aria-level={2} style={s.researchHeadingWrap}>
        <Pressable
          {...linkProps(routePath.read(), () => navigation.navigate('Read'))}
          {...headHover}
          style={s.researchHeadingLink}
        >
          <Text
            style={[
              s.researchHeading,
              { fontSize: phone ? 26 : tablet ? 28 : 30 },
              headHovered && s.researchHeadingHover,
            ]}
          >
            {HOME_RESEARCH_HEADING}
          </Text>
          <View style={{ marginLeft: phone ? 8 : 10 }}>
            <HomeTitleArrow size={phone ? 22 : 26} />
          </View>
        </Pressable>
      </Text>
      <View
        style={[
          { marginTop: phone ? 14 : tablet ? 18 : 20 },
          desktop ? s.researchRow : { gap: phone ? 16 : 14 },
        ]}
      >
        <DebateCard />
        <View style={desktop ? s.readingColumn : { gap: phone ? 16 : 14 }}>
          {HOME_FEATURED_READING.map((item) => (
            <ReadingCard key={item.href} item={item} />
          ))}
        </View>
      </View>
    </View>
  );
}

/** The secondary services invitation: an outlined box with an outlined button. */
export function HomeServicesCard() {
  const navigation = useNavigation<any>();
  const { isMobile: phone } = useResponsive();
  const [hovered, hover] = useFineHover();
  return (
    <View testID="home-services" style={[s.services, phone && s.servicesPhone]}>
      <View style={[s.servicesWords, phone && { flexBasis: 'auto' }]}>
        <Text accessibilityRole="header" aria-level={2} style={s.servicesHeading}>
          {HOME_PUBLIC_SERVICES_HEADING}
        </Text>
        <Text style={s.servicesBody}>{HOME_PUBLIC_SERVICES_BODY}</Text>
      </View>
      <Pressable
        {...linkProps(routePath.services(), () => navigation.navigate('Services'))}
        {...hover}
        style={phone ? { alignSelf: 'stretch' } : undefined}
      >
        <Action label={HOME_PUBLIC_SERVICES_CTA} phone={phone} hovered={hovered} />
      </Pressable>
    </View>
  );
}

const imageStyle = {
  position: 'absolute',
  left: '-41.38%',
  top: 0,
  display: 'block',
  width: '182.9%',
  maxWidth: 'none',
  height: 'auto',
} as const;
const inlineBlock = { display: 'inline-block', maxWidth: '100%' } as object;

const s = StyleSheet.create({
  card: {
    minWidth: 0,
    backgroundColor: '#fff',
    borderWidth: 1,
    borderColor: 'rgba(17,21,15,0.08)',
    borderRadius: 20,
    paddingTop: 34,
    paddingHorizontal: 32,
    paddingBottom: 32,
    boxShadow: '0 18px 44px rgba(17,21,15,0.08)',
  },
  tablet: { paddingTop: 30, paddingHorizontal: 28, paddingBottom: 28 },
  phone: {
    paddingTop: 26,
    paddingHorizontal: 24,
    paddingBottom: 28,
    borderColor: 'rgba(17,21,15,0.10)',
    boxShadow: '0 10px 28px rgba(17,21,15,0.07)',
  },
  heading: {
    fontFamily: t.typography.title,
    fontWeight: '800',
    letterSpacing: -0.6,
    color: '#11150f',
  },
  action: { marginTop: 'auto', paddingTop: 28 },
  button: {
    alignSelf: 'flex-start',
    flexDirection: 'row',
    gap: 10,
    alignItems: 'center',
    justifyContent: 'center',
    minHeight: 52,
    paddingVertical: 14,
    paddingHorizontal: 24,
    borderWidth: 1,
    borderColor: 'rgba(17,21,15,0.16)',
    borderRadius: 12,
    backgroundColor: '#fff',
  },
  buttonPhone: {
    alignSelf: 'stretch',
    minHeight: 56,
    paddingVertical: 15,
    paddingHorizontal: 20,
    width: '100%',
    borderRadius: 14,
  },
  buttonLabel: {
    fontFamily: t.typography.ui,
    fontSize: 17,
    fontWeight: '700',
    color: '#11150f',
  },
  buttonArrow: { fontFamily: t.typography.ui, fontSize: 17, color: '#11150f' },
  buttonHover: { backgroundColor: '#f7f8fa', borderColor: 'rgba(17,21,15,0.3)' },
  titleRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    columnGap: 14,
    rowGap: 2,
    alignItems: 'baseline',
  },
  host: {
    fontFamily: t.typography.body,
    fontSize: 16,
    lineHeight: 22,
    fontWeight: '600',
    color: '#4f5651',
  },
  details: {
    marginTop: 16,
    fontFamily: t.typography.body,
    fontSize: 18,
    lineHeight: 28,
    color: '#4f5651',
    fontVariant: ['tabular-nums'],
  },
  photo: {
    position: 'relative',
    overflow: 'hidden',
    borderRadius: 12,
    backgroundColor: '#dfe3e0',
    minWidth: 0,
  },
  photoDesktop: { marginTop: 20, flexGrow: 1, minHeight: 300 },
  desktopCrop: {
    position: 'absolute',
    left: 0,
    bottom: 0,
    width: '100%',
    height: 0,
    minHeight: '100%',
    paddingTop: '68.15%',
    boxSizing: 'border-box',
  } as object,
  photoTablet: { flex: 52, aspectRatio: '16 / 9' as any, alignSelf: 'stretch' },
  photoPhone: { marginTop: 20, aspectRatio: 3 / 2 },
  researchHeadingWrap: { alignSelf: 'flex-start' },
  researchHeadingLink: { flexDirection: 'row', alignItems: 'center', minHeight: 44 },
  researchHeading: {
    fontFamily: t.typography.title,
    fontWeight: '800',
    letterSpacing: -0.6,
    color: '#11150f',
  },
  researchHeadingHover: { color: '#0f7a45' },
  researchRow: { flexDirection: 'row', gap: 24, alignItems: 'stretch' },
  readingColumn: { flex: 1, minWidth: 0, gap: 20 },
  reading: {
    minWidth: 0,
    backgroundColor: '#fff',
    borderWidth: 1,
    borderColor: 'rgba(17,21,15,0.08)',
    borderRadius: 20,
    boxShadow: '0 18px 44px rgba(17,21,15,0.08)',
  },
  readingDesktop: {
    paddingTop: 28,
    paddingHorizontal: 28,
    paddingBottom: 26,
    ...({ flexGrow: 1, flexBasis: 0, minHeight: 'auto' } as object),
  },
  readingTablet: { paddingTop: 24, paddingHorizontal: 24, paddingBottom: 22 },
  readingPhone: { padding: 22 },
  kind: {
    fontFamily: t.typography.ui,
    fontSize: 13,
    lineHeight: 16,
    fontWeight: '700',
    letterSpacing: 2.08,
    textTransform: 'uppercase',
    color: '#0f7a45',
  },
  readingTitle: {
    marginTop: 10,
    fontFamily: t.typography.title,
    fontSize: 24,
    lineHeight: 29,
    fontWeight: '800',
    letterSpacing: -0.24,
    color: '#11150f',
    ...({ textWrap: 'pretty' } as object),
  },
  meta: {
    marginTop: 'auto',
    paddingTop: 14,
    fontFamily: t.typography.body,
    fontSize: 16,
    lineHeight: 23,
    color: '#4f5651',
    fontVariant: ['tabular-nums'],
  },
  nowrap: { ...({ whiteSpace: 'nowrap' } as object) },
  services: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    rowGap: 20,
    columnGap: 40,
    paddingVertical: 28,
    paddingHorizontal: 32,
    borderWidth: 1,
    borderColor: 'rgba(17,21,15,0.12)',
    borderRadius: 20,
  },
  servicesPhone: {
    flexDirection: 'column',
    alignItems: 'stretch',
    paddingVertical: 24,
    paddingHorizontal: 20,
  },
  servicesWords: { minWidth: 0, flexGrow: 1, flexShrink: 1, flexBasis: 420 },
  servicesHeading: {
    fontFamily: t.typography.title,
    fontSize: 24,
    lineHeight: 27,
    fontWeight: '800',
    letterSpacing: -0.48,
    color: '#11150f',
  },
  servicesBody: {
    marginTop: 10,
    fontFamily: t.typography.body,
    fontSize: 17,
    lineHeight: 26,
    color: '#4f5651',
    maxWidth: 782,
    ...({ textWrap: 'pretty' } as object),
  },
});
