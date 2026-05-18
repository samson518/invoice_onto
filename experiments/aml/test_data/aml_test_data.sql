-- AML 验证数据 v3 — 生成于 2026-05-06T08:35:27.489192+00:00
-- 设计: transaction是裸流水, alert是规则引擎产出, alert_detail是证据关联
-- 包含刻意制造的误报（正常大额交易触发规则但实际合理）
BEGIN;

-- === 客户画像 ===
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C001', '周建国', 'INDIVIDUAL', '320106198503121234', '13812345678', '南京市鼓楼区中山路100号', 'LOW', '退休教师', '南京市某中学（已退休）', 8500.00, NULL, NULL, NULL, NULL, NULL, FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C002', '赵志刚', 'INDIVIDUAL', '440305199001015678', '15987654321', '深圳市南山区科技园路200号', 'HIGH', '无业', NULL, 0.00, NULL, NULL, NULL, NULL, NULL, FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C003', '李明', 'INDIVIDUAL', '510107199502029012', '17712349876', '成都市武侯区人民南路300号', 'MEDIUM', '外卖骑手', '某外卖平台', 4500.00, NULL, NULL, NULL, NULL, NULL, FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C004', '王强', 'INDIVIDUAL', '330102199803033456', '13598762345', '杭州市上城区延安路400号', 'MEDIUM', '网吧收银员', '某网吧', 3500.00, NULL, NULL, NULL, NULL, NULL, FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C005', '汇通达贸易有限公司', 'ENTERPRISE', '91350100MA32ABC123', '0591-87654321', '福州市台江区工业路88号', 'MEDIUM', NULL, NULL, NULL, '综合贸易', '建材、五金交电、电子产品、纺织品、日用品的批发零售；国内贸易代理；供应链管理服务', 500000.00, '2025-05-20'::date, 'ACTIVE', FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C006', '鑫源盛商贸有限公司', 'ENTERPRISE', '91350200MA32DEF456', '0592-12345678', '厦门市湖里区东渡路66号', 'MEDIUM', NULL, NULL, NULL, '综合贸易', '服装鞋帽、工艺品、化妆品、办公用品、计算机硬件及配件的批发零售；企业管理咨询；贸易经纪与代理', 300000.00, '2025-05-22'::date, 'ACTIVE', FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C007', '华鑫供应链管理有限公司', 'ENTERPRISE', '91350300MA32GHI789', '0594-23456789', '莆田市荔城区胜利路300号', 'MEDIUM', NULL, NULL, NULL, '供应链管理', '供应链管理服务；仓储服务（不含危险化学品）；货物运输代理；自营和代理各类商品和技术的进出口业务', 1000000.00, '2025-05-15'::date, 'ACTIVE', FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C008', '盛达进出口有限公司', 'ENTERPRISE', '91350500MA32JKL012', '0595-34567890', '泉州市丰泽区刺桐路500号', 'MEDIUM', NULL, NULL, NULL, '进出口贸易', '自营和代理各类商品和技术的进出口业务；国际货运代理', 2000000.00, '2025-05-18'::date, 'ACTIVE', FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C101', '陈医生', 'INDIVIDUAL', '320105197804151111', '13912340001', '南京市建邺区水西门大街1号', 'LOW', '主任医师', '南京市第一医院', 35000.00, NULL, NULL, NULL, NULL, NULL, FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C102', '刘会计', 'INDIVIDUAL', '320102198508082222', '13823450002', '南京市玄武区珠江路2号', 'LOW', '高级会计师', '某上市公司财务部', 22000.00, NULL, NULL, NULL, NULL, NULL, FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C103', '赵老师', 'INDIVIDUAL', '320104199009093333', '13734560003', '南京市秦淮区夫子庙3号', 'LOW', '高中教师', '南京市某重点中学', 12000.00, NULL, NULL, NULL, NULL, NULL, FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C104', '周工', 'INDIVIDUAL', '320103198212124444', '13645670004', '南京市雨花台区软件大道4号', 'LOW', '高级软件工程师', '某互联网大厂', 45000.00, NULL, NULL, NULL, NULL, NULL, FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C105', '吴老板', 'INDIVIDUAL', '320106197505055555', '13556780005', '南京市江宁区双龙大道5号', 'LOW', '个体工商户', '自家五金店', 15000.00, NULL, NULL, NULL, NULL, NULL, FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C106', '郑阿姨', 'INDIVIDUAL', '320105196010106666', '13467890006', '南京市栖霞区仙林大道6号', 'LOW', '退休工人', '某国营工厂（已退休）', 5500.00, NULL, NULL, NULL, NULL, NULL, FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C107', '雅韵服饰有限公司', 'ENTERPRISE', '91320100MA32MNOP345', '025-87654321', '南京市江宁区纺织路100号', 'LOW', NULL, NULL, NULL, '服装制造', '服装、服饰、针纺织品的研发、设计、生产、加工与销售；面料及辅料销售', 5000000.00, '2015-03-12'::date, 'ACTIVE', FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C108', '锐芯电子科技有限公司', 'ENTERPRISE', '91320100MA32QRS678', '025-76543210', '南京市浦口区高新路200号', 'LOW', NULL, NULL, NULL, '电子元器件', '电子元器件、集成电路、半导体设备的研发、设计、销售；计算机软硬件及辅助设备销售', 10000000.00, '2016-07-20'::date, 'ACTIVE', FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C109', '百味食品有限公司', 'ENTERPRISE', '91320100MA32TUV901', '025-65432109', '南京市六合区食品工业园300号', 'LOW', NULL, NULL, NULL, '食品加工', '预包装食品、散装食品的生产与销售；农副产品收购与加工', 3000000.00, '2017-05-08'::date, 'ACTIVE', FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C110', '金运物流有限公司', 'ENTERPRISE', '91320100MA32WXY234', '025-54321098', '南京市栖霞区龙潭物流园400号', 'LOW', NULL, NULL, NULL, '物流运输', '道路普通货物运输；货物专用运输（集装箱）；仓储服务；国内货物运输代理', 2000000.00, '2018-09-15'::date, 'ACTIVE', FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C111', '博睿管理咨询有限公司', 'ENTERPRISE', '91320100MA32ZAB567', '025-43210987', '南京市鼓楼区中山北路500号', 'LOW', NULL, NULL, NULL, '企业管理咨询', '企业管理咨询；商务信息咨询；市场调查；人力资源服务（不含劳务派遣）', 1000000.00, '2019-11-01'::date, 'ACTIVE', FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C112', '金鼎房地产开发有限公司', 'ENTERPRISE', '91320100MA32CDE890', '025-32109876', '南京市建邺区江东中路600号', 'LOW', NULL, NULL, NULL, '房地产开发', '房地产开发经营；物业管理；室内外装饰工程设计施工；建材销售', 50000000.00, '2012-04-18'::date, 'ACTIVE', FALSE, NOW());
INSERT INTO aml_customer (customer_id, customer_name, entity_type, id_number, phone, address, risk_level, occupation, employer, monthly_income, industry, business_scope, registered_capital, establishment_date, operating_status, is_shell_company, created_at)
VALUES ('C113', '恒信贸易有限公司', 'ENTERPRISE', '91320100MA9QXYZ789', '025-86543210', '南京市雨花台区软件大道180号', 'LOW', NULL, NULL, NULL, '贸易', '办公用品、电子产品、日用品、五金交电的销售；企业管理咨询；国内贸易代理', 2000000.00, '2024-03-15'::date, 'ACTIVE', FALSE, NOW());

-- === 账户信息 ===
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT001', 'C001', 'DEBIT', '2023-05-10'::date, 'ACTIVE', 'DEV-MOB-001', NULL, 85000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT002', 'C002', 'DEBIT', '2025-12-15'::date, 'ACTIVE', 'DEV-Z001', NULL, 1200.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT003', 'C003', 'DEBIT', '2026-01-05'::date, 'ACTIVE', 'DEV-Z001', NULL, 500.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT004', 'C004', 'DEBIT', '2026-01-12'::date, 'ACTIVE', 'DEV-Z001', NULL, 200.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT005', 'C005', 'CORPORATE', '2025-06-10'::date, 'ACTIVE', 'DEV-UB001', 'AGT-UB-001', 5000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT006', 'C006', 'CORPORATE', '2025-06-11'::date, 'ACTIVE', 'DEV-UB001', 'AGT-UB-001', 3000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT007', 'C007', 'CORPORATE', '2025-06-12'::date, 'ACTIVE', 'DEV-UB001', 'AGT-UB-001', 10000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT008', 'C008', 'CORPORATE', '2025-06-13'::date, 'ACTIVE', 'DEV-UB001', 'AGT-UB-001', 20000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT101', 'C101', 'DEBIT', '2018-03-01'::date, 'ACTIVE', 'DEV-NORM-01', NULL, 120000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT102', 'C102', 'DEBIT', '2017-08-15'::date, 'ACTIVE', 'DEV-NORM-02', NULL, 80000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT103', 'C103', 'DEBIT', '2019-06-20'::date, 'ACTIVE', 'DEV-NORM-03', NULL, 45000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT104', 'C104', 'DEBIT', '2020-01-10'::date, 'ACTIVE', 'DEV-NORM-04', NULL, 150000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT105', 'C105', 'DEBIT', '2021-05-08'::date, 'ACTIVE', 'DEV-NORM-05', NULL, 40000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT106', 'C106', 'DEBIT', '2022-09-12'::date, 'ACTIVE', 'DEV-NORM-06', NULL, 30000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT107', 'C107', 'CORPORATE', '2015-04-01'::date, 'ACTIVE', 'DEV-NORM-07', NULL, 600000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT108', 'C108', 'CORPORATE', '2016-08-01'::date, 'ACTIVE', 'DEV-NORM-08', NULL, 1200000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT109', 'C109', 'CORPORATE', '2020-08-20'::date, 'ACTIVE', 'DEV-NORM-09', NULL, 400000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT110', 'C110', 'CORPORATE', '2021-02-10'::date, 'ACTIVE', 'DEV-NORM-10', NULL, 350000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT111', 'C111', 'CORPORATE', '2022-11-05'::date, 'ACTIVE', 'DEV-NORM-11', NULL, 180000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT112', 'C112', 'CORPORATE', '2017-04-18'::date, 'ACTIVE', 'DEV-NORM-12', NULL, 5000000.00, NOW());
INSERT INTO aml_account (account_id, customer_id, account_type, open_date, status, device_id, agent_id, daily_avg_balance, created_at)
VALUES ('ACCT113', 'C113', 'CORPORATE', '2024-04-01'::date, 'ACTIVE', 'DEV-NORM-19', NULL, 250000.00, NOW());

-- === 交易流水（纯事实，无判断字段）===
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0001', 'ACCT001', 'ACCT002', 200000.00, '2026-01-15 14:32:00'::timestamptz, 'MOBILE', '114.88.33.21', 'DEV-MOB-001', '借款', 50000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0002', 'ACCT002', 'ACCT003', 49000.00, '2026-01-15 14:45:00'::timestamptz, 'MOBILE', '120.36.45.67', 'DEV-Z001', '往来款', 151000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0003', 'ACCT002', 'ACCT003', 49000.00, '2026-01-15 14:47:00'::timestamptz, 'MOBILE', '120.36.45.67', 'DEV-Z001', '往来款', 102000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0004', 'ACCT002', 'ACCT003', 48000.00, '2026-01-15 14:49:00'::timestamptz, 'MOBILE', '120.36.45.67', 'DEV-Z001', '往来款', 54000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0005', 'ACCT003', 'ACCT004', 30000.00, '2026-01-15 15:32:00'::timestamptz, 'MOBILE', '120.36.45.67', 'DEV-Z001', '往来款', 116000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0006', 'ACCT003', 'ACCT004', 20000.00, '2026-01-15 15:37:00'::timestamptz, 'MOBILE', '120.36.45.67', 'DEV-Z001', '往来款', 96000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0007', 'ACCT004', 'ACCT004', 49000.00, '2026-01-15 23:50:00'::timestamptz, 'ATM', NULL, 'ATM-SH-001', 'ATM取现', 1000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0008', 'ACCT107', 'ACCT005', 68000.00, '2026-01-20 09:00:00'::timestamptz, 'ONLINE', '10.222.57.181', 'DEV-NORM-07', '面料采购款', 805500.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0009', 'ACCT108', 'ACCT006', 72000.00, '2026-01-20 09:13:00'::timestamptz, 'ONLINE', '10.161.169.194', 'DEV-NORM-08', '电子元器件采购款', 1805500.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0010', 'ACCT109', 'ACCT005', 55000.00, '2026-01-20 09:26:00'::timestamptz, 'ONLINE', '10.132.108.128', 'DEV-NORM-09', '食品包装材料款', 496000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0011', 'ACCT110', 'ACCT006', 48000.00, '2026-01-20 09:39:00'::timestamptz, 'ONLINE', '10.157.230.113', 'DEV-NORM-10', '车辆配件采购款', 602000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0012', 'ACCT111', 'ACCT005', 42000.00, '2026-01-20 09:52:00'::timestamptz, 'ONLINE', '10.167.37.169', 'DEV-NORM-11', '办公设备采购款', 378000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0013', 'ACCT112', 'ACCT006', 85000.00, '2026-01-20 10:05:00'::timestamptz, 'ONLINE', '10.207.50.154', 'DEV-NORM-12', '装修材料款', 7018000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0014', 'ACCT107', 'ACCT006', 53000.00, '2026-01-20 10:18:00'::timestamptz, 'ONLINE', '10.222.57.111', 'DEV-NORM-07', '辅料采购款', 752500.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0015', 'ACCT108', 'ACCT005', 61000.00, '2026-01-20 10:31:00'::timestamptz, 'ONLINE', '10.161.169.164', 'DEV-NORM-08', '实验耗材采购款', 1744500.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0016', 'ACCT109', 'ACCT005', 38000.00, '2026-01-20 10:44:00'::timestamptz, 'ONLINE', '10.132.108.171', 'DEV-NORM-09', '食品包装材料款', 458000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0017', 'ACCT110', 'ACCT005', 45000.00, '2026-01-20 10:57:00'::timestamptz, 'ONLINE', '10.157.230.183', 'DEV-NORM-10', '物流设备采购款', 557000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0018', 'ACCT111', 'ACCT006', 35000.00, '2026-01-20 11:10:00'::timestamptz, 'ONLINE', '10.167.37.153', 'DEV-NORM-11', '办公耗材采购款', 343000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0019', 'ACCT112', 'ACCT005', 92000.00, '2026-01-20 11:23:00'::timestamptz, 'ONLINE', '10.207.50.175', 'DEV-NORM-12', '建材采购款', 6926000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0020', 'ACCT005', 'ACCT007', 393000.00, '2026-01-20 13:00:00'::timestamptz, 'ONLINE', '58.23.112.89', 'DEV-UB001', '货款归集', 8000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0021', 'ACCT006', 'ACCT007', 281000.00, '2026-01-20 13:05:00'::timestamptz, 'ONLINE', '58.23.112.89', 'DEV-UB001', '货款归集', 12000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0022', 'ACCT007', 'ACCT008', 600000.00, '2026-01-20 15:00:00'::timestamptz, 'ONLINE', '58.23.112.89', 'DEV-UB001', '贸易货款-电子元器件', 74000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0023', 'ACCT112', 'ACCT107', 45000.00, '2026-01-02 09:30:00'::timestamptz, 'ONLINE', '10.207.50.100', 'DEV-NORM-12', '工服定制采购-紫金花园项目', 7455000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0024', 'ACCT108', 'ACCT110', 12000.00, '2026-01-05 14:00:00'::timestamptz, 'ONLINE', '10.161.169.120', 'DEV-NORM-08', '设备物流运输费', 1788000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0025', 'ACCT109', 'ACCT110', 8000.00, '2026-01-05 09:15:00'::timestamptz, 'ONLINE', '10.132.108.143', 'DEV-NORM-09', '原料冷链运输费', 592000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0026', 'ACCT112', 'ACCT111', 60000.00, '2026-01-07 14:00:00'::timestamptz, 'ONLINE', '10.207.50.127', 'DEV-NORM-18', '市场调研咨询费-紫金花园二期', 7395000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0027', 'ACCT108', 'ACCT107', 18000.00, '2026-01-08 10:30:00'::timestamptz, 'ONLINE', '10.161.169.143', 'DEV-NORM-08', '防静电工服采购', 1740000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0028', 'ACCT107', 'ACCT111', 15000.00, '2026-01-09 11:00:00'::timestamptz, 'ONLINE', '10.222.57.148', 'DEV-NORM-07', '品牌策划咨询费', 938000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0029', 'ACCT112', 'ACCT110', 22000.00, '2026-01-13 09:30:00'::timestamptz, 'ONLINE', '10.207.50.144', 'DEV-NORM-12', '装修材料运输费', 7173000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0030', 'ACCT107', 'ACCT109', 6500.00, '2026-01-14 14:30:00'::timestamptz, 'ONLINE', '10.222.57.105', 'DEV-NORM-07', '员工福利食品采购', 903500.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0031', 'ACCT108', 'ACCT109', 5500.00, '2026-01-17 10:00:00'::timestamptz, 'ONLINE', '10.161.169.168', 'DEV-NORM-08', '员工生日礼品采购', 1927500.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0032', 'ACCT112', 'ACCT111', 35000.00, '2026-01-19 09:30:00'::timestamptz, 'ONLINE', '10.207.50.148', 'DEV-NORM-12', '人力资源咨询服务费', 7103000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0033', 'ACCT107', 'ACCT110', 18000.00, '2026-01-21 11:00:00'::timestamptz, 'ONLINE', '10.222.57.137', 'DEV-NORM-13', '春季新品物流费', 734500.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0034', 'ACCT109', 'ACCT108', 8000.00, '2026-01-22 10:00:00'::timestamptz, 'ONLINE', '10.132.108.179', 'DEV-NORM-15', '办公电脑采购款', 453000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0035', 'ACCT108', 'ACCT104', 30000.00, '2026-01-06 10:00:00'::timestamptz, 'ONLINE', '10.161.169.146', 'DEV-NORM-08', '工资-2026年1月', 1758000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0036', 'ACCT107', 'ACCT105', 10000.00, '2026-01-06 17:00:00'::timestamptz, 'ONLINE', '10.222.57.190', 'DEV-NORM-07', '外协加工费', 935000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0037', 'ACCT112', 'ACCT108', 200000.00, '2026-01-10 10:00:00'::timestamptz, 'ONLINE', '10.207.50.184', 'DEV-NORM-12', '弱电工程款-紫金花园项目', 7195000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0038', 'ACCT107', 'ACCT110', 28000.00, '2026-01-11 09:00:00'::timestamptz, 'ONLINE', '10.222.57.137', 'DEV-NORM-13', '服装物流运费', 910000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0039', 'ACCT109', 'ACCT110', 15000.00, '2026-01-12 14:00:00'::timestamptz, 'ONLINE', '10.132.108.129', 'DEV-NORM-15', '冷链运输费', 577000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0040', 'ACCT108', 'ACCT111', 45000.00, '2026-01-14 11:00:00'::timestamptz, 'ONLINE', '10.161.169.148', 'DEV-NORM-08', 'IT咨询服务费', 1895000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0041', 'ACCT112', 'ACCT110', 35000.00, '2026-01-15 09:00:00'::timestamptz, 'ONLINE', '10.207.50.181', 'DEV-NORM-18', '建材运输费-紫金花园', 7138000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0042', 'ACCT109', 'ACCT108', 38000.00, '2026-01-16 14:00:00'::timestamptz, 'ONLINE', '10.132.108.120', 'DEV-NORM-09', 'IT设备采购款', 545500.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0043', 'ACCT111', 'ACCT110', 5000.00, '2026-01-16 16:00:00'::timestamptz, 'ONLINE', '10.167.37.126', 'DEV-NORM-11', '办公搬迁物流费', 385000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0044', 'ACCT107', 'ACCT107', 30000.00, '2026-01-18 10:00:00'::timestamptz, 'ONLINE', '10.222.57.189', 'DEV-NORM-13', '缴纳增值税及附加', 873500.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0045', 'ACCT108', 'ACCT108', 50000.00, '2026-01-18 14:00:00'::timestamptz, 'ONLINE', '10.161.169.182', 'DEV-NORM-08', '缴纳员工社保公积金', 1877500.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0046', 'ACCT101', 'ACCT102', 5000.00, '2026-01-07 19:00:00'::timestamptz, 'MOBILE', '10.1.1.70', 'DEV-NORM-03', '还款', 175000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0047', 'ACCT102', 'ACCT103', 3000.00, '2026-01-09 18:00:00'::timestamptz, 'MOBILE', '10.1.1.67', 'DEV-NORM-12', '聚餐分摊', 122000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0048', 'ACCT106', 'ACCT103', 2000.00, '2026-01-10 11:00:00'::timestamptz, 'COUNTER', '10.1.1.57', 'DEV-NORM-03', '生活费', 43000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0049', 'ACCT101', 'ACCT101', 50000.00, '2026-01-19 15:00:00'::timestamptz, 'COUNTER', '10.1.1.64', 'DEV-NORM-07', '转定期存款', 125000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0050', 'ACCT104', 'ACCT104', 100000.00, '2026-01-20 14:00:00'::timestamptz, 'COUNTER', '10.1.1.58', 'DEV-NORM-11', '购买理财产品', 155000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0051', 'ACCT101', 'ACCT109', 3000.00, '2026-01-21 18:00:00'::timestamptz, 'MOBILE', '10.1.1.72', 'DEV-NORM-09', '购买食品礼盒', 122000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0052', 'ACCT102', 'ACCT107', 2000.00, '2026-01-22 17:00:00'::timestamptz, 'MOBILE', '10.1.1.57', 'DEV-NORM-11', '购买服装', 120000.00, NOW());
INSERT INTO aml_transaction (tx_id, from_account, to_account, amount, tx_time, channel, ip_address, device_id, usage, balance_after, created_at)
VALUES ('TX0053', 'ACCT113', 'ACCT005', 80000.00, '2026-01-20 14:30:00'::timestamptz, 'ONLINE', '10.188.92.141', 'DEV-NORM-20', '办公用品采购款', 295000.00, NOW());

-- === 规则引擎警报 ===
INSERT INTO aml_alert (alert_id, rule_id, rule_name, alert_level, detection_window, alert_time, alert_description, status, Case_states, created_at)
VALUES ('ALT001', 'R001', '贴线交易', 'CRITICAL', '7d', '2026-01-16 02:00:00'::timestamptz, '账户ACCT002在7日内出现3笔金额在48000~49999之间的转账，涉嫌拆分交易规避大额报告（个人5万阈值）', 'NEW', '电信诈骗', NOW());
INSERT INTO aml_alert (alert_id, rule_id, rule_name, alert_level, detection_window, alert_time, alert_description, status, Case_states, created_at)
VALUES ('ALT002', 'R002', '新户快进快出', 'CRITICAL', '1d', '2026-01-16 02:15:00'::timestamptz, '账户ACCT004(开户日期2026-01-12，不足6个月)在2026-01-15收到50,000元后，当日ATM取现49,000元(98%)，账户余额仅剩1,000元', 'NEW', '电信诈骗', NOW());
INSERT INTO aml_alert (alert_id, rule_id, rule_name, alert_level, detection_window, alert_time, alert_description, status, Case_states, created_at)
VALUES ('ALT003', 'R002', '新户快进快出', 'WARNING', '1d', '2026-01-16 02:15:00'::timestamptz, '账户ACCT002(开户日期2025-12-15，不足6个月)在2026-01-15收到200,000元后，当日分3笔转出146,000元(73%)', 'NEW', '电信诈骗', NOW());
INSERT INTO aml_alert (alert_id, rule_id, rule_name, alert_level, detection_window, alert_time, alert_description, status, Case_states, created_at)
VALUES ('ALT004', 'R003', '同设备多账户操作', 'WARNING', '1d', '2026-01-16 02:30:00'::timestamptz, '设备DEV-Z001在2026-01-15日操作了ACCT002、ACCT003、ACCT004三个账户，涉及客户赵志刚、李明、王强，疑似工具人账户', 'NEW', '电信诈骗', NOW());
INSERT INTO aml_alert (alert_id, rule_id, rule_name, alert_level, detection_window, alert_time, alert_description, status, Case_states, created_at)
VALUES ('ALT005', 'R004', '大额转账-收入不匹配', 'CRITICAL', 'realtime', '2026-01-15 14:32:10'::timestamptz, '账户ACCT001持有人周建国（月收入8,500元）单笔转出200,000元，转账金额为月收入的23.5倍，严重超出合理消费范围', 'NEW', '电信诈骗', NOW());
INSERT INTO aml_alert (alert_id, rule_id, rule_name, alert_level, detection_window, alert_time, alert_description, status, Case_states, created_at)
VALUES ('ALT006', 'R004', '大额转账-收入不匹配', 'INFO', 'realtime', '2026-01-10 10:00:15'::timestamptz, '账户ACCT112持有人金鼎房地产开发有限公司单笔转出200,000元至锐芯电子科技有限公司，用途：弱电工程款-紫金花园项目', 'NEW', '其他', NOW());
INSERT INTO aml_alert (alert_id, rule_id, rule_name, alert_level, detection_window, alert_time, alert_description, status, Case_states, created_at)
VALUES ('ALT007', 'R004', '大额转账-收入不匹配', 'INFO', '1d', '2026-01-21 02:00:00'::timestamptz, '账户ACCT104持有人周工（月收入45,000元）转出100,000元购买理财产品，转账金额为月收入的2.2倍', 'NEW', '其他', NOW());
INSERT INTO aml_alert (alert_id, rule_id, rule_name, alert_level, detection_window, alert_time, alert_description, status, Case_states, created_at)
VALUES ('ALT008', 'R005', '资金汇聚-多进一出', 'CRITICAL', '1d', '2026-01-21 02:00:00'::timestamptz, '账户ACCT005（汇通达贸易）和ACCT006（鑫源盛商贸）在同日（2026-01-20）分别收到多笔大额入金后，于当日将资金汇聚至ACCT007（华鑫供应链），呈现典型的多进一出汇聚模式。且三家公司均由同代理人AGT-UB-001开户，使用同一设备DEV-UB001操作', 'NEW', '地下钱庄', NOW());
INSERT INTO aml_alert (alert_id, rule_id, rule_name, alert_level, detection_window, alert_time, alert_description, status, Case_states, created_at)
VALUES ('ALT009', 'R006', '壳公司间大额转账', 'CRITICAL', '1d', '2026-01-21 02:15:00'::timestamptz, '账户ACCT007（华鑫供应链，成立不足1年）向ACCT008（盛达进出口，成立不足1年）转账600,000元，用途为''贸易货款-电子元器件''。两家公司经营范围均含进出口业务，但无对应海关报关或物流记录', 'NEW', '地下钱庄', NOW());
INSERT INTO aml_alert (alert_id, rule_id, rule_name, alert_level, detection_window, alert_time, alert_description, status, Case_states, created_at)
VALUES ('ALT010', 'R007', '深夜异常交易', 'WARNING', '1d', '2026-01-16 06:00:00'::timestamptz, '账户ACCT004（持有人王强）在2026-01-15 23:50通过ATM取现49,000元，属深夜时段(23:00-05:00)大额取现', 'NEW', '电信诈骗', NOW());
INSERT INTO aml_alert (alert_id, rule_id, rule_name, alert_level, detection_window, alert_time, alert_description, status, Case_states, created_at)
VALUES ('ALT011', 'R004', '大额转账-收入不匹配', 'INFO', 'realtime', '2026-01-20 14:30:15'::timestamptz, '账户ACCT113持有人恒信贸易有限公司向汇通达贸易有限公司转账80,000元，用途：办公用品采购。付款方成立2年，注册资本200万，经营范围含办公用品销售', 'NEW', '其他', NOW());

-- === 警报-交易关联（最小证据集）===
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT001', 'TX0002', 'EVIDENCE', '贴线金额49000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT001', 'TX0003', 'EVIDENCE', '贴线金额49000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT001', 'TX0004', 'EVIDENCE', '贴线金额48000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT002', 'TX0005', 'EVIDENCE', '资金转入30000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT002', 'TX0006', 'EVIDENCE', '资金转入20000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT002', 'TX0007', 'EVIDENCE', '快速取现49000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT003', 'TX0001', 'EVIDENCE', '大额转入200000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT003', 'TX0002', 'EVIDENCE', '分拆转出49000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT003', 'TX0003', 'EVIDENCE', '分拆转出49000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT003', 'TX0004', 'EVIDENCE', '分拆转出48000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT004', 'TX0002', 'EVIDENCE', '设备DEV-Z001操作，ACCT002→ACCT003 49000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT004', 'TX0003', 'EVIDENCE', '设备DEV-Z001操作，ACCT002→ACCT003 49000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT004', 'TX0004', 'EVIDENCE', '设备DEV-Z001操作，ACCT002→ACCT003 48000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT004', 'TX0005', 'EVIDENCE', '设备DEV-Z001操作，ACCT003→ACCT004 30000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT004', 'TX0006', 'EVIDENCE', '设备DEV-Z001操作，ACCT003→ACCT004 20000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT005', 'TX0001', 'EVIDENCE', '大额转出200000元，用途：借款', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT006', 'TX0037', 'EVIDENCE', '企业间大额转账200000元，用途：弱电工程款-紫金花园项目', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT007', 'TX0050', 'EVIDENCE', '大额转出100000元，用途：购买理财产品', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT008', 'TX0020', 'EVIDENCE', '资金汇聚：ACCT005→ACCT007 393000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT008', 'TX0021', 'EVIDENCE', '资金汇聚：ACCT006→ACCT007 281000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT009', 'TX0022', 'EVIDENCE', '壳公司间大额转账600000元，用途：贸易货款-电子元器件', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT010', 'TX0007', 'EVIDENCE', '深夜23:50 ATM取现49000元', NOW());
INSERT INTO aml_alert_detail (alert_id, tx_id, role, note, created_at)
VALUES ('ALT011', 'TX0053', 'EVIDENCE', '企业间转账80000元，用途：办公用品采购款', NOW());

COMMIT;