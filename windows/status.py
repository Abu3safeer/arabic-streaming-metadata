#!/usr/bin/env python3
"""Writes logs/status.html (Arabic, right-to-left) from logs/last_run.json + status/*.json. Opened by status.bat."""
import datetime as dt
import glob
import html
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LOGS = os.path.join(ROOT, "logs")
RES = {"ok": ("تمت بنجاح", "#1a7f37"), "partial": ("تمت مع ملاحظات", "#b08800"), "failed": ("فشلت", "#cf222e"),
       "running": ("شغالة الآن", "#0969da")}


def load(p, d=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return d


def fmt(s):
    try:
        return dt.datetime.fromisoformat(s).astimezone().strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return "—"


def arg(name):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv and sys.argv.index(name) + 1 < len(sys.argv) else ""


def main():
    last = load(os.path.join(LOGS, "last_run.json"), {}) or {}
    plats = last.get("platforms") or {}
    rows = []
    codes = sorted(set(plats) | {os.path.basename(f)[:-5] for f in glob.glob(os.path.join(ROOT, "status", "*.json"))})
    for c in codes:
        r, st = plats.get(c) or {}, load(os.path.join(ROOT, "status", c + ".json"), {}) or {}
        if r.get("blocked"):
            state, color = "محجوبة (بقيت البيانات القديمة)", "#cf222e"
        elif r:
            state, color = ("تمت", "#1a7f37") if r.get("ok") else ("فيها مشكلة", "#b08800")
        else:
            state, color = "لم تُسحب في آخر دورة", "#6e7781"
        rows.append("<tr><td>%s</td><td>%s</td><td style='color:%s'>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            c, st.get("name") or "", color, state, r.get("fetched", "—"), r.get("changed", "—"), r.get("failed", "—"),
            st.get("remaining", "—"), st.get("titles_total", "—")))
    res, color = RES.get(last.get("result"), ("لا توجد دورة سابقة", "#6e7781"))
    doc = """<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>حالة سحب المنصات</title>
<style>body{font-family:Tahoma,Arial,sans-serif;margin:24px;background:#f6f8fa;color:#1f2328}h1{margin-top:0}
.box{background:#fff;border:1px solid #d0d7de;border-radius:8px;padding:14px 18px;margin-bottom:16px;line-height:2}
table{border-collapse:collapse;width:100%%;background:#fff}th,td{border:1px solid #d0d7de;padding:6px 10px;text-align:right}
th{background:#eaeef2}</style></head><body><h1>حالة سحب المنصات</h1><div class="box">
<div>آخر دورة: <b>%s</b> — النتيجة: <b style="color:%s">%s</b></div>
<div>انتهت: <b>%s</b> · عدد الجولات: <b>%s</b> · رُفعت إلى GitHub: <b>%s</b></div>
<div>الدورة القادمة المجدولة: <b>%s</b></div>%s</div>
<table><tr><th>الرمز</th><th>المنصة</th><th>الحالة</th><th>أعمال جديدة/محدّثة (جُلبت)</th><th>تغيّرت</th><th>أخطاء</th><th>المتبقي في الطابور</th><th>إجمالي المحفوظ</th></tr>%s</table>
<p style="color:#6e7781">ملفات السجلات: %s</p></body></html>""" % (
        fmt(last.get("started")), color, res, fmt(last.get("finished")), last.get("rounds", "—"),
        "نعم" if last.get("pushed") else "لا", html.escape(arg("--next") or "—"),
        (("<div style='color:#cf222e'>ملاحظة: %s</div>" % html.escape(last["error"])) if last.get("error") else "")
        + "".join("<div style='color:#b08800'>تنبيه: %s</div>" % html.escape(w) for w in last.get("warnings") or []),
        "\n".join(rows), html.escape(LOGS))
    os.makedirs(LOGS, exist_ok=True)
    out = os.path.join(LOGS, "status.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(doc)
    print(out)


if __name__ == "__main__":
    main()
