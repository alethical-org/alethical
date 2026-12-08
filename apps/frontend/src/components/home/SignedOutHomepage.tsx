import type { ReactNode } from 'react';
import { useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { useIsFocused, useNavigation } from '@react-navigation/native';

import { Container, Footer, PageBackground, TopNav } from '../../theme/primitives';
import { theme as t } from '../../theme/tokens';
import { useResponsive } from '../../hooks/useResponsive';
import { useHistoryScrollRestoration } from '../../hooks/useHistoryScrollRestoration';
import { useFeaturedBills } from '../../hooks/useAppQueries';
import type { MenuKey } from '../../navigation/ia';
import type { Bill } from '../../data/types';
import { HOME_PUBLIC_INTRO } from '../../lib/homepage';
import { loadOnDemand } from '../../lib/loadOnDemand';
import { SOCIAL_ACCOUNTS } from '../../lib/socialLinks';
import { isWeb } from '../billDetail/interactions';
import { HomeResearchSection, HomeServicesCard } from './HomeFeatureCards';
import { HomeMailCard, HomeTaskPanel } from './HomeTasks';

const HeroSocialIconLink = loadOnDemand(
  () =>
    import('../SocialIconLink').then(({ SocialIconLink }) => ({
      default: SocialIconLink,
    })),
  { kind: 'optional' },
);

// The 7 accounts as quiet grey marks under the hero text. The row's size is fixed
// so the marks can arrive after the page without moving anything. Each link is
// pulled left so the first mark's ink starts 2px inside the text's left edge.
function HeroSocialRow({ phone, narrow }: { phone: boolean; narrow: boolean }) {
  const link = phone ? 44 : 40;
  const gap = phone ? 0 : 2;
  const perLine = narrow ? 4 : SOCIAL_ACCOUNTS.length;
  const lines = Math.ceil(SOCIAL_ACCOUNTS.length / perLine);
  return (
    <View
      accessibilityLabel="Social media"
      {...(isWeb ? ({ role: 'group' } as object) : {})}
      style={[
        s.heroSocial,
        {
          width: perLine * link + (perLine - 1) * gap,
          height: lines * link,
          columnGap: gap,
          // Optical correction, not a misalignment: a rounded mark flush with straight
          // letter edges reads as sticking out, so it sits 2px inside. Keep it.
          marginLeft: phone ? -9 : -8,
        },
      ]}
    >
      {SOCIAL_ACCOUNTS.map((social) => (
        <HeroSocialIconLink key={social.platform} social={social} surface="hero" mobile={phone} />
      ))}
    </View>
  );
}
const NEWS = ['94-2026-HF4138', '94-2025-SF856'];

/**
 * Signed-out Home: the hero, the 3 public tasks in 1 panel, the mail card,
 * Research & reports, then Campaign services and the example answer.
 */
export function SignedOutHomepage({
  renderExample,
  renderNews,
}: {
  renderExample: (dimmed: boolean) => ReactNode;
  renderNews: (bill: Bill, onPress: () => void) => ReactNode;
}) {
  const navigation = useNavigation<any>();
  const { width, isMobile, isTablet, isDesktop } = useResponsive();
  const isFocused = useIsFocused();
  const [openMenu, setOpenMenu] = useState<MenuKey | null>(null);
  const news = useFeaturedBills(NEWS, { enabled: isFocused && isMobile });
  const scroll = useHistoryScrollRestoration(isFocused && (!isMobile || !news.isLoading));
  const newsById = new Map(news.data?.map((bill) => [bill.id, bill]));
  const newsBills = NEWS.flatMap((key) => newsById.get(key) ?? []);
  const inset = isMobile ? 20 : isTablet ? 40 : 56;
  // Preserve the drawn 72px desktop/58px tablet/36px phone sizes at the
  // reference widths, shrinking only where the green line would otherwise clip.
  const headingSize = isDesktop
    ? Math.min(72, ((width - 208) / 1.72) * 0.089)
    : isTablet
      ? 58
      : Math.min(36, (width - 40) * 0.1);

  return (
    <PageBackground>
      <ScrollView {...scroll} style={s.root} contentContainerStyle={s.content}>
        <View
          style={[
            s.hero,
            isWeb
              ? ({
                  backgroundImage: isMobile
                    ? 'linear-gradient(180deg,#edf0f4 0%,#f7f9fb 60%,#fbfcfd 100%)'
                    : 'linear-gradient(180deg,#f4f5f7 0%,#f7f8fa 55%,#fdfdfe 90%,#fbfcfd 100%)',
                } as object)
              : undefined,
          ]}
        >
          {isWeb ? (
            <View
              pointerEvents="none"
              style={[
                StyleSheet.absoluteFill,
                {
                  backgroundImage: t.gradients.dotInk,
                  backgroundSize: '30px 30px',
                  maskImage:
                    'linear-gradient(to bottom, transparent 110px, #000 230px, #000 calc(100% - 180px), transparent 100%)',
                } as object,
              ]}
            />
          ) : null}
          <TopNav
            openMenu={openMenu}
            onOpenMenuChange={setOpenMenu}
            onHome={() => navigation.navigate('Tabs', { screen: 'Home' })}
          />
          <Container
            style={{
              paddingHorizontal: inset,
              paddingTop: isMobile ? 28 : 56,
              paddingBottom: 4,
            }}
          >
            <View style={s.heroCopy}>
              <Text
                style={[
                  s.eyebrow,
                  {
                    marginBottom: isMobile ? 22 : isDesktop ? 36 : 30,
                  },
                ]}
              >
                TRUTH, UNCONCEALED
              </Text>
              <Text
                {...(isFocused ? { accessibilityRole: 'header' as const, 'aria-level': 1 } : {})}
                style={[
                  s.h1,
                  {
                    fontSize: headingSize,
                    lineHeight: headingSize * (isMobile ? 1.05 : isTablet ? 1.02 : 1),
                    letterSpacing: -headingSize * (isMobile ? 0.025 : 0.02),
                  },
                ]}
              >
                Grounded answers{'\n'}
                <Text style={s.green}>on Minnesota politics</Text>
              </Text>
              <Text
                style={[
                  s.intro,
                  {
                    marginTop: isMobile ? 20 : isTablet ? 28 : 36,
                    // On wide screens the drawn 3 lines fill a 640px box to within
                    // a few pixels, so the backup face drawn before Libre Franklin
                    // arrives can wrap to 4 and push the page down. 650 keeps the
                    // same 3 lines and breaks in both faces.
                    maxWidth: isDesktop ? 650 : 640,
                    fontSize: isDesktop ? 23 : 21,
                    lineHeight: isDesktop ? 34.5 : 31.5,
                  },
                ]}
              >
                {HOME_PUBLIC_INTRO}
              </Text>
              <View style={{ marginTop: isMobile ? 14 : isTablet ? 24 : 28 }}>
                <HeroSocialRow phone={isMobile} narrow={width < 336} />
              </View>
            </View>
          </Container>
        </View>
        <Container
          style={{ paddingHorizontal: inset, paddingTop: isMobile ? 24 : isTablet ? 44 : 52 }}
        >
          <HomeTaskPanel />
          <View style={{ marginTop: isMobile ? 28 : isTablet ? 36 : 40 }}>
            <HomeMailCard />
          </View>
          <View style={{ paddingTop: isMobile ? 56 : isTablet ? 72 : 88 }}>
            <HomeResearchSection />
          </View>
          <View style={{ paddingTop: isMobile ? 48 : isTablet ? 64 : 72 }}>
            <HomeServicesCard />
          </View>
        </Container>
        {!isMobile ? (
          <Container
            style={{
              paddingHorizontal: inset,
              paddingTop: isTablet ? 80 : 96,
              paddingBottom: isTablet ? 80 : 96,
            }}
          >
            <Text accessibilityRole="header" aria-level={2} style={s.exampleLabel}>
              What an answer looks like
            </Text>
            <Text
              style={[
                s.exampleQuestion,
                { fontSize: isTablet ? 30 : 34, lineHeight: isTablet ? 36 : 41 },
              ]}
            >
              What’s in the new social media law for kids?
            </Text>
            <View style={s.example}>{renderExample(openMenu !== null)}</View>
          </Container>
        ) : null}
        {isMobile && (news.isLoading || newsBills.length > 0) ? (
          <Container style={s.news}>
            <Text accessibilityRole="header" aria-level={2} style={s.newsLabel}>
              In the news
            </Text>
            <View style={s.newsStack}>
              {news.isLoading
                ? NEWS.map((key) => (
                    <View
                      key={key}
                      aria-busy
                      accessibilityLabel="Loading news bill"
                      style={s.newsSkeleton}
                    />
                  ))
                : newsBills.map((bill) => (
                    <View key={bill.id}>
                      {renderNews(bill, () =>
                        navigation.navigate('BillDetail', { billId: bill.id }),
                      )}
                    </View>
                  ))}
            </View>
          </Container>
        ) : null}
        <Footer
          onPrivacy={() => navigation.navigate('Privacy')}
          onTerms={() => navigation.navigate('Terms')}
        />
      </ScrollView>
    </PageBackground>
  );
}

const s = StyleSheet.create({
  root: { flex: 1, backgroundColor: '#fbfcfd' },
  content: { flexGrow: 1 },
  hero: { position: 'relative', backgroundColor: '#fbfcfd' },
  heroCopy: { minWidth: 0 },
  heroSocial: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center' },
  eyebrow: {
    fontFamily: t.typography.ui,
    fontSize: 15,
    letterSpacing: 2.7,
    fontWeight: '500',
    color: '#0f7a45',
  },
  h1: { fontFamily: t.typography.title, fontWeight: '800', color: '#11150f' },
  green: { color: '#149d5b' },
  intro: { fontFamily: t.typography.body, color: '#6b716b', maxWidth: 640 },
  exampleLabel: {
    fontFamily: t.typography.ui,
    fontSize: 13,
    fontWeight: '700',
    letterSpacing: 2.6,
    color: '#0f7a45',
    textTransform: 'uppercase',
  },
  exampleQuestion: {
    marginTop: 14,
    fontFamily: t.typography.title,
    fontWeight: '800',
    letterSpacing: -0.68,
    color: '#11150f',
  },
  example: { marginTop: 28 },
  news: { paddingHorizontal: 20, paddingTop: 56, paddingBottom: 56 },
  newsLabel: {
    fontFamily: t.typography.ui,
    fontSize: 21,
    fontWeight: '700',
    letterSpacing: 4.2,
    color: '#0f7a45',
    textTransform: 'uppercase',
    marginBottom: 20,
  },
  newsStack: { gap: 18 },
  newsSkeleton: { height: 300, borderRadius: 20, backgroundColor: '#edf0ed' },
});
