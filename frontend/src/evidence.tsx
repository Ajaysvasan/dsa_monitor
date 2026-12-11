import { useEffect, useState } from "react";
import { Context, Row, Form, Panel, api, Empty } from "./ui";
import { Trend, Radar } from "./charts";
import { Feed, Heat } from "./dashboard";
export function Evidence(c: Context) {
  const [pair, set] = useState<Row | null>(null);
  const date = (n: number) =>
    new Date(Date.now() + n * 86400000).toISOString().slice(0, 10);
  const compare = async (v: Row) => {
    let start = Date.parse(v.start) / 1000,
      end = Date.parse(v.end) / 1000 + 86400;
    if (end <= start) throw Error("End date must follow start date");
    const filter = "&difficulty=" + v.difficulty + "&source=" + v.source;
    let [current, previous] = await Promise.all([
      api("analytics?start=" + start + "&end=" + end + filter),
      api("analytics?start=" + (2 * start - end) + "&end=" + start + filter),
    ]);
    set({ current, previous });
  };
  useEffect(() => {
    c.run(() =>
      compare({ start: date(-29), end: date(0), difficulty: "", source: "" }),
    );
  }, []);
  return (
    <>
      <Panel title="Compare training periods" icon="Analytics">
        <Form
          fields={[
            { key: "start", type: "date", value: date(-29), required: true },
            { key: "end", type: "date", value: date(0), required: true },
            { key: "difficulty", options: ["", "Easy", "Medium", "Hard"] },
            { key: "source", options: ["", "manual", "gym", "revision"] },
          ]}
          button="Compare to preceding period"
          submit={(v) => c.run(() => compare(v))}
        />
      </Panel>
      {pair && (
        <>
          <Panel title="Performance evidence" icon="Analytics">
            <table>
              <thead>
                <tr>
                  <th>Measure</th>
                  <th>Previous</th>
                  <th>Selected</th>
                </tr>
              </thead>
              <tbody>
                {[
                  ["first_ac", "First submission accepted"],
                  ["contest_completion", "Contest completion"],
                  ["independent", "Independent solve rate"],
                  ["retention", "Independent revision rate"],
                  ["unseen", "Known unseen success"],
                  ["hints", "Hint dependency"],
                  ["editorial", "Editorial dependency"],
                  ["median", "Median solve time"],
                  ["average", "Average solve time"],
                  ["attempts", "Timed attempts"],
                  ["accepted", "Accepted submissions"],
                  ["failed", "Failed submissions"],
                  ["active_days", "Active practice days"],
                  ["practice_minutes", "Measured practice minutes"],
                  ["wrongs_per_ac", "Wrong submissions per AC"],
                ].map(([k, title]) => (
                  <tr key={k}>
                    <td>{title}</td>
                    {[pair.previous, pair.current].map((r, i) => (
                      <td key={i}>
                        {typeof r[k] === "object" && r[k] !== null
                          ? (r[k].value == null ? "—" : r[k].value + "%") +
                            " (n=" +
                            r[k].n +
                            ")"
                          : r[k] == null
                            ? "—"
                            : ["median", "average"].includes(k)
                              ? r[k].toFixed(1) + "m (n=" + r.timed + ")"
                              : r[k]}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="empty">
              Rates use completed attempts with classified, self-reported
              outcomes. Retention uses revision attempts. Solve times use
              elapsed timers for successful attempts. Date ranges use UTC.
            </p>
          </Panel>
          <Heat days={pair.current.days} />
          <div className="settinggrid">
            <Trend
              title="Median solve time"
              unit="m"
              points={Object.keys(pair.current.trend)
                .sort()
                .map((label) => ({ label, value: pair.current.trend[label] }))}
            />
            <Radar topics={pair.current.topics} />
            <Trend
              title="Independent solve rate"
              unit="%"
              points={Object.keys(pair.current.independent_trend)
                .sort()
                .map((label) => ({
                  label,
                  ...pair.current.independent_trend[label],
                }))}
            />
            <Trend
              title="Revision retention"
              unit="%"
              points={Object.keys(pair.current.retention_trend)
                .sort()
                .map((label) => ({
                  label,
                  ...pair.current.retention_trend[label],
                }))}
            />
          </div>
          <div className="settinggrid">
            {[
              ["topics", "Independent solves by topic"],
              ["verdicts", "Submission verdicts"],
              ["platforms", "Submissions by platform"],
              ["difficulties", "Solved by difficulty"],
              ["solved_platforms", "Solved by platform"],
            ].map(([k, title]) => (
              <Panel title={title} icon="Analytics" key={k}>
                {Object.entries(pair.current[k]).map(
                  ([label, v]: [string, any]) => (
                    <div className="barrow" key={label}>
                      <span>{label}</span>
                      <meter
                        min={0}
                        max={
                          [
                            "topics",
                            "retention_trend",
                            "independent_trend",
                          ].includes(k)
                            ? 100
                            : Math.max(
                                1,
                                ...Object.values(pair.current[k]).map(Number),
                              )
                        }
                        value={v.value ?? v}
                      />
                      <b>
                        {typeof v === "object"
                          ? v.value + "% · n=" + v.n
                          : Math.round(v * 10) / 10}
                      </b>
                    </div>
                  ),
                )}
                {!Object.keys(pair.current[k]).length && (
                  <Empty>No qualifying records in this period.</Empty>
                )}
              </Panel>
            ))}
          </div>
          <Panel title="Contest performance" icon="The Gym">
            {pair.current.contest_history.map((r: Row) => (
              <div className="barrow" key={r.id}>
                <b>{r.name}</b>
                <span>{r.mode}</span>
                <meter value={r.solved} max={r.count} />
                {r.solved}/{r.count}
              </div>
            ))}
            {!pair.current.contest_history.length && (
              <Empty>No contests ended in this range.</Empty>
            )}
          </Panel>
          <Panel title="Competitive rating history" icon="Analytics">
            {pair.current.ratings.map((r: Row) => (
              <div className="barrow" key={r.account_id + "-" + r.contest}>
                <span>
                  {r.platform} / {r.handle}
                </span>
                {r.contest}
                <b>{r.rating}</b>
              </div>
            ))}
            {!pair.current.ratings.length && (
              <Empty>No rating updates in this period.</Empty>
            )}
          </Panel>
        </>
      )}
    </>
  );
}
export function Activity(c: Context) {
  const [data, set] = useState<Row[] | null>(null);
  return (
    <Panel title="Event history" icon="Activity">
      <Form
        fields={[
          {
            key: "kind",
            label: "Source",
            options: [
              "",
              "local",
              "gym",
              "sync",
              "revision",
              "manual",
              "repository",
              "edit",
              "LeetCode",
              "Codeforces",
              "AtCoder",
            ],
          },
          { key: "start", type: "date" },
          { key: "end", type: "date" },
          { key: "problem", type: "number" },
          { key: "contest", type: "number" },
        ]}
        button="Filter history"
        submit={(v) =>
          c.run(async () => {
            let params = new URLSearchParams();
            Object.entries(v).forEach(([k, x]) => {
              if (x)
                params.set(
                  k,
                  k === "start" || k === "end"
                    ? String(Date.parse(x) / 1000 + (k === "end" ? 86400 : 0))
                    : x,
                );
            });
            set(await api("events?" + params));
          })
        }
      />
      <Feed events={data || c.s.events} />
    </Panel>
  );
}
