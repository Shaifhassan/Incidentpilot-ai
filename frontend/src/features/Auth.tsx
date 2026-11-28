import { useEffect, useState, lazy, Suspense } from "react";
import { Navigate, Outlet, useNavigate, Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Activity, Github } from "lucide-react";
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
          {provider === "github" && <Github size={17} />}Continue with{" "}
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
