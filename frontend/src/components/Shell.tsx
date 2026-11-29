import { useEffect, useState, useRef } from "react";
import { Link, Outlet, useNavigate, useLocation } from "react-router-dom";
import { useInfiniteQuery, useMutation, useQuery } from "@tanstack/react-query";
import {
  Activity,
  Plus,
  BookOpen,
  Settings,
  Menu,
  Search,
  MoreHorizontal,
} from "lucide-react";
import { api, type Schema } from "../api/services";
import { mockMode, request } from "../api/client";
import { useUI } from "../stores/ui";
import { client } from "../app/query";
import { Button, ErrorBox, Modal, Field, Loading } from "../components/ui";
export function historyGroup(date: string, now = new Date()) {
  const day = new Date(
    now.getFullYear(),
    now.getMonth(),
    now.getDate(),
  ).getTime();
  const d = new Date(date);
  const stamp = new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((day - stamp) / 86400000);
  return days === 0
    ? "Today"
    : days === 1
      ? "Yesterday"
      : days < 7
        ? "Previous 7 Days"
        : "Older";
}
export function Shell() {
  const ui = useUI();
  const sidebarRef = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!ui.sidebar || window.innerWidth > 760) return;
    const previous = document.activeElement as HTMLElement | null;
    const elements = () =>
      Array.from(
        sidebarRef.current?.querySelectorAll<HTMLElement>(
          "a[href],button:not(:disabled),input",
        ) || [],
      );
    elements()[0]?.focus();
    const keyboard = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        ui.toggle();
        return;
      }
      if (event.key !== "Tab") return;
      const list = elements();
      const first = list[0];
      const last = list.at(-1);
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    };
    document.addEventListener("keydown", keyboard);
    return () => {
      document.removeEventListener("keydown", keyboard);
      previous?.focus();
    };
  }, [ui.sidebar, ui.toggle]);
  const location = useLocation();
  const navigate = useNavigate();
  const me = useQuery({ queryKey: ["me"], queryFn: api.me });
  const history = useInfiniteQuery({
    queryKey: ["conversations"],
    queryFn: ({ pageParam }) => api.conversations(pageParam),
    initialPageParam: 0,
    getNextPageParam: (p, all) =>
      all.reduce((n, x) => n + x.items.length, 0) < p.total
        ? p.offset + p.limit
        : undefined,
  });
  const [search, setSearch] = useState("");
  const [edit, setEdit] = useState<Schema<"ConversationOut">>();
  const [title, setTitle] = useState("");
  const change = useMutation({
    mutationFn: ({ id, remove }: { id: string; remove?: boolean }) =>
      request(
        `/conversations/${id}`,
        remove ? "DELETE" : "PATCH",
        remove ? undefined : { title },
      ),
    onSuccess: (_, v) => {
      client.invalidateQueries({ queryKey: ["conversations"] });
      client.invalidateQueries({ queryKey: ["conversation", v.id] });
      if (v.remove) {
        useUI.getState().setDraft(v.id, { text: "", uploads: [] });
        if (location.pathname.includes(v.id)) navigate("/app");
      }
      setEdit(undefined);
    },
  });
  useEffect(() => {
    if (window.innerWidth <= 760 && useUI.getState().sidebar)
      useUI.getState().toggle();
  }, [location.pathname]);
  const items =
    history.data?.pages
      .flatMap((p) => p.items)
      .filter((c) => c.title.toLowerCase().includes(search.toLowerCase())) ||
    [];
  return (
    <div className="shell">
      {ui.sidebar && (
        <button
          className="drawer-backdrop"
          aria-label="Close navigation"
          onClick={ui.toggle}
        />
      )}
      <aside
        ref={sidebarRef}
        aria-label="Workspace navigation"
        className={ui.sidebar ? "open" : ""}
      >
        <Link className="brand" to="/app">
          <Activity /> IncidentPilot <small>AI</small>
        </Link>
        <Link className="new" to="/app">
          <Plus size={18} /> New investigation
        </Link>
        <label className="search-input">
          <Search size={15} />
          <input
            aria-label="Search history"
            placeholder="Search investigations"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
        <nav className="history">
          {history.isPending && <Loading />}
          {["Today", "Yesterday", "Previous 7 Days", "Older"].map((group) => {
            const rows = items.filter(
              (c) => historyGroup(c.updated_at) === group,
            );
            return rows.length ? (
              <div key={group}>
                <small className="label">{group}</small>
                {rows.map((c) => (
                  <div
                    className={
                      "history-row " +
                      (location.pathname.endsWith(c.id) ? "active" : "")
                    }
                    key={c.id}
                  >
                    <Link title={c.title} to={"/app/chat/" + c.id}>
                      {c.title}
                    </Link>
                    <Button
                      variant="ghost"
                      aria-label={"Manage " + c.title}
                      onClick={() => {
                        setEdit(c);
                        setTitle(c.title);
                      }}
                    >
                      <MoreHorizontal size={15} />
                    </Button>
                  </div>
                ))}
              </div>
            ) : null;
          })}
          {!history.isPending && !items.length && (
            <p className="muted small">Your investigations will appear here.</p>
          )}
          {history.hasNextPage && (
            <Button
              disabled={history.isFetchingNextPage}
              onClick={() => history.fetchNextPage()}
            >
              Load more history
            </Button>
          )}
          <ErrorBox error={history.error} retry={() => history.refetch()} />
        </nav>
        <footer>
          <Link to="/app/knowledge-base">
            <BookOpen size={17} />
            Knowledge base
          </Link>
          <Link to="/app/settings/general">
            <Settings size={17} />
            Settings
          </Link>
          <div className="profile">
            <span className="avatar">
              {me.data?.avatar_url ? (
                <img
                  src={me.data.avatar_url}
                  alt=""
                  referrerPolicy="no-referrer"
                />
              ) : (
                (me.data?.display_name || me.data?.email || "U")
                  .slice(0, 1)
                  .toUpperCase()
              )}
            </span>
            <div>
              {me.data?.display_name || "Your workspace"}
              <small>{me.data?.email}</small>
            </div>
          </div>
        </footer>
      </aside>
      <main>
        {mockMode && (
          <div className="mock-banner">
            DEVELOPMENT DEMO · Synthetic data, no real investigations or
            deliveries
          </div>
        )}
        <header>
          <Button
            variant="ghost"
            aria-label="Toggle sidebar"
            onClick={ui.toggle}
          >
            <Menu size={18} />
          </Button>
          <span>Incident workspace</span>
          <small>Evidence before action</small>
        </header>
        <ErrorBox error={me.error} />
        <Outlet />
      </main>
      <Modal
        open={!!edit}
        onOpenChange={() => setEdit(undefined)}
        title="Manage investigation"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (edit) change.mutate({ id: edit.id });
          }}
        >
          <Field label="Conversation title">
            <input
              required
              maxLength={255}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </Field>
          <ErrorBox error={change.error} />
          <div className="row">
            <Button
              variant="primary"
              disabled={change.isPending || !title.trim()}
            >
              Save title
            </Button>
            <Button
              type="button"
              variant="danger"
              disabled={change.isPending}
              onClick={() => {
                if (
                  edit &&
                  confirm(
                    "Delete this conversation and all its messages, attachments, and investigations?",
                  )
                )
                  change.mutate({ id: edit.id, remove: true });
              }}
            >
              Delete conversation
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
