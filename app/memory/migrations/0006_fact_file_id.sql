ALTER TABLE memory_facts ADD COLUMN file_id uuid NULL REFERENCES memory_files(id) ON DELETE CASCADE;
UPDATE memory_facts AS f
SET file_id = mf.id
FROM memory_files AS mf
WHERE f.file_id IS NULL
  AND f.source_ref ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
  AND mf.id::text = lower(f.source_ref);
CREATE INDEX memory_facts_file_id ON memory_facts (file_id) WHERE file_id IS NOT NULL;
CREATE INDEX memory_facts_pool_lru ON memory_facts (user_id, source_kind, last_used_at) WHERE status = 'active';
