import { useEffect, useRef, useState, type FormEvent } from 'react';
import type {
  AccountCodeAccessController,
  AccountCodePurpose,
  AccountCodePasswordResult,
} from '@alethical/shared/auth/accountCodeFlow';
import type { PasswordSignInController } from '@alethical/shared/auth/passwordSignInFlow';
import {
  normalizeEmail,
  REV9_AUTH_MESSAGES,
  uncertainPasswordSaveMessage,
  validateEmail,
  validatePassword,
  validatePasswordMatch,
} from '@alethical/shared/auth/rev9Auth';

import {
  accountCode,
  passwordSignIn,
  readEmailReturn,
  saveEmailReturn,
  readPendingCode,
  savePendingCode,
} from '../auth/accountFlow';
import {
  clearConfirmation,
  emailConfirmationUrl,
  pendingConfirmation,
} from '../auth/emailConfirmation';
import { Unavailable } from './Status';
import { rememberReturnPath } from '../auth/returnPath';
import { useResearchSession } from '../auth/session';
import { navigate, useLocation } from '../router';
import { safeReturnPath } from '../routes';
import { AccessPage } from './AccessPage';

type Step =
  | 'options'
  | 'email'
  | AccountCodePurpose
  | 'link'
  | 'code'
  | 'password'
  | 'finish'
  | 'choice'
  | 'uncertain'
  | 'confirm'
  | 'done';
type Field = 'email' | 'password' | 'confirmation' | 'code';
const headings: Record<Step, string> = {
  options: 'Sign in',
  email: 'Sign in with email',
  create: 'Create your Alethical account',
  recover: 'Recover your account',
  link: 'Confirm your email',
  code: 'Enter the newest code',
  password: 'Choose a password',
  finish: 'Finish signing in',
  choice: 'Choose an account',
  uncertain: 'Couldn’t confirm the password was saved',
  confirm: 'Confirm your email',
  done: 'Signing in…',
};

const resendDelay = 60_000;

export function SignIn() {
  const {
    supabase,
    apiBaseUrl,
    googleSignIn,
    emailSignIn,
    screens,
    status,
    accessToken,
    email: openEmail,
  } = useResearchSession();
  const location = useLocation();
  const [linkReturnPath, setLinkReturnPath] = useState<string | null>(null);
  const next = safeReturnPath(linkReturnPath ?? location.searchParams.get('next'), screens);
  const [arrival] = useState(pendingConfirmation);
  const confirmWithEmail = arrival?.requiresEmail ?? false;
  const linkProof = useRef(arrival?.tokenHash ?? null);
  useEffect(() => {
    clearConfirmation();
  }, []);
  const [pending] = useState(() => (emailSignIn ? readPendingCode() : null));
  const [step, setStep] = useState<Step>(
    arrival ? 'confirm' : pending?.purpose === 'create' ? 'link' : pending ? 'code' : 'options',
  );
  const [purpose, setPurpose] = useState<AccountCodePurpose>(
    arrival?.purpose ?? pending?.purpose ?? 'create',
  );
  const [email, setEmail] = useState(arrival ? '' : (pending?.email ?? ''));
  const [code, setCode] = useState('');
  const [password, setPassword] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [visible, setVisible] = useState(false);
  const [error, setError] = useState(
    location.searchParams.get('google') === 'cancelled' ? 'Google didn’t finish. Try again.' : '',
  );
  const [fieldError, setFieldError] = useState<{
    field: Field;
    message: string;
  } | null>(null);
  const [busy, setBusy] = useState('');
  const [notice, setNotice] = useState('');
  const [uncertain, setUncertain] = useState(false);
  const [resendAt, setResendAt] = useState((pending?.requestedAt ?? 0) + resendDelay);
  const [now, setNow] = useState(Date.now);
  const codeFlow = useRef<AccountCodeAccessController | null>(null);
  const signInFlow = useRef<PasswordSignInController | null>(null);
  const generation = useRef(0);
  const lock = useRef(false);
  const moved = useRef(false);

  function disposeFlows() {
    void codeFlow.current?.dispose();
    void signInFlow.current?.dispose();
    codeFlow.current = null;
    signInFlow.current = null;
  }

  useEffect(
    () => () => {
      generation.current++;
      disposeFlows();
    },
    [],
  );

  useEffect(() => {
    if (
      (step === 'options' || step === 'done') &&
      !busy &&
      (status === 'granted' || status === 'no-access')
    ) {
      navigate(next, { replace: true });
    }
  }, [next, status, step, busy]);

  useEffect(() => {
    if (!moved.current && !pending && !arrival) return;
    const field =
      step === 'email' ||
      step === 'create' ||
      step === 'recover' ||
      (step === 'confirm' && confirmWithEmail)
        ? 'email'
        : step === 'password'
          ? 'password'
          : step === 'code'
            ? 'code'
            : 'sign-in-heading';
    document.getElementById(field)?.focus();
  }, [step, pending, arrival, confirmWithEmail]);

  useEffect(() => {
    if ((step !== 'code' && step !== 'link') || now >= resendAt) return;
    const timer = window.setTimeout(() => setNow(Date.now()), 1000);
    return () => clearTimeout(timer);
  }, [step, now, resendAt]);

  useEffect(() => {
    function restore(event: PageTransitionEvent) {
      if (event.persisted) {
        lock.current = false;
        setBusy('');
      }
    }
    window.addEventListener('pageshow', restore);
    return () => window.removeEventListener('pageshow', restore);
  }, []);

  function go(to: Step) {
    moved.current = true;
    setFieldError(null);
    setError('');
    setNotice('');
    setCode('');
    setPassword('');
    setConfirmation('');
    setVisible(false);
    setStep(to);
  }

  function startOver(to: Step) {
    generation.current++;
    lock.current = false;
    setBusy('');
    disposeFlows();
    savePendingCode(null);
    setUncertain(false);
    linkProof.current = null;
    go(to);
  }

  function invalid(field: Field, message: string) {
    setFieldError({ field, message });
    document.getElementById(field)?.focus();
  }

  async function perform(label: string, fn: (active: () => boolean) => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    const request = ++generation.current;
    const active = () => generation.current === request;
    setBusy(label);
    setError('');
    setFieldError(null);
    setNotice('');
    try {
      await fn(active);
    } catch {
      if (active()) setError(REV9_AUTH_MESSAGES.requestFailure);
    } finally {
      if (active()) {
        lock.current = false;
        setBusy('');
      }
    }
  }

  function currentCodeFlow(why: AccountCodePurpose) {
    if (
      codeFlow.current &&
      (codeFlow.current.email !== normalizeEmail(email) || codeFlow.current.purpose !== why)
    ) {
      void codeFlow.current.dispose();
      codeFlow.current = null;
    }
    if (!codeFlow.current) codeFlow.current = accountCode(supabase, apiBaseUrl, why, email);
    return codeFlow.current;
  }

  async function requestCode(why: AccountCodePurpose) {
    const address = normalizeEmail(email);
    const validation = validateEmail(address);
    if (validation) return invalid('email', validation);
    await perform(
      step === 'code' || step === 'link' ? 'Sending…' : 'Continuing…',
      async (active) => {
        const result = await currentCodeFlow(why).request(emailConfirmationUrl(why));
        if (!active()) return;
        if (!result.ok) {
          if (result.error.kind === 'too-many-attempts') {
            setResendAt(Date.now() + resendDelay);
            setNow(Date.now());
          }
          return setError(result.error.message);
        }
        const requestedAt = Date.now();
        savePendingCode({ email: address, purpose: why, requestedAt });
        saveEmailReturn(address, next, requestedAt);
        setEmail(address);
        setPurpose(why);
        setNow(requestedAt);
        setResendAt(requestedAt + resendDelay);
        go(why === 'create' ? 'link' : 'code');
        if (step === 'link') setNotice('Confirmation link requested');
        if (step === 'code') {
          setNotice('New code requested');
          document.getElementById('code')?.focus();
        }
      },
    );
  }

  function afterPassword(result: AccountCodePasswordResult) {
    if (!result.ok) {
      if (result.canRetryPassword) return setError(result.error.message);
      go('finish');
      setError(result.error.message);
      return;
    }
    const unknown = result.data.passwordStatus === 'unknown';
    setUncertain(unknown);
    if (result.data.requiresAccountChoice) go('choice');
    else go(unknown ? 'uncertain' : 'done');
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (lock.current) return;
    if (step === 'create' || step === 'recover') return requestCode(step);
    if (step === 'email') {
      const validation = validateEmail(email);
      if (validation) return invalid('email', validation);
      if (!password) return invalid('password', 'Enter your password');
      return perform('Signing in…', async (active) => {
        const flow = passwordSignIn(supabase, apiBaseUrl);
        signInFlow.current = flow;
        const result = await flow.signIn(email, password);
        if (!active()) return;
        if (!result.ok) return setError(result.error.message);
        go('done');
      });
    }
    if (step === 'confirm' || step === 'code') {
      if (step === 'confirm') {
        if (confirmWithEmail) {
          const validation = validateEmail(email);
          if (validation) return invalid('email', validation);
        }
        if (!linkProof.current)
          return setError('That email link has expired. Request a new email.');
      } else if (!code.trim()) return invalid('code', 'Enter your code');
      return perform('Checking…', async (active) => {
        // New links prove their own address in a fresh tab. Recovery and older
        // links also check the address the person entered.
        const flow = currentCodeFlow(purpose);
        const result = await flow.verify(
          step === 'confirm' ? { tokenHash: linkProof.current! } : code,
        );
        if (!active()) return;
        if (!result.ok) {
          const message =
            step === 'confirm' && result.error.kind === 'wrong-or-expired-code'
              ? 'That email link is no longer valid. Request a new email.'
              : result.error.message;
          return setError(message);
        }
        setEmail(flow.email);
        const target = readEmailReturn(flow.email);
        if (step === 'confirm' && target) setLinkReturnPath(target);
        savePendingCode(null);
        const same = await flow.finishCreateIfSameAccountOpen();
        if (!active()) return;
        if (!same.ok) return setError(same.error.message);
        linkProof.current = null;
        go(same.data ? 'done' : 'password');
      });
    }
    if (step === 'password' || step === 'finish') {
      if (step === 'password') {
        const weak = validatePassword(password);
        if (weak) return invalid('password', weak);
        const mismatch = validatePasswordMatch(password, confirmation);
        if (mismatch) return invalid('confirmation', mismatch);
      }
      return perform(step === 'password' ? 'Saving…' : 'Continuing…', async (active) => {
        const flow = currentCodeFlow(purpose);
        const result =
          step === 'finish' ? await flow.retryFinish() : await flow.savePassword(password);
        if (active()) afterPassword(result);
      });
    }
  }

  async function choose(switchAccount: boolean) {
    await perform(switchAccount ? 'Switching…' : 'Continuing…', async (active) => {
      const flow = currentCodeFlow(purpose);
      if (switchAccount) {
        const result = await flow.switchAccount();
        if (!active()) return;
        if (!result.ok) return setError(result.error.message);
      } else await flow.keepCurrentAccount();
      if (active()) go(uncertain ? 'uncertain' : 'done');
    });
  }

  async function google() {
    if (lock.current) return;
    lock.current = true;
    setBusy('Continuing with Google…');
    setError('');
    rememberReturnPath(next, screens);
    try {
      const { error: failure } = await supabase.auth.signInWithOAuth({
        provider: 'google',
        options: {
          redirectTo: `${window.location.origin}/auth/return?source=google`,
        },
      });
      if (!failure) return;
    } catch {
      /* Same recovery path when the provider cannot be reached. */
    }
    lock.current = false;
    setBusy('');
    setError('Google didn’t finish. Try again.');
  }

  function field(id: Field, label: string, value: string, update: (v: string) => void) {
    const isPassword = id === 'password' || id === 'confirmation';
    const failed = fieldError?.field === id;
    return (
      <div className="stack">
        <label htmlFor={id}>{label}</label>
        <input
          id={id}
          autoComplete={
            id === 'email'
              ? 'email'
              : id === 'code'
                ? 'one-time-code'
                : step === 'email'
                  ? 'current-password'
                  : 'new-password'
          }
          type={id === 'email' ? 'email' : isPassword && !visible ? 'password' : 'text'}
          inputMode={id === 'code' ? 'numeric' : id === 'email' ? 'email' : undefined}
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          readOnly={!!busy}
          aria-invalid={failed}
          aria-describedby={failed ? id + '-error' : undefined}
          value={value}
          onChange={(event) => {
            update(event.target.value);
            if (failed) setFieldError(null);
            setError('');
          }}
        />
        {failed && (
          <p className="error" id={id + '-error'} role="alert">
            {fieldError.message}
          </p>
        )}
      </div>
    );
  }

  const form = ['confirm', 'email', 'create', 'recover', 'code', 'password', 'finish'].includes(
    step,
  );
  const seconds = Math.max(0, Math.ceil((resendAt - now) / 1000));
  const codeRequestBusy =
    busy === 'Sending…' || ((step === 'create' || step === 'recover') && busy === 'Continuing…');
  const canLeave = !busy || codeRequestBusy;
  const showBack = form || step === 'link';
  const primary =
    step === 'confirm' && !confirmWithEmail
      ? 'Confirm email'
      : step === 'password'
        ? 'Save password'
        : step === 'email'
          ? 'Sign in'
          : step === 'finish'
            ? 'Try again'
            : 'Continue';
  const googleButton = googleSignIn && (
    <button type="button" className="google" disabled={!!busy} onClick={google}>
      <GoogleMark />
      {busy === 'Continuing with Google…' ? busy : 'Continue with Google'}
    </button>
  );
  if (accessToken && status === 'unavailable' && (step === 'options' || step === 'done'))
    return <Unavailable />;
  return (
    <AccessPage>
      {showBack && (
        <button
          type="button"
          className="link access-back"
          aria-disabled={!canLeave}
          onClick={() => {
            if (canLeave) startOver('options');
          }}
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <path
              d="M15 5 L8 12 L15 19"
              stroke="currentColor"
              strokeWidth="2.2"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          Back to sign-in options
        </button>
      )}
      <h1 id="sign-in-heading" tabIndex={-1}>
        {headings[step]}
      </h1>
      {step === 'link' && (
        <p className="access-lead">
          Open the confirmation link in the email to {email} to choose a password
        </p>
      )}
      {step === 'confirm' && confirmWithEmail && (
        <p className="access-lead">Enter the email address where you received this link</p>
      )}
      {step === 'recover' && (
        <p className="access-lead">
          Enter your email to choose a new password. If no account exists, this creates one.
        </p>
      )}
      {(step === 'code' || step === 'password' || step === 'finish') && (
        <p className="access-lead">For {email}</p>
      )}
      {error && (
        <p role="alert" className="error-box">
          {error}
        </p>
      )}
      {step === 'options' && (
        <div className="stack">
          {googleButton}
          {emailSignIn && (
            <>
              <button type="button" disabled={!!busy} onClick={() => go('email')}>
                Sign in with email
              </button>
              <button
                type="button"
                className="secondary"
                disabled={!!busy}
                onClick={() => go('create')}
              >
                Create account
              </button>
              <button
                type="button"
                className="link"
                disabled={!!busy}
                onClick={() => go('recover')}
              >
                Forgot password?
              </button>
            </>
          )}
          {!emailSignIn && !googleSignIn && <p>Sign-in to Alethical.AI is not open yet</p>}
        </div>
      )}
      {form && (
        <form className="stack" noValidate onSubmit={submit}>
          {step === 'create' && !openEmail && googleButton}
          {((step === 'confirm' && confirmWithEmail) ||
            step === 'create' ||
            step === 'recover' ||
            step === 'email') &&
            field('email', 'Email', email, setEmail)}
          {step === 'code' && field('code', 'Code', code, setCode)}
          {(step === 'password' || step === 'email') && (
            <>
              {field(
                'password',
                step === 'password' ? 'Password (at least 8 characters)' : 'Password',
                password,
                setPassword,
              )}
              {step === 'password' &&
                field('confirmation', 'Confirm password', confirmation, setConfirmation)}
              <button
                type="button"
                className="link"
                aria-pressed={visible}
                onClick={() => setVisible(!visible)}
              >
                {visible ? 'Hide password' : 'Show password'}
              </button>
            </>
          )}
          <button type="submit" aria-disabled={!!busy}>
            {busy && !codeRequestBusy
              ? busy
              : codeRequestBusy && step !== 'code'
                ? 'Continuing…'
                : primary}
          </button>
        </form>
      )}
      {step === 'confirm' && (
        <div className="access-links">
          <button
            type="button"
            className="link"
            disabled={!!busy}
            onClick={() => startOver(purpose)}
          >
            {purpose === 'create' ? 'Request a new link' : 'Request a new code'}
          </button>
        </div>
      )}
      {step === 'email' && (
        <div className="access-links">
          <button className="link" disabled={!!busy} onClick={() => startOver('recover')}>
            Forgot password?
          </button>
          <button className="link" disabled={!!busy} onClick={() => startOver('create')}>
            Create account
          </button>
        </div>
      )}
      {(step === 'code' || step === 'link') && (
        <div className="access-links">
          {seconds > 0 ? (
            <p className="access-wait">
              You can ask for a new {step === 'link' ? 'link' : 'code'} in {seconds} seconds
            </p>
          ) : (
            <button
              className="link"
              aria-disabled={!!busy}
              onClick={() => {
                if (!lock.current) void requestCode(purpose);
              }}
            >
              {busy === 'Sending…' ? busy : step === 'link' ? 'Send a new link' : 'Send a new code'}
            </button>
          )}
          <button
            className="link"
            aria-disabled={!canLeave}
            onClick={() => {
              if (canLeave) startOver(purpose);
            }}
          >
            Use another email
          </button>
        </div>
      )}
      {step === 'code' && (
        <p>
          No code? Check spam or contact <a href="mailto:ask@alethical.com">ask@alethical.com</a>.
        </p>
      )}
      {step === 'choice' && (
        <div className="stack">
          <p>
            {uncertain ? uncertainPasswordSaveMessage(email) : `${email} is ready.`}{' '}
            {openEmail ? `You’re signed in as ${openEmail}.` : 'Choose which account to use.'}
          </p>
          <button disabled={!!busy} onClick={() => void choose(false)}>
            Keep current account
          </button>
          <button className="secondary" disabled={!!busy} onClick={() => void choose(true)}>
            Switch account
          </button>
        </div>
      )}
      {step === 'uncertain' && (
        <div className="stack">
          <p>{uncertainPasswordSaveMessage(email)}</p>
          <button onClick={() => go('done')}>Continue</button>
        </div>
      )}
      {step === 'done' && status === 'signed-out' && (
        <div className="stack">
          <p>Couldn’t finish signing in. Try again.</p>
          <button onClick={() => startOver('options')}>Back to sign-in options</button>
        </div>
      )}
      {(step === 'options' || step === 'create') && (googleSignIn || emailSignIn) && (
        <p>
          By continuing you agree to our <a href="https://www.alethical.com/terms">Terms of Use</a>{' '}
          and <a href="https://www.alethical.com/privacy">Privacy Policy</a>
        </p>
      )}
      <p className={busy ? 'f-visually-hidden' : 'access-status'} role="status">
        {notice || busy}
      </p>
    </AccessPage>
  );
}
/** Google's mark beside Continue with Google (Access drawing). */
function GoogleMark() {
  return (
    <svg width="18" height="18" viewBox="0 0 48 48" aria-hidden="true" focusable="false">
      <path
        fill="#EA4335"
        d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.8 2.4 30.3 0 24 0 14.6 0 6.6 5.4 2.6 13.2l7.9 6.2C12.4 13.6 17.7 9.5 24 9.5z"
      />
      <path
        fill="#4285F4"
        d="M46.1 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.4c-.5 2.9-2.2 5.3-4.6 6.9l7.4 5.8c4.3-4 6.9-9.9 6.9-17.2z"
      />
      <path
        fill="#FBBC05"
        d="M10.5 28.6c-.5-1.4-.8-3-.8-4.6s.3-3.2.8-4.6l-7.9-6.2C.9 16.6 0 20.2 0 24s.9 7.4 2.6 10.8l7.9-6.2z"
      />
      <path
        fill="#34A853"
        d="M24 48c6.5 0 11.9-2.1 15.9-5.8l-7.4-5.8c-2.1 1.4-4.8 2.3-8.5 2.3-6.3 0-11.6-4.1-13.5-9.8l-7.9 6.2C6.6 42.6 14.6 48 24 48z"
      />
    </svg>
  );
}
