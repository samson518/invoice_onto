from typing import List, Optional, Tuple

from psycopg_pool import AsyncConnectionPool

from .models import CaseItem, TrendData, SummaryData


class DashboardDB:
    def __init__(self, pool: AsyncConnectionPool):
        self._pool = pool

    async def get_cases(
        self,
        page: int = 1,
        page_size: int = 20,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        types: Optional[List[str]] = None,
        status: Optional[str] = None,
        risk_level: Optional[str] = None,
        id_filter: Optional[str] = None,
        name_filter: Optional[str] = None,
        trigger_date_start: Optional[str] = None,
        trigger_date_end: Optional[str] = None,
        last_process_date_start: Optional[str] = None,
        last_process_date_end: Optional[str] = None,
    ) -> Tuple[List[CaseItem], int]:
        query = """
            SELECT 
                a.alert_id AS id,
                COALESCE(CAST(m.id AS TEXT), a.alert_id) AS sid,
                a.rule_name AS name,
                CASE a.case_states 
                    WHEN '地下钱庄' THEN 'underground_bank'
                    WHEN '电信诈骗' THEN 'telecom_fraud'
                    ELSE 'other'
                END AS type,
                TO_CHAR(a.alert_time, 'YYYY-MM-DD') AS trigger_date,
                CASE a.status
                    WHEN 'NEW' THEN 'pending'
                    WHEN 'REVIEWING' THEN 'processing'
                    ELSE 'completed'
                END AS status,
                CASE a.alert_level
                    WHEN 'CRITICAL' THEN 'high'
                    WHEN 'WARNING' THEN 'medium'
                    ELSE 'low'
                END AS risk_level,
                TO_CHAR(a.reviewed_at, 'YYYY-MM-DD') AS last_process_date
            FROM aml_alert a
            LEFT JOIN sandbox_mappings m ON a.alert_id = m.alert_id
            WHERE 1=1
        """
        params = []

        if start_date:
            query += " AND a.alert_time >= %s"
            params.append(f"{start_date} 00:00:00")

        if end_date:
            query += " AND a.alert_time <= %s"
            params.append(f"{end_date} 23:59:59")

        if types and len(types) > 0:
            type_mapping = {
                "underground_bank": "地下钱庄",
                "telecom_fraud": "电信诈骗",
                "other": "其他"
            }
            type_values = [type_mapping.get(t, t) for t in types]
            query += f" AND a.case_states IN ({','.join(['%s'] * len(type_values))})"
            params.extend(type_values)

        if status:
            status_mapping = {
                "pending": "NEW",
                "processing": "REVIEWING",
                "completed": ["CONFIRMED", "DISMISSED"]
            }
            status_val = status_mapping.get(status)
            if isinstance(status_val, list):
                query += f" AND a.status IN ({','.join(['%s'] * len(status_val))})"
                params.extend(status_val)
            else:
                query += " AND a.status = %s"
                params.append(status_val)

        if risk_level:
            risk_mapping = {
                "high": "CRITICAL",
                "medium": "WARNING",
                "low": "INFO"
            }
            query += " AND a.alert_level = %s"
            params.append(risk_mapping.get(risk_level, risk_level))

        if id_filter:
            query += " AND LOWER(a.alert_id) LIKE %s"
            params.append(f"%{id_filter.lower()}%")

        if name_filter:
            query += " AND LOWER(a.rule_name) LIKE %s"
            params.append(f"%{name_filter.lower()}%")

        if trigger_date_start:
            query += " AND a.alert_time >= %s"
            params.append(f"{trigger_date_start} 00:00:00")

        if trigger_date_end:
            query += " AND a.alert_time <= %s"
            params.append(f"{trigger_date_end} 23:59:59")

        if last_process_date_start:
            query += " AND a.reviewed_at >= %s"
            params.append(f"{last_process_date_start} 00:00:00")

        if last_process_date_end:
            query += " AND a.reviewed_at <= %s"
            params.append(f"{last_process_date_end} 23:59:59")

        count_query = query.replace(
            """SELECT 
                a.alert_id AS id,
                COALESCE(CAST(m.id AS TEXT), a.alert_id) AS sid,
                a.rule_name AS name,
                CASE a.case_states 
                    WHEN '地下钱庄' THEN 'underground_bank'
                    WHEN '电信诈骗' THEN 'telecom_fraud'
                    ELSE 'other'
                END AS type,
                TO_CHAR(a.alert_time, 'YYYY-MM-DD') AS trigger_date,
                CASE a.status
                    WHEN 'NEW' THEN 'pending'
                    WHEN 'REVIEWING' THEN 'processing'
                    ELSE 'completed'
                END AS status,
                CASE a.alert_level
                    WHEN 'CRITICAL' THEN 'high'
                    WHEN 'WARNING' THEN 'medium'
                    ELSE 'low'
                END AS risk_level,
                TO_CHAR(a.reviewed_at, 'YYYY-MM-DD') AS last_process_date
            FROM""",
            "SELECT COUNT(*) FROM"
        )

        query += " ORDER BY a.alert_time DESC LIMIT %s OFFSET %s"
        params.append(page_size)
        params.append((page - 1) * page_size)

        async with self._pool.connection() as conn:
            count_result = await conn.execute(count_query, tuple(params[:-2]))
            count_row = await count_result.fetchone()
            total = count_row[0] if count_row else 0

            result = await conn.execute(query, tuple(params))
            rows = await result.fetchall()

        items = []
        for row in rows:
            items.append(CaseItem(
                id=row[0],
                sid=row[1],
                name=row[2],
                type=row[3],
                triggerDate=row[4],
                status=row[5],
                riskLevel=row[6],
                lastProcessDate=row[7] if row[7] else None
            ))

        return items, total

    async def get_trend(self, start_date: str, end_date: str) -> List[TrendData]:
        query = """
            SELECT 
                DATE(a.alert_time) AS date,
                SUM(CASE WHEN a.case_states = '地下钱庄' THEN 1 ELSE 0 END) AS underground_bank_count,
                SUM(CASE WHEN a.case_states = '电信诈骗' THEN 1 ELSE 0 END) AS telecom_fraud_count,
                SUM(CASE WHEN a.case_states = '其他' THEN 1 ELSE 0 END) AS other_count,
                SUM(CASE WHEN a.status = 'NEW' THEN 1 ELSE 0 END) AS pending_count,
                SUM(CASE WHEN a.alert_level = 'CRITICAL' THEN 1 ELSE 0 END) AS high_risk_count
            FROM aml_alert a
            WHERE a.alert_time BETWEEN %s AND %s
            GROUP BY DATE(a.alert_time)
            ORDER BY date;
        """

        async with self._pool.connection() as conn:
            result = await conn.execute(
                query,
                (f"{start_date} 00:00:00", f"{end_date} 23:59:59")
            )
            rows = await result.fetchall()

        items = []
        for row in rows:
            items.append(TrendData(
                date=str(row[0]),
                undergroundBankCount=row[1] or 0,
                telecomFraudCount=row[2] or 0,
                otherCount=row[3] or 0,
                pendingCount=row[4] or 0,
                highRiskCount=row[5] or 0
            ))

        return items

    async def get_summary(self) -> List[SummaryData]:
        query = """
            SELECT 
                TO_CHAR(a.alert_time, 'YYYY-MM') AS date,
                SUM(CASE WHEN a.case_states = '地下钱庄' THEN 1 ELSE 0 END) AS underground_bank_count,
                SUM(CASE WHEN a.case_states = '电信诈骗' THEN 1 ELSE 0 END) AS telecom_fraud_count,
                SUM(CASE WHEN a.case_states = '其他' THEN 1 ELSE 0 END) AS other_count,
                SUM(CASE WHEN a.status = 'NEW' THEN 1 ELSE 0 END) AS pending_count,
                SUM(CASE WHEN a.alert_level = 'CRITICAL' THEN 1 ELSE 0 END) AS high_risk_count
            FROM aml_alert a
            GROUP BY TO_CHAR(a.alert_time, 'YYYY-MM')
            ORDER BY date;
        """

        async with self._pool.connection() as conn:
            result = await conn.execute(query)
            rows = await result.fetchall()

        items = []
        for row in rows:
            items.append(SummaryData(
                date=row[0],
                undergroundBankCount=row[1] or 0,
                telecomFraudCount=row[2] or 0,
                otherCount=row[3] or 0,
                pendingCount=row[4] or 0,
                highRiskCount=row[5] or 0
            ))

        return items