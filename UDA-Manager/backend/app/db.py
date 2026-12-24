import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
URL=os.getenv("UDA_DATABASE_URL","sqlite:///./uda.db")
engine=create_engine(URL,connect_args={"check_same_thread":False} if URL.startswith("sqlite") else {},pool_pre_ping=True)
Session=sessionmaker(bind=engine,autoflush=False)
class Base(DeclarativeBase): pass
def get_db():
    db=Session()
    try: yield db
    finally: db.close()
