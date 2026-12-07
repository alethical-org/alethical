import { mapProviderAuthError, type PublicAuthError } from './rev9Auth';

export interface AuthUser {
  id: string;
  name: string;
  email: string;
  signInMethods: { google: boolean; password: boolean } | null;
  isAdmin?: boolean;
}

export type AuthOperationResult<T = undefined> =
  { ok: true; data: T } | { ok: false; error: PublicAuthError };

export function authSuccess<T = undefined>(data?: T): AuthOperationResult<T> {
  return { ok: true, data: data as T };
}

export function authFailure(
  error: unknown,
  email?: string,
  options?: { passwordSave?: boolean },
): AuthOperationResult<never> {
  return { ok: false, error: mapProviderAuthError(error, email, options) };
}
