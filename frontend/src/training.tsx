import { useEffect, useState } from "react";
import {
  Context,
  Row,
  Panel,
  Form,
  Empty,
  api,
  finishAttempt,
  platforms,
  statuses,
  fmt,
} from "./ui";
const modes = [
  "Classic contest",
  "Blind revision",
  "Weakness training",
  "Unseen challenge",
  "Placement simulation",
  "Endurance training",
  "Custom contest",
];
const revisions = [
  "Blind mixed-topic revision",
  "Completely random revision",
  "Spaced repetition",
  "Weakness training",
  "Collection-based revision",
  "Difficulty-based revision",
  "Failed problem revision",
  "DSA Stash revision",
];
function Configure(c: Context & { revision?: boolean }) {
  const [groups, select] = useState<number[]>([]),
    [sources, ss] = useState<string[]>([]);
  const group = c.s.collections.find(
    (g: Row) => groups.length === 1 && g.id === groups[0],
  );
  let defaults: Row = {};
  try {
    defaults = JSON.parse(group?.preferences || "{}") || {};
  } catch {}
  return (
    <>
      <h2>{c.revision ? "Select revision" : "Configure contest"}</h2>
      <h3>Source collections</h3>
      <div className="toolbar">
        {c.s.collections.length ? (
          c.s.collections.map((g: Row) => (
            <label key={g.id} className="check">
              <input
                type="checkbox"
                onChange={(e) =>
                  select(
                    e.target.checked
                      ? [...groups, g.id]
                      : groups.filter((x) => x !== g.id),
                  )
                }
              />
              {g.name}
            </label>
          ))
        ) : (
          <small>Entire repository</small>
        )}
      </div>
      <h3>Source platforms</h3>
      <div className="toolbar">
        {[...platforms, "Custom"].map((p) => (
          <label key={p} className="check">
            <input
              type="checkbox"
              onChange={(e) =>
                ss(
                  e.target.checked
                    ? [...sources, p]
                    : sources.filter((x) => x !== p),
                )
              }
            />
            {p}
          </label>
        ))}
      </div>
      <Form
        key={groups.join(",")}
        fields={[
          {
            key: "mode",
            options: c.revision ? revisions : modes,
            value: c.revision
              ? revisions[0]
              : defaults.mode || c.s.prefs.default_mode,
          },
          ...(!c.revision
            ? [
                { key: "name", value: "Personal contest", required: true },
                {
                  key: "minutes",
                  type: "number",
                  value: defaults.minutes || c.s.prefs.minutes || 90,
                  min: 1,
                },
                {
                  key: "count",
                  type: "number",
                  value: defaults.count || c.s.prefs.count || 4,
                  min: 1,
                },
                {
                  key: "distribution",
                  label: "Difficulty counts (e.g. Easy=1,Medium=2,Hard=1)",
                },
                {
                  key: "points",
                  label: "Points per solve",
                  type: "number",
                  value: 100,
                  min: 1,
                },
                {
                  key: "problem_ids",
                  label: "Custom selection (problem IDs, comma separated)",
                },
                ...[
                  "show_topics",
                  "show_difficulty",
                  "show_history",
                  "hints",
                ].map((k) => ({
                  key: k,
                  options: ["No", "Yes"],
                  value:
                    k === "hints" || k === "show_difficulty" ? "Yes" : "No",
                })),
              ]
            : []),
          { key: "status", options: ["", ...statuses] },
          {
            key: "difficulty",
            value: defaults.difficulty,
            options: ["", "Easy", "Medium", "Hard"],
          },
          {
            key: "min_priority",
            type: "number",
            value: defaults.min_priority || 1,
            min: 1,
            max: 5,
          },
          {
            key: "min_days",
            label: "Minimum days since solve",
            type: "number",
            value: 0,
            min: 0,
          },
          { key: "seed", type: "number" },
        ]}
        button={c.revision ? "Start revision timer" : "Start contest"}
        submit={(v) =>
          c.run(async () => {
            const distribution = Object.fromEntries(
              (v.distribution || "")
                .split(",")
                .filter(Boolean)
                .map((x: string) => {
                  const [k, n] = x.split("=");
                  return [k.trim(), Number(n)];
                }),
            );
            await api(c.revision ? "revision" : "contests", "POST", {
              ...v,
              collections: groups,
              platforms: sources,
              seed: v.seed === "" ? null : +v.seed,
              distribution,
              problem_ids: (v.problem_ids || "")
                .split(",")
                .filter(Boolean)
                .map(Number),
              ...Object.fromEntries(
                ["show_topics", "show_difficulty", "show_history", "hints"].map(
                  (k) => [k, v[k] === "Yes"],
                ),
              ),
            });
            c.close();
          })
        }
      />
    </>
  );
}
function Arena(c: Context & { id: number }) {
  const [report, set] = useState<Row | null>(null),
    [now, tick] = useState(Date.now()),
    [error, err] = useState("");
  useEffect(() => {
    let alive = true;
    const read = () =>
      api("contests/" + c.id)
        .then((v) => {
          if (alive) set(v);
        })
        .catch((e) => {
          if (alive) err(String(e));
        });
    read();
    let timer = setInterval(read, 1600),
      clock = setInterval(() => tick(Date.now()), 500);
    return () => {
      alive = false;
      clearInterval(timer);
      clearInterval(clock);
    };
  }, [c.id]);
  if (!report) return <Empty>{error || "Loading arena…"}</Empty>;
  let r = report,
    active = r.state === "Active",
    left = Math.max(0, Math.ceil(r.deadline - now / 1000));
  return (
    <Panel
      title={r.name}
      icon="The Gym"
      action={<span className="badge mauve">{r.state}</span>}
    >
      <div className="arena">
        <small>
          {r.mode} / contest #{r.id}
        </small>
        <h2>
          {active
            ? [Math.floor(left / 3600), Math.floor(left / 60) % 60, left % 60]
                .map((x) => String(x).padStart(2, "0"))
                .join(" : ")
            : r.score + " pts"}
        </h2>
        <span>
          {r.problems.filter((p: Row) => p.solved).length} / {r.problems.length}{" "}
          solved · {r.score} points
        </span>
      </div>
      {r.problems.map((p: Row, i: number) => (
        <div className="slot" key={p.id}>
          <b className="mauve">{String.fromCharCode(65 + i)}</b>
          <div>
            <strong>{p.title}</strong>{" "}
            {p.url && (
              <a href={p.url} target="_blank" rel="noreferrer">
                ↗
              </a>
            )}
            <small>
              {[
                p.solved ? "Accepted" : "Open",
                p.difficulty,
                p.topics,
                p.attempts + " attempts",
                p.submissions + " submissions",
                p.wrong + " wrong",
                p.seconds != null ? Math.round(p.seconds) + "s tracked" : "",
              ]
                .filter(Boolean)
                .join(" · ")}
            </small>
            {p.statement && (
              <details>
                <summary>Statement</summary>
                <pre>{p.statement}</pre>
              </details>
            )}
            {p.history && (
              <details>
                <summary>Prior attempts ({p.history.length})</summary>
                {p.history.map((a: Row) => (
                  <p key={a.start}>
                    {fmt(a.start)} · {a.result}
                  </p>
                ))}
              </details>
            )}
          </div>
          {active && (
            <button
              onClick={() =>
                p.open_attempt
                  ? finishAttempt(c, p.open_attempt, r.hints)
                  : c.run(() =>
                      api("attempts/" + p.id + "?contest=" + r.id, "POST"),
                    )
              }
            >
              {p.open_attempt ? "Record result" : "Attempt"}
            </button>
          )}
        </div>
      ))}
      {!active && (
        <div className="report">
          <h3>Contest report</h3>
          <p>
            {r.summary.attempted} attempted ·{" "}
            {r.problems.length - r.summary.attempted} unattempted ·{" "}
            {Math.round(r.summary.duration / 60)} minutes · {r.summary.wrong}{" "}
            wrong submissions
          </p>
          <p>
            Independent outcomes {r.summary.independent} /{" "}
            {r.summary.classified} classified attempts · {r.summary.hints}{" "}
            hint-assisted
          </p>
          <p>
            First submission accepted {r.summary.first_ac} / {r.summary.judged}{" "}
            judged problems
          </p>
          {["difficulty", "topics"].map((k) => (
            <p key={k}>
              {k} ·{" "}
              {Object.entries(r.summary[k] || {})
                .map(
                  ([g, v]: [string, any]) => g + " " + v.solved + "/" + v.count,
                )
                .join(" · ")}
            </p>
          ))}
          {r.summary.comparison && (
            <p>
              Previous comparable contest · {r.summary.comparison.name} ·{" "}
              {r.summary.comparison.solved}/{r.problems.length} solved
            </p>
          )}
          <p>Reattempt queue · {r.summary.recommended.join(", ") || "Clear"}</p>
        </div>
      )}
      <div className="report">
        <h3>Contest log</h3>
        {c.s.events
          .filter((e: Row) => e.contest_id === r.id)
          .slice(0, 8)
          .map((e: Row) => (
            <small key={e.id}>
              {fmt(e.stamp)} · {e.message}
            </small>
          ))}
      </div>
      {active && (
        <div className="toolbar">
          {["finish", "abandon"].map((x) => (
            <button
              key={x}
              onClick={() => {
                if (confirm(x + " this contest?"))
                  c.run(() => api("contests/" + r.id + "/" + x, "POST"));
              }}
            >
              {x} contest
            </button>
          ))}
        </div>
      )}
    </Panel>
  );
}
export function Training(c: Context & { revision?: boolean }) {
  const [selected, select] = useState(0);
  let active = c.s.contests.find((r: Row) => r.state === "Active");
  const pending = c.s.open.filter((r: Row) => r.source === "revision");
  return (
    <>
      <div className="toolbar">
        {(c.revision || !active) && (
          <button
            className="primary"
            onClick={() => c.modal(<Configure {...c} />)}
          >
            {c.revision ? "Select blind revision" : "+ New contest"}
          </button>
        )}
      </div>
      {c.revision ? (
        <Panel title="Revision sessions" icon="Revision">
          {pending.map((r: Row) => (
            <div className="listrow" key={r.id}>
              <b>{r.title}</b>
              <button
                onClick={() => {
                  let p = c.s.problems.find((p: Row) => p.id === r.problem_id);
                  c.modal(
                    <>
                      <h2>{p.title}</h2>
                      <pre>{p.statement || "No stored statement."}</pre>
                      {p.url && (
                        <a href={p.url} target="_blank" rel="noreferrer">
                          Open problem ↗
                        </a>
                      )}
                    </>,
                  );
                }}
              >
                Open problem
              </button>
              <button onClick={() => finishAttempt(c, r.id)}>
                Record result
              </button>
            </div>
          ))}
          {!pending.length && (
            <Empty>
              Select a revision to start a timed reattempt. Topics and previous
              notes stay hidden during the session.
            </Empty>
          )}
        </Panel>
      ) : (
        <>
          {(active || selected > 0) && (
            <Arena {...c} id={active?.id || selected} />
          )}
          <Panel title="Contest history" icon="The Gym">
            {c.s.contests
              .filter((x: Row) => x.state !== "Active")
              .map((r: Row) => (
                <button
                  className="listrow"
                  key={r.id}
                  onClick={() => select(r.id)}
                >
                  <b>{r.name}</b>
                  <span>
                    {r.state} · {fmt(r.start)}
                  </span>
                </button>
              ))}
            {!c.s.contests.some((r: Row) => r.state !== "Active") && (
              <Empty>Completed contests and score reports appear here.</Empty>
            )}
          </Panel>
        </>
      )}
    </>
  );
}
