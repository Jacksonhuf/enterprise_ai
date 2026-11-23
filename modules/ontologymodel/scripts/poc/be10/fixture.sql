-- Run once in the approved disposable fact schema only.
CREATE TABLE ecp_be10_facts.orders (
    id INTEGER NOT NULL PRIMARY KEY,
    parent_id INTEGER NULL,
    flag INTEGER NULL,
    status VARCHAR(8) NOT NULL
) ENGINE=InnoDB;

INSERT INTO ecp_be10_facts.orders (id, parent_id, flag, status) VALUES
    (1, 2, 1, 'OPEN'),
    (2, 3, 0, 'OPEN'),
    (3, 1, 1, 'CLOSED'),
    (4, NULL, 9, 'OPEN');
