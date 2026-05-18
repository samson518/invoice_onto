import json
import os
from typing import List, Optional

from fastapi import APIRouter, Query, HTTPException

from config import project_root

from .db import DashboardDB
from .models import CaseItem, CaseListResponse, TrendData, SummaryData

dashboard_router = APIRouter(
    prefix="/dashboard",
    tags=["dashboard"],
    responses={404: {"description": "Not found"}},
)

_db: DashboardDB | None = None


def init_db(pool):
    global _db
    _db = DashboardDB(pool)


@dashboard_router.get("/overview")
async def get_overview():
    """
    获取大屏概览数据
    """
    return {
        "message": "Dashboard API",
        "note": "提供反洗钱案例数据支持"
    }


@dashboard_router.get("/cases", response_model=CaseListResponse)
async def get_cases(
    page: int = Query(1, ge=1),
    pageSize: int = Query(20, ge=1),
    startDate: Optional[str] = Query(None),
    endDate: Optional[str] = Query(None),
    types: Optional[List[str]] = Query(None),
    status: Optional[str] = Query(None),
    riskLevel: Optional[str] = Query(None),
    id: Optional[str] = Query(None),
    name: Optional[str] = Query(None),
    triggerDateStart: Optional[str] = Query(None),
    triggerDateEnd: Optional[str] = Query(None),
    lastProcessDateStart: Optional[str] = Query(None),
    lastProcessDateEnd: Optional[str] = Query(None),
):
    """
    获取案例列表
    """
    if not _db:
        raise HTTPException(status_code=503, detail="Database not initialized")

    try:
        list_data, total = await _db.get_cases(
            page=page,
            page_size=pageSize,
            start_date=startDate,
            end_date=endDate,
            types=types,
            status=status,
            risk_level=riskLevel,
            id_filter=id,
            name_filter=name,
            trigger_date_start=triggerDateStart,
            trigger_date_end=triggerDateEnd,
            last_process_date_start=lastProcessDateStart,
            last_process_date_end=lastProcessDateEnd,
        )

        return CaseListResponse(
            list=list_data,
            total=total,
            page=page,
            pageSize=pageSize,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@dashboard_router.get("/trend", response_model=List[TrendData])
async def get_trend(
    startDate: str = Query(...),
    endDate: str = Query(...),
):
    """
    获取趋势数据（按日统计）
    """
    if not _db:
        print("get_trend Database not initialized")
        raise HTTPException(status_code=503, detail="Database not initialized")

    try:
        return await _db.get_trend(start_date=startDate, end_date=endDate)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@dashboard_router.get("/summary", response_model=List[SummaryData])
async def get_summary():
    """
    获取月度汇总数据
    """
    if not _db:
        print("get_summary Database not initialized")
        raise HTTPException(status_code=503, detail="Database not initialized")

    try:
        return await _db.get_summary()
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@dashboard_router.get("/export-to-mock")
async def export_to_mock():
    """
    将数据库数据导出到 mock 文件，方便定位问题
    """
    if not _db:
        raise HTTPException(status_code=503, detail="Database not initialized")

    try:
        # 获取所有案例数据（不分页）
        cases, _ = await _db.get_cases(page=1, page_size=1000)
        
        # 获取趋势数据（取最近1年）
        from datetime import datetime, timedelta
        end_date = datetime.now().strftime("%Y-%m-%d")
        start_date = (datetime.now() - timedelta(days=365)).strftime("%Y-%m-%d")
        trend = await _db.get_trend(start_date=start_date, end_date=end_date)
        
        # 获取汇总数据
        summary = await _db.get_summary()

        # 构建 mock 数据格式
        mock_data = {
            "trend": [item.dict() for item in trend],
            "summary": [item.dict() for item in summary],
            "cases": [item.dict() for item in cases]
        }

        # 写入 mock 文件
        mock_file_path = os.path.join(project_root, "web", "public", "mock", "dashboard_cases.json")
        with open(mock_file_path, "w", encoding="utf-8") as f:
            json.dump(mock_data, f, ensure_ascii=False, indent=2)

        return {
            "status": "success",
            "message": f"数据已导出到 {mock_file_path}",
            "cases_count": len(cases),
            "trend_count": len(trend),
            "summary_count": len(summary)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))