"""Regenerate the Mermaid ER diagram in docs/DATA_MODEL.md from the SQLAlchemy models.

    cd backend && python ../scripts/gen_er_diagram.py > ../docs/DATA_MODEL.md
"""
import sys

sys.path.insert(0, ".")
from sqlalchemy import CheckConstraint  # noqa: E402

from app.models import Base  # noqa: E402


def mtype(col) -> str:
    t = type(col.type).__name__.lower()
    return {"varchar": "string", "string": "string", "text": "text", "numeric": "decimal", "uuid": "uuid",
            "datetime": "timestamptz", "date": "date", "boolean": "bool", "integer": "int", "jsonb": "jsonb",
            "array": "text_array", "biginteger": "bigint"}.get(t, t)


tables = Base.metadata.sorted_tables
print("# Data model\n")
print("Generated from `backend/app/models.py` by `scripts/gen_er_diagram.py`. The schema itself is created")
print("by the Alembic migration in `backend/alembic/versions/`; CI fails if models and migrations drift.\n")
print("```mermaid\nerDiagram")
rels = set()
for t in tables:
    for fk in t.foreign_keys:
        parent = fk.column.table.name
        nullable = fk.parent.nullable
        rels.add(f'    {parent} ||--o{{ {t.name} : "{fk.parent.name}{"" if not nullable else " (opt)"}"')
for r in sorted(rels):
    print(r)
for t in tables:
    print(f"    {t.name} {{")
    for c in t.columns:
        key = "PK" if c.primary_key else ("FK" if c.foreign_keys else "")
        print(f"        {mtype(c)} {c.name}{(' ' + key) if key else ''}")
    print("    }")
print("```\n")
print("## Integrity rules enforced by the database\n")
print("| Table | Constraint |")
print("|---|---|")
for t in tables:
    for c in t.constraints:
        if isinstance(c, CheckConstraint):
            print(f"| `{t.name}` | `{str(c.sqltext).strip()}` |")
    for ix in t.indexes:
        if ix.unique:
            where = ix.dialect_options["postgresql"].get("where")
            cols = ", ".join(col.name for col in ix.columns)
            print(f"| `{t.name}` | unique ({cols}){' where ' + str(where) if where is not None else ''} |")
    for uc in [c for c in t.constraints if type(c).__name__ == "UniqueConstraint"]:
        print(f"| `{t.name}` | unique ({', '.join(col.name for col in uc.columns)}) |")
