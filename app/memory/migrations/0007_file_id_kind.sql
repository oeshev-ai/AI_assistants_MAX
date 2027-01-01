UPDATE memory_facts
SET file_id = NULL
WHERE file_id IS NOT NULL
  AND source_kind <> 'file';
ALTER TABLE memory_facts
  ADD CONSTRAINT memory_facts_file_id_kind
  CHECK (file_id IS NULL OR source_kind = 'file') NOT VALID;
ALTER TABLE memory_facts
  VALIDATE CONSTRAINT memory_facts_file_id_kind;
