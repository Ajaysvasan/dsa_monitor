CREATE VIRTUAL TABLE problem_search USING fts5(title,topics,notes,statement,content='problems',content_rowid='id');
INSERT INTO problem_search(problem_search) VALUES('rebuild');
CREATE TRIGGER search_insert AFTER INSERT ON problems BEGIN
 INSERT INTO problem_search(rowid,title,topics,notes,statement) VALUES(new.id,new.title,new.topics,new.notes,new.statement);
END;
CREATE TRIGGER search_delete AFTER DELETE ON problems BEGIN
 INSERT INTO problem_search(problem_search,rowid,title,topics,notes,statement) VALUES('delete',old.id,old.title,old.topics,old.notes,old.statement);
END;
CREATE TRIGGER search_update AFTER UPDATE OF title,topics,notes,statement ON problems BEGIN
 INSERT INTO problem_search(problem_search,rowid,title,topics,notes,statement) VALUES('delete',old.id,old.title,old.topics,old.notes,old.statement);
 INSERT INTO problem_search(rowid,title,topics,notes,statement) VALUES(new.id,new.title,new.topics,new.notes,new.statement);
END;
ALTER TABLE workspaces ADD COLUMN filename_pattern TEXT DEFAULT '';
