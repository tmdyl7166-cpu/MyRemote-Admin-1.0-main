"""文件监听：忽略规则、去抖、真实 watchdog 事件。"""

import time
from pathlib import Path

from agent.file_watcher import FileWatcher, should_ignore


def test_ignore_rules():
    root = Path("/repo")
    assert should_ignore(root, "node_modules/react/index.js")
    assert should_ignore(root, "backend/venv/Lib/site-packages/x.py")
    assert should_ignore(root, ".git/HEAD")
    assert should_ignore(root, "frontend/src/App.tsx.bak-20261224")
    assert should_ignore(root, "x.pyc")
    assert should_ignore(root, "development-monitor/database/monitor.db")
    assert not should_ignore(root, "backend/services/executor.py")
    assert not should_ignore(root, "FEATURE_ACCEPTANCE_MATRIX.md")


def test_handle_emits_and_debounces(tmp_path):
    seen = []

    def emit(event_type, title, message, payload, severity="info"):
        seen.append((event_type, title, payload, severity))

    watcher = FileWatcher(tmp_path, emit, debounce=0.3)
    file = tmp_path / "backend" / "main.py"
    file.parent.mkdir(parents=True)
    file.write_text("print('x')", encoding="utf-8")

    watcher.handle("created", str(file))
    watcher.handle("modified", str(file))
    watcher.handle("modified", str(file))  # 去抖窗口内重复修改应被吞掉
    watcher.handle("deleted", str(file))

    types = [s[0] for s in seen]
    assert types == ["file_created", "file_modified", "file_deleted"]
    assert seen[0][2]["path"] == "backend/main.py"
    assert seen[0][2]["ext"] == ".py"


def test_ignored_path_emits_nothing(tmp_path):
    seen = []
    watcher = FileWatcher(tmp_path, lambda *a, **k: seen.append(a))
    assert watcher.handle("created", str(tmp_path / "node_modules" / "a.js")) is None
    assert seen == []


def test_real_watchdog_detects_new_file(tmp_path):
    seen = []

    def emit(event_type, title, message, payload, severity="info"):
        seen.append((event_type, payload.get("path")))

    watcher = FileWatcher(tmp_path, emit).start()
    try:
        target = tmp_path / "e2e_probe.py"
        target.write_text("# probe", encoding="utf-8")
        deadline = time.time() + 8
        while time.time() < deadline and not seen:
            time.sleep(0.05)
        assert any(path == "e2e_probe.py" for _, path in seen), seen
    finally:
        watcher.stop()
