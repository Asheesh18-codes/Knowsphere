/** A lost registration response cannot establish whether the account was saved. */
export function authErrorMessage(mode: 'login' | 'register', status: number | null, message: string): string {
  if (mode === 'register' && (status === null || status === 408 || status >= 500)) {
    return 'Could not confirm account creation because the connection failed. The account may have been created; try signing in with the same email and password before registering again.';
  }
  return message;
}
