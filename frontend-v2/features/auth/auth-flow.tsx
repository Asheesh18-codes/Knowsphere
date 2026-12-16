"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import Link from "next/link";

import { BrandLogo } from "../../components/brand-logo";
import { api } from "../../lib/api";
import { getSupabase } from "../../lib/supabase-auth";
import styles from "./auth-flow.module.css";

type Mode = "register" | "forgot" | "complete";
type LinkKind = "verify" | "reset";

const googleEnabled = Boolean(
  process.env.NEXT_PUBLIC_SUPABASE_URL &&
    process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY,
);

export function AuthFlow({ mode }: { mode: Mode }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [token, setToken] = useState("");
  const [kind, setKind] = useState<LinkKind | null>(null);
  const [ready, setReady] = useState(mode !== "complete");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const linkHandled = useRef(false);

  useEffect(() => {
    if (mode !== "complete" || linkHandled.current) return;

    linkHandled.current = true;

    const match = window.location.hash.match(
      /^#(verify|reset)=([A-Za-z0-9_-]{32,128})$/,
    );

    // Remove the token from the visible URL once it has been read.
    window.history.replaceState(
      null,
      "",
      window.location.pathname + window.location.search,
    );

    if (!match) {
      setError("This link is invalid. Please request a new one.");
      setReady(true);
      return;
    }

    setKind(match[1] as LinkKind);
    setToken(match[2]);
    setReady(true);
  }, [mode]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSuccess("");

    if (mode === "complete" && password !== confirmation) {
      setError("The passwords do not match.");
      return;
    }

    setBusy(true);

    try {
      if (mode === "register") {
        await api("/auth/register", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email }),
        });

        setSuccess(
          "If this address can be registered, a verification email will be sent. Open its link to choose your password.",
        );
      } else if (mode === "forgot") {
        await api("/auth/forgot-password", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ email }),
        });

        setSuccess(
          "If a local account exists for that address, a reset email will be sent.",
        );
      } else {
        if (!token || !kind) {
          throw new Error("This link is invalid. Please request a new one.");
        }

        await api(
          kind === "verify"
            ? "/auth/verify-registration"
            : "/auth/reset-password",
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ token, password }),
          },
        );

        setToken("");
        setPassword("");
        setConfirmation("");

        setSuccess(
          kind === "verify"
            ? "Your email is verified. You can now sign in."
            : "Your password has been updated. Please sign in again.",
        );
      }
    } catch (caught) {
      setError(
        caught instanceof Error
          ? caught.message
          : "The request could not be completed.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function signInWithGoogle() {
    const supabase = getSupabase();

    if (!supabase) {
      setError("Google sign-in is not configured.");
      return;
    }

    setBusy(true);
    setError("");
    sessionStorage.setItem("knowsphere-google-intent", "signin");

    try {
      const { error: providerError } =
        await supabase.auth.signInWithOAuth({
          provider: "google",
          options: {
            redirectTo: `${window.location.origin}/login`,
          },
        });

      if (providerError) throw providerError;
    } catch (caught) {
      sessionStorage.removeItem("knowsphere-google-intent");
      setError(
        caught instanceof Error
          ? caught.message
          : "Google sign-in could not be started.",
      );
      setBusy(false);
    }
  }

  const title =
    mode === "register"
      ? "Create your account."
      : mode === "forgot"
        ? "Reset your password."
        : kind === "verify"
          ? "Complete your account."
          : "Set a new password.";

  return (
    <main className={styles.page}>
      <header className={styles.header}>
        <Link href="/login" aria-label="KnowSphere sign in">
          <BrandLogo />
        </Link>
      </header>

      <section className={styles.card}>
        <h1>{title}</h1>

        <p className={styles.subtitle}>
          {mode === "register"
            ? "Start your journey with KnowSphere."
            : mode === "forgot"
              ? "Enter your email and we’ll send instructions."
              : "Choose a password with at least 12 characters."}
        </p>

        {error && (
          <div className={styles.error} role="alert">
            {error}
          </div>
        )}

        {success ? (
          <div className={styles.success} role="status">
            <h2>Check the next step</h2>
            <p>{success}</p>
            <Link href="/login">Back to sign in</Link>
          </div>
        ) : (
          <>
            {mode === "register" && googleEnabled && (
              <button
                type="button"
                className={styles.google}
                disabled={busy}
                onClick={() => void signInWithGoogle()}
              >
                <span aria-hidden="true">G</span>
                Continue with Google
              </button>
            )}

            {mode === "register" && googleEnabled && (
              <div className={styles.divider}>OR</div>
            )}

            {!ready ? (
              <p>Checking link…</p>
            ) : mode === "complete" && !kind ? (
              <Link href="/login">Back to sign in</Link>
            ) : (
              <form onSubmit={submit} className={styles.form}>
                {mode !== "complete" ? (
                  <label>
                    Email address
                    <input
                      type="email"
                      value={email}
                      onChange={(event) => setEmail(event.target.value)}
                      placeholder="you@example.com"
                      autoComplete="email"
                      maxLength={254}
                      required
                    />
                  </label>
                ) : (
                  <>
                    <label>
                      New password
                      <input
                        type="password"
                        value={password}
                        onChange={(event) => setPassword(event.target.value)}
                        autoComplete="new-password"
                        minLength={12}
                        maxLength={128}
                        required
                      />
                    </label>

                    <label>
                      Confirm new password
                      <input
                        type="password"
                        value={confirmation}
                        onChange={(event) =>
                          setConfirmation(event.target.value)
                        }
                        autoComplete="new-password"
                        minLength={12}
                        maxLength={128}
                        required
                      />
                    </label>

                    <small>Use at least 12 characters.</small>
                  </>
                )}

                <button type="submit" disabled={busy}>
                  {busy
                    ? "Please wait…"
                    : mode === "register"
                      ? "Send verification email"
                      : mode === "forgot"
                        ? "Send reset link"
                        : kind === "verify"
                          ? "Verify and create account"
                          : "Update password"}
                </button>
              </form>
            )}

            <p className={styles.back}>
              <Link href="/login">Back to sign in</Link>
            </p>
          </>
        )}
      </section>
    </main>
  );
}