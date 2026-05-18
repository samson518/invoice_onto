#!/usr/bin/env python3
"""将 data/发票信息样例.csv 转换为 RDF Turtle 格式。

输出: data/invoice-data.ttl
本体: http://invoice.onto/ontology#
数据: http://invoice.onto/data#
"""

import csv
import sys
from pathlib import Path
from decimal import Decimal, InvalidOperation


BASE_ONT = "http://invoice.onto/ontology#"
BASE_DATA = "http://invoice.onto/data#"

CSV_PATH = Path(__file__).parent.parent / "data" / "发票信息样例.csv"
OUTPUT_PATH = Path(__file__).parent.parent / "data" / "invoice-data.ttl"


def safe_decimal(val: str) -> str:
    """清理金额字段，返回合法 xsd:decimal 字面量，失败返回 '0.0'。"""
    val = val.strip().replace('"', "").replace(",", "")
    if val == "" or val == "-":
        return "0.0"
    try:
        Decimal(val)
        return val
    except InvalidOperation:
        return "0.0"


def escape_ttl(val: str) -> str:
    """对 Turtle 字符串字面量做基础转义。"""
    return val.replace("\\", "\\\\").replace('"', '\\"')


def main():
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)

    # 检查列数：期望 26 列 (序号 → 开票人)
    if len(header) < 26:
        print(f"警告: CSV 列数 = {len(header)}，预期 26 列，可能数据不完整", file=sys.stderr)

    rows = []
    with open(CSV_PATH, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        next(reader)  # 跳过 header
        for raw in reader:
            if not raw or not raw[0].strip().isdigit():
                continue
            # 补齐不足 26 列的行
            while len(raw) < 26:
                raw.append("")
            rows.append(raw)

    print(f"读取到 {len(rows)} 行数据")

    # --- 去重集合 ---
    invoices = set()       # (inv_num, seller_id, buyer_id, date, ...)
    buyers = set()         # (tax_id, name)
    sellers = set()        # (tax_id, name)

    for r in rows:
        inv_num = r[3].strip()
        seller_tax = r[4].strip()
        seller_name = r[5].strip()
        buyer_tax = r[6].strip()
        buyer_name = r[7].strip()
        inv_date = r[8].strip()
        tax_code = r[9].strip()
        inv_source = r[20].strip()
        inv_category = r[21].strip()
        inv_status = r[22].strip()
        is_positive = r[23].strip() == "是"
        risk_level = r[24].strip()
        issuer = r[25].strip()

        sellers.add((seller_tax, seller_name))
        buyers.add((buyer_tax, buyer_name))
        invoices.add((inv_num, seller_tax, buyer_tax, inv_date, tax_code, inv_source, inv_category, inv_status, is_positive, risk_level, issuer))

    with open(OUTPUT_PATH, "w", encoding="utf-8") as out:
        out.write("@prefix :      <{}> .\n".format(BASE_ONT))
        out.write("@prefix data:  <{}> .\n".format(BASE_DATA))
        out.write("@prefix xsd:   <http://www.w3.org/2001/XMLSchema#> .\n")
        out.write("\n")

        # --- Company: Seller ---
        out.write("# ============================================================\n")
        out.write("# 销方 (Sellers)\n")
        out.write("# ============================================================\n\n")
        for tax_id, name in sorted(sellers, key=lambda x: x[0]):
            uri = "data:seller_{}".format(tax_id)
            out.write('{} a :Company ;\n'.format(uri))
            out.write('    :taxId       "{}" ;\n'.format(escape_ttl(tax_id)))
            out.write('    :companyName "{}" .\n\n'.format(escape_ttl(name)))

        # --- Company: Buyer ---
        out.write("# ============================================================\n")
        out.write("# 购方 (Buyers)\n")
        out.write("# ============================================================\n\n")
        for tax_id, name in sorted(buyers, key=lambda x: x[0]):
            uri = "data:buyer_{}".format(tax_id)
            out.write('{} a :Company ;\n'.format(uri))
            out.write('    :taxId       "{}" ;\n'.format(escape_ttl(tax_id)))
            out.write('    :companyName "{}" .\n\n'.format(escape_ttl(name)))

        # --- Invoice ---
        out.write("# ============================================================\n")
        out.write("# 发票 (Invoices)\n")
        out.write("# ============================================================\n\n")
        for inv in sorted(invoices, key=lambda x: x[0]):
            inv_num, seller_tax, buyer_tax, inv_date, tax_code, inv_source, inv_category, inv_status, is_positive, risk_level, issuer = inv
            uri = "data:inv_{}".format(inv_num)
            dt = inv_date.replace(" ", "T") if inv_date else ""
            out.write('{} a :Invoice ;\n'.format(uri))
            out.write('    :invoiceNumber   "{}" ;\n'.format(escape_ttl(inv_num)))
            if dt:
                out.write('    :invoiceDate     "{}"^^xsd:dateTime ;\n'.format(dt))
            out.write('    :taxCategoryCode "{}" ;\n'.format(escape_ttl(tax_code)))
            out.write('    :invoiceSource   "{}" ;\n'.format(escape_ttl(inv_source)))
            out.write('    :invoiceCategory "{}" ;\n'.format(escape_ttl(inv_category)))
            out.write('    :invoiceStatus   "{}" ;\n'.format(escape_ttl(inv_status)))
            out.write('    :isPositive      {} ;\n'.format("true" if is_positive else "false"))
            out.write('    :riskLevel       "{}" ;\n'.format(escape_ttl(risk_level)))
            out.write('    :issuer          "{}" ;\n'.format(escape_ttl(issuer)))
            out.write('    :seller          data:seller_{} ;\n'.format(seller_tax))
            out.write('    :buyer           data:buyer_{} .\n\n'.format(buyer_tax))

        # --- InvoiceLine ---
        out.write("# ============================================================\n")
        out.write("# 发票行项目 (Invoice Lines)\n")
        out.write("# ============================================================\n\n")
        for r in rows:
            seq = r[0].strip()
            inv_num = r[3].strip()
            biz_type = r[10].strip()
            goods = r[11].strip()
            spec = r[12].strip()
            unit_name = r[13].strip()
            qty = safe_decimal(r[14])
            price = safe_decimal(r[15])
            amt = safe_decimal(r[16])
            rate = r[17].strip()
            tax_amt = safe_decimal(r[18])
            total = safe_decimal(r[19])

            uri = "data:line_{}".format(seq)
            out.write('{} a :InvoiceLine ;\n'.format(uri))
            out.write('    :lineNumber       {} ;\n'.format(seq))
            out.write('    :belongsToInvoice data:inv_{} ;\n'.format(inv_num))
            out.write('    :amount           "{}"^^xsd:decimal ;\n'.format(amt))
            out.write('    :quantity         "{}"^^xsd:decimal ;\n'.format(qty))
            out.write('    :unitPrice        "{}"^^xsd:decimal ;\n'.format(price))
            out.write('    :taxRate          "{}" ;\n'.format(escape_ttl(rate)))
            out.write('    :taxAmount        "{}"^^xsd:decimal ;\n'.format(tax_amt))
            out.write('    :totalAmount      "{}"^^xsd:decimal'.format(total))
            if unit_name:
                out.write(' ;\n    :unit            "{}"'.format(escape_ttl(unit_name)))
            if biz_type:
                out.write(' ;\n    :bizType         "{}"'.format(escape_ttl(biz_type)))
            if goods:
                out.write(' ;\n    :goodsName       "{}"'.format(escape_ttl(goods)))
            if spec:
                out.write(' ;\n    :specification   "{}"'.format(escape_ttl(spec)))
            out.write(' .\n\n')

        # --- hasLineItem (inverse via belongsToInvoice above) ---
        out.write("# ============================================================\n")
        out.write("# 反向关系: Invoice → hasLineItem → InvoiceLine\n")
        out.write("# ============================================================\n\n")
        grouped = {}
        for r in rows:
            inv_num = r[3].strip()
            grouped.setdefault(inv_num, []).append(r[0].strip())
        for inv_num, line_seqs in sorted(grouped.items()):
            uri = "data:inv_{}".format(inv_num)
            out.write("{}".format(uri))
            for i, seq in enumerate(line_seqs):
                delim = " ;" if i < len(line_seqs) - 1 else " ."
                out.write('\n    :hasLineItem data:line_{}{}'.format(seq, delim))
            out.write("\n\n")

    print(f"输出文件: {OUTPUT_PATH}")
    print(f"  公司(销方): {len(sellers)}  公司(购方): {len(buyers)}  发票: {len(invoices)}  行项目: {len(rows)}")


if __name__ == "__main__":
    main()
