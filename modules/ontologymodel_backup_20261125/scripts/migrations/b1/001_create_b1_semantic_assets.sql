CREATE TABLE b1_model (
    domain_key VARBINARY(64) NOT NULL PRIMARY KEY,
    model_key VARBINARY(64) NOT NULL UNIQUE,
    label VARCHAR(160) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE b1_version (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    model_key VARBINARY(64) NOT NULL,
    version_key VARBINARY(64) NOT NULL,
    digest CHAR(64) CHARACTER SET ascii NOT NULL,
    validation JSON NOT NULL,
    graph_metadata JSON NOT NULL,
    UNIQUE KEY b1_version_model (model_key, version_key),
    FOREIGN KEY (model_key) REFERENCES b1_model (model_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE b1_member (
    version_id BIGINT UNSIGNED NOT NULL,
    name VARBINARY(64) NOT NULL,
    content MEDIUMBLOB NOT NULL,
    digest CHAR(64) CHARACTER SET ascii NOT NULL,
    PRIMARY KEY (version_id, name),
    FOREIGN KEY (version_id) REFERENCES b1_version (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE b1_entity (
    version_id BIGINT UNSIGNED NOT NULL,
    iri VARBINARY(1024) NOT NULL,
    is_object BOOLEAN NOT NULL,
    data JSON NOT NULL,
    search_text MEDIUMTEXT NOT NULL,
    PRIMARY KEY (version_id, iri),
    KEY b1_entity_iri (iri, version_id),
    FOREIGN KEY (version_id) REFERENCES b1_version (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE b1_annotation (
    version_id BIGINT UNSIGNED NOT NULL,
    iri VARBINARY(1024) NOT NULL,
    revision INT UNSIGNED NOT NULL,
    data JSON NOT NULL,
    search_text MEDIUMTEXT NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (version_id, iri, revision),
    FOREIGN KEY (version_id, iri) REFERENCES b1_entity (version_id, iri)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE b1_review (
    version_id BIGINT UNSIGNED NOT NULL,
    revision INT UNSIGNED NOT NULL,
    outcome VARCHAR(24) CHARACTER SET ascii NOT NULL,
    actors JSON NOT NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (version_id, revision),
    FOREIGN KEY (version_id) REFERENCES b1_version (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE b1_reference (
    source_version_id BIGINT UNSIGNED NOT NULL,
    edge_digest BINARY(32) NOT NULL,
    source_iri VARBINARY(1024) NOT NULL,
    relation_iri VARBINARY(1024) NOT NULL,
    target_iri VARBINARY(1024) NOT NULL,
    bound_id BIGINT UNSIGNED NULL,
    candidate_ids JSON NOT NULL,
    PRIMARY KEY (source_version_id, edge_digest),
    KEY b1_reference_reverse (bound_id, target_iri, source_version_id),
    FOREIGN KEY (source_version_id, source_iri) REFERENCES b1_entity (version_id, iri),
    FOREIGN KEY (bound_id, target_iri) REFERENCES b1_entity (version_id, iri)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
