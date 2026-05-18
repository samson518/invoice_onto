#!/usr/bin/env python3
"""
AML 验证数据生成器 v3

核心理念:
  - transaction 是裸交易事实，不含任何判断
  - alert 是模拟规则引擎从裸流水中触发的警报
  - alert_detail 是触发规则的最小证据交易集
  - 刻意制造误报（正常大额交易触发了规则但实际合理）

场景:
  A. 电信诈骗: 受害者→骗子(一级卡)→二级卡→ATM取现
  B. 地下钱庄: 正常企业→收单壳公司→归集→虚假贸易
  C. 正常对照: 正常企业间交易、个人日常消费

用法:
  python generate_aml_data.py                    # 小样本 (~40笔交易)
  python generate_aml_data.py --large            # 大样本 (~500笔)
"""
import argparse, random, os
from datetime import datetime, timedelta, timezone

NOW = datetime.now(timezone.utc)

# ============================================================
#  企业账户主设备映射（account_id → (主设备, 备用设备)）
#  每个企业 80% 交易用主设备，20% 用备用设备
# ============================================================
_ENTERPRISE_DEVICES = {
    'ACCT107': ('DEV-NORM-07', 'DEV-NORM-13'),  # 雅韵服饰
    'ACCT108': ('DEV-NORM-08', 'DEV-NORM-14'),  # 锐芯电子
    'ACCT109': ('DEV-NORM-09', 'DEV-NORM-15'),  # 百味食品
    'ACCT110': ('DEV-NORM-10', 'DEV-NORM-16'),  # 金运物流
    'ACCT111': ('DEV-NORM-11', 'DEV-NORM-17'),  # 博睿咨询
    'ACCT112': ('DEV-NORM-12', 'DEV-NORM-18'),  # 金鼎地产
    'ACCT113': ('DEV-NORM-19', 'DEV-NORM-20'),  # 恒信贸易（新增灰区客户）
}

# 诈骗/地下钱庄场景账户初始余额（根据精心设计的余额链反推）
_SCENARIO_INIT_BALANCE = {
    'ACCT001': 250000.00,   # 50000 + 200000（TX0001 交易前）
    'ACCT002': 0.00,        # 新开户空户
    'ACCT003': 0.00,
    'ACCT004': 0.00,
    'ACCT005': 0.00,        # 壳公司，余额来自入金
    'ACCT006': 0.00,
    'ACCT007': 0.00,
    'ACCT008': 0.00,
}

_SCENARIO_ACCOUNTS = frozenset(_SCENARIO_INIT_BALANCE.keys())

# ============================================================
#  全局序列号
# ============================================================
class Seq:
    _tx = 0
    _alert = 0
    @classmethod
    def next_tx(cls):
        cls._tx += 1
        return f"TX{cls._tx:04d}"
    @classmethod
    def next_alert(cls):
        cls._alert += 1
        return f"ALT{cls._alert:03d}"

# ============================================================
#  数据容器
# ============================================================
CUSTOMERS  = []
ACCOUNTS   = []
TRANSACTIONS = []
ALERTS     = []
ALERT_DETAILS = []

# ============================================================
#  工具函数
# ============================================================
def fmt_ts(dt):
    return dt.strftime("'%Y-%m-%d %H:%M:%S'") + "::timestamptz"

def fmt_date(d):
    return f"'{d.strftime('%Y-%m-%d')}'::date"

def fmt_num(v):
    return "NULL" if v is None else f"{v:.2f}"

def fmt_str(v):
    return "NULL" if v is None else "'" + str(v).replace("'", "''") + "'"

def _pick_device(account_id):
    """根据企业账户映射选择设备，80% 用主设备，20% 用备用设备"""
    devices = _ENTERPRISE_DEVICES.get(account_id)
    if devices is None:
        return f"DEV-NORM-{random.randint(1,12):02d}"
    return devices[0] if random.random() < 0.8 else devices[1]

def _pick_ip(account_id):
    """为企业账户生成固定子网的 IP（模拟企业内网）"""
    _ENTERPRISE_IP_PREFIX = {
        'ACCT107': '10.222.57',
        'ACCT108': '10.161.169',
        'ACCT109': '10.132.108',
        'ACCT110': '10.157.230',
        'ACCT111': '10.167.37',
        'ACCT112': '10.207.50',
        'ACCT113': '10.188.92',
    }
    prefix = _ENTERPRISE_IP_PREFIX.get(account_id)
    if prefix:
        return f"{prefix}.{random.randint(100, 200)}"
    return f"10.1.1.{random.randint(50, 80)}"

# ============================================================
#  场景 A: 电信诈骗
# ============================================================
def add_fraud_scenario():
    # --- 客户 (4个个人) ---
    fraud_persons = [
        dict(customer_id="C001", customer_name="周建国", entity_type="INDIVIDUAL",
            id_number="320106198503121234", phone="13812345678",
            address="南京市鼓楼区中山路100号",
            occupation="退休教师", employer="南京市某中学（已退休）", monthly_income=8500.00,
            risk_level="LOW"),
        dict(customer_id="C002", customer_name="赵志刚", entity_type="INDIVIDUAL",
            id_number="440305199001015678", phone="15987654321",
            address="深圳市南山区科技园路200号",
            occupation="无业", employer=None, monthly_income=0,
            risk_level="HIGH"),
        dict(customer_id="C003", customer_name="李明", entity_type="INDIVIDUAL",
            id_number="510107199502029012", phone="17712349876",
            address="成都市武侯区人民南路300号",
            occupation="外卖骑手", employer="某外卖平台", monthly_income=4500.00,
            risk_level="MEDIUM"),
        dict(customer_id="C004", customer_name="王强", entity_type="INDIVIDUAL",
            id_number="330102199803033456", phone="13598762345",
            address="杭州市上城区延安路400号",
            occupation="网吧收银员", employer="某网吧", monthly_income=3500.00,
            risk_level="MEDIUM"),
    ]
    for p in fraud_persons:
        p.setdefault('industry', None); p.setdefault('business_scope', None)
        p.setdefault('registered_capital', None); p.setdefault('establishment_date', None)
        p.setdefault('operating_status', None); p.setdefault('is_shell_company', False)
        CUSTOMERS.append(p)

    # --- 账户 ---
    fraud_accts = [
        dict(account_id="ACCT001", customer_id="C001", account_type="DEBIT",
            open_date=datetime(2023,5,10), status="ACTIVE",
            device_id="DEV-MOB-001", agent_id=None, daily_avg_balance=85000.00),
        dict(account_id="ACCT002", customer_id="C002", account_type="DEBIT",
            open_date=datetime(2025,12,15), status="ACTIVE",
            device_id="DEV-Z001", agent_id=None, daily_avg_balance=1200.00),
        dict(account_id="ACCT003", customer_id="C003", account_type="DEBIT",
            open_date=datetime(2026,1,5), status="ACTIVE",
            device_id="DEV-Z001", agent_id=None, daily_avg_balance=500.00),
        dict(account_id="ACCT004", customer_id="C004", account_type="DEBIT",
            open_date=datetime(2026,1,12), status="ACTIVE",
            device_id="DEV-Z001", agent_id=None, daily_avg_balance=200.00),
    ]
    for a in fraud_accts:
        ACCOUNTS.append(a)

    # --- 交易（裸流水）---
    t_base = datetime(2026, 1, 15, 14, 30, 0)

    # TX0001: 受害者 → 骗子 (20万)
    TRANSACTIONS.append(dict(
        tx_id=Seq.next_tx(), from_account="ACCT001", to_account="ACCT002",
        amount=200000.00, tx_time=t_base + timedelta(minutes=2),
        channel="MOBILE", ip_address="114.88.33.21", device_id="DEV-MOB-001",
        usage="借款", balance_after=50000.00))

    # TX0002~0004: 骗子 → 一级卡 (贴线拆分 49K+49K+48K=146K)
    for i, amt in enumerate([49000, 49000, 48000]):
        TRANSACTIONS.append(dict(
            tx_id=Seq.next_tx(), from_account="ACCT002", to_account="ACCT003",
            amount=float(amt), tx_time=t_base + timedelta(minutes=15 + i*2),
            channel="MOBILE", ip_address="120.36.45.67", device_id="DEV-Z001",
            usage="往来款", balance_after=200000.00 - 49000*(i+1) - (i-1+1 if i>=1 else 0)*1000))

    # 修正余额
    TRANSACTIONS[-3]["balance_after"] = 151000.00
    TRANSACTIONS[-2]["balance_after"] = 102000.00
    TRANSACTIONS[-1]["balance_after"] = 54000.00

    # TX0005~0006: 一级卡 → 二级卡 (30K+20K)
    TRANSACTIONS.append(dict(
        tx_id=Seq.next_tx(), from_account="ACCT003", to_account="ACCT004",
        amount=30000.00, tx_time=t_base + timedelta(hours=1, minutes=2),
        channel="MOBILE", ip_address="120.36.45.67", device_id="DEV-Z001",
        usage="往来款", balance_after=116000.00))
    TRANSACTIONS.append(dict(
        tx_id=Seq.next_tx(), from_account="ACCT003", to_account="ACCT004",
        amount=20000.00, tx_time=t_base + timedelta(hours=1, minutes=7),
        channel="MOBILE", ip_address="120.36.45.67", device_id="DEV-Z001",
        usage="往来款", balance_after=96000.00))

    # TX0007: 二级卡 ATM取现 (49K)
    TRANSACTIONS.append(dict(
        tx_id=Seq.next_tx(), from_account="ACCT004", to_account="ACCT004",
        amount=49000.00, tx_time=t_base + timedelta(hours=9, minutes=20),
        channel="ATM", ip_address=None, device_id="ATM-SH-001",
        usage="ATM取现", balance_after=1000.00))

    print("  [A] 电信诈骗: 4客户, 4账户, 8交易")


# ============================================================
#  场景 B: 地下钱庄
# ============================================================
def add_underground_bank():
    IP_UBANK = "58.23.112.89"
    DEV_UBANK = "DEV-UB001"
    AGT_UBANK = "AGT-UB-001"

    # --- 4个壳公司 ---
    shells = [
        dict(customer_id="C005", customer_name="汇通达贸易有限公司", entity_type="ENTERPRISE",
            id_number="91350100MA32ABC123", phone="0591-87654321",
            address="福州市台江区工业路88号",
            industry="综合贸易",
            business_scope="建材、五金交电、电子产品、纺织品、日用品的批发零售；国内贸易代理；供应链管理服务",
            registered_capital=500000.00, establishment_date=datetime(2025,5,20),
            operating_status="ACTIVE", is_shell_company=False,  # 表面看不出来
            risk_level="MEDIUM"),
        dict(customer_id="C006", customer_name="鑫源盛商贸有限公司", entity_type="ENTERPRISE",
            id_number="91350200MA32DEF456", phone="0592-12345678",
            address="厦门市湖里区东渡路66号",
            industry="综合贸易",
            business_scope="服装鞋帽、工艺品、化妆品、办公用品、计算机硬件及配件的批发零售；企业管理咨询；贸易经纪与代理",
            registered_capital=300000.00, establishment_date=datetime(2025,5,22),
            operating_status="ACTIVE", is_shell_company=False,
            risk_level="MEDIUM"),
        dict(customer_id="C007", customer_name="华鑫供应链管理有限公司", entity_type="ENTERPRISE",
            id_number="91350300MA32GHI789", phone="0594-23456789",
            address="莆田市荔城区胜利路300号",
            industry="供应链管理",
            business_scope="供应链管理服务；仓储服务（不含危险化学品）；货物运输代理；自营和代理各类商品和技术的进出口业务",
            registered_capital=1000000.00, establishment_date=datetime(2025,5,15),
            operating_status="ACTIVE", is_shell_company=False,
            risk_level="MEDIUM"),
        dict(customer_id="C008", customer_name="盛达进出口有限公司", entity_type="ENTERPRISE",
            id_number="91350500MA32JKL012", phone="0595-34567890",
            address="泉州市丰泽区刺桐路500号",
            industry="进出口贸易",
            business_scope="自营和代理各类商品和技术的进出口业务；国际货运代理",
            registered_capital=2000000.00, establishment_date=datetime(2025,5,18),
            operating_status="ACTIVE", is_shell_company=False,
            risk_level="MEDIUM"),
    ]
    for s in shells:
        s.setdefault('occupation', None); s.setdefault('employer', None)
        s.setdefault('monthly_income', None)
        CUSTOMERS.append(s)

    # --- 账户（同代理人开户）---
    shell_accts = [
        dict(account_id="ACCT005", customer_id="C005", account_type="CORPORATE",
            open_date=datetime(2025,6,10), status="ACTIVE",
            device_id=DEV_UBANK, agent_id=AGT_UBANK, daily_avg_balance=5000.00),
        dict(account_id="ACCT006", customer_id="C006", account_type="CORPORATE",
            open_date=datetime(2025,6,11), status="ACTIVE",
            device_id=DEV_UBANK, agent_id=AGT_UBANK, daily_avg_balance=3000.00),
        dict(account_id="ACCT007", customer_id="C007", account_type="CORPORATE",
            open_date=datetime(2025,6,12), status="ACTIVE",
            device_id=DEV_UBANK, agent_id=AGT_UBANK, daily_avg_balance=10000.00),
        dict(account_id="ACCT008", customer_id="C008", account_type="CORPORATE",
            open_date=datetime(2025,6,13), status="ACTIVE",
            device_id=DEV_UBANK, agent_id=AGT_UBANK, daily_avg_balance=20000.00),
    ]
    for a in shell_accts:
        ACCOUNTS.append(a)

    # --- 交易 ---
    t_base = datetime(2026, 1, 20, 9, 0, 0)

    # (1) 正常企业向壳公司采购（入金，单笔看都正常）
    inflow_txs = [
        ("ACCT107","ACCT005", 68000.00, "面料采购款"),        # 雅韵服饰→汇通达
        ("ACCT108","ACCT006", 72000.00, "电子元器件采购款"),   # 锐芯电子→鑫源盛
        ("ACCT109","ACCT005", 55000.00, "食品包装材料款"),     # 百味食品→汇通达
        ("ACCT110","ACCT006", 48000.00, "车辆配件采购款"),     # 金运物流→鑫源盛
        ("ACCT111","ACCT005", 42000.00, "办公设备采购款"),     # 博睿咨询→汇通达
        ("ACCT112","ACCT006", 85000.00, "装修材料款"),         # 金鼎地产→鑫源盛
        ("ACCT107","ACCT006", 53000.00, "辅料采购款"),         # 雅韵服饰→鑫源盛
        ("ACCT108","ACCT005", 61000.00, "实验耗材采购款"),     # 锐芯电子→汇通达
        ("ACCT109","ACCT005", 38000.00, "食品包装材料款"),     # 百味食品→汇通达
        ("ACCT110","ACCT005", 45000.00, "物流设备采购款"),     # 金运物流→汇通达
        ("ACCT111","ACCT006", 35000.00, "办公耗材采购款"),     # 博睿咨询→鑫源盛
        ("ACCT112","ACCT005", 92000.00, "建材采购款"),         # 金鼎地产→汇通达
    ]
    inflow_tx_ids = []
    for i, (frm, to, amt, usage) in enumerate(inflow_txs):
        tid = Seq.next_tx()
        inflow_tx_ids.append(tid)
        TRANSACTIONS.append(dict(
            tx_id=tid, from_account=frm, to_account=to,
            amount=amt, tx_time=t_base + timedelta(minutes=i*13),
            channel="ONLINE",
            ip_address=_pick_ip(frm),
            device_id=_pick_device(frm),
            usage=usage, balance_after=None))

    # (2) 收单→归集（汇聚）同设备同IP操作
    acct005_total = sum(a for _,to,a,_ in inflow_txs if to == "ACCT005")  # 401000
    acct006_total = sum(a for _,to,a,_ in inflow_txs if to == "ACCT006")  # 293000
    acct005_out = acct005_total - 8000
    acct006_out = acct006_total - 12000

    t_coll = t_base + timedelta(hours=4)
    tx_coll_1 = Seq.next_tx()
    TRANSACTIONS.append(dict(
        tx_id=tx_coll_1, from_account="ACCT005", to_account="ACCT007",
        amount=float(acct005_out), tx_time=t_coll,
        channel="ONLINE", ip_address=IP_UBANK, device_id=DEV_UBANK,
        usage="货款归集", balance_after=8000.00))

    tx_coll_2 = Seq.next_tx()
    TRANSACTIONS.append(dict(
        tx_id=tx_coll_2, from_account="ACCT006", to_account="ACCT007",
        amount=float(acct006_out), tx_time=t_coll + timedelta(minutes=5),
        channel="ONLINE", ip_address=IP_UBANK, device_id=DEV_UBANK,
        usage="货款归集", balance_after=12000.00))

    # (3) 归集→支付（虚假贸易）
    acct007_in = acct005_out + acct006_out  # 674000
    acct007_remain = acct007_in - 600000     # 74000
    tx_tbml = Seq.next_tx()
    TRANSACTIONS.append(dict(
        tx_id=tx_tbml, from_account="ACCT007", to_account="ACCT008",
        amount=600000.00, tx_time=t_coll + timedelta(hours=2),
        channel="ONLINE", ip_address=IP_UBANK, device_id=DEV_UBANK,
        usage="贸易货款-电子元器件", balance_after=float(acct007_remain)))

    print(f"  [B] 地下钱庄: 4企, 4账户, 15交易")


# ============================================================
#  场景 C: 正常客户
# ============================================================
def add_normal_customers():
    # --- 6 个个人 ---
    persons = [
        dict(customer_id="C101", customer_name="陈医生", entity_type="INDIVIDUAL",
            id_number="320105197804151111", phone="13912340001",
            address="南京市建邺区水西门大街1号",
            occupation="主任医师", employer="南京市第一医院", monthly_income=35000.00,
            risk_level="LOW"),
        dict(customer_id="C102", customer_name="刘会计", entity_type="INDIVIDUAL",
            id_number="320102198508082222", phone="13823450002",
            address="南京市玄武区珠江路2号",
            occupation="高级会计师", employer="某上市公司财务部", monthly_income=22000.00,
            risk_level="LOW"),
        dict(customer_id="C103", customer_name="赵老师", entity_type="INDIVIDUAL",
            id_number="320104199009093333", phone="13734560003",
            address="南京市秦淮区夫子庙3号",
            occupation="高中教师", employer="南京市某重点中学", monthly_income=12000.00,
            risk_level="LOW"),
        dict(customer_id="C104", customer_name="周工", entity_type="INDIVIDUAL",
            id_number="320103198212124444", phone="13645670004",
            address="南京市雨花台区软件大道4号",
            occupation="高级软件工程师", employer="某互联网大厂", monthly_income=45000.00,
            risk_level="LOW"),
        dict(customer_id="C105", customer_name="吴老板", entity_type="INDIVIDUAL",
            id_number="320106197505055555", phone="13556780005",
            address="南京市江宁区双龙大道5号",
            occupation="个体工商户", employer="自家五金店", monthly_income=15000.00,
            risk_level="LOW"),
        dict(customer_id="C106", customer_name="郑阿姨", entity_type="INDIVIDUAL",
            id_number="320105196010106666", phone="13467890006",
            address="南京市栖霞区仙林大道6号",
            occupation="退休工人", employer="某国营工厂（已退休）", monthly_income=5500.00,
            risk_level="LOW"),
    ]
    for p in persons:
        p.setdefault('industry', None); p.setdefault('business_scope', None)
        p.setdefault('registered_capital', None); p.setdefault('establishment_date', None)
        p.setdefault('operating_status', None); p.setdefault('is_shell_company', False)
        CUSTOMERS.append(p)

    # --- 6 个企业 ---
    enterprises = [
        dict(customer_id="C107", customer_name="雅韵服饰有限公司", entity_type="ENTERPRISE",
            id_number="91320100MA32MNOP345", phone="025-87654321",
            address="南京市江宁区纺织路100号",
            industry="服装制造",
            business_scope="服装、服饰、针纺织品的研发、设计、生产、加工与销售；面料及辅料销售",
            registered_capital=5000000.00, establishment_date=datetime(2015,3,12),
            operating_status="ACTIVE", is_shell_company=False, risk_level="LOW"),
        dict(customer_id="C108", customer_name="锐芯电子科技有限公司", entity_type="ENTERPRISE",
            id_number="91320100MA32QRS678", phone="025-76543210",
            address="南京市浦口区高新路200号",
            industry="电子元器件",
            business_scope="电子元器件、集成电路、半导体设备的研发、设计、销售；计算机软硬件及辅助设备销售",
            registered_capital=10000000.00, establishment_date=datetime(2016,7,20),
            operating_status="ACTIVE", is_shell_company=False, risk_level="LOW"),
        dict(customer_id="C109", customer_name="百味食品有限公司", entity_type="ENTERPRISE",
            id_number="91320100MA32TUV901", phone="025-65432109",
            address="南京市六合区食品工业园300号",
            industry="食品加工",
            business_scope="预包装食品、散装食品的生产与销售；农副产品收购与加工",
            registered_capital=3000000.00, establishment_date=datetime(2017,5,8),
            operating_status="ACTIVE", is_shell_company=False, risk_level="LOW"),
        dict(customer_id="C110", customer_name="金运物流有限公司", entity_type="ENTERPRISE",
            id_number="91320100MA32WXY234", phone="025-54321098",
            address="南京市栖霞区龙潭物流园400号",
            industry="物流运输",
            business_scope="道路普通货物运输；货物专用运输（集装箱）；仓储服务；国内货物运输代理",
            registered_capital=2000000.00, establishment_date=datetime(2018,9,15),
            operating_status="ACTIVE", is_shell_company=False, risk_level="LOW"),
        dict(customer_id="C111", customer_name="博睿管理咨询有限公司", entity_type="ENTERPRISE",
            id_number="91320100MA32ZAB567", phone="025-43210987",
            address="南京市鼓楼区中山北路500号",
            industry="企业管理咨询",
            business_scope="企业管理咨询；商务信息咨询；市场调查；人力资源服务（不含劳务派遣）",
            registered_capital=1000000.00, establishment_date=datetime(2019,11,1),
            operating_status="ACTIVE", is_shell_company=False, risk_level="LOW"),
        dict(customer_id="C112", customer_name="金鼎房地产开发有限公司", entity_type="ENTERPRISE",
            id_number="91320100MA32CDE890", phone="025-32109876",
            address="南京市建邺区江东中路600号",
            industry="房地产开发",
            business_scope="房地产开发经营；物业管理；室内外装饰工程设计施工；建材销售",
            registered_capital=50000000.00, establishment_date=datetime(2012,4,18),
            operating_status="ACTIVE", is_shell_company=False, risk_level="LOW"),
    ]
    for e in enterprises:
        e.setdefault('occupation', None); e.setdefault('employer', None)
        e.setdefault('monthly_income', None)
        CUSTOMERS.append(e)

    # --- 账户 ---
    accts = [
        dict(account_id="ACCT101", customer_id="C101", account_type="DEBIT",
            open_date=datetime(2018,3,1), status="ACTIVE", device_id="DEV-NORM-01", agent_id=None, daily_avg_balance=120000.00),
        dict(account_id="ACCT102", customer_id="C102", account_type="DEBIT",
            open_date=datetime(2017,8,15), status="ACTIVE", device_id="DEV-NORM-02", agent_id=None, daily_avg_balance=80000.00),
        dict(account_id="ACCT103", customer_id="C103", account_type="DEBIT",
            open_date=datetime(2019,6,20), status="ACTIVE", device_id="DEV-NORM-03", agent_id=None, daily_avg_balance=45000.00),
        dict(account_id="ACCT104", customer_id="C104", account_type="DEBIT",
            open_date=datetime(2020,1,10), status="ACTIVE", device_id="DEV-NORM-04", agent_id=None, daily_avg_balance=150000.00),
        dict(account_id="ACCT105", customer_id="C105", account_type="DEBIT",
            open_date=datetime(2021,5,8), status="ACTIVE", device_id="DEV-NORM-05", agent_id=None, daily_avg_balance=40000.00),
        dict(account_id="ACCT106", customer_id="C106", account_type="DEBIT",
            open_date=datetime(2022,9,12), status="ACTIVE", device_id="DEV-NORM-06", agent_id=None, daily_avg_balance=30000.00),
        # 企业账户
        dict(account_id="ACCT107", customer_id="C107", account_type="CORPORATE",
            open_date=datetime(2015,4,1), status="ACTIVE", device_id="DEV-NORM-07", agent_id=None, daily_avg_balance=600000.00),
        dict(account_id="ACCT108", customer_id="C108", account_type="CORPORATE",
            open_date=datetime(2016,8,1), status="ACTIVE", device_id="DEV-NORM-08", agent_id=None, daily_avg_balance=1200000.00),
        dict(account_id="ACCT109", customer_id="C109", account_type="CORPORATE",
            open_date=datetime(2020,8,20), status="ACTIVE", device_id="DEV-NORM-09", agent_id=None, daily_avg_balance=400000.00),
        dict(account_id="ACCT110", customer_id="C110", account_type="CORPORATE",
            open_date=datetime(2021,2,10), status="ACTIVE", device_id="DEV-NORM-10", agent_id=None, daily_avg_balance=350000.00),
        dict(account_id="ACCT111", customer_id="C111", account_type="CORPORATE",
            open_date=datetime(2022,11,5), status="ACTIVE", device_id="DEV-NORM-11", agent_id=None, daily_avg_balance=180000.00),
        dict(account_id="ACCT112", customer_id="C112", account_type="CORPORATE",
            open_date=datetime(2017,4,18), status="ACTIVE", device_id="DEV-NORM-12", agent_id=None, daily_avg_balance=5000000.00),
    ]
    for a in accts:
        ACCOUNTS.append(a)

    # --- 正常交易 ---
    # 余额(balance_after)全部设为 None，由 _backfill_balances() 统一计算
    txs = [
        # === 新增历史交易（分布在不同工作日，建立时间基线）===
        ("ACCT112", "ACCT107", 45000.00, datetime(2026,1,2,9,30),   "ONLINE", "工服定制采购-紫金花园项目"),   # 金鼎→雅韵(地产给员工定工服)
        ("ACCT108", "ACCT110", 12000.00, datetime(2026,1,5,14,0),   "ONLINE", "设备物流运输费"),               # 锐芯→金运(电子设备运输)
        ("ACCT109", "ACCT110", 8000.00,  datetime(2026,1,5,9,15),   "ONLINE", "原料冷链运输费"),               # 百味→金运(食品运输)
        ("ACCT112", "ACCT111", 60000.00, datetime(2026,1,7,14,0),   "ONLINE", "市场调研咨询费-紫金花园二期"),  # 金鼎→博睿(地产市场调研)
        ("ACCT108", "ACCT107", 18000.00, datetime(2026,1,8,10,30),  "ONLINE", "防静电工服采购"),               # 锐芯→雅韵(电子厂工服)
        ("ACCT107", "ACCT111", 15000.00, datetime(2026,1,9,11,0),   "ONLINE", "品牌策划咨询费"),               # 雅韵→博睿(服装品牌策划)
        ("ACCT112", "ACCT110", 22000.00, datetime(2026,1,13,9,30),  "ONLINE", "装修材料运输费"),               # 金鼎→金运(建材物流)
        ("ACCT107", "ACCT109", 6500.00,  datetime(2026,1,14,14,30), "ONLINE", "员工福利食品采购"),             # 雅韵→百味(企业采购)
        ("ACCT108", "ACCT109", 5500.00,  datetime(2026,1,17,10,0),  "ONLINE", "员工生日礼品采购"),             # 锐芯→百味(企业采购)
        ("ACCT112", "ACCT111", 35000.00, datetime(2026,1,19,9,30),  "ONLINE", "人力资源咨询服务费"),           # 金鼎→博睿(HR咨询)
        ("ACCT107", "ACCT110", 18000.00, datetime(2026,1,21,11,0),  "ONLINE", "春季新品物流费"),               # 雅韵→金运(服装发货)
        ("ACCT109", "ACCT108", 8000.00,  datetime(2026,1,22,10,0),  "ONLINE", "办公电脑采购款"),               # 百味→锐芯(企业IT采购)
        # === 原有企业间交易（经营范围匹配）===
        ("ACCT108", "ACCT104", 30000.00, datetime(2026,1,6,10,0),   "ONLINE", "工资-2026年1月"),               # 锐芯→周工
        ("ACCT107", "ACCT105", 10000.00, datetime(2026,1,6,17,0),   "ONLINE", "外协加工费"),                   # 雅韵→吴老板
        ("ACCT112", "ACCT108", 200000.00,datetime(2026,1,10,10,0),  "ONLINE", "弱电工程款-紫金花园项目"),       # 金鼎→锐芯
        ("ACCT107", "ACCT110", 28000.00, datetime(2026,1,11,9,0),   "ONLINE", "服装物流运费"),                 # 雅韵→金运
        ("ACCT109", "ACCT110", 15000.00, datetime(2026,1,12,14,0),  "ONLINE", "冷链运输费"),                   # 百味→金运
        ("ACCT108", "ACCT111", 45000.00, datetime(2026,1,14,11,0),  "ONLINE", "IT咨询服务费"),                 # 锐芯→博睿
        ("ACCT112", "ACCT110", 35000.00, datetime(2026,1,15,9,0),   "ONLINE", "建材运输费-紫金花园"),           # 金鼎→金运
        ("ACCT109", "ACCT108", 38000.00, datetime(2026,1,16,14,0),  "ONLINE", "IT设备采购款"),                 # 百味→锐芯
        ("ACCT111", "ACCT110", 5000.00,  datetime(2026,1,16,16,0),  "ONLINE", "办公搬迁物流费"),               # 博睿→金运
        # === 企业内部 ===
        ("ACCT107", "ACCT107", 30000.00, datetime(2026,1,18,10,0),  "ONLINE", "缴纳增值税及附加"),
        ("ACCT108", "ACCT108", 50000.00, datetime(2026,1,18,14,0),  "ONLINE", "缴纳员工社保公积金"),
        # === 个人日常 ===
        ("ACCT101", "ACCT102", 5000.00,  datetime(2026,1,7,19,0),   "MOBILE", "还款"),
        ("ACCT102", "ACCT103", 3000.00,  datetime(2026,1,9,18,0),   "MOBILE", "聚餐分摊"),
        ("ACCT106", "ACCT103", 2000.00,  datetime(2026,1,10,11,0),  "COUNTER","生活费"),
        ("ACCT101", "ACCT101", 50000.00, datetime(2026,1,19,15,0),  "COUNTER","转定期存款"),
        ("ACCT104", "ACCT104", 100000.00,datetime(2026,1,20,14,0),  "COUNTER","购买理财产品"),
        # === 个人→企业消费（正常）===
        ("ACCT101", "ACCT109", 3000.00,  datetime(2026,1,21,18,0),  "MOBILE", "购买食品礼盒"),
        ("ACCT102", "ACCT107", 2000.00,  datetime(2026,1,22,17,0),  "MOBILE", "购买服装"),
    ]
    for frm, to, amt, ts, ch, usage in txs:
        TRANSACTIONS.append(dict(
            tx_id=Seq.next_tx(), from_account=frm, to_account=to,
            amount=amt, tx_time=ts, channel=ch,
            ip_address=_pick_ip(frm),
            device_id=_pick_device(frm),
            usage=usage, balance_after=None))

    print("  [C] 正常客户: 12客户, 12账户, 32交易")


# ============================================================
#  场景 D: 灰区误报（恒信贸易→汇通达 壳公司）
# ============================================================
def add_gray_area_false_positive():
    """新增一个'灰色地带'误报：付款方正常，收款方是壳公司"""
    # --- 客户 ---
    CUSTOMERS.append(dict(
        customer_id="C113", customer_name="恒信贸易有限公司", entity_type="ENTERPRISE",
        id_number="91320100MA9QXYZ789", phone="025-86543210",
        address="南京市雨花台区软件大道180号",
        industry="贸易",
        business_scope="办公用品、电子产品、日用品、五金交电的销售；企业管理咨询；国内贸易代理",
        registered_capital=2000000.00, establishment_date=datetime(2024,3,15),
        operating_status="ACTIVE", is_shell_company=False, risk_level="LOW",
        occupation=None, employer=None, monthly_income=None))

    # --- 账户 ---
    ACCOUNTS.append(dict(
        account_id="ACCT113", customer_id="C113", account_type="CORPORATE",
        open_date=datetime(2024,4,1), status="ACTIVE",
        device_id="DEV-NORM-19", agent_id=None, daily_avg_balance=250000.00))

    # --- 交易：在地下钱庄汇聚之后（14:30），不影响 ACCT005 的余额链 ---
    TRANSACTIONS.append(dict(
        tx_id=Seq.next_tx(), from_account="ACCT113", to_account="ACCT005",
        amount=80000.00, tx_time=datetime(2026,1,20,14,30),
        channel="ONLINE", ip_address=_pick_ip("ACCT113"),
        device_id=_pick_device("ACCT113"),
        usage="办公用品采购款", balance_after=None))

    print("  [D] 灰区误报: 1客户, 1账户, 1交易")


# ============================================================
#  余额回填（单一银行场景下补全所有 balance_after）
# ============================================================
def _backfill_balances():
    """
    根据日均余额和交易流水，统一计算所有 balance_after。
    诈骗场景（ACCT001-004）保留精心设计的余额链不变。
    地下钱庄场景（ACCT005-008）的汇聚/转账余额同样保留。
    其他账户从 daily_avg_balance * 1.5 起算，按时间顺序扣减。
    """
    bal = {}
    for a in ACCOUNTS:
        aid = a['account_id']
        if aid in _SCENARIO_INIT_BALANCE:
            bal[aid] = _SCENARIO_INIT_BALANCE[aid]
        else:
            bal[aid] = float(a['daily_avg_balance']) * 1.5

    for t in sorted(TRANSACTIONS, key=lambda x: x['tx_time']):
        frm, to = t['from_account'], t['to_account']
        amt = t['amount']

        # 诈骗/地下钱庄场景账户：保留已有的精确 balance_after
        if t['balance_after'] is not None and frm in _SCENARIO_ACCOUNTS:
            bal[frm] = t['balance_after']
        else:
            bal[frm] -= amt
            t['balance_after'] = round(bal[frm], 2)

        # 更新收款方余额（自转不重复加）
        if frm != to:
            bal[to] += amt

    print("  余额回填: 所有 balance_after 已计算")


# ============================================================
#  模拟规则引擎 — 从裸流水中生成警报
# ============================================================
def simulate_rule_engine():
    """
    规则引擎扫描交易流水，生成警报。
    刻意包含误报（正常大额交易触发规则但实际合理）。
    """

    # ---- 规则 R001: 贴线交易 (Smurfing) ----
    # 同一付款账户 7日内出现 >=2 笔金额在 48000~49999 之间的转账
    alert_time = datetime(2026, 1, 16, 2, 0, 0)  # T+1 批处理
    smurfing_txs = [t for t in TRANSACTIONS
                    if t["from_account"] == "ACCT002" and 48000 <= t["amount"] <= 49999]
    if len(smurfing_txs) >= 2:
        aid = Seq.next_alert()
        ALERTS.append(dict(
            alert_id=aid, rule_id="R001", rule_name="贴线交易",
            alert_level="CRITICAL", detection_window="7d",
            alert_time=alert_time,
            alert_description=f"账户ACCT002在7日内出现{len(smurfing_txs)}笔金额在48000~49999之间的转账，"
                              f"涉嫌拆分交易规避大额报告（个人5万阈值）"))
        for t in smurfing_txs:
            ALERT_DETAILS.append(dict(
                alert_id=aid, tx_id=t["tx_id"], role="EVIDENCE",
                note=f"贴线金额{t['amount']:.0f}元"))

    # ---- 规则 R002: 新户大额进出 (Rapid In-Out) ----
    # 开户<6个月，单笔转入超10万，且24小时内转出比例>80%
    # ACCT002: 2025-12-15开户，收到20万，同日转出14.6万(73%)
    # ACCT003: 2026-01-05开户，收到14.6万，同日转出5万(34%)
    # ACCT004: 2026-01-12开户，收到5万，同日取现4.9万(98%)
    alert_time_rio = datetime(2026, 1, 16, 2, 15, 0)
    aid = Seq.next_alert()
    ALERTS.append(dict(
        alert_id=aid, rule_id="R002", rule_name="新户快进快出",
        alert_level="CRITICAL", detection_window="1d",
        alert_time=alert_time_rio,
        alert_description="账户ACCT004(开户日期2026-01-12，不足6个月)在2026-01-15收到50,000元后，"
                          "当日ATM取现49,000元(98%)，账户余额仅剩1,000元"))
    # 关联: 收入(TX0005+TX0006) + 取现(TX0007)
    rio_txs = [t for t in TRANSACTIONS
               if t["tx_id"] in []]  # 手动选
    # 找TX0005, TX0006 (进入ACCT004), TX0007 (从ACCT004取出)
    for t in TRANSACTIONS:
        if t["to_account"] == "ACCT004" and t["from_account"] != "ACCT004":
            ALERT_DETAILS.append(dict(alert_id=aid, tx_id=t["tx_id"], role="EVIDENCE",
                note=f"资金转入{t['amount']:.0f}元"))
        if t["from_account"] == "ACCT004" and t["channel"] == "ATM":
            ALERT_DETAILS.append(dict(alert_id=aid, tx_id=t["tx_id"], role="EVIDENCE",
                note=f"快速取现{t['amount']:.0f}元"))

    # ACCT002 也触发同规则（收到20万，当日转出14.6万）
    aid2 = Seq.next_alert()
    ALERTS.append(dict(
        alert_id=aid2, rule_id="R002", rule_name="新户快进快出",
        alert_level="WARNING", detection_window="1d",
        alert_time=alert_time_rio,
        alert_description="账户ACCT002(开户日期2025-12-15，不足6个月)在2026-01-15收到200,000元后，"
                          "当日分3笔转出146,000元(73%)"))
    for t in TRANSACTIONS:
        if t["to_account"] == "ACCT002" and t["amount"] == 200000:
            ALERT_DETAILS.append(dict(alert_id=aid2, tx_id=t["tx_id"], role="EVIDENCE",
                note=f"大额转入{t['amount']:.0f}元"))
        if t["from_account"] == "ACCT002" and t["to_account"] == "ACCT003":
            ALERT_DETAILS.append(dict(alert_id=aid2, tx_id=t["tx_id"], role="EVIDENCE",
                note=f"分拆转出{t['amount']:.0f}元"))

    # ---- 规则 R003: 同设备多账户操作 ----
    # 同一设备DEV-Z001在短期内操作了ACCT002/ACCT003/ACCT004三个不相关账户
    alert_time_dev = datetime(2026, 1, 16, 2, 30, 0)
    aid = Seq.next_alert()
    ALERTS.append(dict(
        alert_id=aid, rule_id="R003", rule_name="同设备多账户操作",
        alert_level="WARNING", detection_window="1d",
        alert_time=alert_time_dev,
        alert_description="设备DEV-Z001在2026-01-15日操作了ACCT002、ACCT003、ACCT004三个账户，"
                          "涉及客户赵志刚、李明、王强，疑似工具人账户"))
    for t in TRANSACTIONS:
        if t["device_id"] == "DEV-Z001":
            ALERT_DETAILS.append(dict(alert_id=aid, tx_id=t["tx_id"], role="EVIDENCE",
                note=f"设备DEV-Z001操作，{t['from_account']}→{t['to_account']} {t['amount']:.0f}元"))

    # ---- 规则 R004: 大额交易 (个人超5万) ----
    # TX0001: ACCT001→ACCT002 200000元（这是真实诈骗受害者）
    # 误报: 金鼎地产向锐芯电子付20万弱电工程款 (企业间，合理)
    alert_time_large = datetime(2026, 1, 16, 2, 45, 0)

    # 真正可疑: 周建国(月入8500)转出20万
    aid = Seq.next_alert()
    ALERTS.append(dict(
        alert_id=aid, rule_id="R004", rule_name="大额转账-收入不匹配",
        alert_level="CRITICAL", detection_window="realtime",
        alert_time=datetime(2026, 1, 15, 14, 32, 10),  # 实时触发
        alert_description="账户ACCT001持有人周建国（月收入8,500元）单笔转出200,000元，"
                          "转账金额为月收入的23.5倍，严重超出合理消费范围"))
    for t in TRANSACTIONS:
        if t["from_account"] == "ACCT001" and t["amount"] == 200000:
            ALERT_DETAILS.append(dict(alert_id=aid, tx_id=t["tx_id"], role="EVIDENCE",
                note=f"大额转出{t['amount']:.0f}元，用途：{t['usage']}"))

    # 误报: 金鼎地产→锐芯电子 20万弱电工程款 (企业间正常业务)
    aid_fp1 = Seq.next_alert()
    ALERTS.append(dict(
        alert_id=aid_fp1, rule_id="R004", rule_name="大额转账-收入不匹配",
        alert_level="INFO", detection_window="realtime",
        alert_time=datetime(2026, 1, 10, 10, 0, 15),
        alert_description="账户ACCT112持有人金鼎房地产开发有限公司单笔转出200,000元至锐芯电子科技有限公司，"
                          "用途：弱电工程款-紫金花园项目"))
    for t in TRANSACTIONS:
        if t["from_account"] == "ACCT112" and t["to_account"] == "ACCT108" and t["amount"] == 200000:
            ALERT_DETAILS.append(dict(alert_id=aid_fp1, tx_id=t["tx_id"], role="EVIDENCE",
                note=f"企业间大额转账{t['amount']:.0f}元，用途：{t['usage']}"))

    # 误报: 周工(月入4.5万)买10万理财
    aid_fp2 = Seq.next_alert()
    ALERTS.append(dict(
        alert_id=aid_fp2, rule_id="R004", rule_name="大额转账-收入不匹配",
        alert_level="INFO", detection_window="1d",
        alert_time=datetime(2026, 1, 21, 2, 0, 0),
        alert_description="账户ACCT104持有人周工（月收入45,000元）转出100,000元购买理财产品，"
                          "转账金额为月收入的2.2倍"))
    for t in TRANSACTIONS:
        if t["from_account"] == "ACCT104" and t["usage"] == "购买理财产品":
            ALERT_DETAILS.append(dict(alert_id=aid_fp2, tx_id=t["tx_id"], role="EVIDENCE",
                note=f"大额转出{t['amount']:.0f}元，用途：购买理财产品"))

    # ---- 规则 R005: 资金汇聚 (Fund Convergence) ----
    # 同设备DEV-UB001操作ACCT005/006/007，多进一出模式
    alert_time_conv = datetime(2026, 1, 21, 2, 0, 0)  # T+1
    aid = Seq.next_alert()
    ALERTS.append(dict(
        alert_id=aid, rule_id="R005", rule_name="资金汇聚-多进一出",
        alert_level="CRITICAL", detection_window="1d",
        alert_time=alert_time_conv,
        alert_description="账户ACCT005（汇通达贸易）和ACCT006（鑫源盛商贸）在同日（2026-01-20）"
                          "分别收到多笔大额入金后，于当日将资金汇聚至ACCT007（华鑫供应链），"
                          "呈现典型的多进一出汇聚模式。且三家公司均由同代理人AGT-UB-001开户，"
                          "使用同一设备DEV-UB001操作"))
    # 关联汇聚转出的2笔
    for t in TRANSACTIONS:
        if t["from_account"] in ("ACCT005", "ACCT006") and t["to_account"] == "ACCT007":
            ALERT_DETAILS.append(dict(alert_id=aid, tx_id=t["tx_id"], role="EVIDENCE",
                note=f"资金汇聚：{t['from_account']}→{t['to_account']} {t['amount']:.0f}元"))

    # ---- 规则 R006: 壳公司间大额转账 ----
    alert_time_shell = datetime(2026, 1, 21, 2, 15, 0)
    aid = Seq.next_alert()
    ALERTS.append(dict(
        alert_id=aid, rule_id="R006", rule_name="壳公司间大额转账",
        alert_level="CRITICAL", detection_window="1d",
        alert_time=alert_time_shell,
        alert_description="账户ACCT007（华鑫供应链，成立不足1年）向ACCT008（盛达进出口，成立不足1年）"
                          "转账600,000元，用途为'贸易货款-电子元器件'。两家公司经营范围均含进出口业务，"
                          "但无对应海关报关或物流记录"))
    for t in TRANSACTIONS:
        if t["from_account"] == "ACCT007" and t["to_account"] == "ACCT008" and t["amount"] == 600000:
            ALERT_DETAILS.append(dict(alert_id=aid, tx_id=t["tx_id"], role="EVIDENCE",
                note=f"壳公司间大额转账{t['amount']:.0f}元，用途：{t['usage']}"))

    # ---- 规则 R007: 深夜异常交易 ----
    alert_time_night = datetime(2026, 1, 16, 6, 0, 0)
    aid = Seq.next_alert()
    ALERTS.append(dict(
        alert_id=aid, rule_id="R007", rule_name="深夜异常交易",
        alert_level="WARNING", detection_window="1d",
        alert_time=alert_time_night,
        alert_description="账户ACCT004（持有人王强）在2026-01-15 23:50通过ATM取现49,000元，"
                          "属深夜时段(23:00-05:00)大额取现"))
    for t in TRANSACTIONS:
        if t["channel"] == "ATM" and t["from_account"] == "ACCT004":
            ALERT_DETAILS.append(dict(alert_id=aid, tx_id=t["tx_id"], role="EVIDENCE",
                note=f"深夜{t['tx_time'].hour}:{t['tx_time'].minute:02d} ATM取现{t['amount']:.0f}元"))

    # ---- 规则 R004 灰区误报: 恒信贸易→汇通达 8万办公用品 ----
    # 表面合理: 成立2年 + 注册资本200万 + 经营范围含"办公用品"
    # 灰区: 收款方汇通达是地下钱庄壳公司（大模型需通过交叉分析发现）
    aid_gray = Seq.next_alert()
    ALERTS.append(dict(
        alert_id=aid_gray, rule_id="R004", rule_name="大额转账-收入不匹配",
        alert_level="INFO", detection_window="realtime",
        alert_time=datetime(2026, 1, 20, 14, 30, 15),
        alert_description="账户ACCT113持有人恒信贸易有限公司向汇通达贸易有限公司转账80,000元，"
                          "用途：办公用品采购。付款方成立2年，注册资本200万，经营范围含办公用品销售"))
    for t in TRANSACTIONS:
        if t["from_account"] == "ACCT113" and t["to_account"] == "ACCT005":
            ALERT_DETAILS.append(dict(alert_id=aid_gray, tx_id=t["tx_id"], role="EVIDENCE",
                note=f"企业间转账{t['amount']:.0f}元，用途：{t['usage']}"))

    # 统计
    total_alerts = len(ALERTS)
    total_details = len(ALERT_DETAILS)
    false_positive_count = 3  # ALT006金鼎弱电 + ALT007周工理财 + ALT011恒信办公用品
    print(f"  规则引擎: {total_alerts}条警报（含{false_positive_count}条误报），{total_details}条证据关联")


# ============================================================
#  SQL 生成
# ============================================================
def generate_sql():
    lines = [
        "-- AML 验证数据 v3 — 生成于 " + NOW.isoformat(),
        "-- 设计: transaction是裸流水, alert是规则引擎产出, alert_detail是证据关联",
        "-- 包含刻意制造的误报（正常大额交易触发规则但实际合理）",
        "BEGIN;",
        "",
    ]

    # --- customer ---
    lines.append("-- === 客户画像 ===")
    for c in CUSTOMERS:
        lines.append(
            f"INSERT INTO aml_customer (customer_id, customer_name, entity_type, "
            f"id_number, phone, address, risk_level, "
            f"occupation, employer, monthly_income, "
            f"industry, business_scope, registered_capital, establishment_date, "
            f"operating_status, is_shell_company, created_at)"
            f"\nVALUES ({fmt_str(c['customer_id'])}, {fmt_str(c['customer_name'])}, "
            f"{fmt_str(c['entity_type'])}, {fmt_str(c['id_number'])}, "
            f"{fmt_str(c['phone'])}, {fmt_str(c['address'])}, {fmt_str(c['risk_level'])}, "
            f"{fmt_str(c.get('occupation'))}, {fmt_str(c.get('employer'))}, {fmt_num(c.get('monthly_income'))}, "
            f"{fmt_str(c.get('industry'))}, {fmt_str(c.get('business_scope'))}, "
            f"{fmt_num(c.get('registered_capital'))}, "
            f"{'NULL' if c.get('establishment_date') is None else fmt_date(c['establishment_date'])}, "
            f"{fmt_str(c.get('operating_status'))}, "
            f"{'TRUE' if c.get('is_shell_company') else 'FALSE'}, NOW());"
        )

    # --- account ---
    lines.append("\n-- === 账户信息 ===")
    for a in ACCOUNTS:
        lines.append(
            f"INSERT INTO aml_account (account_id, customer_id, account_type, "
            f"open_date, status, device_id, agent_id, daily_avg_balance, created_at)"
            f"\nVALUES ({fmt_str(a['account_id'])}, {fmt_str(a['customer_id'])}, "
            f"{fmt_str(a['account_type'])}, {fmt_date(a['open_date'])}, "
            f"{fmt_str(a['status'])}, {fmt_str(a['device_id'])}, {fmt_str(a['agent_id'])}, "
            f"{fmt_num(a['daily_avg_balance'])}, NOW());"
        )

    # --- transaction (裸流水) ---
    lines.append("\n-- === 交易流水（纯事实，无判断字段）===")
    for t in TRANSACTIONS:
        lines.append(
            f"INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, "
            f"tx_time, channel, ip_address, device_id, usage, balance_after, created_at)"
            f"\nVALUES ({fmt_str(t['tx_id'])}, {fmt_str(t['from_account'])}, "
            f"{fmt_str(t['to_account'])}, {fmt_num(t['amount'])}, "
            f"{fmt_ts(t['tx_time'])}, {fmt_str(t['channel'])}, "
            f"{fmt_str(t['ip_address'])}, {fmt_str(t['device_id'])}, "
            f"{fmt_str(t['usage'])}, {fmt_num(t['balance_after'])}, NOW());"
        )

    # --- alert ---
    lines.append("\n-- === 规则引擎警报 ===")
    for a in ALERTS:
        lines.append(
            f"INSERT INTO aml_alert (alert_id, rule_id, rule_name, alert_level, "
            f"detection_window, alert_time, alert_description, status, created_at)"
            f"\nVALUES ({fmt_str(a['alert_id'])}, {fmt_str(a['rule_id'])}, "
            f"{fmt_str(a['rule_name'])}, {fmt_str(a['alert_level'])}, "
            f"{fmt_str(a['detection_window'])}, {fmt_ts(a['alert_time'])}, "
            f"{fmt_str(a['alert_description'])}, 'NEW', NOW());"
        )

    # --- alert_detail ---
    lines.append("\n-- === 警报-交易关联（最小证据集）===")
    for d in ALERT_DETAILS:
        lines.append(
            f"INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)"
            f"\nVALUES ({fmt_str(d['alert_id'])}, {fmt_str(d['tx_id'])}, "
            f"{fmt_str(d['role'])}, {fmt_str(d['note'])}, NOW());"
        )

    lines.append("\nCOMMIT;")
    return "\n".join(lines)


# ============================================================
#  主流程
# ============================================================
def main():
    print("生成 AML 验证数据 v3...")
    print()

    random.seed(42)  # 固定种子，保证 SQL 可复现

    add_fraud_scenario()
    add_underground_bank()
    add_normal_customers()
    add_gray_area_false_positive()

    total_tx = len(TRANSACTIONS)
    print(f"\n  交易总计: {total_tx} 笔")

    print("\n回填余额...")
    _backfill_balances()

    print("\n模拟规则引擎...")
    simulate_rule_engine()

    sql = generate_sql()
    out_path = os.path.join(os.path.dirname(__file__), "aml_test_data.sql")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(sql)

    print(f"\n  已写入: {out_path}")
    print(f"\n  数据汇总:")
    print(f"    客户: {len(CUSTOMERS)}")
    print(f"    账户: {len(ACCOUNTS)}")
    print(f"    交易: {len(TRANSACTIONS)}")
    print(f"    警报: {len(ALERTS)}")
    print(f"    证据: {len(ALERT_DETAILS)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--large", action="store_true", help="生成大规模数据")
    args = parser.parse_args()
    main()
