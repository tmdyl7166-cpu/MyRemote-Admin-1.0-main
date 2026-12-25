import json, urllib.request

token = open("p2e_token.txt", encoding="utf-8").read().strip()

def get(path):
    req = urllib.request.Request("http://127.0.0.1:8011" + path, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))

ov = get("/api/v1/redteam/info/capabilities")
print("categories_total:", ov["categories_total"], "| fields_total:", ov["fields_total"])
print("by_capability:", ov["by_capability_status"])
print("records_total:", ov["records_total"], "| high_sensitivity:", ov["high_sensitivity_total"])
for item in ov["categories"]:
    print(" ", item["code"], item["name"], "->", item["capability_status_label"], "| records", item["records_total"], "| sources", [(s["ref"], s["exists"], s["rows"]) for s in item["sources"]])

detail = get("/api/v1/redteam/info/capabilities/website")
print("detail:", detail["name"], "| fields", detail["field_count"], "| result_status", detail["result_status"], "| records", len(detail["records"]))
print("sample keys:", list(detail["sample_structure"]["fields"].keys()))
recs = get("/api/v1/redteam/info/records")
print("records endpoint total:", recs["total"])
