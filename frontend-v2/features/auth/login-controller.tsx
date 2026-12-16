"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";

import { LoginScreen } from "../../components/login-screen";
import { api, ApiError, type Identity } from "../../lib/api";
import { completeGoogleHandoff } from "../../lib/google-handoff";
import { getSupabase } from "../../lib/supabase-auth";

type InitialResult = {
  identity: Identity | null;
  error: string;
};

let initialisation: Promise<InitialResult> | null = null;

async function initialiseAuth(): Promise<InitialResult> {
  let identity: Identity | null = null;
  let error = "";

  try {
    identity = await api<Identity>("/auth/me");
  } catch (caught) {
    if (!(caught instanceof ApiError && caught.status === 401)) {
      throw caught;
    }
  }

  const supabase = getSupabase();
  const intent = sessionStorage.getItem("knowsphere-google-intent");

  if (!supabase) {
    return { identity, error };
  }

  const result = await supabase.auth.getSession();

  if (result.error) {
    throw result.error;
  }

  if (result.data.session) {
    try {
      identity = await completeGoogleHandoff(
        identity,
        intent,
        result.data.session.access_token,
        {
          exchange: (token) =>
            api<Identity>("/auth/supabase", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ access_token: token }),
            }),

          link: (localIdentity, token) =>
            api(
              "/auth/supabase/link",
              {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ access_token: token }),
              },
              localIdentity,
            ),
        },
      );
    } catch (caught) {
      error =
        caught instanceof Error
          ? caught.message
          : "Google sign-in failed.";
    } finally {
      sessionStorage.removeItem("knowsphere-google-intent");
      await supabase.auth.signOut({ scope: "local" });
    }
  } else if (intent) {
    sessionStorage.removeItem("knowsphere-google-intent");
    error = "Google sign-in did not complete. Please try again.";
  }

  return { identity, error };
}

function initialiseOnce() {
  if (!initialisation) {
    initialisation = initialiseAuth().finally(() => {
      initialisation = null;
    });
  }

  return initialisation;
}

const googleEnabled = Boolean(
  process.env.NEXT_PUBLIC_SUPABASE_URL &&
    process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY,
);

export function LoginController() {
  const router = useRouter();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;

    initialiseOnce()
      .then((result) => {
        if (!active) return;

        if (result.error) setError(result.error);

        if (result.identity) {
          router.replace("/workspaces");
        } else {
          setLoading(false);
        }
      })
      .catch((caught) => {
        if (!active) return;

        setError(
          caught instanceof Error
            ? caught.message
            : "Could not connect to the backend.",
        );
        setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [router]);

  async function signIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");

    try {
      await api<Identity>("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });

      setPassword("");
      router.replace("/workspaces");
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Could not sign in.",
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
    setNotice("");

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

  if (loading) {
    return <main style={{ padding: 32 }}>Loading…</main>;
  }

  return (
    <LoginScreen
      email={email}
      password={password}
      busy={busy}
      error={error}
      notice={notice}
      googleEnabled={googleEnabled}
      onEmailChange={setEmail}
      onPasswordChange={setPassword}
      onSubmit={signIn}
      onGoogle={() => void signInWithGoogle()}
      onForgot={() => router.push("/forgot-password")}
      onRegister={() => router.push("/register")}
    />
  );
}