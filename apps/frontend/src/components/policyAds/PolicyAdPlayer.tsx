import { NavigationContext, NavigationRouteContext } from '@react-navigation/native';
import {
  useCallback,
  useContext,
  useEffect,
  useId,
  useRef,
  useState,
  useSyncExternalStore,
} from 'react';

import { countPlacementOnce, pageViews } from '../../data/policyAds';
import { leftPositions, pagePlayback, playLabel, type PlaySubject } from '../../lib/policyAds';
import { pathForRoute } from '../../navigation/webRoutes';

/**
 * The shared video player for policy ads and Alethical's own explainers
 * (docs/product-onboarding/bill-page-policy-ads-guide.md). A native video with
 * the drawn control bar: Play or Pause, progress, Captions and Full screen. It
 * never plays on its own, loads only the video's details until asked, and only
 * 1 video on the page plays at a time. Leaving the page or hiding it pauses the
 * video; coming Back finds it paused at the same place.
 */
export function PolicyAdPlayer({
  video,
  poster,
  captions,
  captionsFromApi = false,
  subject,
  radius,
  onFirstPlay,
}: {
  video: string;
  poster?: string;
  captions?: string | null;
  /** API captions are a redirect to storage, so the request needs CORS. */
  captionsFromApi?: boolean;
  /** Names the Play button: an explainer's title, a paid ad's payer, or a profile's own video. */
  subject: PlaySubject;
  radius: number;
  onFirstPlay?: () => void;
}) {
  const id = useId();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  // Paused looks like idle; loading waits for frames; error offers Try again.
  const [status, setStatus] = useState<'idle' | 'loading' | 'playing' | 'error'>('idle');
  const [progress, setProgress] = useState(0);
  const [captionsOn, setCaptionsOn] = useState(false);
  const firstPlay = useRef(false);

  useEffect(
    () =>
      pagePlayback.register(id, () => {
        videoRef.current?.pause();
      }),
    [id],
  );

  // The app keeps a page drawn under the next one, so a video there would play on
  // out of sight. The screen's blur pauses it; Back draws the page again, so the
  // place is kept by page address and handed to the new player.
  const navigation = useContext(NavigationContext);
  const route = useContext(NavigationRouteContext);
  const page = route
    ? pathForRoute({ name: route.name as never, params: route.params as Record<string, unknown> })
    : null;
  const resumeAt = useRef<number | null>(null);
  if (page !== null && resumeAt.current === null)
    resumeAt.current = leftPositions.take(page, video) ?? -1;
  useEffect(() => {
    if (!navigation || page === null) return;
    const leave = () => {
      const node = videoRef.current;
      if (!node) return;
      if (!node.ended) leftPositions.remember(page, video, node.currentTime);
      node.pause();
    };
    const unsubscribe = navigation.addListener('blur', leave);
    // Shown again without a redraw, the player still holds its place itself.
    const unsubscribeFocus = navigation.addListener('focus', () => {
      leftPositions.take(page, video);
    });
    return () => {
      unsubscribe();
      unsubscribeFocus();
      // Leaving by redrawing the whole app (as Back does) removes the page without a blur.
      if (videoRef.current && !videoRef.current.paused) leave();
    };
  }, [navigation, page, video]);

  // A hidden browser tab or window pauses it too; showing it again does not play.
  useEffect(() => {
    if (typeof document === 'undefined') return;
    const hide = () => {
      if (document.visibilityState === 'hidden') videoRef.current?.pause();
    };
    document.addEventListener('visibilitychange', hide);
    return () => document.removeEventListener('visibilitychange', hide);
  }, []);

  // A track starts "disabled" in some browsers until it is told otherwise.
  const applyCaptions = useCallback((on: boolean) => {
    const tracks = videoRef.current?.textTracks;
    if (!tracks) return;
    for (let index = 0; index < tracks.length; index += 1)
      tracks[index].mode = on ? 'showing' : 'hidden';
  }, []);

  useEffect(() => applyCaptions(captionsOn), [applyCaptions, captionsOn]);

  // Native controls appear only while the video fills the screen, so a reader
  // there can still pause and leave; the page's own bar is used everywhere else.
  useEffect(() => {
    const node = videoRef.current;
    if (!node || typeof document === 'undefined') return;
    const sync = () => {
      node.controls = document.fullscreenElement === node;
    };
    document.addEventListener('fullscreenchange', sync);
    return () => document.removeEventListener('fullscreenchange', sync);
  }, []);

  const start = () => {
    const node = videoRef.current;
    if (!node) return;
    if (node.readyState < 3) setStatus('loading');
    void node.play().catch((failure: unknown) => {
      // A pause before playback began is not a failure.
      if (failure instanceof DOMException && failure.name === 'AbortError') return;
      setStatus(node.error ? 'error' : 'idle');
    });
  };

  const toggle = () => {
    const node = videoRef.current;
    if (!node || status === 'loading' || status === 'error') return;
    if (node.paused || node.ended) start();
    else node.pause();
  };

  const retry = () => {
    const node = videoRef.current;
    if (!node) return;
    node.load();
    start();
  };

  const fullScreen = () => {
    const node = videoRef.current as
      (HTMLVideoElement & { webkitEnterFullscreen?: () => void }) | null;
    if (!node) return;
    if (node.requestFullscreen) void node.requestFullscreen().catch(() => {});
    else node.webkitEnterFullscreen?.();
  };

  const playing = status === 'playing';
  const inert = status === 'loading' || status === 'error';

  return (
    <div className="pa-player" style={{ borderRadius: radius }}>
      <div className="pa-frame">
        <video
          ref={videoRef}
          src={video}
          poster={poster}
          preload="metadata"
          playsInline
          crossOrigin={captions && captionsFromApi ? 'anonymous' : undefined}
          onClick={toggle}
          onPlay={() => {
            pagePlayback.started(id);
            if (!firstPlay.current) {
              firstPlay.current = true;
              onFirstPlay?.();
            }
          }}
          onPlaying={() => setStatus('playing')}
          onWaiting={() => setStatus('loading')}
          onPause={() => setStatus((now) => (now === 'error' ? now : 'idle'))}
          onEnded={() => setStatus('idle')}
          onError={() => setStatus('error')}
          onLoadedMetadata={(event) => {
            applyCaptions(captionsOn);
            const node = event.currentTarget;
            const at = resumeAt.current ?? -1;
            if (at > 0 && at < node.duration) {
              node.currentTime = at;
              setProgress(at / node.duration);
            }
            resumeAt.current = -1;
          }}
          onTimeUpdate={(event) => {
            const node = event.currentTarget;
            setProgress(node.duration > 0 ? Math.min(1, node.currentTime / node.duration) : 0);
          }}
        >
          {captions ? <track kind="captions" src={captions} srcLang="en" label="English" /> : null}
        </video>
        {status === 'loading' ? (
          <>
            <span className="pa-loading" aria-hidden="true">
              <svg className="pa-spin" width="40" height="40" viewBox="0 0 24 24" fill="none">
                <circle cx="12" cy="12" r="9" stroke="rgba(255,255,255,0.3)" strokeWidth="2.4" />
                <path
                  d="M21 12 a9 9 0 0 0 -9 -9"
                  stroke="#ffffff"
                  strokeWidth="2.4"
                  strokeLinecap="round"
                />
              </svg>
            </span>
            <span role="status" className="pa-hidden">
              Loading…
            </span>
          </>
        ) : null}
        {status === 'error' ? (
          <div role="alert" className="pa-error">
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <circle cx="12" cy="12" r="9" stroke="#ffffff" strokeWidth="2" />
              <path
                d="M12 7.5 V13 M12 16 V16.1"
                stroke="#ffffff"
                strokeWidth="2.2"
                strokeLinecap="round"
              />
            </svg>
            <span className="pa-error-text">This video can’t play right now</span>
            <button type="button" className="pa-retry" onClick={retry}>
              Try again
            </button>
          </div>
        ) : null}
      </div>
      <div className="pa-bar">
        <button
          type="button"
          className="pa-btn"
          aria-label={playLabel(subject, playing)}
          aria-disabled={inert || undefined}
          onClick={toggle}
        >
          {playing ? (
            <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M7 5 H10 V19 H7 Z M14 5 H17 V19 H14 Z" fill="currentColor" />
            </svg>
          ) : (
            <svg width="20" height="20" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M7 5 V19 L19 12 Z" fill="currentColor" />
            </svg>
          )}
        </button>
        <span aria-hidden="true" className="pa-track">
          <span className="pa-fill" style={{ width: `${progress * 100}%` }} />
        </span>
        {captions ? (
          <button
            type="button"
            className="pa-btn"
            aria-label="Captions"
            aria-pressed={captionsOn}
            onClick={() => setCaptionsOn((on) => !on)}
          >
            <span aria-hidden="true" className="pa-cc">
              CC
            </span>
          </button>
        ) : null}
        <button type="button" className="pa-btn" aria-label="Full screen" onClick={fullScreen}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path
              d="M4 9 V4 H9 M15 4 H20 V9 M20 15 V20 H15 M9 20 H4 V15"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </button>
      </div>
    </div>
  );
}

/** Report a paid ad as shown once at least half of its card is on screen. */
export function useShownCount(number: number | null) {
  const ref = useRef<HTMLElement | null>(null);
  // A new page view looks at every card again.
  const view = useSyncExternalStore(pageViews.subscribe, pageViews.current, pageViews.current);
  // A page drawn underneath another one is not being shown.
  const navigation = useContext(NavigationContext);
  useEffect(() => {
    const node = ref.current;
    if (number === null || !node || typeof IntersectionObserver === 'undefined') return;
    if (navigation && !navigation.isFocused()) return;
    const observer = new IntersectionObserver(
      (entries) => {
        // isIntersecting alone is true for a thin edge on the first observation; a
        // showing needs at least half the card on screen.
        if (entries.some((entry) => entry.isIntersecting && entry.intersectionRatio >= 0.5)) {
          countPlacementOnce(number, 'shown');
          observer.disconnect();
        }
      },
      { threshold: 0.5 },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [number, view, navigation]);
  return ref;
}

/** An ad that holds only its written message, as text with no player. */
export function AdText({ payer, message }: { payer: string; message: string }) {
  return (
    <div role="group" aria-label={`Ad text, paid for by ${payer}`} className="pa-text">
      <p className="pa-message">{message}</p>
    </div>
  );
}

export function Transcript({ speaker, text }: { speaker: string; text: string }) {
  return (
    <details className="pa-transcript">
      <summary>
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
      </summary>
      <div className="pa-transcript-box">
        <span className="pa-speaker">{speaker}</span>
        <p>{text}</p>
      </div>
    </details>
  );
}

export function ArrowLinkText({ first, last }: { first: string; last: string }) {
  return (
    <span>
      {first}{' '}
      <span className="pa-nowrap">
        {last}
        <svg width="19" height="19" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path
            d="M3.5 12 H19.5 M13 6 L19.5 12 L13 18"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </span>
    </span>
  );
}

/** In-app navigation for a plain left click; the browser keeps every other click. */
export function inAppClick(event: React.MouseEvent<HTMLAnchorElement>, go: () => void) {
  if (
    event.defaultPrevented ||
    event.button !== 0 ||
    event.metaKey ||
    event.ctrlKey ||
    event.shiftKey ||
    event.altKey
  )
    return;
  event.preventDefault();
  go();
}

const FONT = "'Libre Franklin','Libre Franklin Fallback',Helvetica,Arial,sans-serif";

/** The shared look of players, transcripts, cards and links on both pages. */
export const POLICY_AD_CSS = `
.pa-root{font-family:${FONT};color:#11150f}
.pa-root h2,.pa-root h3,.pa-root p{font-family:${FONT}}
.pa-player{width:100%;overflow:hidden}
.pa-frame{position:relative;width:100%;aspect-ratio:16/9;background:radial-gradient(120% 90% at 30% 20%, #23352b 0%, #0e1410 100%)}
.pa-frame video{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;display:block;cursor:pointer}
.pa-bar{display:flex;align-items:center;gap:6px;padding:4px 8px;background:#11150f}
.pa-btn{width:44px;height:44px;flex:none;display:inline-flex;align-items:center;justify-content:center;padding:0;background:transparent;border:none;border-radius:10px;color:#ffffff;cursor:pointer;font-family:${FONT}}
@media(hover:hover){.pa-btn:hover{background:#2c322c}}
.pa-btn:active{background:#ffffff;color:#11150f}
.pa-btn:focus-visible{outline:2px solid #7c5cff;outline-offset:2px}
.pa-btn:focus:not(:focus-visible){outline:none}
.pa-cc{display:inline-flex;align-items:center;justify-content:center;min-width:30px;height:20px;padding:0 4px;box-sizing:border-box;border:1.6px solid currentColor;border-radius:4px;font-size:11px;font-weight:800;letter-spacing:0.04em}
.pa-btn[aria-disabled="true"]{cursor:default}
.pa-loading{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;background:rgba(14,20,16,0.55)}
.pa-spin{animation:pa-spin .9s linear infinite}
@keyframes pa-spin{to{transform:rotate(360deg)}}
@media(prefers-reduced-motion:reduce){.pa-spin{animation:none}}
.pa-hidden{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
.pa-error{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:16px;text-align:center;background:#0e1410}
.pa-error-text{font-size:16px;font-weight:700;color:#ffffff}
.pa-retry{min-height:44px;padding:0 18px;background:#ffffff;border:none;border-radius:10px;font-family:${FONT};font-size:15px;font-weight:700;color:#11150f;cursor:pointer}
@media(hover:hover){.pa-retry:hover{background:#eef1ef}}
.pa-retry:active{background:#dfe3e0}
.pa-retry:focus-visible{outline:2px solid #7c5cff;outline-offset:2px}
.pa-retry:focus:not(:focus-visible){outline:none}
.pa-track{flex:1;height:4px;margin:0 6px;border-radius:2px;background:rgba(255,255,255,0.28);position:relative}
.pa-fill{position:absolute;left:0;top:0;bottom:0;border-radius:2px;background:#2ed47e}
.pa-transcript{margin-top:4px}
.pa-transcript>summary{list-style:none;display:inline-flex;align-items:center;gap:8px;min-height:44px;cursor:pointer;font-size:15.5px;font-weight:700;color:#11150f;border-radius:4px}
.pa-transcript>summary::-webkit-details-marker{display:none}
.pa-transcript>summary svg{flex:none}
.pa-transcript[open]>summary svg{transform:rotate(90deg)}
@media(hover:hover){.pa-transcript>summary:hover{text-decoration:underline;text-underline-offset:3px}}
.pa-transcript>summary:active{color:#4b524b}
.pa-transcript>summary:focus-visible{outline:2px solid #7c5cff;outline-offset:2px}
.pa-transcript>summary:focus:not(:focus-visible){outline:none}
.pa-transcript-box{margin:6px 0 4px;padding:14px 16px;background:#f7f8f8;border-radius:12px;display:flex;flex-direction:column;gap:9px}
.pa-speaker{font-size:14px;font-weight:700;color:#4b524b}
.pa-transcript-box p{margin:0;font-size:15.5px;line-height:1.6;color:#2c322c;text-wrap:pretty;white-space:pre-line;overflow-wrap:anywhere}
.pa-link{display:inline-flex;align-items:center;min-height:44px;font-size:15px;font-weight:700;color:#0f7a45;text-decoration:none;border-radius:4px}
.pa-link svg{flex:none;vertical-align:-0.26em;margin-left:6px}
.pa-nowrap{white-space:nowrap}
@media(hover:hover){.pa-link:hover{color:#11832b;text-decoration:underline;text-underline-offset:3px}}
.pa-link:active{color:#0b5e35;text-decoration:underline;text-underline-offset:3px}
.pa-link:focus-visible{outline:2px solid #7c5cff;outline-offset:2px}
.pa-link:focus:not(:focus-visible){outline:none}
.pa-card{min-width:0;display:flex;flex-direction:column;background:#eef0ef;border-radius:16px;padding:12px 12px 6px}
.pa-text{padding:20px 22px;background:#ffffff;border:1px solid rgba(17,21,15,0.1);border-radius:10px}
.pa-card-body{padding:12px 5px 0;display:flex;flex-direction:column}
.pa-paid-label{font-size:13.5px;font-weight:600;color:#6f756f}
.pa-payer{margin-top:2px;font-size:17px;font-weight:700;line-height:1.35;color:#11150f;text-wrap:pretty;overflow-wrap:anywhere}
.pa-card-body>.pa-link{align-self:flex-start}
.pa-message{margin:0;font-size:16px;line-height:1.55;color:#2c322c;text-wrap:pretty;white-space:pre-line;overflow-wrap:anywhere}
.pa-pill{align-self:flex-start;padding:5px 11px;background:#f1f1f4;border-radius:8px;font-size:13.5px;font-weight:700;color:#2c322c}
.pa-byline{font-size:15px;line-height:1.45;color:#4f5651;text-wrap:pretty;overflow-wrap:anywhere}
.pa-byname{font-weight:700;color:#11150f}
.pa-written{min-width:0;padding:20px 22px;background:#ffffff;border:1px solid rgba(17,21,15,0.1);border-radius:16px;display:flex;flex-direction:column;gap:10px}
@media(max-width:767.98px){
.pa-transcript>summary{font-size:15px}
.pa-transcript-box p{font-size:15px}
.pa-written{padding:18px}
.pa-text{padding:18px}
}
`;
