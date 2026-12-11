# Configuration

| Setting | Location or meaning |
|---|---|
| Database | `$XDG_DATA_HOME/ascend/ascend.db`, falling back to `~/.local/share/ascend/ascend.db`. `ASCEND_DB` overrides the file. |
| First workspace | `ASCEND_WORKSPACE` overrides the initial `~/Documents/DSA_in_cpp` registration. Subsequent starts use saved workspaces. |
| Server | `./start.sh --port 8765` binds IPv4 loopback. API reference at /docs. |
| Preferences | Stored with the database so themes, fonts, timezone, training defaults and source configuration migrate with a backup. |
| Account editing | Re-enter the same handle to update interval or reconnect. Disconnect an old handle before registering its replacement. |
| Source directories | Register or update the same absolute path. Extensions and excluded directory names are comma separated. The optional filename template accepts one {title} placeholder and matches a unique known problem title. |
| Backups | Settings controls interval and number retained. Zero interval disables automatic backups. Automatic copies are placed under backups beside the live database while Ascend is running. |
| Keyboard | Ctrl+K or / opens the palette. g then d/p/g/r/a/c/s changes buffers. In focused lists gg goes to the first item, G to the last, j/k traverses controls, h/l traverses panels. Escape dismisses dialogs. Settings can disable keyboard navigation. |
| Notifications | Optional browser notifications announce a contest ending while the workspace is open. |
| Import | XLSX reads the first worksheet. CSV uses UTF-8. JSON accepts arrays of records. Use Ascend status names for a mapped status and integers 1–5 for priority. The original file is read-only. |

## Evidence definitions

- The heatmap counts timestamped submissions and completed timed attempts. A timed attempt and a submission inside it are two activity events. Newly indexed files do not imply practice on their import date.
- The dashboard's streak uses the configured timezone. A streak remains current through yesterday if today has no events. Range filters in Analytics use UTC date boundaries. Daily groupings use the configured timezone.
- Independent, hint and editorial rates use classified completed attempt outcomes. Each displays its eligible sample. Imported judge data contributes no assistance classifications.
- Retention uses independent completions divided by classified revision attempts. Success with assistance counts separately in revision success. Unseen success requires an explicitly unattempted state when the attempt began.
- Solve time uses the elapsed timer for successful classified sessions. Practice minutes merge overlapping intervals among completed attempts in the selected cohort. Wall-clock time includes breaks.
- Judged first-attempt acceptance uses the earliest recorded submission per problem/account for synchronized public Codeforces and AtCoder accounts. LeetCode recent-accept data is ineligible. Mirror omissions can still affect this measure.
- Daily, weekly, monthly and yearly first solves use the earliest timestamped success Ascend has observed. A status-only spreadsheet row can establish a solved status without establishing a solve date.
- Dated comparisons show both periods and sample sizes. Source/difficulty filters apply to training observations. Contest and rating histories are account-level date-range series.
- Gym reports count manual timer sessions and judged submissions separately. Scores default to 100 points per solved problem. Time spent is known only for a started timer.

Navigation keys can be reassigned per buffer in Settings. Enter ten comma-separated entries in the displayed order. A blank entry leaves that buffer unassigned. For collection-specific Gym defaults, edit the collection's preferences JSON. Supported keys are minutes, count, mode, difficulty and min_priority. Selecting one source collection applies its defaults before the contest starts.
