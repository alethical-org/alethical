import { NavigationContext } from '@react-navigation/native';
import { useContext, useEffect, useState } from 'react';

import { beginPageView } from '../../data/policyAds';

/**
 * Call once on each screen that counts paid ads. Each arrival at the screen, by
 * any route, begins a new page view: the first time it is drawn, and each time it
 * is shown again from underneath another screen, or when the screen turns to
 * another record. Switching the screen's own views is not an arrival.
 */
export function usePageView(record: string) {
  const navigation = useContext(NavigationContext);
  const [focused, setFocused] = useState(() => navigation?.isFocused() ?? true);
  useEffect(() => {
    if (!navigation) return;
    const offFocus = navigation.addListener('focus', () => setFocused(true));
    const offBlur = navigation.addListener('blur', () => setFocused(false));
    return () => {
      offFocus();
      offBlur();
    };
  }, [navigation]);
  useEffect(() => {
    if (focused) beginPageView();
  }, [focused, record]);
}
