import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { Context, Row, api, Icon, pages, shortcuts, platforms } from "./ui";
import { Dashboard } from "./dashboard";
import { Problems, Local, Collections } from "./library";
import { Training } from "./training";
import { Evidence, Activity } from "./evidence";
import { Settings } from "./settings";
import "./style.css";
const descriptions = [
  "Your training activity, performance, and workspace at a glance.",
  "Search problems, review submissions, and record attempts.",
  "Build and compete in a personal programming contest.",
  "Reattempt problems and measure independent recall.",
  "Compare measured performance across training periods.",
  "Organize source problems and import revision sheets.",
  "Review approaches, invariants, and reattempt objectives.",
  "Classify source files discovered in your workspaces.",
  "Inspect the chronological training and synchronization log.",
  "Configure your local training environment.",
];
function pageHash() {
  const hash = decodeURIComponent(location.hash.slice(1));
  return pages.includes(hash) ? hash : "Dashboard";
}
function App() {
  const [s, set] = useState<Row | null>(null),
    [page, change] = useState(pageHash),
    [node, modal] = useState<React.ReactNode>(null),
    [palette, pal] = useState(false),
    [query, search] = useState(""),
    [error, err] = useState(""),
    [tabs, tab] = useState<string[]>(["Dashboard"]),
    [side, menu] = useState(false),
    [now, tick] = useState(Date.now());
  const dialog = useRef<HTMLDialogElement>(null),
    serial = useRef(0);
  const navKeys: string[] = s?.prefs.navigation?.split(",") || shortcuts;
  const previousActive = useRef<number | undefined>(undefined);
  useEffect(() => {
    if (!s) return;
    const previous = s.contests.find(
      (c: Row) => c.id === previousActive.current,
    );
    if (
      previous &&
      previous.state !== "Active" &&
      s.prefs.notifications === "On" &&
      "Notification" in window &&
      Notification.permission === "granted"
    )
      new Notification("Ascend · contest ended", { body: previous.name });
    previousActive.current = s.contests.find(
      (c: Row) => c.state === "Active",
    )?.id;
  }, [s]);
  const refresh = async () => {
    let id = ++serial.current;
    const d = await api("state");
    if (id === serial.current) set(d);
  };
  const run = async (fn: () => Promise<unknown>) => {
    try {
      await fn();
      await refresh();
      return true;
    } catch (e) {
      err((e as Error).message);
      return false;
    }
  };
  const close = () => {
    modal(null);
    pal(false);
    search("");
  };
  const go = (p: string) => {
    location.hash = encodeURIComponent(p);
    change(p);
    tab((t) => (t.includes(p) ? t : [...t.slice(-4), p]));
    menu(false);
    close();
  };
  useEffect(() => {
    const load = () => refresh().catch((e) => err(e.message));
    load();
    const stream = new EventSource("/api/stream");
    stream.onmessage = load;
    let poll = setInterval(load, 60000),
      timer = setInterval(() => tick(Date.now()), 1000);
    const hash = () => {
      change(pageHash());
      close();
    };
    window.addEventListener("hashchange", hash);
    return () => {
      stream.close();
      clearInterval(poll);
      clearInterval(timer);
      window.removeEventListener("hashchange", hash);
    };
  }, []);
  useEffect(() => {
    let d = dialog.current;
    if ((node || palette) && !d?.open) d?.showModal();
    if (!node && !palette) d?.close();
  }, [node, palette]);
  useEffect(() => {
    document.documentElement.dataset.theme = s?.prefs.theme || "Mocha";
    document.documentElement.style.fontSize = (s?.prefs.font || 13) + "px";
  }, [s?.prefs.theme, s?.prefs.font]);
  useEffect(() => {
    let last = 0;
    function key(e: KeyboardEvent) {
      const target = e.target as HTMLElement;
      if (
        target.closest("input,textarea,select,[contenteditable=true]") ||
        s?.prefs.keys === "Disabled"
      )
        return;
      if ((e.ctrlKey && e.key === "k") || e.key === "/") {
        e.preventDefault();
        modal(null);
        pal(true);
        return;
      }
      if (node || palette || e.altKey || e.metaKey || e.ctrlKey) return;
      let items = Array.from(
        document.querySelectorAll<HTMLElement>(
          "main button,main select,main input,main a[href]",
        ),
      );
      let i = items.indexOf(target);
      if (Date.now() - last < 850 && navKeys.includes(e.key)) {
        if (e.key === "g" && i >= 0) items[0]?.focus();
        else go(pages[navKeys.indexOf(e.key)]);
        last = 0;
        return;
      }
      if (e.key === "g") last = Date.now();
      if (e.key === "G") items.at(-1)?.focus();
      if (["j", "k"].includes(e.key)) {
        e.preventDefault();
        items[
          Math.max(0, Math.min(items.length - 1, i + (e.key === "j" ? 1 : -1)))
        ]?.focus();
      }
      if (["h", "l"].includes(e.key)) {
        let panels = Array.from(document.querySelectorAll("main section"));
        panels[
          Math.max(
            0,
            Math.min(
              panels.length - 1,
              panels.indexOf(target.closest("section")!) +
                (e.key === "l" ? 1 : -1),
            ),
          )
        ]
          ?.querySelector<HTMLElement>("button,input,select,a")
          ?.focus();
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [node, palette, s?.prefs.keys, s?.prefs.navigation]);
  const c: Context = { s: s || {}, go, run, modal, close };
  const nav = (p: string) => (
    <button
      key={p}
      className={"nav " + (p === page ? "selected" : "")}
      onClick={() => go(p)}
    >
      <Icon name={p} />
      <span>{p}</span>
      {navKeys[pages.indexOf(p)] && <kbd>g {navKeys[pages.indexOf(p)]}</kbd>}
    </button>
  );
  const watcher = s?.workspaces.some((r: Row) => r.state === "Watching");
  const accounts = s?.accounts.filter((a: Row) => a.enabled) || [];
  const sync = () =>
    accounts.length
      ? run(async () => {
          for (const a of accounts)
            await api("accounts/" + a.id + "/sync", "POST");
        })
      : go("Settings");
  return (
    <div className="shell">
      <header className="top">
        <button className="brand" onClick={() => go("Dashboard")}>
          <Icon name="mountain" size={31} /> ASCEND
        </button>
        <span className="buffer">
          workspace <i>/</i> <b>personal</b>
        </span>
        <button className="command" onClick={() => pal(true)}>
          <Icon name="search" /> Command palette <kbd>Ctrl K</kbd>
        </button>
        <button className="mobile" onClick={() => menu(!side)}>
          Menu
        </button>
      </header>
      <aside className={side ? "shown" : ""}>
        <div className="sidetitle">
          EXPLORER <span>⌄</span>
        </div>
        <label>WORKSPACE</label>
        {pages.slice(0, 7).map(nav)}
        <label>DATA SOURCES</label>
        {platforms.map((p) => (
          <button className="platform" key={p} onClick={() => go("Settings")}>
            <i
              className={
                accounts.some((a: Row) => a.platform === p) ? "on" : ""
              }
            />
            {p}
          </button>
        ))}
        {nav("Local inbox")}
        <label>SYSTEM</label>
        {nav("Activity")}
        {nav("Settings")}
        <div className="sidebottom">
          <Icon name="database" />
          <div>
            Local storage<small>ascend.db</small>
          </div>
        </div>
      </aside>
      <div className="work">
        <div className="tabs">
          {(tabs.includes(page) ? tabs : [...tabs, page]).map((p) => (
            <button
              key={p}
              onClick={() => go(p)}
              className={p === page ? "current" : ""}
            >
              <Icon name={p} />
              {p.toLowerCase().replace(" ", "_")}.asc
            </button>
          ))}
        </div>
        <main>
          <div className="crumb">
            workspace <i>/</i> <b>{page.toLowerCase()}</b>
          </div>
          <div className="pagehead">
            <div>
              <h1>{page === "Dashboard" ? "Training dashboard" : page}</h1>
              <p>{descriptions[pages.indexOf(page)]}</p>
            </div>
            {page === "Dashboard" && (
              <button onClick={sync}>
                <Icon name="sync" />
                {accounts.length ? "Sync now" : "Connect platform"}
              </button>
            )}
          </div>
          {!s ? (
            <p>Opening local database…</p>
          ) : page === "Dashboard" ? (
            <Dashboard {...c} />
          ) : page === "Problems" || page === "DSA Stash" ? (
            <Problems {...c} stashOnly={page === "DSA Stash"} />
          ) : page === "Collections" ? (
            <Collections {...c} />
          ) : page === "Local inbox" ? (
            <Local {...c} />
          ) : page === "The Gym" || page === "Revision" ? (
            <Training key={page} {...c} revision={page === "Revision"} />
          ) : page === "Settings" ? (
            <Settings {...c} />
          ) : page === "Activity" ? (
            <Activity {...c} />
          ) : (
            <Evidence {...c} />
          )}
        </main>
      </div>
      <footer>
        <b>◆ NORMAL</b>
        <span>
          <Icon name="branch" /> personal
        </span>
        <span>
          <i className={watcher ? "on" : ""} /> watcher{" "}
          {watcher ? "on" : s?.workspaces[0]?.state || "idle"}
        </span>
        <span className="footright">{s?.prefs.theme || "Mocha"}</span>
        <span>UTF-8</span>
        <span>{new Date(now).toLocaleTimeString("en-GB")}</span>
      </footer>
      <dialog
        ref={dialog}
        onCancel={close}
        onClick={(e) => {
          if (e.target === dialog.current) close();
        }}
      >
        <div className="dialogbody">
          {error && (
            <p role="alert" className="inlineerror">
              {error}
              <button onClick={() => err("")}>Dismiss</button>
            </p>
          )}
          <button className="x" aria-label="Close dialog" onClick={close}>
            ×
          </button>
          {palette ? (
            <>
              <h2>Command palette</h2>
              <input
                autoFocus
                value={query}
                onChange={(e) => search(e.target.value)}
                placeholder="Find a command…"
              />
              {pages
                .filter((p) => p.toLowerCase().includes(query.toLowerCase()))
                .map(nav)}
              <small>
                j / k · move focus　 h / l · panels　 gg / G · first / last　
                Esc · close
              </small>
            </>
          ) : (
            node
          )}
        </div>
      </dialog>
      {error && !node && !palette && (
        <div role="alert" className="error">
          {error}
          <button onClick={() => err("")}>Dismiss</button>
        </div>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
