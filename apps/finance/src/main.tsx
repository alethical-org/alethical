import './moneySign';
import { StrictMode } from 'react';
import { createRoot, hydrateRoot } from 'react-dom/client';

import { createFinanceSupabase } from './auth/supabase';
import { SessionProvider } from './auth/session';
import { readConfig, screensApproved } from './config';
import { FinanceSite } from './landing/PublicSite';
import { NotConfigured } from './pages/Status';
import './styles.css';

const config = readConfig(import.meta.env);
const screens = screensApproved(import.meta.env);
const container = document.getElementById('root')!;

if (!config) {
  createRoot(container).render(<NotConfigured />);
} else {
  const site = (
    <StrictMode>
      <SessionProvider
        supabase={createFinanceSupabase(config)}
        apiBaseUrl={config.apiBaseUrl}
        googleSignIn={config.googleSignIn}
        emailSignIn={config.emailSignIn}
        screens={screens}
      >
        <FinanceSite screens={screens} />
      </SessionProvider>
    </StrictMode>
  );
  if (container.hasChildNodes() && window.location.pathname === '/') {
    hydrateRoot(container, site);
  } else {
    createRoot(container).render(site);
  }
}
