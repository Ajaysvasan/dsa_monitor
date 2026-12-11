import { useState } from "react";
import { Context, Icon, Panel, Row, Empty, colors, fmt } from "./ui";
export function Heat({ days }: { days: Row }) {
  const [weeks, set] = useState(26);
  const today = new Date();
  const last = new Date(today);
  last.setDate(last.getDate() + 6 - last.getDay());
  const cells = Array.from({ length: weeks * 7 }, (_, i) => {
    let d = new Date(last);
    d.setDate(d.getDate() - weeks * 7 + i + 1);
    const key = [
      d.getFullYear(),
      String(d.getMonth() + 1).padStart(2, "0"),
      String(d.getDate()).padStart(2, "0"),
    ].join("-");
    return { d, key, n: days[key] || 0 };
  });
  const total = cells.reduce((v, d) => v + d.n, 0);
  return (
    <Panel
      title="Practice activity"
      icon="Activity"
      action={
        <select
          aria-label="Heatmap range"
          value={weeks}
          onChange={(e) => set(+e.target.value)}
        >
          <option value={26}>26 weeks</option>
          <option value={13}>13 weeks</option>
          <option value={52}>52 weeks</option>
        </select>
      }
    >
      <div className="heatbox">
        <div className="heatmonths">
          {cells
            .filter((_, i) => i % 7 === 0)
            .map((c, i) => (
              <span key={i}>
                {c.d.getDate() < 8
                  ? c.d.toLocaleDateString("en", { month: "short" })
                  : ""}
              </span>
            ))}
        </div>
        <div className="heatrow">
          <div className="weekdays">
            Mon
            <br />
            Wed
            <br />
            Fri
          </div>
          <div
            className="heat"
            style={{ gridTemplateColumns: "repeat(" + weeks + ",1fr)" }}
          >
            {cells.map((c) => (
              <i
                key={c.key}
                className={
                  c.d > today ? "future" : c.n ? "level" + Math.min(c.n, 4) : ""
                }
                title={c.key + " · " + c.n + " recorded events"}
              />
            ))}
          </div>
        </div>
        <div className="heatfoot">
          <span>{total} practice events</span>
          <span>
            Less{" "}
            {[0, 1, 2, 3, 4].map((i) => (
              <i className={"level" + i} key={i} />
            ))}{" "}
            More
          </span>
        </div>
      </div>
    </Panel>
  );
}
export function Feed({ events }: { events: Row[] }) {
  return events.length ? (
    <div className="feed">
      {events.map((e) => (
        <div key={e.id}>
          <time title={fmt(e.stamp)}>
            {new Date(e.stamp * 1000).toLocaleTimeString("en-GB")}
          </time>
          <b
            className={
              "badge " +
              (e.kind === "local"
                ? "blue"
                : e.kind === "gym"
                  ? "mauve"
                  : "green")
            }
          >
            {e.kind}
          </b>
          <span title={e.message}>{e.message}</span>
        </div>
      ))}
    </div>
  ) : (
    <Empty>Activity will appear after your first session or import.</Empty>
  );
}
export function Dashboard(c: Context) {
  const { s, go } = c,
    a = s.analytics;
  const files = s.files.filter((f: Row) => f.present && !f.ignored);
  const solved = s.total_solved;
  const [filter, set] = useState("All events");
  let stats = [
    ["solved", "Problems solved", solved || "—", "Unique repository problems"],
    [
      "flame",
      "Practice streak",
      a.streak ? a.streak + "d" : "—",
      "Consecutive practice days",
    ],
    [
      "Analytics",
      "Independent solves",
      a.independent.value == null ? "—" : a.independent.value + "%",
      a.independent.n + " classified attempts",
    ],
    [
      "clock",
      "Median solve time",
      a.median == null ? "—" : Math.round(a.median) + "m",
      a.timed + " timed solves",
    ],
  ];
  return (
    <>
      <div className="metrics">
        {stats.map(([icon, title, val, n], i) => (
          <div key={title} className={"metric " + colors[i]}>
            <div>
              <span>{title}</span>
              <Icon name={icon} />
            </div>
            <strong>{val}</strong>
            <small>{n}</small>
          </div>
        ))}
      </div>
      <div className="dashgrid">
        <div>
          <Heat days={a.days} />
          <Panel
            title="Activity stream"
            icon="terminal"
            action={
              <select
                aria-label="Event type"
                value={filter}
                onChange={(e) => set(e.target.value)}
              >
                {[
                  "All events",
                  ...new Set<string>(s.events.map((e: Row) => e.kind)),
                ].map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            }
          >
            <Feed
              events={s.events
                .filter(
                  (e: Row) => filter === "All events" || filter === e.kind,
                )
                .slice(0, 7)}
            />
            <button className="panellink" onClick={() => go("Activity")}>
              Open event history <Icon name="arrow" />
            </button>
          </Panel>
        </div>
        <div>
          <Panel title="Training queue" icon="The Gym">
            {[
              [
                "The Gym",
                s.contests.some((x: Row) => x.state === "Active")
                  ? "Resume contest"
                  : "Launch The Gym",
                "Timed competitive practice",
                "mauve",
              ],
              [
                "Revision",
                "Blind revision",
                s.problems.filter(
                  (p: Row) => p.due && p.due < Date.now() / 1000,
                ).length + " problems due",
                "peach",
              ],
              ["Problems", "Start an attempt", "Record a timed solve", "green"],
            ].map(([page, t, sub, color]) => (
              <button className="actionrow" onClick={() => go(page)} key={t}>
                <span className={"tile " + color}>
                  <Icon name={page} />
                </span>
                <span>
                  <b>{t}</b>
                  <small>{sub}</small>
                </span>
                <i>›</i>
              </button>
            ))}
          </Panel>
          <Panel title="Local workspace" icon="Local inbox">
            <div className="folder">
              <b>
                ⌁ {s.workspaces[0]?.path.split("/").pop() || "No directory"}
              </b>
              <small>{files.length} source files indexed</small>
            </div>
            {files.slice(0, 3).map((f: Row) => (
              <button
                className="filerow"
                key={f.id}
                onClick={() => go("Local inbox")}
              >
                <span className="blue">{"{ }"}</span> {f.path.split("/").pop()}
              </button>
            ))}
            <button className="panellink" onClick={() => go("Local inbox")}>
              Open local inbox <Icon name="arrow" />
            </button>
          </Panel>
        </div>
      </div>
      <Panel
        title="Training evidence"
        icon="Analytics"
        action={
          <button onClick={() => go("Analytics")}>Compare periods →</button>
        }
      >
        <div className="evidencerow">
          <div>
            <small>Independent revision rate</small>
            <b>
              {a.retention.value == null ? "—" : a.retention.value + "%"} · n=
              {a.retention.n}
            </b>
          </div>
          <div>
            <small>First recorded solves this week</small>
            <b>{s.week_solved}</b>
          </div>
          <div>
            <small>Recent contest</small>
            <b>{a.contest_history.at(-1)?.name || "No contests yet"}</b>
          </div>
          <div>
            <small>Classified topics</small>
            <b>{Object.keys(a.topics).length}</b>
          </div>
        </div>
      </Panel>
      <div className="settinggrid">
        <Panel title="Recent submissions" icon="Problems">
          {s.latest_submissions?.length ? (
            s.latest_submissions.map((r: Row) => (
              <button
                className="listrow"
                key={r.id}
                onClick={() => go("Problems")}
              >
                <b>{r.title}</b>
                <span className={r.verdict === "AC" ? "green" : "peach"}>
                  {r.verdict} · {r.platform}
                </span>
              </button>
            ))
          ) : (
            <Empty>Connect a judge account or import submission history.</Empty>
          )}
        </Panel>
        <Panel title="Topic strengths & weaknesses" icon="Analytics">
          {Object.entries(a.topics).length ? (
            Object.entries(a.topics)
              .sort((a: any, b: any) => a[1].value - b[1].value)
              .map(([t, r]: [string, any]) => (
                <div className="barrow" key={t}>
                  {t}
                  <meter min={0} max={100} value={r.value} />
                  {r.value}% · n={r.n}
                </div>
              ))
          ) : (
            <Empty>
              Time an attempt on a tagged problem to measure independent
              outcomes.
            </Empty>
          )}
        </Panel>
      </div>
    </>
  );
}
