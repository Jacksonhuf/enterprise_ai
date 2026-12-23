"""Exercise compiled substitution projections against the real local table without importing rows."""

import subprocess
from types import SimpleNamespace

from cognitive_platform.domains.a_assets.a5_model import Anchor, ClassItem, Resource
from cognitive_platform.domains.c_resources.c2_obda import _assertion
from scripts.poc.abc_val.substitution_qualification_mapping import SHAPE, candidate


TABLE = "mcp_substitution_qualification"
SCHEMA = "Ontology_Demo_Database"
SQL_TYPES = {"varchar": "string", "enum": "string", "date": "date", "decimal": "decimal"}


def run(sql):
    return subprocess.run(["mysql", "--protocol=socket", "--default-character-set=utf8mb4", "-NB", "-D", SCHEMA],
                          input=sql + ";\n", text=True, capture_output=True, check=True).stdout.splitlines()


def probe(query):
    actual = query("SELECT COLUMN_NAME, DATA_TYPE FROM information_schema.COLUMNS "
                   f"WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='{TABLE}'")
    columns = {p[0]: SQL_TYPES.get(p[1]) for line in actual if len(p := line.split("\t")) == 2}
    if columns != SHAPE:
        raise ValueError("Qualification table differs from the reviewed field contract")
    model = candidate(Anchor(domain="abc-val", model="qualification", version="1.0.0", digest="0" * 64),
                      Resource(resource_id="qualification-source", source_id="demo", revision=1, source_revision=1))
    classes = {i.item_id: i for i in model.items if isinstance(i, ClassItem)}
    relations = {"qualification-source": SimpleNamespace(database=SCHEMA, table=TABLE, columns=tuple(columns.items()))}
    count = int(query(f"SELECT COUNT(*) FROM `{TABLE}`")[0])
    for item in model.items:
        sql = _assertion(item, classes, relations).split("\nsource\t\t", 1)[1]
        result = query(f"SELECT COUNT(*) FROM ({sql}) AS projection")
        if int(result[0]) != count:
            raise ValueError(f"Projection omitted qualification rows: {item.item_id}")
    return count, len(model.items)


if __name__ == "__main__":
    count, shapes = probe(run)
    print(f"Local SQL projections valid: {shapes} shapes, {count} source rows; not activation or authorization")
