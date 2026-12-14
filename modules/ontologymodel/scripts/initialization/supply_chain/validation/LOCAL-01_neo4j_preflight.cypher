// Run statements individually in an approved session. First confirm the database name.
SHOW DATABASES YIELD name, currentStatus
WHERE name IN ['neo4j', 'system']
RETURN name, currentStatus;

// Switch via :use neo4j only if the dedicated project DB was confirmed.
MATCH (n)
RETURN count(CASE WHEN n:BE04Entity THEN 1 END) AS old_entity_count,
       count(CASE WHEN n:BE04LoadBatch THEN 1 END) AS old_batch_count,
       count(CASE WHEN n:T04SupplyChain THEN 1 END) AS new_namespace_count,
       count(CASE WHEN NOT (n:BE04Entity OR n:BE04LoadBatch OR n:T04SupplyChain) THEN 1 END) AS outside_count;

MATCH (marker:BE04LoadBatch {dataset:'be04-supply-chain'})
RETURN count(marker) AS expected_dataset_markers, collect(marker.batch_id) AS batch_ids;

MATCH (a)-[r]->(b)
RETURN count(CASE WHEN a:BE04Entity AND b:BE04Entity THEN 1 END) AS old_internal_edges,
       count(CASE WHEN (a:BE04Entity OR a:BE04LoadBatch) <> (b:BE04Entity OR b:BE04LoadBatch)
                  THEN 1 END) AS boundary_edges;

SHOW CONSTRAINTS YIELD name, type, labelsOrTypes, properties
RETURN name, type, labelsOrTypes, properties;

SHOW INDEXES YIELD name, type, labelsOrTypes, properties
RETURN name, type, labelsOrTypes, properties;
