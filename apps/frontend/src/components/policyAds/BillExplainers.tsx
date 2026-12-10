import { NavigationContext, NavigationRouteContext } from '@react-navigation/native';
import { useContext, useEffect, useId, useRef, useState } from 'react';

import {
  alethicalExplainers,
  leftPositions,
  pagePlayback,
  type AlethicalExplainer,
} from '../../lib/policyAds';
import { pathForRoute } from '../../navigation/webRoutes';
import { ArrowLinkText, POLICY_AD_CSS, PolicyAdPlayer } from './PolicyAdPlayer';
import { useSectionLanding } from './useSectionLanding';

/** The section's # name; `?tab=summary#two-things-to-consider` lands on it. */
export const EXPLAINERS_SECTION_ID = 'two-things-to-consider';
const LANDING_IDS = [EXPLAINERS_SECTION_ID] as const;

/**
 * "Two things to consider": Alethical's own explainers, near the top of the bill
 * page (HF 5162 only). On a computer they open the right column, above the facts
 * rail; on tablet and phone they follow Key points. The sponsor and the official
 * bill page show once, under the heading. Each row keeps its poster, title, length
 * and Transcript; Play opens the video full screen, and leaving full screen comes
 * back to the same row. They are never ads: no payer, no position, never counted.
 * Reader guide: docs/product-onboarding/bill-page-policy-ads-guide.md.
 */
export function BillExplainers({ billId }: { billId: string }) {
  const explainers = alethicalExplainers(billId);
  useSectionLanding(LANDING_IDS, Boolean(explainers));
  if (!explainers) return null;
  return (
    <section aria-labelledby={EXPLAINERS_SECTION_ID} className="pa-root bx-root">
      <style>{POLICY_AD_CSS + EXPLAINER_CSS}</style>
      <h2 id={EXPLAINERS_SECTION_ID} className="bx-h2">
        Two things to consider
      </h2>
      <p className="bx-sponsor">
        <span>Sponsored by Alethical</span>
        <span aria-hidden="true">·</span>
        <a className="pa-link" href={explainers.source} target="_blank" rel="noopener noreferrer">
          <ArrowLinkText first="Official bill" last="page" />
        </a>
      </p>
      <div className="bx-list">
        {explainers.items.map((item) => (
          <ExplainerRow key={item.key} item={item} />
        ))}
      </div>
    </section>
  );
}

type FullscreenVideo = HTMLVideoElement & {
  webkitEnterFullscreen?: () => void;
  webkitDisplayingFullscreen?: boolean;
};

function ExplainerRow({ item }: { item: AlethicalExplainer }) {
  const id = useId();
  const headingId = `bx-${item.key}`;
  const transcriptId = `bx-transcript-${item.key}`;
  const [transcriptOpen, setTranscriptOpen] = useState(false);
  // Only where the browser cannot fill the screen does the video play in the page.
  const [inline, setInline] = useState(false);
  const videoRef = useRef<FullscreenVideo | null>(null);
  const playRef = useRef<HTMLButtonElement | null>(null);

  // The app keeps a page drawn under the next one and Back draws it again, so the place
  // a reader left an explainer is kept by page address and handed to the new row, as a
  // paid ad's player does. Back finds it paused there; Play carries on from there.
  const navigation = useContext(NavigationContext);
  const route = useContext(NavigationRouteContext);
  const page = route
    ? pathForRoute({ name: route.name as never, params: route.params as Record<string, unknown> })
    : null;
  const resumeAt = useRef<number | null>(null);
  if (page !== null && resumeAt.current === null)
    resumeAt.current = leftPositions.take(page, item.video) ?? -1;
  useEffect(() => {
    const node = videoRef.current;
    const at = resumeAt.current ?? -1;
    // Before the video loads this sets where it starts; the getter reports it too.
    if (node && at > 0) node.currentTime = at;
    resumeAt.current = -1;
  }, []);
  useEffect(() => {
    if (!navigation || page === null) return;
    const leave = () => {
      const node = videoRef.current;
      if (!node) return;
      if (!node.ended) leftPositions.remember(page, item.video, node.currentTime);
      node.pause();
    };
    const unsubscribe = navigation.addListener('blur', leave);
    // Shown again without a redraw, the row still holds its place itself.
    const unsubscribeFocus = navigation.addListener('focus', () => {
      leftPositions.take(page, item.video);
    });
    return () => {
      unsubscribe();
      unsubscribeFocus();
      // Leaving by redrawing the whole app (as Back does) removes the page without a blur.
      if (videoRef.current && !videoRef.current.paused) leave();
    };
  }, [navigation, page, item.video]);

  useEffect(
    () =>
      pagePlayback.register(id, () => {
        videoRef.current?.pause();
      }),
    [id],
  );

  // Leaving full screen pauses the video and returns the reader to this row's Play.
  useEffect(() => {
    const node = videoRef.current;
    if (!node || typeof document === 'undefined') return;
    let wasFull = false;
    const back = () => {
      node.pause();
      playRef.current?.focus({ preventScroll: true });
    };
    const sync = () => {
      const full = document.fullscreenElement === node;
      node.controls = full;
      if (wasFull && !full) back();
      wasFull = full;
    };
    // Hiding the page (another tab, a minimized window) pauses it where it is, as a paid
    // ad does; showing the page again never starts it.
    const hide = () => {
      if (document.visibilityState === 'hidden') node.pause();
    };
    document.addEventListener('fullscreenchange', sync);
    document.addEventListener('visibilitychange', hide);
    node.addEventListener('webkitendfullscreen', back);
    return () => {
      document.removeEventListener('fullscreenchange', sync);
      document.removeEventListener('visibilitychange', hide);
      node.removeEventListener('webkitendfullscreen', back);
    };
  }, []);

  const play = () => {
    const node = videoRef.current;
    if (!node) return;
    const start = () => {
      void node.play().catch(() => {});
    };
    if (typeof node.requestFullscreen === 'function') {
      // Asked for inside the click, as browsers require; the video starts once it fills the screen.
      node.requestFullscreen().then(start, () => setInline(true));
    } else if (typeof node.webkitEnterFullscreen === 'function') {
      // iPhone Safari fills the screen only from a playing or loaded video.
      start();
      try {
        node.webkitEnterFullscreen();
      } catch {
        setInline(true);
      }
    } else {
      setInline(true);
    }
  };

  return (
    <article aria-labelledby={headingId} className="bx-item">
      <div className="bx-row">
        <button
          ref={playRef}
          type="button"
          className="bx-play"
          aria-label={`Play ${item.title}`}
          style={{ backgroundImage: `url('${item.poster}')` }}
          onClick={play}
        >
          <span aria-hidden="true" className="bx-badge">
            <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M8 5 V19 L19 12 Z" fill="currentColor" />
            </svg>
          </span>
        </button>
        <div className="bx-meta">
          <h3 id={headingId} className="bx-h3">
            {item.title}
          </h3>
          <span className="bx-length">
            <span className="pa-hidden">Length </span>
            {item.duration}
          </span>
          <span className="bx-transcript-row">
            <button
              type="button"
              className="bx-transcript"
              aria-expanded={transcriptOpen}
              aria-controls={transcriptId}
              aria-describedby={headingId}
              onClick={() => setTranscriptOpen((open) => !open)}
            >
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                <path
                  d="M9 6 L15 12 L9 18"
                  stroke="currentColor"
                  strokeWidth="2.2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
              Transcript
            </button>
          </span>
        </div>
      </div>
      {/* The full-screen copy: out of sight and out of the tab order in the page. */}
      <video
        ref={videoRef}
        className="bx-video"
        src={item.video}
        poster={item.poster}
        preload="none"
        playsInline
        tabIndex={-1}
        aria-hidden="true"
        onPlay={() => pagePlayback.started(id)}
      >
        <track kind="captions" src={item.captions} srcLang="en" label="English" />
      </video>
      {inline ? (
        <div className="bx-inline">
          <PolicyAdPlayer
            video={item.video}
            poster={item.poster}
            captions={item.captions}
            subject={{ title: item.title }}
            radius={10}
          />
        </div>
      ) : null}
      <div id={transcriptId} hidden={!transcriptOpen} className="pa-transcript-box bx-panel">
        <span className="pa-speaker">{item.speaker}</span>
        <p>{item.transcript}</p>
      </div>
    </article>
  );
}

// Drawn values (Alethical.com v77, LIVE Bill profile, Proposal 02). Computer: rows with a
// 200px poster; tablet: 2 cards with the poster on top; phone: rows with a 150px poster.
const EXPLAINER_CSS = `
.bx-root{min-width:0}
.bx-h2{margin:0;font-size:22px;line-height:1.2;font-weight:800;letter-spacing:-0.01em;color:#11150f;scroll-margin-top:24px}
.bx-sponsor{margin:6px 0 0;display:flex;flex-wrap:wrap;align-items:center;gap:0 8px;font-size:15.5px;color:#4f5651}
.bx-list{margin-top:14px;display:flex;flex-direction:column;gap:16px}
.bx-item{min-width:0;position:relative}
.bx-row{display:flex;align-items:flex-start;gap:18px}
.bx-play{position:relative;display:block;flex:none;width:200px;aspect-ratio:16/9;padding:0;border:none;border-radius:10px;cursor:pointer;background-color:#0e1410;background-position:center;background-size:cover;background-repeat:no-repeat}
.bx-badge{position:absolute;right:8px;bottom:8px;width:36px;height:36px;border-radius:50%;display:flex;align-items:center;justify-content:center;background:#11150f;color:#ffffff}
@media(hover:hover){.bx-play:hover{box-shadow:0 6px 18px rgba(17,21,15,0.22)}.bx-play:hover .bx-badge{background:#2c322c}}
.bx-play:active .bx-badge{background:#ffffff;color:#11150f}
.bx-play:focus-visible{outline:2px solid #7c5cff;outline-offset:2px}
.bx-play:focus:not(:focus-visible){outline:none}
.bx-meta{min-width:0;display:flex;flex-direction:column}
.bx-h3{margin:0;font-size:17px;line-height:1.25;font-weight:800;letter-spacing:-0.01em;color:#11150f}
.bx-length{margin-top:7px;display:flex;align-items:center;min-height:14px;font-size:14px;font-weight:600;color:#4f5651;font-variant-numeric:tabular-nums}
.bx-transcript-row{margin-top:2px}
.bx-transcript{display:inline-flex;align-items:center;gap:8px;min-height:44px;padding:0;background:none;border:none;border-radius:3px;cursor:pointer;font-family:inherit;font-size:15.5px;font-weight:700;color:#11150f}
.bx-transcript svg{flex:none}
.bx-transcript[aria-expanded="true"] svg{transform:rotate(90deg)}
@media(hover:hover){.bx-transcript:hover{text-decoration:underline;text-underline-offset:3px}}
.bx-transcript:active{color:#4b524b}
.bx-transcript:focus-visible{outline:2px solid #7c5cff;outline-offset:2px}
.bx-transcript:focus:not(:focus-visible){outline:none}
.bx-panel{margin:10px 0 0}
.bx-panel[hidden]{display:none}
.bx-video{position:absolute;left:0;top:0;width:1px;height:1px;opacity:0;pointer-events:none}
.bx-video:fullscreen{opacity:1;pointer-events:auto;background:#000000}
.bx-video:-webkit-full-screen{opacity:1;pointer-events:auto;background:#000000}
.bx-inline{margin-top:12px}
@media(max-width:1099.98px){
.bx-h2{font-size:24px;scroll-margin-top:140px}
}
@media(min-width:768px) and (max-width:1099.98px){
.bx-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));align-items:start;gap:16px}
.bx-row{flex-direction:column;align-items:stretch;gap:0}
.bx-play{width:100%}
.bx-h3{margin-top:12px;font-size:18px}
}
@media(max-width:767.98px){
.bx-sponsor{font-size:15px}
.bx-row{gap:16px}
.bx-play{width:150px}
.bx-badge{width:32px;height:32px}
}
`;
