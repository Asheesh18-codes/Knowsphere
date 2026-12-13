import test from 'node:test';
import assert from 'node:assert/strict';
import { completeGoogleHandoff } from '../lib/google-handoff.ts';

test('sign-in exchanges a verified-provider token with the backend', async () => {
  const expected={id:'new',email:'new@example.com',csrf_token:'csrf'};
  let seen='';
  const result=await completeGoogleHandoff(null,'signin','provider-token',{
    exchange:async token=>{seen=token;return expected},
    link:async()=>{throw new Error('must not link')},
  });
  assert.equal(seen,'provider-token');
  assert.equal(result,expected);
});

test('link requires an existing session and preserves its local user ID', async () => {
  const local={id:'existing',email:'owner@example.com',csrf_token:'csrf'};
  let linked;
  const actions={exchange:async()=>{throw new Error('must not exchange')},link:async(identity,token)=>{linked={identity,token}}};
  assert.equal(await completeGoogleHandoff(local,'link','provider-token',actions),local);
  assert.deepEqual(linked,{identity:local,token:'provider-token'});
  await assert.rejects(()=>completeGoogleHandoff(null,'link','provider-token',actions),/local session expired/);
});

test('unsolicited provider sessions cannot trigger exchange or linking', async () => {
  const actions={exchange:async()=>{throw new Error('unexpected')},link:async()=>{throw new Error('unexpected')}};
  await assert.rejects(()=>completeGoogleHandoff(null,null,'provider-token',actions),/not started/);
  await assert.rejects(()=>completeGoogleHandoff(null,'signin','',actions),/missing/);
});
