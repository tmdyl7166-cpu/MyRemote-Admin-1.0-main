import subprocess
import os

env = os.environ.copy()
env["PYTHONPATH"] = "/workspaces/MyRemote-Admin-1.0-main"
result = subprocess.run(
    ["/workspaces/MyRemote-Admin-1.0-main/backend/venv/bin/python", "-m", "backend.scripts.create_initial_admin"],
    cwd="/workspaces/MyRemote-Admin-1.0-main",
    env=env,
    capture_output=True,
    text=True,
    timeout=30,
)
print("STDOUT:", result.stdout)
print("STDERR:", result.stderr)
print("RC:", result.returncode)