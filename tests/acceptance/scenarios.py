"""BiletFlow acceptance scenarios against a running API (http://localhost:8080).

Run on a fresh database (seed data from V2). Prints one line per check: PASS/FAIL, expected vs actual.
"""
import json, sys, urllib.request, urllib.error, concurrent.futures as cf

BASE = "http://localhost:8080"
results = []


def call(method, path, token=None, body=None, raw=False):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            content = r.read()
            if raw:
                return r.status, r.headers.get("Content-Type"), content
            return r.status, (json.loads(content) if content else None)
    except urllib.error.HTTPError as e:
        content = e.read()
        try:
            payload = json.loads(content)
        except Exception:
            payload = content.decode(errors="replace")[:200]
        if raw:
            return e.code, None, payload
        return e.code, payload


def login(email):
    s, b = call("POST", "/api/auth/login", body={"email": email, "password": "123"})
    assert s == 200, (email, s, b)
    return b["token"]


def check(sid, name, ok, expected, actual):
    results.append((sid, name, ok, expected, actual))
    print(f"{'PASS' if ok else 'FAIL'} | {sid} | {name} | expected: {expected} | actual: {actual}")


att = login("attendee@biletflow.kz")
org = login("organizer@biletflow.kz")
staff = login("eventadmin@biletflow.kz")
admin = login("admin@biletflow.kz")

EVENT = 2  # seeded paid conference, paid sales activated
_, types = call("GET", f"/api/events/{EVENT}/ticket-types")
paid = [t for t in types if not t["free"]]
std = next(t for t in paid if "Standard" in t["name"])

# S1 main journey: promo purchase, pay, ticket persists, PDF available
s, order = call("POST", "/api/orders", att, {"eventId": EVENT, "promoCode": "BF-LAUNCH20",
                                              "items": [{"ticketTypeId": std["id"], "quantity": 1}]})
created = s == 200 and order["status"] == "PENDING"
check("S1a", "create order with promo BF-LAUNCH20", created and float(order["discountAmount"]) > 0,
      "PENDING, 20% discount applied", f"HTTP {s}, status {order.get('status') if isinstance(order, dict) else order}, "
      f"subtotal-discount {order.get('discountAmount') if isinstance(order, dict) else '-'}, fee {order.get('serviceFee') if isinstance(order, dict) else '-'}, total {order.get('totalAmount') if isinstance(order, dict) else '-'}")
s, paidOrder = call("POST", f"/api/orders/{order['id']}/pay", att)
check("S1b", "pay (simulated)", s == 200 and paidOrder["status"] == "COMPLETED", "COMPLETED", f"HTTP {s}, {paidOrder.get('status') if isinstance(paidOrder, dict) else paidOrder}")
s, mine = call("GET", "/api/tickets/my", att)
tickets = [t for t in mine if (t.get("order") or {}).get("id", t.get("orderId")) == order["id"]] or mine
ticket = tickets[-1]
code = ticket.get("ticketCode") or ticket.get("qrCode") or ticket.get("code")
s2, mine2 = call("GET", "/api/tickets/my", att)
check("S1c", "ticket persists on re-fetch (refresh)", s2 == 200 and any(t["id"] == ticket["id"] for t in mine2), "ticket still listed", f"HTTP {s2}, {len(mine2)} ticket(s) listed")
s, ctype, pdf = call("GET", f"/api/tickets/{ticket['id']}/pdf", att, raw=True)
check("S1d", "printable PDF ticket", s == 200 and isinstance(pdf, bytes) and pdf[:4] == b"%PDF", "HTTP 200, PDF file", f"HTTP {s}, {ctype}, {len(pdf) if isinstance(pdf, bytes) else 0} bytes")

# S2 check-in
_, before = call("GET", f"/api/checkin/stats/{EVENT}", staff)
s, scan = call("POST", "/api/checkin/scan", staff, {"ticketCode": code, "eventId": EVENT})
_, after = call("GET", f"/api/checkin/stats/{EVENT}", staff)
check("S2", "staff scans the new ticket", s == 200 and scan.get("verdict") == "OK", "verdict OK, checked-in +1",
      f"HTTP {s}, verdict {scan.get('verdict') if isinstance(scan, dict) else scan}, stats {before.get('checkedIn')}->{after.get('checkedIn')}")

# S3 repeat scan
s, scan2 = call("POST", "/api/checkin/scan", staff, {"ticketCode": code, "eventId": EVENT})
_, after2 = call("GET", f"/api/checkin/stats/{EVENT}", staff)
check("S3", "same QR scanned again", scan2.get("verdict") == "ALREADY_USED" and after2.get("checkedIn") == after.get("checkedIn"),
      "ALREADY_USED, count unchanged", f"HTTP {s}, verdict {scan2.get('verdict')}, stats {after.get('checkedIn')}->{after2.get('checkedIn')}")

# S4 admin pauses paid sales -> purchase rejected, no order created
_, ordersBefore = call("GET", "/api/orders/my", att)
s, _ = call("POST", f"/api/admin/events/{EVENT}/suspend-sales", admin)
s4, rej = call("POST", "/api/orders", att, {"eventId": EVENT, "items": [{"ticketTypeId": std["id"], "quantity": 1}]})
_, ordersAfter = call("GET", "/api/orders/my", att)
check("S4", "buy while admin has paused paid sales", s4 >= 400 and len(ordersAfter) == len(ordersBefore),
      "rejected with message, no order created", f"suspend HTTP {s}; order HTTP {s4}: {rej.get('message', rej) if isinstance(rej, dict) else rej}; orders {len(ordersBefore)}->{len(ordersAfter)}")
call("POST", f"/api/admin/events/{EVENT}/resume-sales", admin)

# S5 campaign/promo code presented at the gate
s, sp = call("POST", "/api/checkin/scan", staff, {"ticketCode": "BF-LAUNCH20", "eventId": EVENT})
check("S5", "promo code scanned as a ticket", isinstance(sp, dict) and sp.get("verdict") == "PROMO_CODE", "PROMO_CODE, no admission", f"HTTP {s}, verdict {sp.get('verdict') if isinstance(sp, dict) else sp}")

# S7 wrong event
s, w = call("POST", "/api/checkin/scan", staff, {"ticketCode": code, "eventId": 1})
check("S7", "ticket for event 2 scanned at event 1", isinstance(w, dict) and w.get("verdict") == "WRONG_EVENT", "WRONG_EVENT", f"HTTP {s}, verdict {w.get('verdict') if isinstance(w, dict) else w}")

# Extra failure cases
s, nf = call("POST", "/api/checkin/scan", staff, {"ticketCode": "NO-SUCH-CODE", "eventId": EVENT})
check("X1", "unknown code", isinstance(nf, dict) and nf.get("verdict") == "NOT_FOUND", "NOT_FOUND", f"HTTP {s}, verdict {nf.get('verdict') if isinstance(nf, dict) else nf}")
s, x2 = call("POST", "/api/checkin/scan", att, {"ticketCode": code, "eventId": EVENT})
check("X2", "attendee tries to use the scanner endpoint", s in (400, 401, 403), "rejected (HTTP 4xx), no check-in", f"HTTP {s}: {x2.get('error', x2) if isinstance(x2, dict) else x2}")
s, _ = call("GET", "/api/admin/users", None)
check("X3", "admin endpoint without a token", s in (401, 403), "HTTP 401/403", f"HTTP {s}")
s, users = call("GET", "/api/admin/users", admin)
leak = any(k in json.dumps(users) for k in ('"password"', "verificationToken", "resetPasswordToken"))
check("X4", "admin user list has no password hash or tokens", s == 200 and not leak, "no sensitive fields", f"HTTP {s}, sensitive fields present: {leak}")
s, u = call("POST", f"/api/checkin/undo/{ticket['id']}", staff, {"reason": "Scanned by mistake"})
s2, again = call("POST", "/api/checkin/scan", staff, {"ticketCode": code, "eventId": EVENT})
check("X5", "undo check-in with reason, then rescan", s == 200 and again.get("verdict") == "OK", "undo OK, rescan OK", f"undo HTTP {s}, rescan verdict {again.get('verdict')}")

# C1 concurrency: last ticket of a type, 10 buyers at once
s, tt = call("POST", f"/api/events/{EVENT}/ticket-types", org, {"name": "Last seat test", "price": 1000, "quantity": 1, "free": False, "maxPerOrder": 1})
tokens = [att] * 10


def buy(_):
    s, o = call("POST", "/api/orders", att, {"eventId": EVENT, "items": [{"ticketTypeId": tt["id"], "quantity": 1}]})
    if s == 200:
        ps, po = call("POST", f"/api/orders/{o['id']}/pay", att)
        return 200 if ps == 200 else ps
    return s


with cf.ThreadPoolExecutor(10) as ex:
    codes = list(ex.map(buy, range(10)))
ok = codes.count(200)
_, ttAfter = call("GET", f"/api/events/{EVENT}/ticket-types/all", org)
sold = next(t["sold"] for t in ttAfter if t["id"] == tt["id"])
_, mineC1 = call("GET", "/api/tickets/my", att)
issued = sum(1 for t in mineC1 if (t.get("ticketType") or {}).get("id") == tt["id"] or t.get("ticketTypeName") == "Last seat test")
check("C1", "10 simultaneous buy+pay for a ticket type with quantity 1", ok <= 1, "at most 1 order paid, 1 ticket issued", f"{ok} orders created and paid, tickets issued for that type: {issued}, sold counter={sold} of quantity 1")

# C2 concurrency: same ticket scanned by 5 gates at once
s, o = call("POST", "/api/orders", att, {"eventId": EVENT, "items": [{"ticketTypeId": std["id"], "quantity": 1}]})
call("POST", f"/api/orders/{o['id']}/pay", att)
_, mine = call("GET", "/api/tickets/my", att)
t2 = max(mine, key=lambda t: t["id"])
code2 = t2.get("ticketCode") or t2.get("qrCode") or t2.get("code")


def scan(_):
    s, r = call("POST", "/api/checkin/scan", staff, {"ticketCode": code2, "eventId": EVENT})
    return r.get("verdict") if isinstance(r, dict) else f"HTTP {s}"


with cf.ThreadPoolExecutor(5) as ex:
    verdicts = list(ex.map(scan, range(5)))
check("C2", "same ticket scanned at 5 gates simultaneously", verdicts.count("OK") == 1, "exactly 1 OK", f"verdicts {verdicts}")

# C3 concurrency: promo limited to 1 redemption, 10 orders at once
s, camp = call("POST", "/api/promo/campaigns", org, {"eventId": EVENT, "name": "Race test", "discountType": "PERCENTAGE", "discountValue": 10, "maxRedemptions": 1})
pc_field = camp.get("promoCode") if isinstance(camp, dict) else None
pcode = pc_field if isinstance(pc_field, str) else (pc_field or {}).get("code") if isinstance(pc_field, dict) else camp.get("code")


def buypromo(_):
    s, o = call("POST", "/api/orders", att, {"eventId": EVENT, "promoCode": pcode, "items": [{"ticketTypeId": std["id"], "quantity": 1}]})
    return s


with cf.ThreadPoolExecutor(10) as ex:
    pc = list(ex.map(buypromo, range(10)))
check("C3", "promo with max 1 redemption used by 10 simultaneous orders", pc.count(200) <= 1, "at most 1 order gets the discount", f"code {pcode}: {pc.count(200)} orders accepted")

print()
print(f"{sum(r[2] for r in results)}/{len(results)} checks passed")
json.dump([dict(id=a, name=b, ok=c, expected=d, actual=e) for a, b, c, d, e in results],
          open(sys.argv[1] if len(sys.argv) > 1 else "results.json", "w"), indent=1)
