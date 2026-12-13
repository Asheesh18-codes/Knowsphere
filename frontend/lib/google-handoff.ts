export type GoogleHandoffIdentity = {id:string; email:string; csrf_token:string};
type GoogleHandoffActions = {
  exchange: (token:string) => Promise<GoogleHandoffIdentity>;
  link: (identity:GoogleHandoffIdentity, token:string) => Promise<unknown>;
};

/** Existing accounts are linked only while their local session is authenticated. */
export async function completeGoogleHandoff(
  identity:GoogleHandoffIdentity|null,
  intent:string|null,
  token:string,
  actions:GoogleHandoffActions,
): Promise<GoogleHandoffIdentity> {
  if (!token) throw new Error('Google session is missing.');
  if (intent === 'link') {
    if (!identity) throw new Error('Your local session expired. Sign in locally and connect Google again.');
    await actions.link(identity, token);
    return identity;
  }
  if (intent !== 'signin') throw new Error('Google sign-in was not started in this browser.');
  return actions.exchange(token);
}
