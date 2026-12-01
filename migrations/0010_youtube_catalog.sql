CREATE TABLE IF NOT EXISTS stream_youtube_catalog (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  pacific_day TEXT NOT NULL DEFAULT '',
  units INTEGER NOT NULL DEFAULT 0,
  retry_after INTEGER NOT NULL DEFAULT 0,
  lease TEXT NOT NULL DEFAULT '',
  report TEXT
);
INSERT OR IGNORE INTO stream_youtube_catalog (id) VALUES (1);
