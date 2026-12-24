"""工具台账 API（攻方 / 防御 / 靶场 / 逆向）

- GET  /attack-tools           列出工具（自然语言说明 + 真实探测状态）
- GET  /attack-tools/summary   按组统计“装了多少、缺多少”
- POST /attack-tools/detect    管理员触发一次真实探测并写回状态

状态只来自真实探测（`shutil.which` + 版本命令），本接口不安装任何东西。
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.core.security import get_current_admin_user, get_current_user
from backend.db.base import get_db
from backend.db.models import Users
from backend.services import attack_tools as tools_service

router = APIRouter(prefix="/attack-tools", tags=["attack-tools"])


@router.get("")
async def list_attack_tools(
    group: Optional[str] = None,
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
) -> List[Dict[str, Any]]:
    rows = tools_service.list_tools(db, group=group, status=status_filter)
    return [tools_service.tool_to_dict(row) for row in rows]


@router.get("/summary")
async def attack_tools_summary(
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_user),
) -> Dict[str, Any]:
    return tools_service.summary(db)


@router.post("/detect")
async def detect_attack_tools(
    group: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: Users = Depends(get_current_admin_user),
) -> Dict[str, Any]:
    """真实刷新：逐个 `shutil.which` + 版本命令，写回 installed / not_installed。"""
    return tools_service.refresh(db, group=group)
