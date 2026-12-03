import csv, http.cookiejar, json, os, smtplib, ssl, sys, time, urllib.request
from email.message import EmailMessage
from pathlib import Path

BASE = os.environ["SOURCE_URL"].rstrip("/")
WS = BASE + "/WebServicesAjax.asmx/"
PAGE = 500
MIN_ITEMS = 1000
BRANCHES = {"ADEL": "Adelaide", "BRIS": "Brisbane", "GEEL": "Melbourne", "LIV": "Ingleburn",
            "PERT": "Perth", "TAM": "Tamworth", "TVL": "Townsville"}

cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
op.addheaders = [("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130.0")]


def call(method, payload):
    url = f"{WS}{method}?rand={int(time.time() * 1000)}"
    req = urllib.request.Request(url, json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    raw = json.loads(op.open(req, timeout=180).read())["d"]
    return json.loads(raw) if isinstance(raw, str) else raw


def fetch():
    op.open(BASE + "/Home.aspx", timeout=60).read()
    rows, skip, total = [], 0, None
    while total is None or skip < total:
        d = call("GetCustomTableData", {"key": "zSWD", "jsonFieldGroupName": "StockWarehouseDetail",
                                        "skip": skip, "take": PAGE, "filter": ""})
        total = d["recordCount"]
        rows += d.get("Data") or []
        skip += PAGE
        print(f"{len(rows)}/{total}")
        time.sleep(0.6)
    return rows


def build(rows, today):
    by_code = {}
    for x in rows:
        by_code.setdefault("".join(str(x["stockcode"]).split()).upper(), []).append(x)
    out = []
    for code, mine in sorted(by_code.items()):
        avail = {x["whsecode"]: (0 if x["whseqtyavailable"] >= 99999999 else x["whseqtyavailable"]) for x in mine}
        r = {"ItemNo": code}
        for wc, name in BRANCHES.items():
            r[f"Avail_{name}"] = avail.get(wc, "")
        r["OnHand_All"] = sum(x["whseqtyonhand"] for x in mine)
        r["CurrentOrders_All"] = sum(x["whsecurrentorders"] for x in mine)
        r["Backorders_All"] = sum(x["whsebackorders"] for x in mine)
        r["StockDate"] = today
        out.append(r)
    return out


def send(path, count):
    msg = EmailMessage()
    msg["Subject"] = "Quantity Search Export"
    msg["From"] = os.environ["SMTP_USER"]
    msg["To"] = os.environ["MAIL_TO"]
    msg.set_content(f"{count} items.")
    msg.add_attachment(path.read_bytes(), maintype="text", subtype="csv", filename=path.name)
    host = os.environ.get("SMTP_HOST") or "smtp.gmail.com"
    port = int(os.environ.get("SMTP_PORT") or 465)
    with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=60) as s:
        s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASS"])
        s.send_message(msg)


def main():
    today = time.strftime("%Y-%m-%d")
    items = build(fetch(), today)
    if len(items) < MIN_ITEMS:
        sys.exit(f"Only {len(items)} items; not sending.")
    path = Path(f"qty_{today}.csv")
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(items[0].keys()))
        w.writeheader()
        w.writerows(items)
    send(path, len(items))
    print(f"Sent {path.name} ({len(items)} items).")


if __name__ == "__main__":
    main()
