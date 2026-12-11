# Ascend development checklist

## Delivered

- [x] React/TypeScript workspace, FastAPI API, versioned SQLite/FTS5 schema, XDG storage, centralized theme tokens, nine themes, buffer navigation and command palette.
- [x] LeetCode, Codeforces and AtCoder public adapters, per-account retry state, incremental overlap, pagination where supported, manual/full sync and archive import.
- [x] Recursive startup scans, debounced Linux filesystem monitoring, polling fallback, solution inbox, explicit mappings, source preview and retained deletion history.
- [x] Search, filters, problem metadata, equivalence links, custom statements, timed attempts, approach notes, dynamic collections and mapped CSV/JSON/XLSX import.
- [x] CSV/XLSX collection export, JSON history exports, live database backup, offline restore and optional periodic backup.
- [x] Configurable Gym selection, fixed deadlines, restart recovery, source/difficulty filters, blind/unseen/placement/endurance/weakness/custom modes, scoring and post-contest reports.
- [x] Independent revision sessions, weighted draws, configurable weights, due dates, blind selection and DSA Stash.
- [x] Date-range comparisons, difficulty and source filters, timed solve distributions, independent outcomes, revision retention, first observed solves, activity heatmap, topic radar, judged verdicts, rating observations and contest history.
- [x] Localhost launcher, installation and development scripts, architecture/schema/configuration documentation and integration limitations.
- [x] Regression tests for normalization, cursor replay, partial failure recovery, rejudging, startup, filesystem events, moves/deletions, imports, contests, analytics, migrations, and restore.

## Verification

- Production TypeScript check and Vite build passed.
- 20 pytest cases passed with temporary databases and mocked remote responses. In this sandbox the test runner capped epoll sleep to allow thread wakeups; application code and assertions were unchanged.
- Ten UI views and the command palette rendered in a DOM smoke test against a real local scan snapshot.
- A read-only scan of the configured development workspace indexed 431 source files. Files, paths from the scan, personal data and databases are excluded from delivery.
- Live endpoint probes for all three platforms encountered DNS restrictions. Localhost TCP binding was restricted here. FastAPI routes, static entry point and restart lifecycle were exercised through the in-process HTTP transport.

## Decisions and boundaries

- Public-only integrations keep credentials out of the app. Complete LeetCode history depends on a user-provided archive. Public mirror gaps, rejudges older than the overlap, and inaccessible private contests can require a full resync or manual import.
- The source workspace remains read-only. Identity-based matching is conservative. Explicitly map ambiguous solutions or files moved across registered roots.
- Custom statements support free-form constraints, I/O and example cases. Custom outcomes are self-reported. There is no local code execution or test-case judge.
- Collection spreadsheets are one-way imports. Linked-sheet monitoring and formatted write-back are optional features outside this implementation.
- Attempt outcomes encode independence, hint assistance or editorial assistance as mutually exclusive classifications. Simultaneous hint and editorial use can be described in notes. Runtime supplied by a judge is separate from a personal solving timer.
- Contests expose platform results after synchronization. A delayed result can change a previously viewed report. Only intervals measured by Ascend timers contribute practice-time evidence.
- Problem equivalence is a user-managed relationship. Counts retain each platform's problem identity. Topics and classifications without evidence remain unknown.
- The app is designed for one local user and one server process. SQLite backups contain metadata and training history. Source files must be migrated separately.

## Pending release verification

- [ ] Run an unrestricted browser session and exercise real account synchronization on Fedora and Arch Linux.
- [ ] Validate authentication-free endpoint behavior against the user's actual accounts and spreadsheet formats. No handles or revision sheets were provided.
- [ ] Profile large-scale imports and very long histories. Current workspace snapshot and analytics operate on local records in memory.
