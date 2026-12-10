// @vitest-environment jsdom

import { act, type Ref } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { useHistoryScrollRestoration } from '../useHistoryScrollRestoration';
import {
  initializeWebHistory,
  pushWebHistory,
  readCurrentScrollPosition,
  saveCurrentScrollPosition,
} from '../../navigation/webHistory';

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT =
  true;

let currentScroll: ReturnType<typeof useHistoryScrollRestoration>;
function ScrollHarness({
  ready = true,
  article,
  fragment = false,
  visible = true,
  path,
  readerFirst = false,
}: {
  ready?: boolean;
  article?: string;
  fragment?: boolean;
  visible?: boolean;
  path?: string;
  readerFirst?: boolean;
}) {
  const scroll = useHistoryScrollRestoration(ready, article, fragment, path, readerFirst);
  currentScroll = scroll;
  return visible ? (
    <div data-testid="page-scroller" ref={scroll.ref as unknown as Ref<HTMLDivElement>} />
  ) : null;
}

beforeEach(() => {
  // jsdom has no layout. Model a connected visible scroller and a hidden stack screen.
  vi.spyOn(HTMLElement.prototype, 'getClientRects').mockImplementation(function (
    this: HTMLElement,
  ) {
    return (this.hidden ? [] : [{}]) as unknown as DOMRectList;
  });
});

afterEach(() => {
  document.body.replaceChildren();
  window.sessionStorage.clear();
  window.history.replaceState({}, '', '/');
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function mountScroll(
  ready = true,
  article?: string,
  fragment = false,
  path?: string,
  readerFirst = false,
) {
  const frames = new Map<number, FrameRequestCallback>();
  let nextFrame = 0;
  vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
    frames.set(++nextFrame, callback);
    return nextFrame;
  });
  vi.stubGlobal('cancelAnimationFrame', (id: number) => frames.delete(id));
  const flush = () =>
    act(() => {
      const pending = [...frames.values()];
      frames.clear();
      pending.forEach((frame) => frame(0));
    });
  const mount = document.createElement('div');
  document.body.append(mount);
  const root = createRoot(mount);
  const render = (ready: boolean, article?: string, visible = true) =>
    act(() =>
      root.render(
        <ScrollHarness
          ready={ready}
          article={article}
          fragment={fragment}
          visible={visible}
          path={path}
          readerFirst={readerFirst}
        />,
      ),
    );
  render(ready, article);
  const node = mount.querySelector<HTMLDivElement>('[data-testid="page-scroller"]')!;
  return { root, node, flush, render };
}

function scrollEvent(y: number): Parameters<typeof currentScroll.onScroll>[0] {
  return { nativeEvent: { contentOffset: { y } } } as Parameters<typeof currentScroll.onScroll>[0];
}

describe('browser-history scroll restoration', () => {
  it.each(['#%E0%A4%A', '#missing', '#outside'])('ignores unusable fragment %s', (hash) => {
    window.history.replaceState({}, '', `/blog/events/forward-debate-2026${hash}`);
    initializeWebHistory();
    const outside = document.createElement('h3');
    outside.id = 'outside';
    document.body.append(outside);
    const screen = mountScroll(true, 'forward-debate-2026', true);
    screen.flush();
    expect(screen.node.scrollTop).toBe(0);
    act(() => screen.root.unmount());
  });

  it.each([null, 0, 640])(
    'opens a shared event topic without overriding saved position %s',
    (saved) => {
      window.history.replaceState({}, '', '/blog/events/forward-debate-2026#topic-2983');
      initializeWebHistory();
      if (saved !== null) saveCurrentScrollPosition(saved);
      const screen = mountScroll(true, 'forward-debate-2026', true);
      const topic = document.createElement('h3');
      topic.id = 'topic-2983';
      screen.node.append(topic);
      vi.spyOn(topic, 'getBoundingClientRect').mockReturnValue({ top: 1200 } as DOMRect);
      vi.spyOn(screen.node, 'getBoundingClientRect').mockReturnValue({ top: 40 } as DOMRect);
      screen.flush();
      expect(screen.node.scrollTop).toBe(saved ?? 1160);
      act(() => screen.root.unmount());
    },
  );

  it('uses the known article path when client navigation updates the address after mount', () => {
    window.history.replaceState({}, '', '/blog/events');
    initializeWebHistory();
    const screen = mountScroll(
      true,
      'forward-debate-2026',
      true,
      '/blog/events/forward-debate-2026',
    );
    pushWebHistory('/blog/events/forward-debate-2026');
    screen.flush();
    saveCurrentScrollPosition(640);
    pushWebHistory('/blog/events/forward-debate-2026#topic-100');
    screen.flush();
    window.dispatchEvent(new PopStateEvent('popstate', { state: window.history.state }));
    saveCurrentScrollPosition(1200);
    screen.flush();
    expect(screen.node.scrollTop).toBe(1200);
    act(() => screen.root.unmount());
  });

  it('restores the saved reading position when a returning screen creates a new scroll box', () => {
    window.history.replaceState({}, '', '/blog/events/forward-debate-2026');
    initializeWebHistory();
    const screen = mountScroll(true, 'forward-debate-2026', true);
    screen.flush();
    screen.node.scrollTop = 640;
    currentScroll.onScroll(scrollEvent(640));
    screen.render(false, 'forward-debate-2026', false);
    screen.render(true, 'forward-debate-2026');
    screen.flush();
    const replacement = document.querySelector<HTMLElement>('[data-testid="page-scroller"]')!;
    expect(replacement).not.toBe(screen.node);
    expect(replacement.scrollTop).toBe(640);
    act(() => screen.root.unmount());
  });

  it('restores distinct same-article entries through Back and Forward', () => {
    window.history.replaceState({}, '', '/blog/events/forward-debate-2026#topic-0');
    initializeWebHistory();
    const first = window.history.state;
    saveCurrentScrollPosition(400);
    const screen = mountScroll(true, 'forward-debate-2026', true);
    screen.flush();
    pushWebHistory('/blog/events/forward-debate-2026#topic-3451');
    const second = window.history.state;
    saveCurrentScrollPosition(1300);
    window.dispatchEvent(new Event('alethical-return-context'));
    screen.flush();
    expect(screen.node.scrollTop).toBe(1300);

    window.history.replaceState(first, '', '/blog/events/forward-debate-2026#topic-0');
    window.dispatchEvent(new PopStateEvent('popstate', { state: first }));
    screen.flush();
    expect(screen.node.scrollTop).toBe(400);
    window.history.replaceState(second, '', '/blog/events/forward-debate-2026#topic-3451');
    window.dispatchEvent(new PopStateEvent('popstate', { state: second }));
    screen.flush();
    expect(screen.node.scrollTop).toBe(1300);
    act(() => screen.root.unmount());
  });

  it.each([{}, null])(
    'restores a native fragment with state %s to its contained heading',
    (state) => {
      window.history.replaceState({}, '', '/blog/events/forward-debate-2026');
      initializeWebHistory();
      const screen = mountScroll(true, 'forward-debate-2026', true);
      screen.flush();
      const topic = document.createElement('h3');
      topic.id = 'topic-3451';
      topic.style.scrollMarginTop = '12px';
      screen.node.append(topic);
      vi.spyOn(topic, 'getBoundingClientRect').mockReturnValue({ top: 1500 } as DOMRect);
      vi.spyOn(screen.node, 'getBoundingClientRect').mockReturnValue({ top: 0 } as DOMRect);
      window.history.replaceState(state, '', '/blog/events/forward-debate-2026#topic-3451');
      window.dispatchEvent(new PopStateEvent('popstate', { state }));
      screen.flush();
      expect(screen.node.scrollTop).toBe(1488);
      act(() => screen.root.unmount());
    },
  );

  it('restores a legacy cloned fragment entry to its contained heading', () => {
    window.history.replaceState({}, '', '/blog/events/forward-debate-2026');
    initializeWebHistory();
    saveCurrentScrollPosition(640);
    const screen = mountScroll(true, 'forward-debate-2026', true);
    const topic = document.createElement('h3');
    topic.id = 'topic-3451';
    topic.style.scrollMarginTop = '12px';
    screen.node.append(topic);
    vi.spyOn(topic, 'getBoundingClientRect').mockImplementation(
      () => ({ top: 1500 - screen.node.scrollTop }) as DOMRect,
    );
    vi.spyOn(screen.node, 'getBoundingClientRect').mockReturnValue({ top: 0 } as DOMRect);
    screen.flush();
    window.history.replaceState(
      window.history.state,
      '',
      '/blog/events/forward-debate-2026#topic-3451',
    );
    window.dispatchEvent(new PopStateEvent('popstate', { state: window.history.state }));
    screen.flush();
    expect(screen.node.scrollTop).toBe(1488);
    act(() => screen.root.unmount());
  });

  it('opens another article at the top when the reading screen is reused', () => {
    window.history.replaceState({}, '', '/blog/guides/first');
    initializeWebHistory();
    const screen = mountScroll(true, 'first');
    screen.flush();
    screen.node.scrollTop = 640;
    currentScroll.onScroll(scrollEvent(640));
    expect(readCurrentScrollPosition()).toBe(640);

    pushWebHistory('/blog/guides/second');
    screen.render(true, 'second');
    screen.flush();

    expect(screen.node.scrollTop).toBe(0);
    expect(readCurrentScrollPosition()).toBe(0);
    // A delayed event from the old article must not save its old position
    // against the new article's history entry.
    currentScroll.onScroll(scrollEvent(640));
    expect(readCurrentScrollPosition()).toBe(0);
    act(() => screen.root.unmount());
  });

  it('restores the earlier article when Back returns after another article opens', () => {
    window.history.replaceState({}, '', '/blog/guides/first');
    initializeWebHistory();
    const firstEntry = window.history.state;
    const screen = mountScroll(true, 'first');
    screen.flush();
    screen.node.scrollTop = 640;
    currentScroll.onScroll(scrollEvent(640));

    pushWebHistory('/blog/guides/second');
    screen.render(true, 'second');
    screen.flush();
    window.history.replaceState(firstEntry, '', '/blog/guides/first');
    screen.render(true, 'first');
    screen.flush();

    expect(screen.node.scrollTop).toBe(640);
    act(() => screen.root.unmount());
  });

  it('keeps the reading position for a section link within the same article', () => {
    window.history.replaceState({}, '', '/blog/guides/first');
    initializeWebHistory();
    const screen = mountScroll(true, 'first');
    screen.flush();
    screen.node.scrollTop = 640;
    currentScroll.onScroll(scrollEvent(640));

    window.history.pushState(window.history.state, '', '/blog/guides/first#sources');
    screen.render(true, 'first');
    screen.flush();

    expect(screen.node.scrollTop).toBe(640);
    expect(readCurrentScrollPosition()).toBe(640);
    act(() => screen.root.unmount());
  });

  it('opens a new page at the top instead of copying the prior page position', () => {
    window.history.replaceState({}, '', '/bills');
    initializeWebHistory();
    saveCurrentScrollPosition(640);
    expect(readCurrentScrollPosition()).toBe(640);

    const frames: FrameRequestCallback[] = [];
    vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
      frames.push(callback);
      return frames.length;
    });
    vi.stubGlobal('cancelAnimationFrame', vi.fn());

    const mount = document.createElement('div');
    document.body.append(mount);
    const root = createRoot(mount);
    act(() => root.render(<ScrollHarness />));

    const scroller = document.querySelector<HTMLDivElement>('[data-testid="page-scroller"]');
    expect(scroller).not.toBeNull();
    scroller!.scrollTop = 640;

    pushWebHistory('/bills/94-2025-HF719');
    expect(readCurrentScrollPosition()).toBe(0);
    act(() => frames.splice(0).forEach((frame) => frame(0)));

    expect(scroller?.scrollTop).toBe(0);
    act(() => root.unmount());
  });

  it('restores the saved position after Back returns to an earlier page', () => {
    window.history.replaceState({}, '', '/bills');
    initializeWebHistory();
    saveCurrentScrollPosition(640);
    const billListEntry = window.history.state;

    pushWebHistory('/bills/94-2025-HF719');
    window.history.replaceState(billListEntry, '', '/bills');
    expect(readCurrentScrollPosition()).toBe(640);

    const frames: FrameRequestCallback[] = [];
    vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => {
      frames.push(callback);
      return frames.length;
    });
    vi.stubGlobal('cancelAnimationFrame', vi.fn());

    const mount = document.createElement('div');
    document.body.append(mount);
    const root = createRoot(mount);
    act(() => root.render(<ScrollHarness />));

    const scroller = document.querySelector<HTMLDivElement>('[data-testid="page-scroller"]');
    act(() => frames.splice(0).forEach((frame) => frame(0)));

    expect(scroller?.scrollTop).toBe(640);
    act(() => root.unmount());
  });

  it('does not let a departing screen overwrite the destination history entry', () => {
    initializeWebHistory();
    saveCurrentScrollPosition(699);
    const browseEntry = window.history.state;
    pushWebHistory('/money/outside-spending?about=25');
    const screen = mountScroll();
    screen.flush();
    const departingScroll = currentScroll.onScroll;

    // Back changes the browser entry before the old screen finishes its last callback.
    window.history.replaceState(browseEntry, '', '/money/outside-spending?page=3');
    departingScroll(scrollEvent(377));
    expect(readCurrentScrollPosition()).toBe(699);
    act(() => screen.root.unmount());
  });

  it('ignores trailing callbacks after unmount', () => {
    initializeWebHistory();
    saveCurrentScrollPosition(699);
    const screen = mountScroll();
    screen.flush();
    const trailingScroll = currentScroll.onScroll;
    act(() => screen.root.unmount());
    trailingScroll(scrollEvent(377));
    expect(readCurrentScrollPosition()).toBe(699);
  });

  it('does not save or adopt a new entry from a hidden stack screen', () => {
    initializeWebHistory();
    const screen = mountScroll();
    screen.flush();
    screen.node.hidden = true;
    currentScroll.onScroll(scrollEvent(377));
    expect(readCurrentScrollPosition()).toBe(0);

    pushWebHistory('/money/outside-spending?about=25');
    saveCurrentScrollPosition(699);
    screen.render(true);
    screen.flush();
    // If the hidden render adopted the destination, this callback would corrupt it.
    screen.node.hidden = false;
    currentScroll.onScroll(scrollEvent(377));
    expect(readCurrentScrollPosition()).toBe(699);
    act(() => screen.root.unmount());
  });

  it('adopts a filter entry after rendering without remounting the scroller', () => {
    initializeWebHistory();
    saveCurrentScrollPosition(640);
    const originalEntry = window.history.state;
    const screen = mountScroll();
    screen.flush();

    pushWebHistory('/money/outside-spending?page=3');
    currentScroll.onScroll(scrollEvent(377));
    expect(readCurrentScrollPosition()).toBe(0);
    screen.render(true);
    screen.flush();
    currentScroll.onScroll(scrollEvent(699));
    expect(readCurrentScrollPosition()).toBe(699);
    window.history.replaceState(originalEntry, '', '/money/outside-spending');
    expect(readCurrentScrollPosition()).toBe(640);
    act(() => screen.root.unmount());
  });

  it('waits for loaded content before restoring and ignores loading-time scrolls', () => {
    initializeWebHistory();
    saveCurrentScrollPosition(699);
    const screen = mountScroll(false);
    screen.flush();
    expect(screen.node.scrollTop).toBe(0);
    currentScroll.onScroll(scrollEvent(377));
    expect(readCurrentScrollPosition()).toBe(699);

    screen.render(true);
    screen.flush();
    expect(screen.node.scrollTop).toBe(699);
    act(() => screen.root.unmount());
  });

  it('by default, sets a first visit to the top once loaded, over a loading-time scroll', () => {
    initializeWebHistory();
    const screen = mountScroll(false);
    screen.flush();
    screen.node.scrollTop = 377;
    currentScroll.onScroll(scrollEvent(377));
    screen.render(true);
    screen.flush();
    expect(screen.node.scrollTop).toBe(0);
    act(() => screen.root.unmount());
  });

  describe('reader first', () => {
    it('never makes a first visit wait, so a loading-time scroll is kept and saved', () => {
      initializeWebHistory();
      const screen = mountScroll(false, undefined, false, undefined, true);
      screen.flush();
      screen.node.scrollTop = 377;
      currentScroll.onScroll(scrollEvent(377));
      expect(readCurrentScrollPosition()).toBe(377);
      screen.render(true);
      screen.flush();
      expect(screen.node.scrollTop).toBe(377);
      act(() => screen.root.unmount());
    });

    it('still waits for loaded content before restoring a saved position', () => {
      initializeWebHistory();
      saveCurrentScrollPosition(699);
      const screen = mountScroll(false, undefined, false, undefined, true);
      screen.flush();
      expect(screen.node.scrollTop).toBe(0);
      screen.render(true);
      screen.flush();
      expect(screen.node.scrollTop).toBe(699);
      act(() => screen.root.unmount());
    });

    it('cancels a pending restore when the reader scrolls first', () => {
      initializeWebHistory();
      saveCurrentScrollPosition(699);
      const screen = mountScroll(false, undefined, false, undefined, true);
      screen.flush();
      screen.node.scrollTop = 120;
      currentScroll.onScroll(scrollEvent(120));
      expect(readCurrentScrollPosition()).toBe(120);
      screen.render(true);
      screen.flush();
      expect(screen.node.scrollTop).toBe(120);
      act(() => screen.root.unmount());
    });

    it.each(['wheel', 'touchstart', 'keydown', 'pointerdown'])(
      'cancels a pending restore on reader %s',
      (type) => {
        initializeWebHistory();
        saveCurrentScrollPosition(699);
        const screen = mountScroll(false, undefined, false, undefined, true);
        screen.flush();
        act(() => {
          window.dispatchEvent(new Event(type));
        });
        screen.render(true);
        screen.flush();
        expect(screen.node.scrollTop).toBe(0);
        act(() => screen.root.unmount());
      },
    );
  });
});
