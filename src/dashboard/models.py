from typing import List, Optional

from pydantic import BaseModel


class CaseItem(BaseModel):
    id: str
    sid: str
    name: str
    type: str
    triggerDate: str
    status: str
    riskLevel: str
    lastProcessDate: Optional[str] = None


class TrendData(BaseModel):
    date: str
    undergroundBankCount: int
    telecomFraudCount: int
    otherCount: int
    pendingCount: int
    highRiskCount: int


class SummaryData(BaseModel):
    date: str
    undergroundBankCount: int
    telecomFraudCount: int
    otherCount: int
    pendingCount: int
    highRiskCount: int


class CaseListResponse(BaseModel):
    list: List[CaseItem]
    total: int
    page: int
    pageSize: int