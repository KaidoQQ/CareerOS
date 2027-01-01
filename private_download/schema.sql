PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS invites (
  id TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS tickets (
  digest TEXT PRIMARY KEY, invite TEXT NOT NULL REFERENCES invites(id) ON DELETE CASCADE,
  artifact TEXT NOT NULL, expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ticket_expiry ON tickets(expires);
CREATE INDEX IF NOT EXISTS ticket_invite ON tickets(invite);

CREATE TABLE IF NOT EXISTS applications (
  email TEXT PRIMARY KEY NOT NULL, name TEXT NOT NULL, github TEXT NOT NULL,
  intro TEXT NOT NULL, consented INTEGER NOT NULL, expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS application_expiry ON applications(expires);

CREATE TABLE IF NOT EXISTS daily_counts (
  day TEXT NOT NULL, event TEXT NOT NULL, source TEXT NOT NULL,
  total INTEGER NOT NULL,
  PRIMARY KEY(day,event,source)
) WITHOUT ROWID;
