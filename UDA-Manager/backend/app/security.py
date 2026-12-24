import os,jwt
from datetime import datetime,timedelta,timezone
from passlib.context import CryptContext
from fastapi import Depends,HTTPException
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
pwd=CryptContext(schemes=["bcrypt"],deprecated="auto")
bearer=HTTPBearer(auto_error=False)
SECRET=os.getenv("UDA_JWT_SECRET","DEV_ONLY_CHANGE_THIS_SECRET")
def hashpw(p): return pwd.hash(p)
def checkpw(p,h): return pwd.verify(p,h)
def token_for(u): return jwt.encode({"sub":u,"exp":datetime.now(timezone.utc)+timedelta(hours=12)},SECRET,algorithm="HS256")
def admin(c:HTTPAuthorizationCredentials=Depends(bearer)):
    if not c: raise HTTPException(401,"需要管理员登录")
    try: return jwt.decode(c.credentials,SECRET,algorithms=["HS256"])["sub"]
    except Exception: raise HTTPException(401,"令牌无效或过期")
def enroll(t):
    if not t or t!=os.getenv("UDA_ENROLLMENT_TOKEN","DEV_ENROLLMENT_TOKEN"): raise HTTPException(403,"注册令牌无效")
