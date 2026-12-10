import { saveCurrentScrollPosition } from '../navigation/webHistory';

// Input that means the reader is moving the app themselves, once it has drawn.
const READER_INPUT = ['wheel', 'touchstart', 'pointerdown', 'keydown'] as const;
const PASSAGES = 'a[href],h1,h2,h3,h4,[role="heading"]';

interface Passage {
  href: string | null;
  heading: string | null;
  /** Where the passage sat in the window when last measured. */
  top: number;
}

function normalized(text: string | null) {
  return (text ?? '').replace(/\s+/g, ' ').trim().toLowerCase();
}

/**
 * The scroller that moves this passage, or null when nothing does: a passage in a
 * column pinned on screen (a wide bill page's side column) stays put while the page
 * scrolls, so lining it up would only throw the reader's text out of place.
 */
function scrollOwner(node: Element): HTMLElement | null {
  for (let el: Element | null = node; el; el = el.parentElement) {
    const style = getComputedStyle(el);
    if (style.position === 'sticky' || style.position === 'fixed') return null;
    if (el !== node && /^(auto|scroll)$/.test(style.overflowY) && el.scrollHeight > el.clientHeight)
      return el as HTMLElement;
  }
  return null;
}

/**
 * The passages nearest the middle of the window, nearest first. Some served
 * passages have no twin in the app (a heading worded differently), so ones just
 * off screen count too: lining one of those up still keeps the reader close.
 */
function passagesNearby(snapshot: HTMLElement): Passage[] {
  const middle = innerHeight / 2;
  return [...snapshot.querySelectorAll<HTMLElement>(`main ${PASSAGES.split(',').join(',main ')}`)]
    .map((node) => ({ node, rect: node.getBoundingClientRect() }))
    .filter(({ rect }) => rect.height && rect.bottom > -innerHeight && rect.top < 2 * innerHeight)
    .sort(
      (a, b) =>
        Math.abs(a.rect.top + a.rect.height / 2 - middle) -
        Math.abs(b.rect.top + b.rect.height / 2 - middle),
    )
    .map(({ node, rect }) => ({
      href: node.getAttribute('href'),
      heading: node.getAttribute('href') === null ? normalized(node.textContent) : null,
      top: rect.top,
    }))
    .filter((passage) => passage.href || passage.heading);
}

interface Match {
  target: HTMLElement;
  owner: HTMLElement;
  passage: Passage;
}

/** The app's copy of a passage, when there is exactly 1 of it outside the top bar. */
function findInApp(root: HTMLElement, passage: Passage): HTMLElement | null {
  const matches = [...root.querySelectorAll<HTMLElement>(PASSAGES)].filter(
    (el) =>
      !el.closest('nav,header,[role="navigation"]') &&
      el.getClientRects().length > 0 &&
      (passage.href !== null
        ? el.getAttribute('href') === passage.href
        : el.getAttribute('href') === null && normalized(el.textContent) === passage.heading),
  );
  return matches.length === 1 ? matches[0] : null;
}

/**
 * The served page (src/lib/pageSnapshot.ts) is a readable copy the app replaces
 * when it first draws. A reader who scrolls that copy would otherwise be sent to
 * the top of the app's new scroller. Keep the passage they were looking at where
 * it was on screen, until they scroll the app themselves or 10 seconds pass.
 */
export function retainSnapshotReadingPosition() {
  const root = document.getElementById('root');
  const snapshot = root?.querySelector<HTMLElement>(':scope > .page-snapshot');
  // An address with a section in it goes to that section instead.
  if (!root || !snapshot || location.hash) return;

  const originalUrl = location.href;
  let offset = 0;
  let passages: Passage[] = [];
  // Read the place on every scroll of the served copy, so a reader still scrolling
  // when the app draws keeps their latest place, not the one at the start.
  const record = () => {
    if (!snapshot.isConnected) return;
    offset = snapshot.scrollTop;
    passages = offset > 0 ? passagesNearby(snapshot) : [];
  };
  record();

  const controller = new AbortController();
  const listen = { capture: true, passive: true, signal: controller.signal };
  let deadline: ReturnType<typeof setTimeout> | undefined;
  let resized: ResizeObserver | null = null;
  let watched: Element | null = null;
  let scroller: HTMLElement | null = null;
  let placed: number | null = null;
  let changedAt = 0;
  const stop = () => {
    controller.abort();
    observer.disconnect();
    resized?.disconnect();
    clearTimeout(deadline);
  };

  const changed = () => {
    changedAt = performance.now();
    restore();
  };

  const restore = () => {
    if (snapshot.isConnected) return;
    if (location.href !== originalUrl || offset === 0) return stop();
    if (deadline === undefined) {
      // The app has drawn: from now on the reader's own input wins.
      deadline = setTimeout(stop, 10_000);
      for (const type of READER_INPUT) window.addEventListener(type, stop, listen);
    }
    // The nearest passage the app can put back where it was. One the app draws
    // somewhere else, such as a link a wide screen shows beside the text at the
    // top, would need a position the page cannot scroll to; skip it.
    let fallback: Match | null = null;
    let chosen: Match | null = null;
    for (const passage of passages) {
      const target = findInApp(root, passage);
      const owner = target && scrollOwner(target);
      if (!target || !owner) continue;
      const wanted = owner.scrollTop + target.getBoundingClientRect().top - passage.top;
      if (wanted >= 0 && wanted <= owner.scrollHeight - owner.clientHeight) {
        chosen = { target, owner, passage };
        break;
      }
      fallback ??= { target, owner, passage };
    }
    chosen ??= fallback;
    if (!chosen) return;
    const { target, owner, passage } = chosen;
    // Content that arrives later above the passage moves it without a mutation
    // here, so watch the scrolled content's size as well.
    if (owner.firstElementChild && owner.firstElementChild !== watched) {
      watched = owner.firstElementChild;
      resized ??= new ResizeObserver(changed);
      resized.disconnect();
      resized.observe(watched);
    }
    if (owner !== scroller) {
      scroller = owner;
      // A scroll this did not make, right after the page changed, is the browser
      // keeping its own place through that change: line the passage up again.
      // Any other (a find in the page, a screen reader, the reader) is theirs.
      owner.addEventListener(
        'scroll',
        () => {
          if (placed === null || Math.abs(owner.scrollTop - placed) <= 1) return;
          if (performance.now() - changedAt < 200) restore();
          else stop();
        },
        listen,
      );
    }
    const shift = target.getBoundingClientRect().top - passage.top;
    if (Math.abs(shift) > 0.5) owner.scrollTop += shift;
    placed = owner.scrollTop;
    // The page's own Back restore reads this, so it agrees with the reader's place.
    saveCurrentScrollPosition(owner.scrollTop);
  };

  const observer = new MutationObserver(changed);
  observer.observe(root, { childList: true, subtree: true });
  snapshot.addEventListener('scroll', record, listen);
  window.addEventListener('resize', record, listen);
  window.addEventListener('pagehide', stop, listen);
}
