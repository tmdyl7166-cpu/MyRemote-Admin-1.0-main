import argparse,platform,time,json,sys,requests
VERSION="0.1.0"
def main():
 p=argparse.ArgumentParser();p.add_argument("--server",required=True);p.add_argument("--enrollment-token",required=True);p.add_argument("--name",default=platform.node());p.add_argument("--interval",type=int,default=15);a=p.parse_args();base=a.server.rstrip("/")
 r=requests.post(base+"/api/v1/devices/register",headers={"X-Enrollment-Token":a.enrollment_token},json={"name":a.name,"platform":platform.system().lower(),"agent_version":VERSION},timeout=15);r.raise_for_status();v=r.json();did=v["device_id"];h={"X-Device-Token":v["device_token"]};print("UDA 已注册",did,"；Ctrl+C 退出")
 while True:
  try:
   requests.post(base+"/api/v1/devices/heartbeat",headers=h,json={"device_id":did,"agent_version":VERSION},timeout=10).raise_for_status()
   ts=requests.get(base+f"/api/v1/devices/{did}/tasks",headers=h,timeout=10);ts.raise_for_status()
   for t in ts.json():
    typ=t["task_type"];status="succeeded"
    if typ=="health.check": result=json.dumps({"platform":platform.platform(),"python":platform.python_version(),"healthy":True})
    elif typ=="agent.info": result=json.dumps({"name":a.name,"platform":platform.system(),"version":VERSION})
    elif typ=="user.notify": result="设备终端通知："+str(t["payload"].get("message",""));print("\n"+result+"\n")
    elif typ=="clipboard.write": status="awaiting_approval";result="拒绝后台静默修改；需要原生 UI 和设备用户现场确认"
    else: status="failed";result="任务类型不在本地白名单"
    requests.post(base+f"/api/v1/tasks/{t['id']}/result",headers=h,json={"status":status,"result":result},timeout=10).raise_for_status()
   print("心跳正常；本轮任务",len(ts.json()))
  except KeyboardInterrupt: print("Agent 已退出");return
  except Exception as e: print("通信异常",e,file=sys.stderr)
  time.sleep(max(5,a.interval))
if __name__=="__main__":main()
