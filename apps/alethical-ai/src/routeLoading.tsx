import {
  Component,
  Suspense,
  createElement,
  isValidElement,
  useLayoutEffect,
  type ComponentType,
  type ComponentProps,
  useCallback,
  useEffect,
  useRef,
  useSyncExternalStore,
  type ReactNode,
} from 'react';

import {
  cameByHistory,
  keepsSearchFocus,
  savedScroll,
  savedReturnControl,
  useHistoryNavigationKey,
} from './router';
import { Refused } from './ui/controls';
import { LoadingLine } from './ui/parts';

interface ScreenAsset {
  load(): void;
  status(): 'waiting' | 'ready' | 'failed';
  subscribe(listener: () => void): () => void;
}

const screenAssets = new WeakMap<object, ScreenAsset>();
const noAsset: ScreenAsset = {
  load: () => {},
  status: () => 'ready',
  subscribe: () => () => {},
};

/** Start a private route's import only when that route is requested. Subscribe to
 * the actual asset promise so a quickly loaded page can render on the next frame,
 * independently of React's minimum Suspense fallback display interval. */
export function lazyScreen<T extends ComponentType<any>>(load: () => Promise<{ default: T }>) {
  let loaded: T | undefined;
  let began = false;
  let failed = false;
  const listeners = new Set<() => void>();
  function notify() {
    for (const listener of listeners) listener();
  }
  const asset: ScreenAsset = {
    load() {
      if (began) return;
      began = true;
      void load().then(
        (module) => {
          loaded = module.default;
          notify();
        },
        () => {
          failed = true;
          notify();
        },
      );
    },
    status: () => (failed ? 'failed' : loaded ? 'ready' : 'waiting'),
    subscribe(listener) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
  };
  function Route(props: ComponentProps<T>) {
    if (!loaded) throw new Error('Page assets unavailable');
    return createElement(loaded, props);
  }
  screenAssets.set(Route, asset);
  return Route;
}

function ScreenContent({ children, onReady }: { children: ReactNode; onReady: () => void }) {
  const type = isValidElement(children) ? children.type : null;
  const asset = (typeof type === 'function' && screenAssets.get(type)) || noAsset;
  const state = useSyncExternalStore(asset.subscribe, asset.status, asset.status);
  useLayoutEffect(() => {
    asset.load();
  }, [asset]);
  if (state === 'failed') throw new Error('Page assets unavailable');
  if (state === 'waiting') return <PageLoading />;
  return <ScreenReady onReady={onReady}>{children}</ScreenReady>;
}

function PageLoading() {
  return (
    <main id="main" className="f-page" aria-busy="true">
      <LoadingLine>Loading page…</LoadingLine>
    </main>
  );
}

// Vite remembers attempted CSS preloads, including failed ones. After one fails,
// another route sharing that stylesheet could otherwise render without styles.
// Keep private destinations recoverable through a fresh document/asset manifest.
let preloadFailed = false;
const preloadListeners = new Set<() => void>();
window.addEventListener('vite:preloadError', () => {
  preloadFailed = true;
  for (const listener of preloadListeners) listener();
});
function subscribePreload(listener: () => void) {
  preloadListeners.add(listener);
  return () => {
    preloadListeners.delete(listener);
  };
}
function AssetsReady({ children }: { children: ReactNode }) {
  const failed = useSyncExternalStore(
    subscribePreload,
    () => preloadFailed,
    () => false,
  );
  if (failed) throw new Error('Page assets unavailable; reload the current document');
  return children;
}

/** Capture navigation intent now, but apply it only after the destination commits.
 * A suspended page must not consume its heading focus or history scroll request. */
export function useScreenFocus(page: string) {
  const historyVisit = useHistoryNavigationKey();
  const screen = page + '|' + historyVisit;
  const request = useRef({
    screen,
    pending: false,
    preserve: false,
    scroll: 0,
  });
  if (request.current.screen !== screen) {
    request.current = {
      screen,
      pending: true,
      preserve: keepsSearchFocus(),
      scroll: (cameByHistory() ? savedScroll() : null) ?? 0,
    };
  }
  return useCallback(() => {
    const current = request.current;
    if (current.screen !== screen || !current.pending) return;
    current.pending = false;
    if (current.preserve) return;
    window.scrollTo(0, current.scroll);
    const previous = cameByHistory() ? savedReturnControl() : null;
    const focusHeading = () =>
      (
        (window.history.state?.focusTab &&
          document.querySelector<HTMLElement>('main [role="tab"][aria-selected="true"]')) ||
        document.querySelector<HTMLElement>('main h1, .lp-hero h1, main[tabindex="-1"]')
      )?.focus({ preventScroll: true });
    if (previous || window.scrollY < current.scroll) {
      let focused: HTMLAnchorElement | null = null;
      const restore = () => {
        // A loading list can be too short for the saved position. Restore it
        // when its rows appear, even when resizing removed the original link.
        if (
          window.scrollY < current.scroll &&
          document.documentElement.scrollHeight - window.innerHeight >= current.scroll
        ) {
          window.scrollTo(0, current.scroll);
        }
        if (!previous) return window.scrollY >= current.scroll;
        const element = [...document.querySelectorAll<HTMLAnchorElement>('main a[href]')].find(
          (a) =>
            previous.key
              ? a.getAttribute('data-return-key') === previous.key
              : a.getAttribute('href') === previous.href,
        );
        if (!element) return false;
        if (focused !== element) {
          focused = element;
          element.focus({ preventScroll: true });
          element.classList.add('f-returned');
          element.addEventListener('blur', () => element.classList.remove('f-returned'), {
            once: true,
          });
        }
        // Navigation may already be present while the list is still loading.
        return window.scrollY >= current.scroll;
      };
      if (restore()) return;
      if (!focused) focusHeading();
      const observer = new MutationObserver(() => {
        if (restore()) stop();
      });
      const stop = () => {
        observer.disconnect();
        window.removeEventListener('pointerdown', stop);
        window.removeEventListener('keydown', stop);
        window.removeEventListener('wheel', stop);
        window.clearTimeout(timer);
      };
      const timer = window.setTimeout(stop, 8000);
      window.addEventListener('pointerdown', stop, { once: true });
      window.addEventListener('keydown', stop, { once: true });
      window.addEventListener('wheel', stop, { once: true, passive: true });
      observer.observe(document.querySelector('main') ?? document.body, {
        subtree: true,
        childList: true,
      });
      return () => {
        stop();
        // If React remounts this ready screen while its data is pending,
        // the next effect still needs to finish the same return request.
        current.pending = true;
      };
    }
    focusHeading();
  }, [screen]);
}

export function ScreenReady({ children, onReady }: { children: ReactNode; onReady: () => void }) {
  useEffect(onReady, [onReady]);
  return children;
}

function reloadPage() {
  // Reload the current address and its current asset manifest. Resetting React.lazy
  // alone cannot recover a cached rejected import or a removed old-deployment chunk.
  window.location.reload();
}

class ScreenError extends Component<
  {
    children: ReactNode;
    onReady: () => void;
    reload: () => void;
    resetKey: string;
  },
  { failed: boolean; resetKey: string }
> {
  state = { failed: false, resetKey: this.props.resetKey };

  static getDerivedStateFromProps(props: { resetKey: string }, state: { resetKey: string }) {
    // A record's render error must not poison another record in the same family.
    // Healthy pages keep their mounted state through in-place search navigation.
    return props.resetKey === state.resetKey ? null : { failed: false, resetKey: props.resetKey };
  }

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <ScreenReady onReady={this.props.onReady}>
        <main id="main" className="f-page">
          <h1 tabIndex={-1} className="f-page-title">
            Couldn’t load this page
          </h1>
          <Refused>
            <p>Reload this page to try again</p>
            <div className="f-alert-action">
              <button
                type="button"
                className="f-btn f-btn-secondary f-btn-small"
                onClick={this.props.reload}
              >
                Reload page
              </button>
            </div>
          </Refused>
        </main>
      </ScreenReady>
    );
  }
}

export function DeferredScreen({
  children,
  onReady,
  reload = reloadPage,
  resetKey = '',
}: {
  children: ReactNode;
  onReady: () => void;
  reload?: () => void;
  resetKey?: string;
}) {
  return (
    <ScreenError onReady={onReady} reload={reload} resetKey={resetKey}>
      <Suspense fallback={<PageLoading />}>
        <AssetsReady>
          <ScreenContent onReady={onReady}>{children}</ScreenContent>
        </AssetsReady>
      </Suspense>
    </ScreenError>
  );
}
