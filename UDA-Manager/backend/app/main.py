import os,json,uuid
from datetime import datetime,timezone,timedelta
from fastapi import FastAPI,Depends,HTTPException,Header
from fastapi.responses import HTMLResponse
from pydantic import BaseModel,Field
from sqlalchemy.orm import Session
from sqlalchemy import desc
from .db import Base,engine,get_db,Session as DBSession
from .models import Admin,Device,Grant,Task,Audit,utcnow
from .security import hashpw,checkpw,token_for,admin,enroll
from pathlib import Path
app=FastAPI(title="UDA Manager",version="0.1.0")
Base.metadata.create_all(bind=engine)
@app.on_event("startup")
def init():
    db=DBSession()
    try:
        u=os.getenv("UDA_ADMIN_USER","admin"); p=os.getenv("UDA_ADMIN_PASSWORD","")
        if not p: p="ChangeMe-Immediately-123!"
        if not db.query(Admin).filter_by(username=u).first():
            db.add(Admin(username=u,password_hash=hashpw(p))); db.commit()
    finally: db.close()
def log(db,actor,action,target="",detail=""):
    db.add(Audit(actor=actor,action=action,target=target,detail=detail)); db.commit()
class Login(BaseModel): username:str; password:str
class Reg(BaseModel):
    name:str=Field(min_length=1,max_length=160)
    platform:str=Field(min_length=2,max_length=40)
    agent_version:str="0.1.0"
class Beat(BaseModel): device_id:str; agent_version:str="0.1.0"
class TaskIn(BaseModel):
    device_id:str; task_type:str; payload:dict={}
    requires_consent:bool=True
class Result(BaseModel): status:str; result:str=""
class GrantIn(BaseModel): permission:str; granted:bool
@app.get("/",response_class=HTMLResponse)
def home(): return Path("backend/app/static/index.html").read_text(encoding="utf-8")
@app.get("/health")
def health(): return {"status":"ok","version":"0.1.0"}
@app.post("/api/v1/auth/login")
def login(x:Login,db:Session=Depends(get_db)):
    a=db.query(Admin).filter_by(username=x.username).first()
    if not a or not checkpw(x.password,a.password_hash): raise HTTPException(401,"用户名或密码错误")
    return {"access_token":token_for(a.username),"token_type":"bearer"}
@app.get("/api/v1/devices")
def devices(user=Depends(admin),db:Session=Depends(get_db)):
    cutoff=datetime.now(timezone.utc)-timedelta(seconds=90); out=[]
    for d in db.query(Device).order_by(desc(Device.last_seen)).all():
        seen=d.last_seen if d.last_seen.tzinfo else d.last_seen.replace(tzinfo=timezone.utc)
        out.append({"id":d.id,"name":d.name,"platform":d.platform,"agent_version":d.agent_version,"status":"disabled" if d.disabled else ("online" if seen>cutoff else "offline"),"last_seen":d.last_seen.isoformat()})
    return out
@app.post("/api/v1/devices/register")
def register(x:Reg,x_enrollment_token:str=Header(default=""),db:Session=Depends(get_db)):
    enroll(x_enrollment_token); did=str(uuid.uuid4())
    db.add(Device(id=did,name=x.name,platform=x.platform,agent_version=x.agent_version)); db.commit()
    log(db,"device:"+did,"device.registered",did,x.platform)
    return {"device_id":did,"device_token":did}
@app.post("/api/v1/devices/heartbeat")
def heartbeat(x:Beat,x_device_token:str=Header(default=""),db:Session=Depends(get_db)):
    d=db.get(Device,x.device_id)
    if not d or x_device_token!=d.id: raise HTTPException(401,"设备身份验证失败")
    if d.disabled: raise HTTPException(403,"设备已禁用")
    d.last_seen=utcnow(); d.agent_version=x.agent_version; db.commit()
    return {"ok":True}
@app.get("/api/v1/devices/{did}/grants")
def grants(did:str,user=Depends(admin),db:Session=Depends(get_db)):
    return [{"permission":g.permission,"granted":g.granted,"source":g.source} for g in db.query(Grant).filter_by(device_id=did).all()]
@app.put("/api/v1/devices/{did}/grants")
def revoke(did:str,x:GrantIn,user=Depends(admin),db:Session=Depends(get_db)):
    if not db.get(Device,did): raise HTTPException(404,"设备不存在")
    if x.granted: raise HTTPException(403,"管理员不能代替设备用户同意授权")
    g=db.query(Grant).filter_by(device_id=did,permission=x.permission).first()
    if not g: db.add(Grant(device_id=did,permission=x.permission,granted=False,source="admin_revoke"))
    else: g.granted=False; g.source="admin_revoke"; g.decided_at=utcnow()
    db.commit(); log(db,user,"grant.revoked",did,x.permission)
    return {"ok":True,"granted":False}
@app.post("/api/v1/tasks")
def create_task(x:TaskIn,user=Depends(admin),db:Session=Depends(get_db)):
    if not db.get(Device,x.device_id): raise HTTPException(404,"设备不存在")
    if x.task_type not in {"health.check","agent.info","user.notify","clipboard.write"}: raise HTTPException(400,"任务类型不在白名单")
    if x.task_type=="clipboard.write":
        g=db.query(Grant).filter_by(device_id=x.device_id,permission="clipboard.write",granted=True).first()
        if not g: raise HTTPException(403,"设备未授权剪切板写入")
    t=Task(device_id=x.device_id,task_type=x.task_type,payload=json.dumps(x.payload,ensure_ascii=False))
    db.add(t); db.commit(); db.refresh(t); log(db,user,"task.created",str(t.id),x.task_type)
    return {"id":t.id,"status":t.status}
@app.get("/api/v1/devices/{did}/tasks")
def poll(did:str,x_device_token:str=Header(default=""),db:Session=Depends(get_db)):
    if x_device_token!=did or not db.get(Device,did): raise HTTPException(401,"设备身份验证失败")
    rows=db.query(Task).filter_by(device_id=did,status="queued").order_by(Task.id).limit(10).all(); out=[]
    for t in rows:
        t.status="dispatched"; t.updated_at=utcnow()
        out.append({"id":t.id,"task_type":t.task_type,"payload":json.loads(t.payload)})
    db.commit(); return out
@app.post("/api/v1/tasks/{tid}/result")
def result(tid:int,x:Result,x_device_token:str=Header(default=""),db:Session=Depends(get_db)):
    t=db.get(Task,tid)
    if not t or x_device_token!=t.device_id: raise HTTPException(401,"设备身份验证失败")
    if x.status not in {"succeeded","failed","awaiting_approval","cancelled"}: raise HTTPException(400,"非法状态")
    t.status=x.status;t.result=x.result[:4000];t.updated_at=utcnow();db.commit()
    log(db,"device:"+t.device_id,"task.result",str(tid),x.status);return {"ok":True}
@app.get("/api/v1/tasks")
def tasks(user=Depends(admin),db:Session=Depends(get_db)):
    return [{"id":t.id,"device_id":t.device_id,"task_type":t.task_type,"status":t.status,"result":t.result} for t in db.query(Task).order_by(desc(Task.id)).limit(200)]
@app.get("/api/v1/audit")
def audits(user=Depends(admin),db:Session=Depends(get_db)):
    return [{"id":a.id,"actor":a.actor,"action":a.action,"target":a.target,"detail":a.detail,"created_at":a.created_at.isoformat()} for a in db.query(Audit).order_by(desc(Audit.id)).limit(300)]
