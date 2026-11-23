CREATE TABLE cognara_fg_outbox (
 outbox_id VARBINARY(512) NOT NULL,
 tenant_id VARBINARY(64) NOT NULL,
 ordinal BIGINT UNSIGNED NOT NULL,
 kind VARBINARY(64) NOT NULL,
 target_path VARBINARY(512) NOT NULL,
 ref_event_id VARBINARY(512) NOT NULL,
 status VARBINARY(32) NOT NULL,
 attempts INT UNSIGNED NOT NULL,
 next_attempt_at VARBINARY(64) NOT NULL,
 created_at VARBINARY(64) NOT NULL,
 metadata JSON NOT NULL,
 raw_payload LONGBLOB NOT NULL,
 PRIMARY KEY(outbox_id),
 KEY outbox_tenant_status(tenant_id,status,ordinal),
 KEY outbox_ref_event(ref_event_id),
 CONSTRAINT outbox_metadata_object CHECK(JSON_TYPE(metadata)='OBJECT')
) ENGINE=InnoDB DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;