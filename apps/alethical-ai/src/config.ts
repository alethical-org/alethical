/** Publishable settings, read once at build time. Missing values stop the app. */
export interface AppConfig {
  supabaseUrl: string;
  supabasePublishableKey: string;
  apiBaseUrl: string;
  /** On only once Supabase accepts Alethical.AI's return address; otherwise Google
   * would hand the reader back to the project's default site. */
  googleSignIn: boolean;
  /** Enable the shared email/password, account creation and recovery forms. */
  emailSignIn: boolean;
}

export function readConfig(env: Record<string, string | undefined>): AppConfig | null {
  const supabaseUrl = env.VITE_SUPABASE_URL?.trim();
  const supabasePublishableKey = env.VITE_SUPABASE_PUBLISHABLE_KEY?.trim();
  const apiBaseUrl = env.VITE_API_BASE_URL?.trim().replace(/\/+$/, '');
  if (!supabaseUrl || !supabasePublishableKey || !apiBaseUrl) return null;
  return {
    supabaseUrl,
    supabasePublishableKey,
    apiBaseUrl,
    googleSignIn: env.VITE_GOOGLE_SIGN_IN?.trim() === 'on',
    emailSignIn: env.VITE_EMAIL_SIGN_IN?.trim() === 'on',
  };
}

/** On only once Alethical.AI's signed-in screens are approved for the public address;
 * until then the app serves the landing page and sign-in alone. */
export function screensApproved(env: Record<string, string | undefined>): boolean {
  return env.VITE_FINANCE_SCREENS?.trim() === 'on';
}
