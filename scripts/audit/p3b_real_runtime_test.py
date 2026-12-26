#!/usr/bin/env python3
"""P3-B 真实运行时与推理测试（正式后端 API 路径）。"""

import json
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8000/api/v1"
TOKEN = Path("/tmp/kilo/token.txt").read_text().strip()
MODEL = Path("/tmp/kilo/model_ref.txt").read_text().strip()
INSTANCE = Path("/tmp/kilo/instance_ref.txt").read_text().strip()
RESULTS = {}


def req(method, path, data=None, timeout=180):
    url = BASE + path
    body = None if data is None else json.dumps(data).encode()
    r = urllib.request.Request(url, data=body, method=method)
    r.add_header("Authorization", "Bearer " + TOKEN)
    if body is not None:
        r.add_header("Content-Type", "application/json")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(r, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode())
            return resp.status, payload, round(time.perf_counter() - t0, 3)
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read().decode())
        except Exception:
            payload = {"raw": e.read().decode()[:300]}
        return e.code, payload, round(time.perf_counter() - t0, 3)
    except Exception as e:
        return 0, {"error": str(e)}, round(time.perf_counter() - t0, 3)


def step(name, fn):
    print(f"\n=== {name} ===")
    try:
        out = fn()
        RESULTS[name] = out
        print(json.dumps(out, ensure_ascii=False, indent=2)[:1500])
    except Exception as e:
        RESULTS[name] = {"exception": str(e)}
        print("EXCEPTION:", e)


# 1. 健康检查
def t_health():
    code, data, el = req("POST", f"/models/instances/{INSTANCE}/health-check")
    return {"http": code, "elapsed_s": el, "status": data.get("status"), "live_status": data.get("live_status"),
            "healthy": data.get("live", {}).get("healthy"), "alive": data.get("live", {}).get("alive")}

step("health_check", t_health)

# 2. 状态查询
def t_status():
    code, data, el = req("GET", f"/models/instances/{INSTANCE}/status")
    return {"http": code, "elapsed_s": el, "status": data.get("status"), "effective_status": data.get("effective_status")}

step("status_query", t_status)

# 3. 简单推理
def t_simple():
    code, data, el = req("POST", f"/models/{MODEL}/test-runs", {
        "instance_ref": INSTANCE, "prompt": "Say hello in one short sentence.", "max_tokens": 32, "temperature": 0.2
    })
    return {"http": code, "elapsed_s": el, "status": data.get("status"), "latency_ms": data.get("latency_ms"),
            "completion_tokens": data.get("completion_tokens"), "tokens_per_second": data.get("tokens_per_second"),
            "reply": data.get("result_summary", {}).get("reply_preview")}

step("simple_inference", t_simple)

# 4. 多轮上下文（单请求内嵌对话历史）
def t_multiturn():
    prompt = "User: What is 2+2?\nAssistant: 4.\nUser: What is that plus 3?"
    code, data, el = req("POST", f"/models/{MODEL}/test-runs", {
        "instance_ref": INSTANCE, "prompt": prompt, "max_tokens": 32, "temperature": 0.2
    })
    return {"http": code, "elapsed_s": el, "status": data.get("status"), "latency_ms": data.get("latency_ms"),
            "completion_tokens": data.get("completion_tokens"), "reply": data.get("result_summary", {}).get("reply_preview")}

step("multiturn_context", t_multiturn)

# 5. 不同生成长度
def t_genlen():
    out = {}
    for mt in (8, 64, 256):
        code, data, el = req("POST", f"/models/{MODEL}/test-runs", {
            "instance_ref": INSTANCE, "prompt": "Count from 1 to 20.", "max_tokens": mt, "temperature": 0.2
        })
        out[str(mt)] = {"http": code, "status": data.get("status"), "latency_ms": data.get("latency_ms"),
                        "completion_tokens": data.get("completion_tokens"), "elapsed_s": el}
    return out

step("generation_lengths", t_genlen)

# 6. 错误参数
def t_errors():
    out = {}
    cases = {
        "empty_prompt": {"instance_ref": INSTANCE, "prompt": "", "max_tokens": 16, "temperature": 0.2},
        "max_tokens_0": {"instance_ref": INSTANCE, "prompt": "hi", "max_tokens": 0, "temperature": 0.2},
        "temp_3": {"instance_ref": INSTANCE, "prompt": "hi", "max_tokens": 16, "temperature": 3.0},
        "max_tokens_9999": {"instance_ref": INSTANCE, "prompt": "hi", "max_tokens": 9999, "temperature": 0.2},
    }
    for name, payload in cases.items():
        code, data, el = req("POST", f"/models/{MODEL}/test-runs", payload)
        out[name] = {"http": code, "code": data.get("detail", {}).get("code") if isinstance(data.get("detail"), dict) else data.get("detail")}
    return out

step("error_params", t_errors)

# 7. 停止后请求
def t_stop_then_request():
    code, data, el = req("POST", f"/models/instances/{INSTANCE}/stop")
    r1 = {"stop_http": code, "stop_elapsed": el, "status": data.get("status")}
    code2, data2, el2 = req("POST", f"/models/{MODEL}/test-runs", {
        "instance_ref": INSTANCE, "prompt": "hi", "max_tokens": 8, "temperature": 0.2
    })
    r1["request_after_stop_http"] = code2
    r1["request_after_stop_detail"] = data2.get("detail")
    return r1

step("stop_then_request", t_stop_then_request)

# 8. 重新加载
def t_reload():
    code, data, el = req("POST", f"/models/instances/{INSTANCE}/load")
    r = {"load_http": code, "load_elapsed": el, "status": data.get("status"), "pid": data.get("process_id")}
    # verify inference works
    code2, data2, el2 = req("POST", f"/models/{MODEL}/test-runs", {
        "instance_ref": INSTANCE, "prompt": "Reply with OK.", "max_tokens": 8, "temperature": 0.1
    })
    r["inference_http"] = code2
    r["inference_status"] = data2.get("status")
    r["reply"] = data2.get("result_summary", {}).get("reply_preview")
    return r

step("reload", t_reload)

# 9. 并发请求
def t_concurrent():
    import concurrent.futures

    def one(i):
        code, data, el = req("POST", f"/models/{MODEL}/test-runs", {
            "instance_ref": INSTANCE, "prompt": f"Say number {i}.", "max_tokens": 8, "temperature": 0.2
        })
        return {"i": i, "http": code, "status": data.get("status"), "elapsed": el}

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = [ex.submit(one, i) for i in range(4)]
        res = [f.result() for f in concurrent.futures.as_completed(futs)]
    return {"results": res, "success_count": sum(1 for r in res if r["status"] == "SUCCEEDED")}

step("concurrent_requests", t_concurrent)

# 10. 连续推理
def t_continuous():
    succ = 0
    lats = []
    for i in range(20):
        code, data, el = req("POST", f"/models/{MODEL}/test-runs", {
            "instance_ref": INSTANCE, "prompt": "Hello.", "max_tokens": 8, "temperature": 0.2
        })
        if data.get("status") == "SUCCEEDED":
            succ += 1
        lats.append(data.get("latency_ms"))
    return {"total": 20, "success": succ, "latency_ms_list": lats}

step("continuous_inference", t_continuous)

Path("/tmp/kilo/p3b_runtime_results.json").write_text(json.dumps(RESULTS, ensure_ascii=False, indent=2))
print("\nSAVED /tmp/kilo/p3b_runtime_results.json")
