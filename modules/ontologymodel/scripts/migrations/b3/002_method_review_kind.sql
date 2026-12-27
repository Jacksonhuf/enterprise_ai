-- P7-2. Explicit, after backup. Keep the event keys, grants and existing rows.
ALTER TABLE b3_review_event
    DROP CHECK b3_review_kind,
    ADD CONSTRAINT b3_review_kind CHECK (kind IN ('B3.1','B3.2','B3.3','B3.4','B3.5'));
