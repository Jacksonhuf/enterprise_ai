-- Explicit P5-3 migration. Append the new purpose, preserving existing ENUM ordinals.
ALTER TABLE b2_metric_review_event
    MODIFY COLUMN purpose ENUM('DEFINITION','RESULT','FACTS') NOT NULL;
