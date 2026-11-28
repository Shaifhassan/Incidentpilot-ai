import { useEffect, useState, lazy, Suspense } from "react";
import { Navigate, Outlet, useNavigate, Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Activity } from "lucide-react";
import { auth, mockMode } from "../api/client";
import { api } from "../api/services";
import { client } from "../app/query";
import { useUI } from "../stores/ui";
import { Button, ErrorBox, Loading } from "../components/ui";
const KeySettings = lazy(() =>
  import("./Settings").then((m) => ({ default: m.KeySettings })),
);
const ModelSettings = lazy(() =>
  import("./Settings").then((m) => ({ default: m.ModelSettings })),
);
function GoogleIcon({ size = 18 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" aria-hidden="true">
      <path
        fill="#EA4335"
        d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"
      />
      <path
        fill="#4285F4"
        d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"
      />
      <path
        fill="#FBBC05"
        d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"
      />
      <path
        fill="#34A853"
        d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"
      />
    </svg>
  );
}
function GithubIcon({ size = 18 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="currentColor"
      aria-hidden="true"
    >
      <path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27s1.36.09 2 .27c1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z" />
    </svg>
  );
}
export function Login() {
  const session = auth.useSession();
  const [error, setError] = useState<unknown>();
  const [pending, setPending] = useState(false);
  if (session.data) return <Navigate to="/auth/callback" replace />;
  return (
    <div className="login">
      <div className="mark">
        <Activity size={36} />
      </div>
      <p className="eyebrow">INCIDENTPILOT AI</p>
      <h1>
        Clarity when
        <br />
        systems go sideways.
      </h1>
      <p>
        Your intelligent incident response team.
        <br />
        Investigate with evidence. Recover with confidence.
      </p>
      {(["google", "github"] as const).map((provider) => (
        <Button
          key={provider}
          disabled={pending}
          onClick={async () => {
            setPending(true);
            setError(undefined);
            try {
              const r = await auth.signIn.social({
                provider,
                callbackURL: location.origin + import.meta.env.BASE_URL + "auth/callback",
                errorCallbackURL: location.origin + import.meta.env.BASE_URL + "login",
              });
              if (r.error) throw new Error(r.error.message || "Sign-in failed");
            } catch (e) {
              setError(e);
            } finally {
              setPending(false);
            }
          }}
        >
          {provider === "google" ? <GoogleIcon /> : <GithubIcon />}Continue with{" "}
          {provider === "google" ? "Google" : "GitHub"}
        </Button>
      ))}
      <ErrorBox error={error || session.error} />
      {mockMode && (
        <p className="mock-banner">Development demo · synthetic data</p>
      )}
      <small>Bring your own OpenRouter key. You stay in control.</small>
    </div>
  );
}
export function Protected() {
  const session = auth.useSession();
  const navigate = useNavigate();
  const [account, setAccount] = useState<string | null>(null);
  const [expired, setExpired] = useState(false);
  // Synchronize identity before parallel feature queries can create the same user.
  const profile = useQuery({
    queryKey: ["me"],
    queryFn: api.me,
    enabled: !!session.data && account === session.data.user.id && !expired,
  });
  useEffect(() => {
    const id = session.data?.user.id || null;
    if (account !== id) {
      void client.cancelQueries();
      client.clear();
      useUI.getState().clear();
      setAccount(id);
    }
  }, [session.data?.user.id, account]);
  useEffect(() => {
    const handler = () => {
      setExpired(true);
      void client.cancelQueries();
      client.clear();
      useUI.getState().clear();
    };
    window.addEventListener("session-expired", handler);
    return () => window.removeEventListener("session-expired", handler);
  }, []);
  if (session.isPending)
    return (
      <div className="login">
        <Loading />
      </div>
    );
  if (session.error)
    return (
      <div className="login">
        <ErrorBox error={session.error} />
        <Button onClick={() => session.refetch()}>Retry session</Button>
      </div>
    );
  if (!session.data || expired)
    return (
      <div className="login">
        <p>
          {expired
            ? "Your session expired. Please sign in again."
            : "Sign in to continue."}
        </p>
        <Button
          onClick={async () => {
            if (expired) await auth.signOut();
            navigate("/login", { replace: true });
          }}
        >
          Go to sign in
        </Button>
      </div>
    );
  if (account !== session.data.user.id) return <Loading />;
  if (profile.error)
    return (
      <div className="login">
        <ErrorBox error={profile.error} retry={() => profile.refetch()} />
      </div>
    );
  if (!profile.data) return <Loading />;
  return <Outlet key={account} />;
}
export function AuthCallback() {
  const profile = useQuery({ queryKey: ["me"], queryFn: api.me });
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  if (profile.error || settings.error)
    return (
      <div className="login">
        <ErrorBox
          error={profile.error || settings.error}
          retry={() => {
            profile.refetch();
            settings.refetch();
          }}
        />
        <Link to="/app">Browse workspace</Link>
      </div>
    );
  if (!profile.data || !settings.data) return <Loading />;
  return (
    <Navigate
      to={
        settings.data.openrouter_key.configured && settings.data.default_model
          ? "/app"
          : "/onboarding"
      }
      replace
    />
  );
}
export function Onboarding() {
  const [step, setStep] = useState(0);
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  return (
    <div className="onboarding">
      <Link className="brand" to="/app">
        <Activity /> IncidentPilot AI
      </Link>
      <p className="eyebrow">GET STARTED · {step + 1} / 3</p>
      {step === 0 ? (
        <>
          <h1>Your incident response team is ready.</h1>
          <p>
            Connect your OpenRouter account, choose a model, and start
            investigating. Your logs go to the backend for processing; recovery
            commands always require your approval.
          </p>
          <Button variant="primary" onClick={() => setStep(1)}>
            Connect OpenRouter
          </Button>
        </>
      ) : step === 1 ? (
        <>
          <Suspense fallback={<Loading />}>
            <KeySettings />
          </Suspense>
          <Button
            variant="primary"
            disabled={!settings.data?.openrouter_key.configured}
            onClick={() => setStep(2)}
          >
            Choose default model
          </Button>
        </>
      ) : (
        <>
          <Suspense fallback={<Loading />}>
            <ModelSettings onboarding />
          </Suspense>
          <Link className="button primary" to="/app">
            Start investigating
          </Link>
        </>
      )}
      <p>
        <Link to="/app">Skip setup and browse</Link>
      </p>
    </div>
  );
}
