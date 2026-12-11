# Architecture

FastAPI serves the compiled React/TypeScript client and the same-origin REST API. The supported launcher runs one backend process, holding an exclusive file lock. The browser receives SQLite change notifications over Server-Sent Events and refreshes its snapshot on reconnect. Contest timers also refresh from persisted timestamps.

## Modules

| Module | Responsibility |
|---|---|
| db and migrations | XDG data path, WAL, transactions, foreign keys, schema version and SQLite backup |
| api | Input validation, API routes, application lifecycle and per-account/per-directory workers |
| platforms and history | Public platform adapters, normalized submission ingestion, historical upload and independent retry state |
| files | Recursive scans, inotify events, debounce, conservative identity checks and source discovery |
| repository and sheets | URL identity, SQLite FTS5, problem creation, collection imports and exports |
| training | Contest selection, time windows, manual timers, revision selection, reports and scheduling |
| analytics and evidence | Reproducible observation counts, period aggregations, daily trends, ratings and outcome comparisons |
| maintenance and cli | Scheduled consistent backups, startup and offline restore |
| frontend/src | Workspace shell, theme tokens, repository views, sources, training and interactive charts |

The adapter registry accepts asynchronous page generators. Each normalized page commits atomically; the durable account cursor advances after a successful traversal. A one-day overlap handles delayed reporting. Account requests run independently. Poll intervals have a one-minute floor. Transient errors back off exponentially; a numeric Retry-After extends the delay. A manual full sync resets the cursor and retains deduplication keys.

## Platform access

- **Codeforces** uses public user.status pagination and user.rating. Problem metadata includes tags, rating, language, contest, time and memory when returned. Private gym activity and submissions unavailable to the public API remain outside the import. [Codeforces methods](https://codeforces.com/apiHelp/methods)
- **AtCoder** uses the AtCoder Problems community mirror, walking the timestamp cursor and retaining an overlap at a full page boundary. Problem identifiers serve as titles when the submission data contains no title. A stalled cursor reports partial history. Ratings use the public AtCoder profile history JSON. [AtCoder Problems API](https://github.com/kenkoooo/AtCoderProblems/blob/main/doc/api.md)
- **LeetCode** uses the website's public profile GraphQL interface for recent accepted submissions. This undocumented interface can change or be blocked. The adapter requests 20 entries. Earlier solves and failed submissions require a user-provided sheet or submission archive. Ascend stores no session cookie. [Public profile query implementation](https://github.com/codewithsathya/leetcode-api/blob/master/src/leetcode.ts)

## Filesystem semantics

An inotify reader coalesces editor events. A periodic reconciliation corrects missed events, and startup always scans current files. Without inotify-tools, the backend reports polling. Configured extensions, exclusions, and hidden directories bound the scan. Source files remain on disk. SQLite stores file identity, path, content hash, language and timestamps. A unique missing inode/device and matching content hash preserve identity across a move within one workspace. Cross-filesystem moves or simultaneous rewrite-and-move operations can yield separate file records. Confirm ambiguous mappings in the inbox.

## Contest evidence

The authoritative interval is the persisted start through the earlier of completion and deadline, with an exclusive upper bound. The report joins actual submission times to selected problems, including after the contest finishes. A pre-contest acceptance cannot score. Manual attempts have independent start and end timestamps. External platform submissions use whole seconds, so a submission in the same fractional second as contest creation is conservatively excluded. External problem pages control their own topic and editorial visibility.
