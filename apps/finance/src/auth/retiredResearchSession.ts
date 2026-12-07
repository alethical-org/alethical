import { clearDrafts } from '../ui/drafts';
import { STORAGE_KEY } from './supabase';

/** Before Supabase restores a session, sign browsers with the retired shared
 * login out of both identities. Never restore an older account underneath it. */
export function clearRetiredResearchSession() {
  try {
    const key = 'alethical-finance-research-session';
    if (window.localStorage.getItem(key) !== null) {
      window.localStorage.removeItem(STORAGE_KEY);
      clearDrafts();
      window.localStorage.removeItem(key);
    }
    window.sessionStorage.removeItem('alethical-finance-code-request');
  } catch {
    // The app never uses the retired session, even if storage is unavailable.
  }
}
