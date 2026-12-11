import { useEffect, useState } from "react";
import {
  Context,
  Row,
  Panel,
  Empty,
  Form,
  api,
  editor,
  fmt,
  statuses,
  finishAttempt,
  platforms,
} from "./ui";
const problemFields = (p: Row = {}) => [
  { key: "title", value: p.title, required: true },
  ...(!p.id ? [{ key: "url", type: "url" }] : []),
  {
    key: "difficulty",
    options: ["", "Easy", "Medium", "Hard"],
    value: p.difficulty,
  },
  { key: "status", options: statuses, value: p.status },
  { key: "topics", value: p.topics },
  { key: "priority", type: "number", min: 1, max: 5, value: p.priority || 1 },
  {
    key: "statement",
    label: "Statement, constraints and examples",
    type: "textarea",
    value: p.statement,
  },
  { key: "notes", type: "textarea", value: p.notes },
];
export function newProblem(c: Context, file?: Row) {
  editor(
    c,
    "Create problem",
    problemFields(
      file
        ? {
            title: file.path
              .split("/")
              .pop()
              .replace(/\.[^.]+$/, ""),
          }
        : {},
    ),
    async (v) => {
      let id = await api("problems", "POST", v);
      if (file) await api("files/" + file.id + "?pid=" + id, "PUT");
    },
  );
}
function stashEdit(c: Context, p: Row, details: Row) {
  editor(
    c,
    "DSA Stash · " + p.title,
    [
      "Original approach",
      "Original time complexity",
      "Original space complexity",
      "Reason for failure",
      "Optimal approach",
      "Observations",
      "Key invariants",
      "Patterns learned",
      "Reattempt objectives",
      "Revision date",
    ].map((k) => ({
      key: k,
      type: k === "Revision date" ? "date" : "textarea",
      value: details[k],
    })),
    (v) =>
      api(
        "stash/" +
          p.id +
          (v["Revision date"]
            ? "?due=" + Date.parse(v["Revision date"]) / 1000
            : ""),
        "PUT",
        v,
      ),
  );
}
export async function showProblem(c: Context, p: Row) {
  await c.run(async () => {
    const d = await api("problems/" + p.id);
    const ongoing = c.s.open.find((a: Row) => a.problem_id === p.id);
    c.modal(
      <>
        <small className="eyebrow">
          {p.platform} / problem {p.id}
        </small>
        <h2>{p.title}</h2>
        <p>{[p.status, p.difficulty, p.topics].filter(Boolean).join(" · ")}</p>
        {p.url && (
          <a href={p.url} target="_blank" rel="noreferrer">
            Open original problem ↗
          </a>
        )}
        <pre>{p.statement}</pre>
        <p>{p.notes}</p>
        <div className="toolbar">
          <button
            className="primary"
            onClick={() =>
              ongoing
                ? finishAttempt(c, ongoing.id)
                : c.run(async () => {
                    await api("attempts/" + p.id, "POST");
                    c.close();
                  })
            }
          >
            {ongoing ? "Finish attempt" : "Start timer"}
          </button>
          <button
            onClick={() =>
              editor(c, "Edit problem", problemFields(p), (v) =>
                api("problems/" + p.id, "PATCH", v),
              )
            }
          >
            Edit
          </button>
          <button
            onClick={() =>
              stashEdit(c, p, JSON.parse(d.stash[0]?.details || "{}"))
            }
          >
            Stash notes
          </button>
        </div>
        <h3>Attempt timeline</h3>
        {d.attempts.map((a: Row) => (
          <p key={a.id}>
            {fmt(a.start)} · {a.result || "In progress"} ·{" "}
            {a.end ? Math.round(a.end - a.start) + "s" : "timer active"}
          </p>
        ))}
        {!d.attempts.length && <Empty>No timed attempts recorded.</Empty>}
        <h3>Judged submissions</h3>
        {d.submissions.map((a: Row) => (
          <p key={a.id}>
            {fmt(a.stamp)} · {a.verdict} · {a.language}
          </p>
        ))}
        <h3>Equivalent problems</h3>
        {d.equivalents.map((e: Row) => (
          <p key={e.left_id + "-" + e.right_id}>
            {
              c.s.problems.find(
                (x: Row) =>
                  x.id === (e.left_id === p.id ? e.right_id : e.left_id),
              )?.title
            }
          </p>
        ))}
        {c.s.problems.length > 1 && (
          <button
            onClick={() =>
              editor(
                c,
                "Link equivalent problem",
                [
                  {
                    key: "problem",
                    options: c.s.problems
                      .filter((x: Row) => x.id !== p.id)
                      .map((x: Row) => x.id + " · " + x.title),
                  },
                ],
                (v) =>
                  api("equivalence/" + p.id + "/" + parseInt(v.problem), "PUT"),
              )
            }
          >
            Link equivalent
          </button>
        )}
        <h3>Solution files</h3>
        {c.s.files
          .filter((f: Row) => f.problem_id === p.id)
          .map((f: Row) => (
            <div key={f.id}>{f.path}</div>
          ))}
      </>,
    );
  });
}
export function Problems(c: Context & { stashOnly?: boolean }) {
  const [q, setQ] = useState(""),
    [status, ss] = useState(""),
    [difficulty, sd] = useState(""),
    [platform, sp] = useState(""),
    [sort, order] = useState("id"),
    [collection, sc] = useState(""),
    [priority, spr] = useState("");
  const [hits, found] = useState<number[]>([]);
  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      if (q.trim())
        api("search?q=" + encodeURIComponent(q))
          .then((rows) => {
            if (active) found(rows.map((r: Row) => r.id));
          })
          .catch(() => {});
    }, 150);
    return () => {
      active = false;
      clearTimeout(timer);
      found([]);
    };
  }, [q]);
  const data = c.s.problems
    .filter(
      (p: Row) =>
        (!c.stashOnly || c.s.stash.some((r: Row) => r.problem_id === p.id)) &&
        (!status || p.status === status) &&
        (!difficulty || p.difficulty === difficulty) &&
        (!platform || p.platform === platform) &&
        (!priority || p.priority === +priority) &&
        (!collection ||
          c.s.members.some(
            (r: Row) =>
              r.collection_id === +collection && r.problem_id === p.id,
          )) &&
        (hits.includes(p.id) ||
          [p.title, p.notes, p.topics, p.statement, p.url]
            .join(" ")
            .toLowerCase()
            .includes(q.toLowerCase())),
    )
    .sort((a: Row, b: Row) => (b[sort] || 0) - (a[sort] || 0));
  return (
    <Panel
      icon="Problems"
      title={c.stashOnly ? "Saved approaches" : "Problem repository"}
      action={<button onClick={() => newProblem(c)}>+ Problem</button>}
    >
      <div className="toolbar">
        <input
          aria-label="Search repository"
          placeholder="Search title, topic or notes…"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        {[
          [status, ss, statuses, "Status"],
          [difficulty, sd, ["Easy", "Medium", "Hard"], "Difficulty"],
          [platform, sp, [...platforms, "Custom"], "Platform"],
          [priority, spr, ["1", "2", "3", "4", "5"], "Priority"],
        ].map(([v, fn, opts, label]: any) => (
          <select
            key={label}
            aria-label={label}
            value={v}
            onChange={(e) => fn(e.target.value)}
          >
            <option value="">{label}</option>
            {opts.map((x: string) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        ))}
        <select
          aria-label="Collection"
          value={collection}
          onChange={(e) => sc(e.target.value)}
        >
          <option value="">Collection</option>
          {c.s.collections.map((v: Row) => (
            <option value={v.id} key={v.id}>
              {v.name}
            </option>
          ))}
        </select>
        <select
          aria-label="Sort"
          value={sort}
          onChange={(e) => order(e.target.value)}
        >
          {[
            "id",
            "last_attempt",
            "duration",
            "attempt_count",
            "confidence",
          ].map((x) => (
            <option key={x} value={x}>
              {x === "id" ? "Newest" : x.replace("_", " ")}
            </option>
          ))}
        </select>
      </div>
      {data.map((p: Row) => (
        <button
          className="listrow"
          key={p.id}
          onClick={() => showProblem(c, p)}
        >
          <b>{p.title}</b>
          <span>
            {p.platform} · {p.status}
          </span>
        </button>
      ))}
      {!data.length && (
        <Empty>
          {c.stashOnly
            ? "Open a problem and save your approach in Stash notes."
            : "No matching problems. Add a problem, import a sheet or connect a platform."}
        </Empty>
      )}
    </Panel>
  );
}
export function Local(c: Context) {
  const [q, set] = useState(""),
    [scope, ss] = useState("Inbox");
  let files = c.s.files.filter(
    (f: Row) =>
      f.path.toLowerCase().includes(q.toLowerCase()) &&
      (scope === "All files" || (f.present && !f.ignored && !f.problem_id)),
  );
  function inspect(f: Row) {
    c.modal(
      <>
        <h2>{f.path.split("/").pop()}</h2>
        <p>{f.path}</p>
        <p>
          {f.language} · {f.present ? "On disk" : "Removed"} · {fmt(f.modified)}
        </p>
        <div className="toolbar">
          <button onClick={() => newProblem(c, f)}>Create problem</button>
          <button
            onClick={() =>
              c.run(async () => {
                await api("files/" + f.id + "?ignore=true", "PUT");
                c.close();
              })
            }
          >
            Ignore
          </button>
          {!!f.present && (
            <button
              onClick={() =>
                c.run(async () => {
                  const code = await api("files/" + f.id + "/source");
                  c.modal(
                    <>
                      <h2>{f.path}</h2>
                      <pre className="code">
                        {code
                          .split(
                            /(\b(?:int|class|return|const|public|void|def|for|while|if|else|include|using|namespace|import)\b)/g,
                          )
                          .map((t: string, i: number) => (
                            <span className={i % 2 ? "mauve" : ""} key={i}>
                              {t}
                            </span>
                          ))}
                      </pre>
                    </>,
                  );
                })
              }
            >
              View source
            </button>
          )}
        </div>
        {c.s.problems.length > 0 && (
          <Form
            fields={[
              {
                key: "problem",
                options: c.s.problems.map((p: Row) => p.id + " · " + p.title),
              },
            ]}
            button="Link problem"
            submit={(v) =>
              c.run(async () => {
                await api(
                  "files/" + f.id + "?pid=" + parseInt(v.problem),
                  "PUT",
                );
                c.close();
              })
            }
          />
        )}
      </>,
    );
  }
  return (
    <Panel title="Source files" icon="Local inbox">
      <div className="toolbar">
        <input
          placeholder="Filter paths…"
          value={q}
          onChange={(e) => set(e.target.value)}
        />
        <select value={scope} onChange={(e) => ss(e.target.value)}>
          <option>Inbox</option>
          <option>All files</option>
        </select>
        <small>{files.length} files</small>
      </div>
      {files.map((f: Row) => (
        <button className="listrow" key={f.id} onClick={() => inspect(f)}>
          <b>{f.path}</b>
          <span>{f.language}</span>
        </button>
      ))}
      {!files.length && <Empty>No matching local files.</Empty>}
    </Panel>
  );
}
function Importer(c: Context) {
  const [sheet, set] = useState<Row | null>(null);
  return (
    <>
      <h2>Import revision sheet</h2>
      <input
        type="file"
        accept=".csv,.json,.xlsx"
        onChange={(e) => {
          let f = e.target.files?.[0];
          if (f)
            c.run(async () => {
              const content = await new Promise<string>((resolve, reject) => {
                const reader = new FileReader();
                reader.onload = () =>
                  resolve(String(reader.result).split(",")[1]);
                reader.onerror = reject;
                reader.readAsDataURL(f);
              });
              const data = { filename: f.name, content };
              set({ ...data, ...(await api("sheets/preview", "POST", data)) });
            });
        }}
      />
      {sheet && (
        <>
          <p>{sheet.count} rows · map source columns</p>
          <Form
            key={sheet.filename}
            fields={[
              {
                key: "name",
                label: "Collection name",
                value: sheet.filename.split(".")[0],
                required: true,
              },
              ...[
                "title",
                "url",
                "difficulty",
                "topics",
                "subtopic",
                "priority",
                "status",
                "notes",
                "statement",
              ].map((k) => ({
                key: k,
                options: ["", ...sheet.columns],
                value:
                  sheet.columns.find((v: string) => v.toLowerCase() === k) ||
                  "",
              })),
            ]}
            button="Import collection"
            submit={(v) =>
              c.run(async () => {
                const { name, ...mapping } = v;
                await api("sheets/import", "POST", { ...sheet, name, mapping });
                c.close();
              })
            }
          />
        </>
      )}
    </>
  );
}
export function Collections(c: Context) {
  const [chosen, select] = useState(0);
  const group = c.s.collections.find((x: Row) => x.id === chosen);
  const fields = (g: Row = {}) =>
    ["name", "notes", "tags", "preferences"].map((k) => ({
      key: k,
      value: g[k] || (k === "preferences" ? "{}" : ""),
      required: k === "name",
    }));
  return (
    <>
      <div className="toolbar">
        <button
          className="primary"
          onClick={() =>
            editor(c, "New collection", fields(), (v) =>
              api("collections", "POST", v),
            )
          }
        >
          + Collection
        </button>
        <button onClick={() => c.modal(<Importer {...c} />)}>
          Import spreadsheet
        </button>
      </div>
      <Panel title="Collections" icon="Collections">
        {c.s.collections.map((g: Row) => (
          <button key={g.id} className="listrow" onClick={() => select(g.id)}>
            <b>{g.name}</b>
            <span>
              {g.solved} / {g.size} solved
            </span>
          </button>
        ))}
        {!c.s.collections.length && (
          <Empty>Create a collection or import your revision sheet.</Empty>
        )}
      </Panel>
      {group && (
        <Panel title={group.name} icon="Collections">
          <div className="toolbar">
            <button
              onClick={() =>
                editor(c, "Edit collection", fields(group), (v) =>
                  api("collections/" + chosen, "PUT", v),
                )
              }
            >
              Edit
            </button>
            <button
              onClick={() => {
                if (
                  confirm(
                    "Delete this collection? Problem history is preserved.",
                  )
                )
                  c.run(() => api("collections/" + chosen, "DELETE"));
              }}
            >
              Delete
            </button>
            {["csv", "xlsx"].map((f) => (
              <a key={f} href={"/api/export/collection/" + chosen + "/" + f}>
                Export {f.toUpperCase()}
              </a>
            ))}
          </div>
          {c.s.problems.map((p: Row) => {
            let on = c.s.members.some(
              (m: Row) => m.collection_id === chosen && m.problem_id === p.id,
            );
            return (
              <label className="check" key={p.id}>
                <input
                  type="checkbox"
                  checked={on}
                  onChange={() =>
                    c.run(() =>
                      api(
                        "collections/" + chosen + "/" + p.id + "?remove=" + on,
                        "PUT",
                      ),
                    )
                  }
                />
                {p.title}
              </label>
            );
          })}
        </Panel>
      )}
    </>
  );
}
