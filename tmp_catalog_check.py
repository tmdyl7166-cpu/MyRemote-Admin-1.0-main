import json
from types import SimpleNamespace
from backend.db.base import SessionLocal
from backend.platform.catalog import build_catalog, build_api_matrix
db = SessionLocal()
u = SimpleNamespace(is_superuser=True, role="admin")
c = build_catalog(db, u)
print("workspaces", [(w["key"], w["module_total"], w["verified_total"], w["planned_total"]) for w in c["workspaces"]])
print("summary", c["summary"])
print("status_counts", c["summary"]["status_counts"])
for m in c["modules"][:3]:
    print(m["key"], m["status"], m["counts"], m["can_do"][:1], m["cannot_do"][:1])
bad = [ (m["key"], m["status_reason"]) for m in c["modules"] if m["status"]=="CLAIM_UNVERIFIED"]
print("claim_unverified", bad)
mat = build_api_matrix(db, u)
print("matrix", mat["summary"])
db.close()
