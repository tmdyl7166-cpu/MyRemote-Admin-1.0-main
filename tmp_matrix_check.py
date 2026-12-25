import json, sys
from pathlib import Path
sys.path.insert(0, str(Path("development-monitor").resolve()))
from server.services.progress import parse_matrix
m = parse_matrix(Path("docs/status/FEATURE_ACCEPTANCE_MATRIX.md"))
print(json.dumps(m, ensure_ascii=False)[:1200])
