ALTER TABLE problems ADD COLUMN declared_status TEXT DEFAULT 'Unknown';
UPDATE problems SET declared_status=status WHERE status!='Solved' OR NOT EXISTS(SELECT 1 FROM submissions WHERE problem_id=problems.id AND verdict='AC');
ALTER TABLE files ADD COLUMN detected_url TEXT;
CREATE INDEX file_url ON files(detected_url) WHERE problem_id IS NULL;
CREATE TRIGGER link_new_problem AFTER INSERT ON problems WHEN new.url IS NOT NULL BEGIN
 UPDATE files SET problem_id=new.id WHERE problem_id IS NULL AND detected_url=new.url AND ignored=0;
END;
CREATE TABLE submission_changes(id INTEGER PRIMARY KEY,submission_id INTEGER REFERENCES submissions,observed REAL NOT NULL,previous_verdict TEXT NOT NULL,new_verdict TEXT NOT NULL);
