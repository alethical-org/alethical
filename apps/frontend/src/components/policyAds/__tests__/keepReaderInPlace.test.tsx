// @vitest-environment jsdom

import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { useKeepReaderInPlace } from '../keepReaderInPlace';

(globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT =
  true;

// jsdom has no layout: the scroller sits at the top of the window and the content
// after the section reports wherever `nextContentTop` puts it in the scrolled page.
let nextContentTop = 0;

function Harness({ shown, waiting }: { shown: boolean; waiting: boolean }) {
  const marker = useKeepReaderInPlace(shown, waiting);
  return (
    <>
      {shown ? <div /> : null}
      <span hidden ref={marker} />
      <div data-testid="next" />
    </>
  );
}

let root: Root | null = null;

function mount(scrollTop: number, contentTop: number) {
  const scroller = document.createElement('div');
  scroller.style.overflowY = 'auto';
  document.body.append(scroller);
  vi.spyOn(scroller, 'getBoundingClientRect').mockReturnValue({ top: 0 } as DOMRect);
  scroller.scrollTop = scrollTop;
  nextContentTop = contentTop;
  root = createRoot(scroller);
  const render = (shown: boolean, waiting: boolean) =>
    act(() => root!.render(<Harness shown={shown} waiting={waiting} />));
  render(false, true);
  const next = scroller.querySelector<HTMLDivElement>('[data-testid="next"]')!;
  vi.spyOn(next, 'getBoundingClientRect').mockImplementation(
    () => ({ top: nextContentTop - scroller.scrollTop }) as DOMRect,
  );
  // Record the place again now that the content after the section can be measured.
  render(false, true);
  return { scroller, render };
}

afterEach(() => {
  act(() => root?.unmount());
  root = null;
  document.body.replaceChildren();
  vi.restoreAllMocks();
});

describe('keeping a reader in place when a late section appears above them', () => {
  it('moves the view with the content when the reader has scrolled past the section', () => {
    const page = mount(1000, 600);
    nextContentTop = 1100;
    page.render(true, false);
    expect(page.scroller.scrollTop).toBe(1500);
  });

  it('agrees with a browser that already kept the reader in place', () => {
    const page = mount(1000, 600);
    nextContentTop = 1100;
    page.scroller.scrollTop = 1500;
    page.render(true, false);
    expect(page.scroller.scrollTop).toBe(1500);
  });

  it('uses where the reader scrolled to after the last render', () => {
    const page = mount(1000, 600);
    page.scroller.scrollTop = 1200;
    act(() => {
      page.scroller.dispatchEvent(new Event('scroll'));
    });
    nextContentTop = 1100;
    page.render(true, false);
    expect(page.scroller.scrollTop).toBe(1700);
  });

  it('leaves a reader at the top of the page where they are', () => {
    const page = mount(0, 600);
    nextContentTop = 1100;
    page.render(true, false);
    expect(page.scroller.scrollTop).toBe(0);
  });

  it('lets the page grow below a reader who has not reached the section', () => {
    const page = mount(300, 600);
    nextContentTop = 1100;
    page.render(true, false);
    expect(page.scroller.scrollTop).toBe(300);
  });

  it('does nothing when the read ends with nothing to show', () => {
    const page = mount(1000, 600);
    nextContentTop = 1100;
    page.render(false, false);
    expect(page.scroller.scrollTop).toBe(1000);
  });
});
