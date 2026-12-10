import { registerRootComponent } from 'expo';

import App from './App';
import { preloadScreenForPath } from './src/navigation/screenPreload';

// registerRootComponent calls AppRegistry.registerComponent('main', () => App);
// It also ensures that whether you load the app in Expo Go or in a native build,
// the environment is set up appropriately

// On the web, fetch this address's screen before React draws for the first time.
// React empties the app's mount point on that first draw, and the server's
// readable text sits inside it (src/lib/pageSnapshot.ts), so drawing before the
// screen is ready would swap real words for an empty box. Waiting keeps the text
// up until the screen itself can replace it. Nothing waits on a native build,
// where there is no server-written text and no separate download.
// Direct-entry video events retain their article outside that mount point;
// EventScreen adds navigation and comments without replacing the playing frame.
if (typeof document === 'undefined') {
  registerRootComponent(App);
} else {
  // The whole address, query string included: /money/payments?name=…&role=… is
  // one screen and the same path with no query string is the not-found page, so
  // reading the pathname alone fetched the wrong screen's file and then made the
  // right one wait behind React's 300 ms marker (measured 17 Sep 2026).
  // Load private upload credentials only on their route. The production HTML
  // already stripped the invitation before outside resources; this also covers
  // local entry before React or its analytics can mount.
  const { pathname, search } = window.location;
  const isMailUpload = pathname.replace(/\/$/, '') === '/mail-upload';
  const prepare = isMailUpload
    ? import('./src/data/mailUpload').then(({ captureMailInvitation }) => captureMailInvitation())
    : Promise.resolve();
  // A reader may scroll the served text before the app replaces it. Keep their
  // place, in its own small file so the first download does not grow. It is
  // ready before React draws; if it cannot load, the page draws without it.
  const keepPlace = document.querySelector('#root > .page-snapshot')
    ? import('./src/lib/snapshotReadingPosition')
        .then(({ retainSnapshotReadingPosition }) => retainSnapshotReadingPosition())
        .catch(() => undefined)
    : undefined;
  void Promise.all([
    prepare,
    keepPlace,
    preloadScreenForPath(isMailUpload ? pathname : `${pathname}${search}`),
  ]).then(() => registerRootComponent(App));
}
