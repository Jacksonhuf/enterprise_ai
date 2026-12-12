-- Run in an already approved local MySQL Workbench session. Structure only.
SELECT @@version AS mysql_version, @@port AS port, @@lower_case_table_names AS case_mode,
       LEFT(SHA2(@@server_uuid, 256), 12) AS server_uuid_sha256_prefix;

SELECT SCHEMA_NAME, DEFAULT_CHARACTER_SET_NAME, DEFAULT_COLLATION_NAME
FROM information_schema.SCHEMATA
WHERE SCHEMA_NAME IN ('ontology_demo_database', 'cognitive_platform_data', 'cognitive_platform_metadata')
ORDER BY SCHEMA_NAME;

SELECT TABLE_SCHEMA, TABLE_NAME, TABLE_TYPE, ENGINE
FROM information_schema.TABLES
WHERE TABLE_SCHEMA IN ('ontology_demo_database', 'cognitive_platform_data', 'cognitive_platform_metadata')
ORDER BY TABLE_SCHEMA, TABLE_NAME;

SELECT TABLE_SCHEMA, TABLE_NAME, ORDINAL_POSITION, COLUMN_NAME, COLUMN_TYPE, IS_NULLABLE, COLUMN_KEY
FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA IN ('ontology_demo_database', 'cognitive_platform_data', 'cognitive_platform_metadata')
ORDER BY TABLE_SCHEMA, TABLE_NAME, ORDINAL_POSITION;

SELECT TABLE_SCHEMA, TABLE_NAME, CONSTRAINT_NAME, COLUMN_NAME,
       REFERENCED_TABLE_SCHEMA, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME
FROM information_schema.KEY_COLUMN_USAGE
WHERE REFERENCED_TABLE_NAME IS NOT NULL AND
      (TABLE_SCHEMA IN ('ontology_demo_database', 'cognitive_platform_data', 'cognitive_platform_metadata')
       OR REFERENCED_TABLE_SCHEMA IN ('ontology_demo_database', 'cognitive_platform_data', 'cognitive_platform_metadata'))
ORDER BY TABLE_SCHEMA, TABLE_NAME, CONSTRAINT_NAME, ORDINAL_POSITION;

SELECT VIEW_SCHEMA, VIEW_NAME, TABLE_SCHEMA, TABLE_NAME
FROM information_schema.VIEW_TABLE_USAGE
WHERE VIEW_SCHEMA IN ('ontology_demo_database', 'cognitive_platform_data', 'cognitive_platform_metadata')
   OR TABLE_SCHEMA IN ('ontology_demo_database', 'cognitive_platform_data', 'cognitive_platform_metadata')
ORDER BY VIEW_SCHEMA, VIEW_NAME, TABLE_SCHEMA, TABLE_NAME;

SELECT TRIGGER_SCHEMA, TRIGGER_NAME, EVENT_OBJECT_TABLE
FROM information_schema.TRIGGERS
WHERE EVENT_OBJECT_SCHEMA IN ('ontology_demo_database', 'cognitive_platform_data', 'cognitive_platform_metadata')
ORDER BY TRIGGER_SCHEMA, TRIGGER_NAME;

SELECT ROUTINE_SCHEMA AS object_schema, ROUTINE_NAME AS object_name, ROUTINE_TYPE AS object_type
FROM information_schema.ROUTINES
WHERE ROUTINE_SCHEMA IN ('ontology_demo_database', 'cognitive_platform_data', 'cognitive_platform_metadata')
UNION ALL
SELECT EVENT_SCHEMA, EVENT_NAME, 'EVENT'
FROM information_schema.EVENTS
WHERE EVENT_SCHEMA IN ('ontology_demo_database', 'cognitive_platform_data', 'cognitive_platform_metadata')
ORDER BY 1, 2, 3;
