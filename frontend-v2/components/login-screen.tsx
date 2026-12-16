"use client";

import { useState, type FormEvent } from "react";
import { ArrowRight, Eye, EyeOff } from "lucide-react";

import { BrandLogo } from "./brand-logo";
import styles from "./login-screen.module.css";

type LoginScreenProps = {
  email: string;
  password: string;
  busy: boolean;
  error: string;
  notice: string;
  googleEnabled: boolean;
  onEmailChange: (value: string) => void;
  onPasswordChange: (value: string) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  onGoogle: () => void;
  onForgot: () => void;
  onRegister: () => void;
};

export function LoginScreen({
  email,
  password,
  busy,
  error,
  notice,
  googleEnabled,
  onEmailChange,
  onPasswordChange,
  onSubmit,
  onGoogle,
  onForgot,
  onRegister,
}: LoginScreenProps) {
  const [showPassword, setShowPassword] = useState(false);

  return (
    <main className={styles.page}>
      <div className={styles.layout}>
        <aside className={styles.visual}>
          <BrandLogo inverse />

          <div className={styles.visualCopy}>
            <h1>A little more room<br />for your thoughts.</h1>
            <p>Your ideas, documents and discoveries belong together.</p>
          </div>

          <div className={styles.orbitArt} aria-hidden="true">
            <div className={styles.planet} />
            <div className={`${styles.orbit} ${styles.orbitOne}`} />
            <div className={`${styles.orbit} ${styles.orbitTwo}`} />
            <span className={`${styles.node} ${styles.nodeOne}`} />
            <span className={`${styles.node} ${styles.nodeTwo}`} />
            <span className={`${styles.node} ${styles.nodeThree}`} />
          </div>

          <div className={styles.tagline}>AN OPEN WORLD OF IDEAS</div>
        </aside>

        <section className={styles.formSide}>
          <div className={styles.mobileBrand}>
            <BrandLogo />
          </div>

          <div className={styles.formContent}>
            <h2>Welcome back.</h2>
            <p className={styles.subtitle}>
              Pick up where your curiosity left off.
            </p>

            {error && (
              <div className={styles.error} role="alert">
                {error}
              </div>
            )}

            {notice && (
              <div className={styles.notice} role="status">
                {notice}
              </div>
            )}

            {googleEnabled && (
              <>
                <button
                  type="button"
                  className={styles.google}
                  disabled={busy}
                  onClick={onGoogle}
                >
                  <span className={styles.googleMark} aria-hidden="true">
                    G
                  </span>
                  Continue with Google
                </button>

                <div className={styles.divider}>
                  <span />
                  <small>OR</small>
                  <span />
                </div>
              </>
            )}

            <form onSubmit={onSubmit} className={styles.form}>
              <label>
                <span>Email address</span>
                <input
                  aria-label="Email"
                  type="email"
                  value={email}
                  onChange={(event) => onEmailChange(event.target.value)}
                  placeholder="you@example.com"
                  autoComplete="email"
                  maxLength={254}
                  required
                />
              </label>

              <label>
                <span>Password</span>
                <div className={styles.passwordField}>
                  <input
                    aria-label="Password"
                    type={showPassword ? "text" : "password"}
                    value={password}
                    onChange={(event) => onPasswordChange(event.target.value)}
                    placeholder="Enter your password"
                    autoComplete="current-password"
                    minLength={12}
                    maxLength={128}
                    required
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((value) => !value)}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                  >
                    {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
                  </button>
                </div>
              </label>

              <button
                type="button"
                className={styles.forgot}
                onClick={onForgot}
              >
                Forgot password?
              </button>

              <button
                type="submit"
                className={styles.submit}
                disabled={busy}
              >
                {busy ? "Please wait…" : "Sign in"}
                {!busy && <ArrowRight size={16} />}
              </button>
            </form>

            <p className={styles.register}>
              New here?{" "}
              <button type="button" onClick={onRegister}>
                Create an account
              </button>
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}