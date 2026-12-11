import React, { useState } from "react";
export type Row = Record<string, any>;
export type Context = {
  s: Row;
  go: (page: string) => void;
  run: (fn: () => Promise<unknown>) => Promise<boolean>;
  modal: (node: React.ReactNode) => void;
  close: () => void;
};
export const pages = [
  "Dashboard",
  "Problems",
  "The Gym",
  "Revision",
  "Analytics",
  "Collections",
  "DSA Stash",
  "Local inbox",
  "Activity",
  "Settings",
];
export const shortcuts = ["d", "p", "g", "r", "a", "c", "", "", "", "s"];
export const platforms = ["LeetCode", "Codeforces", "AtCoder"];
export const statuses = [
  "Unknown",
  "Discovered",
  "Unattempted",
  "Attempted",
  "Implemented",
  "Tested",
  "Solved",
  "Needs revision",
];
export const results = [
  "Independent",
  "With hints",
  "With editorial",
  "Partial",
  "Failed",
  "Abandoned",
  "Unknown",
];
export const colors = ["mauve", "green", "peach", "blue"];
const paths: Record<string, string> = {
  Dashboard: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  Problems: "m8 6-6 6 6 6 m8-12 6 6-6 6 m-3-15-3 18",
  "The Gym":
    "m3 8 5-5 3 3-5 5z m10 10 5-5 3 3-5 5z M8 8l8 8 M2 5l3-3 M19 22l3-3",
  Revision: "M4 9a8 8 0 1 1 0 7 M4 3v6h6 M12 7v6l3 2",
  Analytics: "M3 3v18h18 M6 16l5-6 4 3 6-8",
  Collections: "M2 6h8l2 3h10v11H2z",
  "DSA Stash": "m3 7 9-5 9 5-9 5z m0 5 9 5 9-5 m-18 5 9 5 9-5",
  "Local inbox": "M3 4h18v16H3z m4 4 4 4-4 4 m7 0h4",
  Activity: "M2 12h5l3-8 4 16 3-8h5",
  Settings: "M3 6h6m4 0h8 M3 12h12m4 0h2 M3 18h2m4 0h12 M9 3v6 M15 9v6 M5 15v6",
  sync: "M3 10a9 9 0 0 1 15-5l3 3 M21 3v5h-5 M21 14a9 9 0 0 1-15 5l-3-3 M3 21v-5h5",
  solved: "m3 12 5 5L20 5",
  clock: "M12 2a10 10 0 1 0 .01 0 M12 6v6l4 2",
  flame:
    "M13 2c3 6-2 7 0 10 2-1 3-3 3-5 8 9 2 15-4 15S2 16 5 10c1 3 2 4 3 4-2-5 2-8 5-12z",
  search: "m16 16 6 6 M10 2a8 8 0 1 0 .1 0",
  terminal: "m3 5 7 7-7 7 m10-1h8",
  arrow: "M4 12h15 m-6-6 6 6-6 6",
  branch: "M6 4v16 M6 14c8 0 11-2 11-10",
  database:
    "M3 5c0-4 18-4 18 0s-18 4-18 0v14c0 4 18 4 18 0V5 M3 12c0 4 18 4 18 0",
  mountain: "m1 20 10-17 5 9 2-3 6 11H1z m6-8 4 2 2-3",
};
export function Icon({ name, size = 16 }: { name: string; size?: number }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.65"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={paths[name] || paths.terminal} />
    </svg>
  );
}
export async function api(path: string, method = "GET", body?: unknown) {
  const r = await fetch("/api/" + path, {
    method,
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await r.json();
  if (!r.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : JSON.stringify(data.detail),
    );
  return data;
}
export function Panel({
  title,
  icon,
  action,
  children,
}: {
  title: string;
  icon: string;
  action?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className="panel">
      <header>
        <span>
          <Icon name={icon} />
          {title}
        </span>
        {action}
      </header>
      {children}
    </section>
  );
}
export function Empty({ children }: { children: React.ReactNode }) {
  return <p className="empty">{children}</p>;
}
export type Field = {
  key: string;
  label?: string;
  options?: string[];
  type?: string;
  value?: any;
  required?: boolean;
  min?: number;
  max?: number;
};
export function Form({
  title,
  fields,
  submit,
  button = "Save",
}: {
  title?: string;
  fields: Field[];
  submit: (values: Row) => unknown;
  button?: string;
}) {
  const [busy, set] = useState(false);
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        if (busy) return;
        set(true);
        try {
          await submit(Object.fromEntries(new FormData(e.currentTarget)));
        } finally {
          set(false);
        }
      }}
    >
      {title && <h2>{title}</h2>}
      <div className="formgrid">
        {fields.map((f) => (
          <label key={f.key}>
            {f.label || f.key.replaceAll("_", " ")}
            {f.options ? (
              <select name={f.key} defaultValue={f.value}>
                {f.options.map((o) => (
                  <option key={o}>{o}</option>
                ))}
              </select>
            ) : f.type === "textarea" ? (
              <textarea name={f.key} defaultValue={f.value} />
            ) : (
              <input
                type={f.type || "text"}
                name={f.key}
                defaultValue={f.value}
                required={f.required}
                min={f.min}
                max={f.max}
              />
            )}
          </label>
        ))}
      </div>
      <button className="primary" disabled={busy}>
        {busy ? "Saving…" : button}
      </button>
    </form>
  );
}
export const fmt = (t: number) => new Date(t * 1000).toLocaleString();
export function editor(
  c: Context,
  title: string,
  fields: Field[],
  action: (v: Row) => Promise<unknown>,
  button?: string,
) {
  c.modal(
    <Form
      title={title}
      fields={fields}
      button={button}
      submit={async (v) => {
        if (await c.run(() => action(v))) c.close();
      }}
    />,
  );
}
export function finishAttempt(c: Context, id: number, hints = true) {
  editor(
    c,
    "Record attempt",
    [
      {
        key: "result",
        options: hints
          ? results
          : results.filter(
              (x) => !["With hints", "With editorial"].includes(x),
            ),
      },
      { key: "confidence", type: "number", min: 1, max: 5 },
      { key: "language" },
      { key: "approach", type: "textarea" },
      { key: "time_complexity" },
      { key: "space_complexity" },
      { key: "notes", type: "textarea" },
    ],
    (v) =>
      api("attempts/" + id, "PUT", {
        ...v,
        confidence: Number(v.confidence) || null,
      }),
    "Finish attempt",
  );
}
