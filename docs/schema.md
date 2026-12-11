# Database schema

Ordered SQL migrations in ascend/migrations are the schema definition. Startup applies each pending migration in a transaction and records SQLite user_version. Every application connection enables foreign keys and a 15-second busy timeout. Writes acquire an immediate transaction. WAL permits concurrent snapshot readers.

| Records | Identity and lifetime |
|---|---|
| problems | Integer identity. Unique platform/external ID and unique canonical URL. User status, confidence, metadata and due date live here. Topic labels are comma-separated. |
| problem_search | FTS5 external-content index over title, topics, notes and statement. Triggers keep it synchronized. |
| equivalent_problems | Explicit ordered pairs of problem IDs. Cross-platform identities and histories remain distinct. |
| accounts | Unique platform/handle with polling interval, enabled flag, cursor, failures, next run and last success. Disconnect retains history. |
| submissions | Unique platform/submission ID. Actual timestamps, verdict, account, problem and available judge metadata. |
| ratings | Unique account/contest observations. |
| attempts | Independent timed sessions, start/end, prior status, outcome, source, optional contest, complexity, confidence and notes. One open session per problem. |
| attempt_submissions | Associations between qualifying judged submissions and timed sessions. |
| collections, members | Named collections and many-to-many problem membership. Removing a collection cascades only to memberships. |
| contests, slots | Immutable generated membership and position, persisted rules, start/deadline/end and lifecycle state. Scores derive from timestamps and qualifying records. |
| stash | Structured approach notes per problem. |
| workspaces, files | Registered roots and retained file records. Partial unique index protects live paths. Deleted files remain historical records. |
| events | Timestamped user-facing changes, including previous metadata on explicit problem edits. |
| preferences | JSON-encoded user preferences. |

Backup uses sqlite3.Connection.backup against a live database. Offline restore requires an exact compatible schema. Credentials, cached virtual environments, source files and user databases are excluded from the repository.

The fourth migration adds declared status, detected source URLs and a submission_changes audit table. A new problem can resolve an earlier local discovery by its unambiguous URL. Rejudged submissions retain their former verdict in the audit log.
