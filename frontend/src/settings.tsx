import { Context, Form, Row, Panel, api, platforms, shortcuts } from "./ui";
export const themes = [
  "Mocha",
  "Macchiato",
  "Frappé",
  "Latte",
  "Tokyo Night",
  "Gruvbox",
  "Rose Pine",
  "Nord",
  "Kanagawa",
];
export function Settings(c: Context) {
  return (
    <div className="settinggrid">
      <Panel title="Workspace preferences" icon="Settings">
        <Form
          fields={[
            {
              key: "theme",
              options: themes,
              value: c.s.prefs.theme || "Mocha",
            },
            { key: "timezone", value: c.s.prefs.timezone || "Asia/Kolkata" },
            {
              key: "font",
              label: "Font size (px)",
              type: "number",
              min: 11,
              max: 20,
              value: c.s.prefs.font || 13,
            },
            {
              key: "minutes",
              label: "Default contest minutes",
              type: "number",
              min: 1,
              value: c.s.prefs.minutes || 90,
            },
            {
              key: "count",
              label: "Default problems",
              type: "number",
              min: 1,
              value: c.s.prefs.count || 4,
            },
            {
              key: "keys",
              label: "Keyboard shortcuts",
              options: ["Enabled", "Disabled"],
              value: c.s.prefs.keys,
            },
            {
              key: "navigation",
              label:
                "Navigation keys (Dashboard, Problems, Gym, Revision, Analytics, Collections, Stash, Inbox, Activity, Settings)",
              value: c.s.prefs.navigation ?? shortcuts.join(","),
            },
            {
              key: "default_mode",
              label: "Default Gym mode",
              options: [
                "Classic contest",
                "Blind revision",
                "Weakness training",
                "Unseen challenge",
                "Placement simulation",
                "Endurance training",
                "Custom contest",
              ],
              value: c.s.prefs.default_mode,
            },
            {
              key: "backup_days",
              label: "Backup interval in days (0 disables)",
              type: "number",
              min: 0,
              max: 365,
              value: c.s.prefs.backup_days || 0,
            },
            {
              key: "backup_keep",
              label: "Automatic backups to retain",
              type: "number",
              min: 1,
              max: 100,
              value: c.s.prefs.backup_keep || 7,
            },
            {
              key: "notifications",
              label: "Contest finish notification",
              options: ["Off", "On"],
              value: c.s.prefs.notifications || "Off",
            },
            ...[
              "age",
              "failure",
              "confidence",
              "time",
              "recall",
              "coverage",
              "difficulty",
            ].map((k) => ({
              key: k,
              label: k + " revision weight",
              type: "number",
              min: 0,
              max: 100,
              value: c.s.prefs.weights?.[k] ?? 1,
            })),
          ]}
          submit={(v) =>
            c.run(async () => {
              if (
                v.notifications === "On" &&
                (!("Notification" in window) ||
                  (await Notification.requestPermission()) !== "granted")
              )
                throw Error("Browser notification permission is required");
              await api("settings", "PUT", {
                ...v,
                weights: Object.fromEntries(
                  [
                    "age",
                    "failure",
                    "confidence",
                    "time",
                    "recall",
                    "coverage",
                    "difficulty",
                  ].map((k) => [k, +v[k]]),
                ),
              });
            })
          }
        />
      </Panel>
      <Panel title="Platform accounts" icon="sync">
        {c.s.accounts.map((a: Row) => (
          <div className="account" key={a.id}>
            <b>
              {a.platform} / {a.handle}
            </b>
            <small>
              {a.message} ·{" "}
              {a.last_success
                ? new Date(a.last_success * 1000).toLocaleString()
                : "Awaiting first sync"}
            </small>
            <label className="upload">
              Import submission JSON
              <input
                type="file"
                accept=".json"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f)
                    c.run(async () =>
                      api(
                        "history/" + a.id,
                        "POST",
                        JSON.parse(await f.text()),
                      ),
                    );
                }}
              />
            </label>
            {!!a.enabled &&
              ["sync", "full", "disconnect"].map((x) => (
                <button
                  key={x}
                  onClick={() =>
                    c.run(() => api("accounts/" + a.id + "/" + x, "POST"))
                  }
                >
                  {x}
                </button>
              ))}
          </div>
        ))}
        <Form
          fields={[
            { key: "platform", options: platforms },
            { key: "handle", label: "Username or profile URL", required: true },
            {
              key: "interval",
              label: "Polling interval (seconds)",
              type: "number",
              min: 60,
              value: 300,
            },
          ]}
          button="Connect / update"
          submit={(v) => c.run(() => api("accounts", "POST", v))}
        />
        <div className="limitations">
          {Object.entries(c.s.limits).map(([k, v]) => (
            <p key={k}>
              <b>{k}</b> · {String(v)}
            </p>
          ))}
        </div>
      </Panel>
      <Panel title="Filesystem watcher" icon="Local inbox">
        {c.s.workspaces.map((w: Row) => (
          <p className="account" key={w.id}>
            {w.path}
            <small>{w.state}</small>
          </p>
        ))}
        <Form
          fields={[
            {
              key: "path",
              label: "Directory path",
              value: c.s.workspaces[0]?.path || "~/Documents/DSA_in_cpp",
              required: true,
            },
            {
              key: "extensions",
              value:
                c.s.workspaces[0]?.extensions ||
                ".cpp,.cc,.cxx,.c,.java,.py,.js,.ts,.rs,.go",
            },
            {
              key: "filename_pattern",
              label: "Filename convention (e.g. solution_{title})",
              value: c.s.workspaces[0]?.filename_pattern,
            },
            {
              key: "exclusions",
              value:
                c.s.workspaces[0]?.exclusions ||
                ".git,node_modules,build,.venv,target",
            },
          ]}
          submit={(v) => c.run(() => api("workspaces", "POST", v))}
          button="Register / update directory"
        />
      </Panel>
      <Panel title="Backup & exports" icon="database">
        <div className="exports">
          <a href="/api/backup">Download SQLite backup ↓</a>
          {[
            "problems",
            "submissions",
            "attempts",
            "contests",
            "revision",
            "analytics",
            "events",
          ].map((k) => (
            <a key={k} href={"/api/export/" + k}>
              {k} · JSON ↓
            </a>
          ))}
        </div>
        <p className="empty">
          Restore offline with <code>./start.sh restore BACKUP.db</code>.
        </p>
      </Panel>
    </div>
  );
}
