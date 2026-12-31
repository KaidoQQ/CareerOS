-- Optional operator-only view. A decision and any invitation are one statement.
CREATE VIEW IF NOT EXISTS beta_decisions AS
SELECT rowid AS request_id, consented, NULL AS invite_id, NULL AS digest
FROM applications WHERE 0;

CREATE TRIGGER IF NOT EXISTS beta_decide
INSTEAD OF INSERT ON beta_decisions
BEGIN
  DELETE FROM applications
    WHERE rowid=NEW.request_id AND consented=NEW.consented AND expires>unixepoch();
  SELECT CASE WHEN changes() <> 1 THEN RAISE(ABORT,'Already reviewed or expired') END;
  INSERT INTO invites(id,digest,expires)
    SELECT NEW.invite_id,NEW.digest,unixepoch()+604800 WHERE NEW.invite_id IS NOT NULL;
END;
