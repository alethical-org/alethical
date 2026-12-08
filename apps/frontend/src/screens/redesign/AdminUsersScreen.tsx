import { useReturnPageName, forgetReturnPageName } from '../../navigation/returnDestination';
import { useEffect, useState, type ReactNode } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { GoBackLink } from '../../components/GoBackLink';
import { SearchPageShell } from '../../components/search/searchPieces';
import { ApiError } from '../../data/api';
import { searchAdminUsersFromApi } from '../../data/adminUsers';
import { useAdminAccess } from '../../hooks/useAdminAccess';
import { useDebouncedSearchCommit } from '../../hooks/useDebouncedSearchCommit';
import { useResponsive } from '../../hooks/useResponsive';
import {
  adminAccountDate,
  type AdminUsersResult,
  type AdminUsersSearch,
} from '../../lib/adminUsers';
import { useDocumentTitle } from '../../navigation/documentTitle';
import type { MenuKey } from '../../navigation/ia';
import { routePath } from '../../navigation/links';
import { navigateTopNavItem } from '../../navigation/topNavRoutes';
import type { RootScreenProps } from '../../navigation/types';
import { useAuth } from '../../providers/AuthProvider';
import { useSignInModal } from '../../providers/signInModalContext';
import { fieldFocusRing, fieldOutlineReset, useFieldFocus } from '../../theme/fieldFocus';
import { theme as t } from '../../theme/tokens';

function Action({
  label,
  onPress,
  disabled = false,
  fillRowHeight = false,
}: {
  label: string;
  onPress: () => void;
  disabled?: boolean;
  fillRowHeight?: boolean;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled }}
      disabled={disabled}
      onPress={onPress}
      style={(state) => [
        styles.button,
        fillRowHeight && styles.fillRowHeight,
        disabled && styles.disabled,
        !disabled &&
          (state.pressed || ('hovered' in state && state.hovered === true)) &&
          styles.pressed,
      ]}
    >
      <Text style={styles.buttonText}>{label}</Text>
    </Pressable>
  );
}

function StateMessage({
  message,
  action,
  onPress,
  loading = false,
}: {
  message: string;
  action?: string;
  onPress?: () => void;
  loading?: boolean;
}) {
  return (
    <View style={styles.stateBox} accessibilityLiveRegion="polite" aria-busy={loading}>
      <Text style={styles.body}>{message}</Text>
      {action && onPress ? <Action label={action} onPress={onPress} /> : null}
    </View>
  );
}

type LoadedSearch = {
  search: AdminUsersSearch;
  attempt: number;
  state: 'ready' | 'error' | 'restricted';
};

const periods = [7, 30, 90] as const;
const groups = [
  ['admin', 'Admins'],
  ['member', 'Other team members'],
  ['test', 'Testing accounts'],
] as const;

function SignupsTable({ accounts }: { accounts: AdminUsersResult['data'] }) {
  const columns = [
    'Email address',
    'Email verified?',
    'Method',
    'Signup date and time (CT)',
    'Platform',
  ];
  const widths = [2, 1, 0.8, 1.7, 1.1];
  return (
    <ScrollView
      horizontal
      tabIndex={0}
      role="region"
      contentContainerStyle={styles.tableScroll}
      accessibilityLabel="Signup details"
    >
      <View role="table" aria-label="Signups" style={styles.table}>
        <View role="row" style={styles.tableRow}>
          {columns.map((column, i) => (
            <Text key={column} role="columnheader" style={[styles.label, { flex: widths[i] }]}>
              {column}
            </Text>
          ))}
        </View>
        {accounts.map((account) => (
          <View key={account.id} role="row" style={styles.tableRow}>
            {[
              account.email ?? 'Email not available',
              account.confirmed_at ? 'Yes' : 'No',
              account.signup_method === 'google'
                ? 'Google'
                : account.signup_method === 'email'
                  ? 'Email'
                  : 'Not recorded',
              adminAccountDate(account.created_at),
              account.signup_platform ?? 'Not recorded',
            ].map((value, i) => (
              <Text
                key={columns[i]}
                selectable
                role={i === 0 ? 'rowheader' : 'cell'}
                style={[i === 0 ? styles.email : styles.body, { flex: widths[i] }]}
              >
                {value}
              </Text>
            ))}
          </View>
        ))}
      </View>
    </ScrollView>
  );
}

/** This component is destroyed on sign-out, account change, or lost permission. */
function PrivateUsers({
  accessToken,
  renderPage,
}: {
  accessToken: string;
  renderPage: (content: ReactNode, refresh?: ReactNode) => ReactNode;
}) {
  const { focused, focusProps } = useFieldFocus();
  const [draft, setDraft] = useState('');
  const [search, setSearch] = useState<AdminUsersSearch>({ query: '', offset: 0, limit: 25 });
  const [attempt, setAttempt] = useState(0);
  const [loaded, setLoaded] = useState<LoadedSearch | null>(null);
  const [result, setResult] = useState<AdminUsersResult | null>(null);
  const commit = (query: string) =>
    setSearch((value) => (value.query === query ? value : { ...value, query, offset: 0 }));
  useDebouncedSearchCommit(draft, search.query, commit);
  const submit = () => commit(draft.trim());

  useEffect(() => {
    const controller = new AbortController();
    void searchAdminUsersFromApi(accessToken, search, controller.signal).then(
      (next) => {
        if (controller.signal.aborted) return;
        setResult(next);
        setLoaded({ search, attempt, state: 'ready' });
      },
      (error: unknown) => {
        if (controller.signal.aborted) return;
        const restricted =
          error instanceof ApiError && (error.status === 401 || error.status === 403);
        if (restricted) {
          setResult(null);
          forgetReturnPageName('/admin/users');
          forgetReturnPageName('/admin');
        }
        setLoaded({ search, attempt, state: restricted ? 'restricted' : 'error' });
      },
    );
    return () => controller.abort();
  }, [accessToken, search, attempt]);

  const current = loaded?.search === search && loaded.attempt === attempt ? loaded : null;
  if (current?.state === 'restricted')
    return renderPage(
      <StateMessage message="Restricted access. This account does not have access to Users." />,
    );
  const total = result ? result.summary.confirmed_accounts + result.summary.pending_accounts : 0;
  return renderPage(
    <View style={styles.content}>
      {result && (
        <>
          <Text style={styles.h2}>
            {total.toLocaleString('en-US')} {total === 1 ? 'account' : 'accounts'} ·{' '}
            {result.summary.pending_accounts.toLocaleString('en-US')} unverified
          </Text>
          <View role="table" aria-label="Recent verified signups" style={styles.periods}>
            <View role="row" style={styles.periodRow}>
              <Text role="columnheader" style={styles.label}>
                Signup period
              </Text>
              <Text role="columnheader" style={styles.label}>
                Verified signups
              </Text>
            </View>
            {periods.map((days) => (
              <View key={days} role="row" style={styles.periodRow}>
                <Text role="rowheader" style={styles.body}>
                  Last {days} days
                </Text>
                <Text role="cell" style={styles.body}>
                  {result.summary[`verified_signups_${days}d`].toLocaleString('en-US')}
                </Text>
              </View>
            ))}
          </View>
        </>
      )}
      <View style={styles.listHeading}>
        <Text accessibilityRole="header" aria-level={2} style={styles.h2}>
          Signups
        </Text>
        <Text style={styles.note}>Newest first</Text>
      </View>
      <View style={styles.filters}>
        <Text nativeID="admin-email-search-label" style={styles.label}>
          Search email
        </Text>
        <View style={styles.searchRow}>
          <TextInput
            accessibilityLabel="Search email"
            aria-labelledby="admin-email-search-label"
            value={draft}
            onChangeText={setDraft}
            onSubmitEditing={submit}
            autoCapitalize="none"
            autoComplete="off"
            autoCorrect={false}
            spellCheck={false}
            maxLength={254}
            returnKeyType="search"
            placeholder="Email or part of an email"
            placeholderTextColor={t.colors.text.faint}
            {...focusProps}
            style={[styles.input, fieldOutlineReset, ...fieldFocusRing(focused)]}
          />
          <Action label="Search" onPress={submit} fillRowHeight />
        </View>
      </View>
      {!current ? (
        <StateMessage message={result ? 'Updating accounts…' : 'Loading accounts…'} loading />
      ) : current.state === 'error' ? (
        <StateMessage
          message={
            result
              ? 'Couldn’t update accounts. Showing the last results.'
              : 'Couldn’t load accounts. Try again.'
          }
          action="Retry"
          onPress={() => setAttempt((value) => value + 1)}
        />
      ) : null}
      {result && (
        <>
          {result.data.length ? (
            <SignupsTable accounts={result.data} />
          ) : result.page.total ? (
            <StateMessage
              message="No accounts on this page"
              action="First page"
              onPress={() => setSearch((value) => ({ ...value, offset: 0 }))}
            />
          ) : current?.state === 'ready' ? (
            <StateMessage
              message={search.query ? 'No matching accounts' : 'No signups yet'}
              action={search.query ? 'Clear search' : undefined}
              onPress={() => {
                setDraft('');
                commit('');
              }}
            />
          ) : null}
          <View style={styles.pagination}>
            <Text accessibilityLiveRegion="polite" style={styles.note}>
              {result.data.length
                ? `${result.page.offset + 1}–${result.page.offset + result.data.length} of ${result.page.total.toLocaleString('en-US')} ${result.page.total === 1 ? 'account' : 'accounts'}`
                : `${result.page.total.toLocaleString('en-US')} matching ${result.page.total === 1 ? 'account' : 'accounts'}`}
            </Text>
            {result.page.total > result.page.limit && (
              <View style={styles.choices}>
                <Action
                  label="Previous"
                  disabled={current?.state !== 'ready' || result.page.offset === 0}
                  onPress={() =>
                    setSearch((value) => ({
                      ...value,
                      offset: Math.max(0, result.page.offset - result.page.limit),
                    }))
                  }
                />
                <Action
                  label="Next"
                  disabled={current?.state !== 'ready' || !result.page.has_more}
                  onPress={() =>
                    setSearch((value) => ({
                      ...value,
                      offset: result.page.offset + result.page.limit,
                    }))
                  }
                />
              </View>
            )}
          </View>
          <View style={styles.excluded}>
            <Text accessibilityRole="header" aria-level={2} style={styles.h2}>
              Team accounts
            </Text>
            {groups.map(([key, label]) => {
              const members = result.excluded_accounts.filter((account) => account.group === key);
              return (
                <View key={key} style={styles.teamGroup}>
                  <Text accessibilityRole="header" aria-level={3} style={styles.label}>
                    {label}
                  </Text>
                  {members.length ? (
                    members.map((account) => (
                      <Text key={account.id} selectable style={styles.body}>
                        {account.email ?? 'Email not available'}
                      </Text>
                    ))
                  ) : (
                    <Text style={styles.note}>None</Text>
                  )}
                </View>
              );
            })}
          </View>
        </>
      )}
    </View>,
    <View style={styles.refreshRow}>
      {result && <Text style={styles.note}>Updated {adminAccountDate(result.as_of)} CT</Text>}
      <Action
        label="Refresh"
        disabled={!current}
        onPress={() => setAttempt((value) => value + 1)}
      />
    </View>,
  );
}

export function AdminUsersScreen({ navigation }: RootScreenProps<'AdminUsers'>) {
  const { user, accessToken } = useAuth();
  const access = useAdminAccess();
  useReturnPageName('/admin/users', access.state === 'allowed' ? 'Users' : null);
  useReturnPageName('/admin', access.state === 'allowed' ? 'Users' : null);
  useEffect(() => {
    if (access.state === 'restricted' || access.state === 'signed-out') {
      forgetReturnPageName('/admin/users');
      forgetReturnPageName('/admin');
    }
  }, [access.state]);
  const { openSignIn } = useSignInModal();
  const { isMobile } = useResponsive();
  const [openMenu, setOpenMenu] = useState<MenuKey | null>(null);
  useDocumentTitle('/admin/users', 'Users | Alethical');
  const renderPage = (content: ReactNode, refresh?: ReactNode) => (
    <SearchPageShell
      openMenu={openMenu}
      onOpenMenuChange={setOpenMenu}
      onNavigate={(item) => navigateTopNavItem(navigation, item)}
      onHome={() => navigation.navigate('Tabs', { screen: 'Home' })}
      onPrivacy={() => navigation.navigate('Privacy')}
      onTerms={() => navigation.navigate('Terms')}
      heroBottomPadding={8}
      hero={
        <View>
          <GoBackLink
            destinationName="Home"
            href={routePath.home()}
            mobile={isMobile}
            onPress={() => navigation.navigate('Tabs', { screen: 'Home' })}
          />
          <Text
            accessibilityRole="header"
            aria-level={1}
            style={[styles.h1, isMobile && styles.h1Mobile]}
          >
            Users
          </Text>
          <View style={[styles.introRow, isMobile && styles.introRowMobile]}>
            <Text style={styles.subhead}>
              Each current account from alethical.com or alethical.ai appears once. Team accounts
              are listed separately and excluded from totals and search results.
            </Text>
            {refresh ? <View style={isMobile && styles.refreshMobile}>{refresh}</View> : null}
          </View>
        </View>
      }
    >
      {content}
    </SearchPageShell>
  );
  return access.state === 'allowed' && user && accessToken ? (
    <PrivateUsers
      key={`${user.id}:${accessToken}`}
      accessToken={accessToken}
      renderPage={renderPage}
    />
  ) : (
    renderPage(
      access.state === 'signed-out' ? (
        <StateMessage
          message="Sign in with an administrator account to view Users."
          action="Sign in"
          onPress={() => openSignIn({ intent: 'nav', returnTo: '/admin/users' })}
        />
      ) : access.state === 'loading' ? (
        <StateMessage message="Checking access…" loading />
      ) : access.state === 'restricted' ? (
        <StateMessage message="Restricted access. This account does not have access to Users." />
      ) : access.state === 'error' ? (
        <StateMessage
          message="Couldn’t check access. Try again."
          action="Retry"
          onPress={access.retry}
        />
      ) : null,
    )
  );
}

const styles = StyleSheet.create({
  content: { gap: 22, paddingBottom: 32 },
  introRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 24,
    marginTop: 14,
  },
  introRowMobile: { flexDirection: 'column', alignItems: 'stretch', gap: 16 },
  refreshMobile: { alignSelf: 'flex-end' },
  excluded: { gap: 14, marginTop: 26 },
  h1: {
    fontFamily: t.typography.title,
    fontSize: 48,
    fontWeight: '800',
    color: t.colors.text.primary,
  },
  h1Mobile: { fontSize: 36 },
  h2: {
    fontFamily: t.typography.title,
    fontSize: 23,
    fontWeight: '700',
    color: t.colors.text.primary,
  },
  subhead: {
    fontFamily: t.typography.body,
    fontSize: 17,
    lineHeight: 26,
    color: t.colors.text.secondary,
    flexShrink: 1,
    minWidth: 0,
    maxWidth: 720,
  },
  body: {
    fontFamily: t.typography.body,
    fontSize: 15,
    lineHeight: 23,
    color: t.colors.text.primary,
  },
  note: {
    fontFamily: t.typography.body,
    fontSize: 14,
    lineHeight: 22,
    color: t.colors.text.secondary,
  },
  teamGroup: { gap: 8 },
  tableScroll: { flexGrow: 1 },
  table: { minWidth: 800, flexGrow: 1 },
  tableRow: {
    flexDirection: 'row',
    gap: 16,
    paddingVertical: 14,
    borderBottomWidth: 1,
    borderColor: t.colors.border,
  },
  periods: { width: '100%', maxWidth: 420 },
  periodRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    gap: 16,
    paddingVertical: 8,
    borderBottomWidth: 1,
    borderColor: t.colors.border,
  },
  refreshRow: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 12 },
  filters: { gap: 10 },
  label: {
    fontFamily: t.typography.ui,
    fontSize: 14,
    fontWeight: '600',
    color: t.colors.text.primary,
  },
  searchRow: { flexDirection: 'row', gap: 10, alignItems: 'stretch' },
  fillRowHeight: { alignSelf: 'stretch' },
  input: {
    flex: 1,
    minWidth: 0,
    maxWidth: 480,
    minHeight: 46,
    borderWidth: 1,
    borderColor: t.colors.border,
    borderRadius: 8,
    paddingHorizontal: 14,
    fontFamily: t.typography.body,
    fontSize: 16,
    color: t.colors.text.primary,
    backgroundColor: t.colors.surface,
  },
  choices: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  button: {
    minHeight: 44,
    alignSelf: 'flex-start',
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderWidth: 1,
    borderColor: t.colors.border,
    borderRadius: 8,
    backgroundColor: t.colors.surface,
  },
  buttonText: {
    fontFamily: t.typography.ui,
    fontSize: 14,
    fontWeight: '600',
    color: t.colors.text.primary,
  },
  disabled: { opacity: 0.45 },
  pressed: { backgroundColor: t.colors.surfaceAlt },
  stateBox: { alignItems: 'flex-start', gap: 16, paddingVertical: 28 },
  listHeading: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 8,
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  email: {
    fontFamily: t.typography.ui,
    fontSize: 16,
    fontWeight: '600',
    color: t.colors.text.primary,
    overflowWrap: 'anywhere',
  } as any,
  pagination: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 12,
    alignItems: 'center',
    justifyContent: 'space-between',
  },
});
