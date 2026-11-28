import { useEffect, Component, lazy, Suspense, type ReactNode } from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { QueryClientProvider } from "@tanstack/react-query";
import { client } from "./query";
import { useUI } from "../stores/ui";
import { Login, Protected, AuthCallback, Onboarding } from "../features/Auth";
import { Shell } from "../components/Shell";
const Chat = lazy(() =>
  import("../features/Chat").then((m) => ({ default: m.Chat })),
);
const Knowledge = lazy(() =>
  import("../features/Knowledge").then((m) => ({ default: m.Knowledge })),
);
const Settings = lazy(() =>
  import("../features/Settings").then((m) => ({ default: m.Settings })),
);
class Boundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? (
      <div className="login">
        <h1>Something went wrong</h1>
        <p>Reload the application to recover.</p>
        <button onClick={() => location.reload()}>Reload</button>
      </div>
    ) : (
      this.props.children
    );
  }
}
export function App() {
  const theme = useUI((s) => s.theme);
  useEffect(() => {
    document.documentElement.style.colorScheme =
      theme === "system" ? "light dark" : theme;
  }, [theme]);
  return (
    <Boundary>
      <QueryClientProvider client={client}>
        <BrowserRouter basename={import.meta.env.BASE_URL.replace(/\/$/, "")}>
          <Suspense
            fallback={
              <div role="status" className="skeleton">
                Loading workspace…
              </div>
            }
          >
            <Routes>
              <Route path="/login" element={<Login />} />
              <Route element={<Protected />}>
                <Route path="/auth/callback" element={<AuthCallback />} />
                <Route path="/onboarding" element={<Onboarding />} />
                <Route path="/app" element={<Shell />}>
                  <Route index element={<Chat />} />
                  <Route path="chat/:conversationId" element={<Chat />} />
                  <Route path="knowledge-base" element={<Knowledge />} />
                  <Route path="settings/:tab" element={<Settings />} />
                </Route>
              </Route>
              <Route path="*" element={<Navigate to="/app" replace />} />
            </Routes>
          </Suspense>
        </BrowserRouter>
      </QueryClientProvider>
    </Boundary>
  );
}
