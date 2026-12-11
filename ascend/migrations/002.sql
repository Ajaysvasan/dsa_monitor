CREATE TABLE equivalent_problems(left_id INTEGER REFERENCES problems,right_id INTEGER REFERENCES problems,CHECK(left_id<right_id),PRIMARY KEY(left_id,right_id));
CREATE TABLE ratings(account_id INTEGER REFERENCES accounts,contest TEXT NOT NULL,stamp INTEGER NOT NULL,rating INTEGER NOT NULL,PRIMARY KEY(account_id,contest));
CREATE TABLE attempt_submissions(attempt_id INTEGER REFERENCES attempts,submission_id INTEGER REFERENCES submissions,PRIMARY KEY(attempt_id,submission_id));
CREATE INDEX submission_time ON submissions(stamp);
CREATE INDEX file_identity ON files(workspace_id,identity);
