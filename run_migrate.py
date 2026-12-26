import subprocess
import sys

result = subprocess.run(
    ["/workspaces/MyRemote-Admin-1.0-main/backend/venv/bin/python", "-m", "backend.db.migrate", "upgrade"],
    cwd="/workspaces/MyRemote-Admin-1.0-main",
    capture_output=True,
    text=True,
    timeout=120,
)
print("STDOUT:", result.stdout)
print("STDERR:", result.stderr)
print("RC:", result.returncode)