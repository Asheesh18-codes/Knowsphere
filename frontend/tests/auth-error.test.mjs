import test from 'node:test';
import assert from 'node:assert/strict';
import { authErrorMessage } from '../lib/auth-error.ts';

test('a failed registration response explains the uncertain outcome', () => {
  for (const status of [null, 408, 500, 502, 503]) {
    assert.match(authErrorMessage('register', status, 'Request failed'), /may have been created.*try signing in/i);
  }
});

test('definite validation, duplicate, and login errors keep their original message', () => {
  assert.equal(authErrorMessage('register', 409, 'Account already exists.'), 'Account already exists.');
  assert.equal(authErrorMessage('register', 422, 'Invalid email.'), 'Invalid email.');
  assert.equal(authErrorMessage('login', 401, 'Invalid email or password.'), 'Invalid email or password.');
});
