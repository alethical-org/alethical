import './moneySign';
import { StrictMode } from 'react';
import { createRoot, hydrateRoot } from 'react-dom/client';

import { captureEmailConfirmation } from './auth/emailConfirmation';
import { clearRetiredResearchSession } from './auth/retiredResearchSession';
import { createResearchAuthClient } from './auth/supabase';
import { SessionProvider } from './auth/session';
import { readConfig, screensApproved } from './config';
import { ResearchSite } from './landing/PublicSite';
import { NotConfigured } from './pages/Status';
import './styles.css';

const config = readConfig(import.meta.env);
const screens = screensApproved(import.meta.env);
const container = document.getElementById('root')!;

if (!config) {
  createRoot(container).render(<NotConfigured />);
} else {
  captureEmailConfirmation();
  clearRetiredResearchSession();
  const site = (
    <StrictMode>
      <SessionProvider
        supabase={createResearchAuthClient(config)}
        apiBaseUrl={config.apiBaseUrl}
        googleSignIn={config.googleSignIn}
        emailSignIn={config.emailSignIn}
        screens={screens}
      >
        <ResearchSite screens={screens} />
      </SessionProvider>
    </StrictMode>
  );
  if (container.hasChildNodes() && window.location.pathname === '/') {
    hydrateRoot(container, site);
  } else {
    createRoot(container).render(site);
  }
}
