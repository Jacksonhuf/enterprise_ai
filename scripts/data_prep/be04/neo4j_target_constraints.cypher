// Apply separately only on the approved target after G-NEO4J-WRITE authorization.
CREATE CONSTRAINT be04_instance_id IF NOT EXISTS
FOR (n:BE04Entity) REQUIRE n.instance_id IS UNIQUE;

CREATE CONSTRAINT be04_load_dataset IF NOT EXISTS
FOR (b:BE04LoadBatch) REQUIRE b.dataset IS UNIQUE;
