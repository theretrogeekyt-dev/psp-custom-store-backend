"""HTTP(S) application: native-store protocol endpoints + PSP-browser storefront.

Endpoint paths come from URL templates recovered from the decrypted 6.61 firmware
(see docs/PROTOCOL.md). Response *bodies* for native endpoints are not recoverable
from strings alone and are our own documented formats.
"""
import os, time
from html import escape
from xml.sax.saxutils import escape as xesc
from flask import Flask, request, Response, g, redirect, abort, send_file
from . import config, db

PAGE = """<html><head><meta name="viewport" content="width=480"><title>{t}</title></head>
<body bgcolor="#000033" text="#ffffff" link="#99ccff" vlink="#99ccff" style="margin:4px;font-size:12px;width:472px">
<table width="472" cellpadding="2" cellspacing="0"><tr bgcolor="#003399"><td><b>PSP Custom Store</b></td>
<td align="right">{u}</td></tr></table>{b}<hr><a href="/store/">Top</a> | <a href="/store/downloads">Downloads</a></body></html>"""

def create_app(conn=None):
    app = Flask(__name__)
    app.config["DB"] = conn or db.connect()
    db.seed_demo(app.config["DB"])

    def c(): return app.config["DB"]

    def xml(body, status=200):
        return Response('<?xml version="1.0" encoding="UTF-8"?>\n' + body, status, mimetype="text/xml")

    def sess():
        tok = request.cookies.get("SESSIONID") or request.values.get("sid") or request.values.get("session")
        return db.session(c(), tok)

    def page(title, body, s=None):
        u = escape(s["online_id"]) if s and s["online_id"] else '<a href="/store/login">Sign in</a>'
        return Response(PAGE.format(t=escape(title), u=u, b=body), mimetype="text/html")

    def product_xml(p):
        return (f'<product id="{xesc(p["id"])}" skuId="{xesc(p["sku_id"])}" titleId="{xesc(p["title_id"] or "")}" '
                f'price="{p["price_cents"]}"><name>{xesc(p["name"])}</name><publisher>{xesc(p["publisher"] or "")}'
                f'</publisher><description>{xesc(p["description"] or "")}</description></product>')

    @app.after_request
    def log_req(resp):
        app.logger.info("%s %s%s -> %s UA=%s", request.method, request.host, request.full_path,
                        resp.status_code, request.headers.get("User-Agent"))
        return resp

    # ---------------- connectivity / update ----------------
    @app.route("/networktest/trial.txt")
    def nettest():  # netconf_plugin: http://fj00.psp.update.playstation.org/networktest/trial.txt
        return Response("OK\n", mimetype="text/plain")

    @app.route("/update/psp/list2/<region>/<name>")
    @app.route("/update/psp/list/<region>/<name>")
    def updatelist(region, name):  # libupdown: <host>.psp.update.playstation.org + /update/psp/list2 + /<rg>/
        fw = os.path.join(config.CONTENT_DIR, "firmware", "EBOOT.PBP")
        ver = config.LATEST_FW
        sysver = "%02d.%s" % (int(ver.split(".")[0]), ver.split(".")[1])
        size = os.path.getsize(fw) if os.path.exists(fw) else 0
        img = f'http://{request.host}/update/psp/image/{xesc(region)}/EBOOT.PBP'
        return xml(f'<update_data_list><region id="{xesc(region)}"><np level0_system_version="{sysver}.000" '
                   f'level0_area="Map" level1_system_version="{sysver}.000" level1_area="Map" />'
                   f'<version system_version="{sysver}" label="{xesc(ver)}"><image size="{size}">{img}</image>'
                   f'</version></region></update_data_list>')

    @app.route("/update/psp/image/<region>/EBOOT.PBP")
    def update_image(region):
        fw = os.path.join(config.CONTENT_DIR, "firmware", "EBOOT.PBP")
        if not os.path.exists(fw): abort(404)
        return send_file(os.path.abspath(fw), mimetype="application/octet-stream", conditional=True)

    # ---------------- NP auth (np_core: https://auth.%s.ac.playstation.net/nav/auth) ----------------
    @app.route("/nav/auth", methods=["POST"])
    def nav_auth():
        f = request.form
        acct = db.check_login(c(), f.get("loginid", ""), f.get("password", ""))
        if not acct:
            r = Response("", 403); r.headers["X-I-5-Status"] = "NG; reason=0x8002a008"; return r
        tok = db.new_session(c(), acct["id"])
        # Real tickets are signed binary blobs; this server issues its own opaque ticket.
        body = f"PSPCUSTOM-TICKET\nserviceid={f.get('serviceid','')}\nonline_id={acct['online_id']}\ncookie={tok}\n"
        r = Response(body, mimetype="application/x-i-5-ticket"); r.headers["X-I-5-Status"] = "OK"
        r.set_cookie("SESSIONID", tok); return r

    # ---------------- commerce2 native actions (https://native.<env>.ac.playstation.net/native/<svc>/<act>.action) ----
    @app.route("/native/<svc>/<action>.action", methods=["GET", "POST"])
    def native(svc, action):
        v = request.values; s = sess()
        if action in ("crSess", "crGuestSess", "crSessTicket", "authenticate"):
            acct = db.check_login(c(), v.get("username", ""), v.get("password", "")) if v.get("username") else None
            if action == "authenticate" and not acct: return xml('<result code="1" reason="wrong id/password"/>', 403)
            tok = db.new_session(c(), acct["id"] if acct else (s["id"] if s else None))
            r = xml(f'<result code="0"><session id="{tok}"/></result>'); r.set_cookie("SESSIONID", tok); return r
        if action == "delSess":
            return xml('<result code="0"/>')
        if action == "getCat":
            cid = v.get("categoryId")
            if not cid:
                rows = c().execute("SELECT * FROM categories ORDER BY id").fetchall()
                return xml('<result code="0"><categories>' + "".join(
                    f'<category id="{xesc(r["id"])}" type="{r["kind"]}"><name>{xesc(r["name"])}</name></category>' for r in rows)
                    + '</categories></result>')
            start = int(v.get("startPosition", 0) or 0); n = int(v.get("maxCountOfResults", 50) or 50)
            rows = c().execute("SELECT * FROM products WHERE category_id=? ORDER BY id LIMIT ? OFFSET ?", (cid, n, start)).fetchall()
            return xml(f'<result code="0"><category id="{xesc(cid)}">' + "".join(map(product_xml, rows)) + '</category></result>')
        if action in ("getProd", "getProdList", "srchProd"):
            if action == "srchProd":
                rows = c().execute("SELECT * FROM products WHERE name LIKE ?", ("%" + v.get("queryValue", "") + "%",)).fetchall()
            else:
                ids = (v.get("productIds") or v.get("productId") or "").split(",")
                rows = [r for i in ids if (r := c().execute("SELECT * FROM products WHERE id=?", (i,)).fetchone())]
            return xml('<result code="0"><products>' + "".join(map(product_xml, rows)) + '</products></result>')
        if not s or not s["id"]:
            return xml('<result code="2" reason="not signed in"/>', 401)
        if action in ("getWal", "getWalOpt"):
            return xml(f'<result code="0"><wallet balance="{s["wallet_cents"]}" currency="CREDIT"/></result>')
        if action == "addCart":
            for sku in (v.get("skuIds") or v.get("skuId") or "").split(","):
                if sku: c().execute("INSERT OR IGNORE INTO cart VALUES(?,?)", (s["id"], sku))
            c().commit(); return xml('<result code="0"/>')
        if action == "remCart":
            c().execute("DELETE FROM cart WHERE account_id=? AND sku_id=?", (s["id"], v.get("skuId"))); c().commit()
            return xml('<result code="0"/>')
        if action == "clearCart":
            c().execute("DELETE FROM cart WHERE account_id=?", (s["id"],)); c().commit(); return xml('<result code="0"/>')
        if action == "getCart":
            rows = c().execute("SELECT p.* FROM cart JOIN products p ON p.sku_id=cart.sku_id WHERE cart.account_id=?", (s["id"],)).fetchall()
            total = sum(r["price_cents"] for r in rows)
            return xml(f'<result code="0"><cart total="{total}">' + "".join(map(product_xml, rows)) + '</cart></result>')
        if action == "purPrev":
            rows = c().execute("SELECT p.* FROM cart JOIN products p ON p.sku_id=cart.sku_id WHERE cart.account_id=?", (s["id"],)).fetchall()
            out = []
            for r in rows:
                ok, msg = db.purchase(c(), s["id"], r["id"])
                out.append(f'<item productId="{xesc(r["id"])}" ok="{int(ok)}" message="{xesc(msg)}"/>')
            return xml('<result code="0">' + "".join(out) + '</result>')
        if action == "getDrm":
            pid = v.get("productId") or v.get("contentId")
            if not c().execute("SELECT 1 FROM entitlements WHERE account_id=? AND product_id=?", (s["id"], pid)).fetchone():
                return xml('<result code="3" reason="not entitled"/>', 403)
            t = db.download_token(c(), s["id"], pid)
            return xml(f'<result code="0"><download url="http://{request.host}/dl/{t}"/></result>')
        if action == "getTranHist":
            rows = c().execute("SELECT * FROM entitlements WHERE account_id=?", (s["id"],)).fetchall()
            return xml('<result code="0">' + "".join(f'<transaction productId="{xesc(r["product_id"])}" time="{int(r["purchased"])}"/>' for r in rows) + '</result>')
        return xml(f'<result code="99" reason="action {xesc(action)} not supported by this server"/>', 501)

    # ---------------- npinstaller_plugin DRM / commerce endpoints ----------------
    @app.route("/cdp.m", methods=["GET", "POST"])
    @app.route("/kdp.m", methods=["GET", "POST"])
    @app.route("/cap.m", methods=["GET", "POST"])
    @app.route("/ecomm/ingame/startDownloadDRM", methods=["GET", "POST"])
    @app.route("/ecomm/ingame/finishDownloadDRM", methods=["GET", "POST"])
    def drm_endpoints():
        s = sess()
        if not s or not s["id"]: return xml('<result code="2" reason="not signed in"/>', 401)
        pid = request.values.get("productId") or request.values.get("contentId")
        if request.path.endswith("finishDownloadDRM"): return xml('<result code="0"/>')
        if not pid or not c().execute("SELECT 1 FROM entitlements WHERE account_id=? AND product_id=?", (s["id"], pid)).fetchone():
            return xml('<result code="3" reason="not entitled"/>', 403)
        return xml(f'<result code="0"><download url="http://{request.host}/dl/{db.download_token(c(), s["id"], pid)}"/></result>')

    # ---------------- NSX catalog entry points (store_browser_plugin) ----------------
    @app.route("/nsx/psp")
    @app.route("/nsx/sec/<path:rest>")
    def nsx(rest=None):
        rows = c().execute("SELECT * FROM categories ORDER BY id").fetchall()
        body = "".join(f'<category id="{xesc(r["id"])}" type="{r["kind"]}" href="http://{request.host}/native/store/getCat.action?categoryId={xesc(r["id"])}">'
                       f'<name>{xesc(r["name"])}</name></category>' for r in rows)
        return xml(f'<nsx sid="{xesc(request.args.get("sid", ""))}" t="{xesc(request.args.get("t", ""))}" '
                   f'c="{xesc(request.args.get("c", ""))}" l="{xesc(request.args.get("l", ""))}"><top>{body}</top></nsx>')

    @app.route("/cdn/<a>/<b>/<path:rest>")
    def cdn(a, b, rest):  # http://%s.dl.playstation.net/cdn/%s/%s/g...
        p = os.path.join(config.CONTENT_DIR, "cdn", os.path.basename(a), os.path.basename(b), os.path.basename(rest))
        if not os.path.isfile(p): abort(404)
        return send_file(os.path.abspath(p), conditional=True)

    # ---------------- downloads ----------------
    @app.route("/dl/<token>")
    def download(token):
        r = c().execute("SELECT p.* FROM downloads d JOIN products p ON p.id=d.product_id WHERE d.token=?", (token,)).fetchone()
        if not r: abort(404)
        path = os.path.join(config.CONTENT_DIR, os.path.basename(r["file_name"]))
        if not os.path.isfile(path): abort(410)
        return send_file(os.path.abspath(path), mimetype=r["content_type"], as_attachment=True,
                         download_name=r["file_name"], conditional=True)  # Range supported for resume

    # ---------------- 480x272 storefront for the PSP browser ----------------
    @app.route("/")
    @app.route("/store/")
    def top():
        s = sess(); rows = c().execute("SELECT * FROM categories ORDER BY id").fetchall()
        return page("Store", "<p><b>Categories</b></p>" + "".join(
            f'<a href="/store/cat/{escape(r["id"])}">{escape(r["name"])}</a><br>' for r in rows), s)

    @app.route("/store/cat/<cid>")
    def cat(cid):
        s = sess(); rows = c().execute("SELECT * FROM products WHERE category_id=?", (cid,)).fetchall()
        items = "".join(f'<tr><td><a href="/store/p/{escape(r["id"])}">{escape(r["name"])}</a></td>'
                        f'<td align="right">{"FREE" if not r["price_cents"] else "%d.%02d" % divmod(r["price_cents"], 100)}</td></tr>' for r in rows)
        return page(cid, f'<table width="472">{items or "<tr><td>No content found.</td></tr>"}</table>', s)

    @app.route("/store/p/<pid>")
    def prod(pid):
        s = sess(); r = c().execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if not r: abort(404)
        owned = s and s["id"] and c().execute("SELECT 1 FROM entitlements WHERE account_id=? AND product_id=?", (s["id"], pid)).fetchone()
        action = (f'<a href="/store/download/{escape(pid)}">Download</a>' if owned else
                  f'<form method="post" action="/store/buy/{escape(pid)}"><input type="submit" value="'
                  f'{"Get it free" if not r["price_cents"] else "Buy"}"></form>')
        return page(r["name"], f'<b>{escape(r["name"])}</b><br>{escape(r["publisher"] or "")}<br>'
                    f'<p>{escape(r["description"] or "")}</p>{action}', s)

    @app.route("/store/login", methods=["GET", "POST"])
    def login():
        msg = ""
        if request.method == "POST":
            a = db.check_login(c(), request.form.get("login", ""), request.form.get("password", ""))
            if a:
                r = redirect("/store/"); r.set_cookie("SESSIONID", db.new_session(c(), a["id"])); return r
            msg = "<p>Wrong sign-in ID or password.</p>"
        return page("Sign in", msg + '<form method="post">ID <input name="login" size="20"><br>'
                    'PW <input name="password" type="password" size="20"><br><input type="submit" value="Sign in"></form>')

    @app.route("/store/buy/<pid>", methods=["POST"])
    def buy(pid):
        s = sess()
        if not s or not s["id"]: return redirect("/store/login")
        ok, msg = db.purchase(c(), s["id"], pid)
        return redirect(f"/store/download/{pid}") if ok else page("Error", f"<p>{escape(msg)}</p>", s)

    @app.route("/store/download/<pid>")
    def dlpage(pid):
        s = sess()
        if not s or not s["id"]: return redirect("/store/login")
        if not c().execute("SELECT 1 FROM entitlements WHERE account_id=? AND product_id=?", (s["id"], pid)).fetchone(): abort(403)
        return redirect(f"/dl/{db.download_token(c(), s['id'], pid)}")

    @app.route("/store/downloads")
    def downloads():
        s = sess()
        if not s or not s["id"]: return redirect("/store/login")
        rows = c().execute("SELECT p.* FROM entitlements e JOIN products p ON p.id=e.product_id WHERE e.account_id=?", (s["id"],)).fetchall()
        return page("Downloads", "".join(f'<a href="/store/download/{escape(r["id"])}">{escape(r["name"])}</a><br>' for r in rows) or "Nothing yet.", s)

    return app
