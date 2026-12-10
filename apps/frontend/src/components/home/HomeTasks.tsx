import { Pressable, StyleSheet, Text, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';
import { useNavigation } from '@react-navigation/native';

import { useResponsive } from '../../hooks/useResponsive';
import {
  HOME_FINANCE_TASK,
  HOME_MAIL_BODY,
  HOME_MAIL_HREF,
  HOME_MAIL_TITLE,
  HOME_TASKS,
  type HomeTask,
  type HomeTaskKey,
} from '../../lib/homepage';
import { linkProps } from '../../navigation/links';
import {
  LINK_ARROW_PATH,
  LINK_ARROW_STROKE_WIDTH,
  LINK_ARROW_VIEW_BOX,
} from '../../lib/linkArrowGeometry';
import { GREEN_LINK_ARROW_COLOR } from '../LinkArrow';
import { UploadIconPaths } from '../../theme/primitives';
import { theme as t, prefersReducedMotion } from '../../theme/tokens';
import { isWeb, useFineHover } from '../billDetail/interactions';

/** The in-app route each task opens; the address comes from `HOME_TASKS`. */
const TASK_ROUTE: Record<HomeTaskKey, string> = {
  candidates: 'Candidates',
  money: 'MoneyLanding',
  bills: 'Bills',
};

/**
 * The shared destination arrow (`lib/linkArrowGeometry.ts`) at a title's size,
 * used after a title that is itself a link.
 */
export function HomeTitleArrow({ size }: { size: number }) {
  return (
    <Svg width={size} height={size} viewBox={LINK_ARROW_VIEW_BOX} fill="none" aria-hidden>
      <Path
        d={LINK_ARROW_PATH}
        stroke={GREEN_LINK_ARROW_COLOR}
        strokeWidth={LINK_ARROW_STROKE_WIDTH}
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </Svg>
  );
}

/** The filled green button inside a task or the finance card; never a link of its own. */
function GreenButton({
  label,
  hovered,
  phone,
  size = 'md',
}: {
  label: string;
  hovered: boolean;
  phone: boolean;
  size?: 'md' | 'lg';
}) {
  const large = size === 'lg';
  return (
    <View
      style={[
        s.green,
        large && s.greenLarge,
        phone && s.greenPhone,
        hovered && s.greenHover,
        isWeb && (s.colorTransition as object),
      ]}
    >
      <Text style={[s.greenLabel, large && { fontSize: 18 }, phone && s.greenLabelPhone]}>
        {label}
      </Text>
      <Text aria-hidden style={[s.greenArrow, phone && s.greenLabelPhone]}>
        →
      </Text>
    </View>
  );
}

function Task({ task, index }: { task: HomeTask; index: number }) {
  const navigation = useNavigation<any>();
  const { isMobile: phone, isDesktop: desktop } = useResponsive();
  const [hovered, hover] = useFineHover();
  const first = index === 0;
  const last = index === HOME_TASKS.length - 1;
  return (
    <Pressable
      testID={`home-task-${task.key}`}
      {...linkProps(task.href, () => navigation.navigate(TASK_ROUTE[task.key]))}
      {...hover}
      style={[
        s.task,
        desktop ? s.taskDesktop : phone ? s.taskPhone : s.taskTablet,
        !first && (desktop ? s.taskDividerLeft : s.taskDividerTop),
        desktop && first && s.taskFirstDesktop,
        desktop && last && s.taskLastDesktop,
        !desktop && first && s.taskFirstStacked,
        !desktop && last && s.taskLastStacked,
        hovered && s.taskHover,
        isWeb && (s.colorTransition as object),
      ]}
    >
      <Text
        accessibilityRole="header"
        aria-level={2}
        style={[
          s.taskTitle,
          {
            fontSize: phone ? 22 : desktop ? 28 : 26,
            lineHeight: phone ? 25 : desktop ? 32 : 30,
          },
        ]}
      >
        {task.title}
      </Text>
      {task.body ? (
        <Text style={[s.taskBody, phone && { fontSize: 19, lineHeight: 29.5 }]}>{task.body}</Text>
      ) : null}
      <View style={[s.taskAction, { paddingTop: phone ? 18 : desktop ? 24 : 20 }]}>
        <GreenButton label={task.cta} hovered={hovered} phone={phone} />
      </View>
    </Pressable>
  );
}

/**
 * The 3 public tasks in 1 shared panel. Each task is 1 link and 1 focus stop; on
 * hover its cell tints grey and its button darkens, without lifting.
 */
export function HomeTaskPanel() {
  const { isMobile: phone, isDesktop: desktop } = useResponsive();
  return (
    <View testID="home-tasks" style={[s.panel, desktop && s.panelDesktop, phone && s.panelPhone]}>
      {HOME_TASKS.map((task, index) => (
        <Task key={task.key} task={task} index={index} />
      ))}
    </View>
  );
}

/** White-card hover shared by the whole-card links: border, shadow and a 3px lift. */
export function cardLinkHover(hovered: boolean, enabled = true) {
  const motion = !prefersReducedMotion();
  return [
    isWeb && motion
      ? ({
          transitionProperty: 'border-color, box-shadow, transform',
          transitionDuration: '0.16s',
          transitionTimingFunction: 'ease',
        } as object)
      : {},
    enabled && hovered && s.cardHover,
    enabled && hovered && motion && { transform: [{ translateY: -3 }] },
  ];
}

/** Upload political mail, below the task panel (signed out) or finance card (signed in). */
export function HomeMailCard() {
  const navigation = useNavigation<any>();
  const { isMobile: phone, isTablet: tablet } = useResponsive();
  const [hovered, hover] = useFineHover();
  return (
    <Pressable
      testID="home-mail-upload"
      {...linkProps(HOME_MAIL_HREF, () => navigation.navigate('MailUpload'))}
      {...hover}
      style={[s.mail, tablet && { gap: 18 }, phone && s.mailPhone, ...cardLinkHover(hovered)]}
    >
      <View style={[s.mailIcon, phone && s.mailIconPhone]}>
        <Svg width={phone ? 22 : 24} height={phone ? 22 : 24} viewBox="0 0 24 24" fill="none">
          <UploadIconPaths color="#0f7a45" />
        </Svg>
      </View>
      <View style={s.mailWords}>
        <Text style={[s.mailTitle, phone && { fontSize: 20, lineHeight: 24 }]}>
          {HOME_MAIL_TITLE.replace(/ \S+$/, ' ')}
          <Text style={s.nowrap}>
            {HOME_MAIL_TITLE.split(' ').pop()}
            <View style={s.mailArrow}>
              <HomeTitleArrow size={20} />
            </View>
          </Text>
        </Text>
        <Text style={[s.mailBody, phone && { fontSize: 16, lineHeight: 24 }]}>
          {HOME_MAIL_BODY}
        </Text>
      </View>
    </Pressable>
  );
}

/** Signed-in Home's finance card: the same task, drawn on its own. */
export function HomeFinanceCard() {
  const navigation = useNavigation<any>();
  const { isMobile: phone, isTablet: tablet } = useResponsive();
  const [hovered, hover] = useFineHover();
  const task = HOME_FINANCE_TASK;
  return (
    <Pressable
      testID="home-finance-card"
      {...linkProps(task.href, () => navigation.navigate(TASK_ROUTE[task.key]))}
      {...hover}
      style={[
        s.finance,
        tablet && s.financeTablet,
        phone && s.financePhone,
        ...cardLinkHover(hovered),
      ]}
    >
      <Text
        accessibilityRole="header"
        aria-level={2}
        style={[
          s.financeTitle,
          {
            fontSize: phone ? 26 : tablet ? 32 : 44,
            lineHeight: phone ? 29 : tablet ? 35 : 46,
          },
        ]}
      >
        {task.title}
      </Text>
      <Text
        style={[
          s.financeBody,
          {
            fontSize: phone ? 17 : tablet ? 18 : 21,
            lineHeight: phone ? 26 : tablet ? 28 : 32.5,
            marginTop: phone ? 11 : tablet ? 14 : 28,
          },
        ]}
      >
        {task.body}
      </Text>
      <View style={{ paddingTop: phone ? 20 : tablet ? 22 : 32 }}>
        <View
          style={[
            s.green,
            { minHeight: phone ? 48 : tablet ? 51 : 60 },
            hovered && s.greenHover,
            isWeb && (s.colorTransition as object),
          ]}
        >
          <Text style={[s.greenLabel, { fontSize: phone ? 16 : tablet ? 17 : 18 }]}>
            {task.cta}
          </Text>
          <Text aria-hidden style={[s.greenArrow, { fontSize: phone ? 16 : tablet ? 17 : 18 }]}>
            →
          </Text>
        </View>
      </View>
    </Pressable>
  );
}

const s = StyleSheet.create({
  colorTransition: {
    transitionProperty: 'background-color, border-color',
    transitionDuration: '0.15s',
    transitionTimingFunction: 'ease',
  } as object,
  panel: {
    backgroundColor: '#ffffff',
    borderWidth: 1,
    borderColor: 'rgba(17,21,15,0.08)',
    borderRadius: 20,
    boxShadow: '0 18px 44px rgba(17,21,15,0.08)',
  } as object,
  panelDesktop: { flexDirection: 'row' },
  panelPhone: {
    borderColor: 'rgba(17,21,15,0.10)',
    boxShadow: '0 10px 28px rgba(17,21,15,0.07)',
  } as object,
  task: { minWidth: 0 },
  taskDesktop: { flex: 1, paddingTop: 30, paddingHorizontal: 30, paddingBottom: 32 },
  taskTablet: { paddingTop: 26, paddingHorizontal: 30, paddingBottom: 28 },
  taskPhone: { paddingTop: 20, paddingHorizontal: 18, paddingBottom: 22 },
  taskDividerLeft: { borderLeftWidth: 1, borderLeftColor: 'rgba(17,21,15,0.08)' },
  taskDividerTop: { borderTopWidth: 1, borderTopColor: 'rgba(17,21,15,0.08)' },
  taskFirstDesktop: { borderTopLeftRadius: 19, borderBottomLeftRadius: 19 },
  taskLastDesktop: { borderTopRightRadius: 19, borderBottomRightRadius: 19 },
  taskFirstStacked: { borderTopLeftRadius: 19, borderTopRightRadius: 19 },
  taskLastStacked: { borderBottomLeftRadius: 19, borderBottomRightRadius: 19 },
  taskHover: { backgroundColor: '#f7f8fa' },
  taskTitle: {
    fontFamily: t.typography.title,
    fontWeight: '800',
    letterSpacing: -0.56,
    color: '#11150f',
    ...({ textWrap: 'pretty' } as object),
  },
  taskBody: {
    marginTop: 12,
    fontFamily: t.typography.body,
    fontSize: 18,
    lineHeight: 28,
    color: '#4f5651',
    ...({ textWrap: 'pretty' } as object),
  },
  taskAction: { marginTop: 'auto', paddingTop: 24 },
  green: {
    alignSelf: 'flex-start',
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 10,
    minHeight: 52,
    paddingVertical: 14,
    paddingHorizontal: 24,
    borderWidth: 1,
    borderColor: '#2ed47e',
    borderRadius: 12,
    backgroundColor: '#2ed47e',
  },
  greenLarge: { minHeight: 60 },
  greenPhone: {
    alignSelf: 'stretch',
    gap: 11,
    minHeight: 56,
    paddingVertical: 15,
    paddingHorizontal: 20,
    borderRadius: 14,
  },
  greenHover: { backgroundColor: '#28bf71', borderColor: '#28bf71' },
  greenLabel: {
    fontFamily: t.typography.ui,
    fontSize: 17,
    fontWeight: '700',
    color: '#06231a',
  },
  greenLabelPhone: { fontSize: 19 },
  greenArrow: { fontFamily: t.typography.ui, fontSize: 17, color: '#06231a' },
  cardHover: { borderColor: 'rgba(45,212,126,0.85)', boxShadow: '0 22px 46px rgba(17,21,15,0.14)' },
  mail: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 20,
    paddingVertical: 22,
    paddingHorizontal: 30,
    backgroundColor: '#ffffff',
    borderWidth: 1,
    borderColor: 'rgba(17,21,15,0.08)',
    borderRadius: 20,
    boxShadow: '0 10px 28px rgba(17,21,15,0.06)',
  } as object,
  mailPhone: { padding: 18, gap: 14, alignItems: 'flex-start' },
  mailIcon: {
    width: 48,
    height: 48,
    borderRadius: 14,
    backgroundColor: '#e4f8ee',
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
  },
  mailIconPhone: { width: 44, height: 44 },
  mailWords: { flex: 1, minWidth: 0 },
  mailTitle: {
    fontFamily: t.typography.title,
    fontSize: 22,
    lineHeight: 26,
    fontWeight: '800',
    letterSpacing: -0.22,
    color: '#11150f',
  },
  nowrap: { ...({ whiteSpace: 'nowrap' } as object) },
  mailArrow: {
    marginLeft: 8,
    ...({ display: 'inline-flex', verticalAlign: '-0.12em' } as object),
  },
  mailBody: {
    marginTop: 4,
    fontFamily: t.typography.body,
    fontSize: 17,
    lineHeight: 25.5,
    color: '#4f5651',
    ...({ textWrap: 'pretty' } as object),
  },
  finance: {
    paddingVertical: 46,
    paddingHorizontal: 44,
    backgroundColor: '#ffffff',
    borderWidth: 1,
    borderColor: 'transparent',
    borderRadius: 20,
    boxShadow: '0 18px 44px rgba(17,21,15,0.08)',
  } as object,
  financeTablet: {
    paddingTop: 26,
    paddingHorizontal: 26,
    paddingBottom: 28,
    borderColor: 'rgba(17,21,15,0.10)',
    boxShadow: '0 10px 28px rgba(17,21,15,0.07)',
  } as object,
  financePhone: {
    paddingTop: 22,
    paddingHorizontal: 20,
    paddingBottom: 24,
    borderColor: 'rgba(17,21,15,0.10)',
    boxShadow: '0 10px 28px rgba(17,21,15,0.07)',
  } as object,
  financeTitle: {
    fontFamily: t.typography.title,
    fontWeight: '800',
    letterSpacing: -0.6,
    color: '#11150f',
  },
  financeBody: { fontFamily: t.typography.body, color: '#4f5651' },
});
