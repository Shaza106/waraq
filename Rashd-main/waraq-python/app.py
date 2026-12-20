"""نظام إدارة المقاولات. التشغيل: python app.py ثم http://127.0.0.1:5000"""
import csv
import hmac
import io
import re
import secrets
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

import pymysql
from flask import (Flask, Response, abort, flash, g, redirect, render_template, request,
                   send_file, send_from_directory, session, url_for)
from werkzeug.exceptions import SecurityError
from werkzeug.security import check_password_hash, generate_password_hash

from access import (ACTIONS, DEFAULTS, EXTERNAL, HIDDEN, LOCKED, ONLY, ROLES, permissions, scope)
from db import close_db, get_db, query
from modules import MODULES

FILE_TYPES = {"pdf", "png", "jpg", "jpeg", "webp", "docx", "xlsx", "dwg"}


def execute(sql, params=()):
    with get_db().cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.lastrowid


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_pyfile("config.py")
    app.config.from_pyfile("config_local.py", silent=True)
    app.config.update(
        SECRET_KEY=secrets.token_hex(32), SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
        TRUSTED_HOSTS=["localhost", "127.0.0.1", "[::1]"], MAX_CONTENT_LENGTH=10 * 1024 * 1024,
        UPLOAD_DIR=str(Path(app.instance_path) / "uploads"),
    )
    if test_config:
        app.config.update(test_config)
    app.teardown_appcontext(close_db)

    @app.template_filter("money")
    def money(value):
        return f"\u2066{Decimal(str(value or 0)):,.2f} $\u2069"  # عزل الاتجاه للأرقام السالبة

    def can(key, action="view"):
        return f"{key}.{action}" in g.user["perms"]

    def need(key, action="view"):
        if not can(key, action):
            abort(403, "ليست لديك صلاحية لهذا الإجراء.")

    def scoped(key, columns="*", order="id DESC"):
        where, args = scope(g.user, key)
        return query(f"SELECT {columns} FROM {key} WHERE {where} ORDER BY {order}", args)

    @app.context_processor
    def common():
        return {"modules": MODULES, "can": can, "ROLES": ROLES, "ACTIONS": ACTIONS}

    @app.before_request
    def guard():
        session.setdefault("csrf", secrets.token_hex(32))
        if request.method == "POST":
            supplied = request.form.get("csrf", "")
            if not hmac.compare_digest(session["csrf"].encode(), supplied.encode()):
                abort(400, "انتهت صلاحية النموذج. أعد تحميل الصفحة ثم حاول مجددًا.")
        if request.endpoint in ("login", "static"):
            return None
        # حساب محذوف يخرج فورًا. أول حساب هو المالك دائمًا.
        user = session.get("uid") and query(
            "SELECT u.id,u.username,u.password,a.role,a.client_id,a.supplier_id,a.perms,"
            "u.id=(SELECT MIN(id) FROM users) first FROM users u LEFT JOIN user_access a ON a.user_id=u.id "
            "WHERE u.id=%s", (session["uid"],), one=True)
        if not user:
            session.clear()
            return redirect(url_for("login"))
        user["role"] = "owner" if user["first"] else user["role"] or "employee"
        user["perms"] = permissions(user["role"], user["perms"])
        g.user = user

    @app.route("/login", methods=["GET", "POST"])
    def login():
        first = not query("SELECT id FROM users LIMIT 1")
        # أول حساب يُنشأ من جهاز الخادم فقط.
        if first and request.remote_addr not in ("127.0.0.1", "::1"):
            abort(403, "أنشئ حساب المدير من جهاز الخادم.")
        error = ""
        if request.method == "POST":
            name = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            if first:
                if not 3 <= len(name) <= 50 or len(password) < 8:
                    error = "اسم المستخدم 3 أحرف على الأقل، وكلمة المرور 8 على الأقل."
                else:
                    execute("INSERT INTO users(username,password) VALUES(%s,%s)",
                            (name, generate_password_hash(password)))
            user = query("SELECT * FROM users WHERE username=%s", (name,), one=True)
            if not error and user and check_password_hash(user["password"], password):
                session.clear()
                session["user"], session["uid"] = user["username"], user["id"]
                return redirect(url_for("dashboard"), code=303)
            error = error or "اسم المستخدم أو كلمة المرور غير صحيحة."
        return render_template("login.html", first=first, error=error)

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"), code=303)

    @app.route("/users", methods=["GET", "POST"])
    def users():
        owner = g.user["role"] == "owner"
        error = ""
        if request.method == "POST":
            action = request.form.get("action")
            password = request.form.get("password", "")
            target = request.form.get("id", 0, type=int)
            name = request.form.get("username", "").strip()
            if action != "own" and not owner:
                abort(403, "إدارة الحسابات لمالك الشركة فقط.")
            first = query("SELECT MIN(id) n FROM users", one=True)["n"]
            if action == "own":
                if len(password) < 8 or not check_password_hash(g.user["password"], request.form.get("current", "")):
                    error = "تأكد من كلمة المرور الحالية، والجديدة 8 أحرف على الأقل."
                else:
                    execute("UPDATE users SET password=%s WHERE id=%s",
                            (generate_password_hash(password), g.user["id"]))
            elif action == "delete":
                if target in (first, g.user["id"]):
                    error = "لا يمكن حذف هذا الحساب."
                else:
                    execute("DELETE FROM users WHERE id=%s", (target,))
            elif action == "save":
                role = request.form.get("role")
                if target == first or role not in ROLES:
                    abort(400, "لا يمكن تغيير هذا الحساب أو أن الدور غير معروف.")
                if target and not query("SELECT id FROM users WHERE id=%s", (target,), one=True):
                    abort(404, "الحساب غير موجود.")
                if (not target or password) and len(password) < 8:
                    error = "كلمة المرور 8 أحرف على الأقل."
                elif not target and not 3 <= len(name) <= 50:
                    error = "اسم المستخدم من 3 إلى 50 حرفًا."
                elif not target and query("SELECT id FROM users WHERE username=%s", (name,), one=True):
                    error = "اسم المستخدم مستعمل."
                else:
                    links = {}
                    for kind, table in (("client", "clients"), ("supplier", "suppliers")):
                        links[kind] = None
                        if role == kind:
                            chosen = request.form.get(f"{kind}_id", 0, type=int)
                            if not query(f"SELECT id FROM {table} WHERE id=%s", (chosen,), one=True):
                                new = name or query("SELECT username FROM users WHERE id=%s", (target,), one=True)["username"]
                                chosen = execute(f"INSERT INTO {table}(name) VALUES(%s)", (new,))
                            links[kind] = chosen
                    if not target:
                        target = execute("INSERT INTO users(username,password) VALUES(%s,%s)",
                                         (name, generate_password_hash(password)))
                    elif password:
                        execute("UPDATE users SET password=%s WHERE id=%s", (generate_password_hash(password), target))
                    perms = " ".join(request.form.getlist("perm")) if request.form.get("custom") else None
                    execute("REPLACE INTO user_access(user_id,role,client_id,supplier_id,perms) VALUES(%s,%s,%s,%s,%s)",
                            (target, role, links["client"], links["supplier"], perms))
            else:
                abort(400, "إجراء غير معروف.")
            if not error:
                flash("تم الحفظ.")
                return redirect(url_for("users"), code=303)
        people = query("SELECT u.id,u.username,a.role,a.client_id,a.supplier_id,a.perms,"
                       "u.id=(SELECT MIN(id) FROM users) first FROM users u "
                       "LEFT JOIN user_access a ON a.user_id=u.id ORDER BY u.id") if owner else []
        for person in people:
            person["role"] = "owner" if person["first"] else person["role"] or "employee"
        edited = next((p for p in people if p["id"] == request.args.get("edit", 0, type=int) and not p["first"]), {})
        return render_template(
            "users.html", error=error, users=people, edited=edited, owner=owner,
            granted=permissions(edited.get("role", "employee"), edited.get("perms")),
            clients=query("SELECT id,name FROM clients ORDER BY name") if owner else [],
            suppliers=query("SELECT id,name FROM suppliers ORDER BY name") if owner else [])

    def summary():
        """صف لكل مشروع: الإنجاز والتكلفة والمقبوض."""
        total = "(SELECT COALESCE(SUM(amount),0) FROM {} WHERE project_id=p.id{})"
        return query(
            "SELECT p.id,p.name,p.status,p.contract_value,p.budget,p.end_date,c.name client,"
            "COALESCE((SELECT ROUND(AVG(progress)) FROM phases WHERE project_id=p.id),p.progress,0) progress,"
            + total.format("purchases", "") + "+" + total.format("expenses", "") + " spent,"
            + total.format("payments", " AND direction='وارد من العميل' AND status='مدفوعة'") + " received,"
            "(SELECT COUNT(*) FROM phases WHERE project_id=p.id) phases,"
            "(SELECT COUNT(*) FROM phases WHERE project_id=p.id AND progress=100) done,"
            "(SELECT MAX(date) FROM logs WHERE project_id=p.id) last_log "
            "FROM projects p JOIN clients c ON c.id=p.client_id ORDER BY p.id DESC")

    def visible_summary():
        ids = {r["id"] for r in scoped("projects", "id")} if can("projects") else set()
        return [p for p in summary() if p["id"] in ids]

    @app.get("/")
    def dashboard():
        money_view = g.user["role"] not in EXTERNAL and can("payments") and can("expenses")
        return render_template(
            "dashboard.html", projects=visible_summary(), money_view=money_view,
            activity=query("SELECT * FROM activity ORDER BY id DESC LIMIT 8") if g.user["role"] == "owner" else [],
            overdue=query("SELECT COUNT(*) n FROM payments WHERE status='مستحقة' AND date<CURDATE()",
                          one=True)["n"] if money_view else 0)

    def references(key, module):
        refs = {}
        for f in module["fields"]:
            if f["kind"] != "ref":
                continue
            table = f["options"]
            where, args = scope(g.user, table)
            if g.user["role"] == "supplier":
                where, args = (("id=%s", (g.user["supplier_id"],)) if table == "suppliers" else
                               ("id IN (SELECT project_id FROM purchase_orders WHERE supplier_id=%s)",
                                (g.user["supplier_id"],)))
            refs[f["name"]] = {r["id"]: r["name"] for r in
                               query(f"SELECT id,name FROM {table} WHERE {where} ORDER BY name", args)}
        return refs

    def parse(field, refs):
        """يعيد القيمة المتحقق منها أو يرفع ValueError."""
        value = request.form.get(field["name"], "").strip()
        kind, label = field["kind"], field["label"]
        if not value:
            if field["required"]:
                raise ValueError(f"الحقل «{label}» مطلوب.")
            return None
        try:
            if kind == "money" and re.fullmatch(r"[0-9]{1,12}(\.[0-9]{1,2})?", value):
                return Decimal(value)
            if kind in ("int", "pct") and re.fullmatch(r"[0-9]{1,6}", value):
                if kind == "int" or int(value) <= 100:
                    return int(value)
            if kind == "date":
                return date.fromisoformat(value)
            if kind == "ref" and int(value) in refs[field["name"]]:
                return int(value)
            if kind == "sel" and value in field["options"]:
                return value
            if kind in ("text", "area") and len(value) <= (5000 if kind == "area" else 200):
                return value
        except ValueError:
            pass
        raise ValueError(f"قيمة غير صالحة في «{label}».")

    def log(action, module, name):
        execute("INSERT INTO activity(username,description) VALUES(%s,%s)",
                (session["user"], f"{action} {module['one']}: {name}"[:300]))

    def find(key, item_id, action="view"):
        if key not in MODULES:
            abort(404, "القسم غير موجود.")
        need(key, action)
        row = None
        if item_id:
            where, args = scope(g.user, key)
            row = query(f"SELECT * FROM {key} WHERE id=%s AND {where}", (item_id, *args), one=True)
            if not row:
                abort(404, "السجل غير موجود.")
        return MODULES[key], row

    def shown(key, module):
        hidden = HIDDEN.get((g.user["role"], key), set())
        return [f for f in module["fields"] if f["name"] not in hidden]

    @app.get("/m/<key>")
    def records(key):
        module, _ = find(key, 0)
        refs = references(key, module)
        rows = scoped(key)
        q = request.args.get("q", "").strip().casefold()
        project = request.args.get("project", 0, type=int)
        if project and any(f["name"] == "project_id" for f in module["fields"]):
            rows = [r for r in rows if r["project_id"] == project]
        fields = {f["name"]: f for f in shown(key, module)}
        if q:  # بحث في الحقول المسموح برؤيتها فقط.
            rows = [r for r in rows if q in " ".join(
                str(refs[k].get(r[k], "") if k in refs else r[k] or "") for k in fields).casefold()]
        return render_template("list.html", key=key, module=module, rows=rows, refs=refs,
                               columns=[fields[c] for c in module["cols"] if c in fields], q=q, project=project)

    @app.route("/m/<key>/<int:item_id>", methods=["GET", "POST"])  # 0 = سجل جديد
    def edit(key, item_id):
        module, row = find(key, item_id, "edit" if item_id else "add")
        refs = references(key, module)
        role = g.user["role"]
        # المتعهد والعميل يعدّلان فقط ما لم يُبتّ فيه بعد.
        if row and ((role in ("contractor", "client") and key == "quotes" and row["status"] != "قيد الانتظار")
                    or (role == "client" and key == "projects" and row["status"] != "قيد التخطيط")):
            abort(403, "لا يمكن تعديل هذا السجل بعد اعتماده.")
        fields = [f for f in shown(key, module) if f["name"] not in LOCKED.get((role, key), set())
                  and (not row or f["name"] in ONLY.get((role, key), {f["name"]}))]
        forced = {}
        if not row and role == "client" and key == "projects":
            forced = {"client_id": g.user["client_id"], "status": "قيد التخطيط",
                      "contract_value": 0, "budget": 0, "progress": 0}
        if not row and key == "quotes" and role == "contractor":
            forced = {"contractor_id": g.user["id"], "name": g.user["username"], "status": "قيد الانتظار"}
        if not row and role == "supplier" and key == "offers":
            forced = {"supplier_id": g.user["supplier_id"]}
        error = ""
        if request.method == "POST":
            saved = None
            try:
                new_client = (request.form.get("new_client", "").strip()
                              if key == "projects" and role not in EXTERNAL and can("clients", "add") else "")
                if len(new_client) > 200:
                    raise ValueError("اسم العميل طويل جدًا.")
                values = {f["name"]: parse(f, refs) for f in fields
                          if f["kind"] != "file" and not (new_client and f["name"] == "client_id")}
                if new_client:  # يُنشأ العميل بعد التحقق من بقية الحقول، ويُعاد استخدامه إن وُجد.
                    found = query("SELECT id FROM clients WHERE name=%s LIMIT 1", (new_client,), one=True)
                    values["client_id"] = found["id"] if found else execute(
                        "INSERT INTO clients(name) VALUES(%s)", (new_client,))
                upload = request.files.get("file")
                if any(f["kind"] == "file" for f in fields):
                    if upload and upload.filename:
                        ext = upload.filename.rsplit(".", 1)[-1].lower()
                        if ext not in FILE_TYPES:
                            raise ValueError("نوع الملف غير مسموح.")
                        Path(app.config["UPLOAD_DIR"]).mkdir(parents=True, exist_ok=True)
                        saved = Path(app.config["UPLOAD_DIR"]) / f"{uuid.uuid4().hex}.{ext}"
                        upload.save(saved)
                        values["file"] = saved.name
                    elif not item_id:
                        raise ValueError("اختر ملفًا.")
                values.update(forced)
                accept = key == "quotes" and values.get("status") == "مقبول"
                if accept:
                    project_id = values.get("project_id") or row["project_id"]
                    taken = query("SELECT id FROM quotes WHERE project_id=%s AND status='مقبول' AND id<>%s",
                                  (project_id, item_id), one=True)
                    if taken:
                        raise ValueError("يوجد عرض مقبول لهذا المشروع.")
                names = list(values)
                if item_id:
                    execute(f"UPDATE {key} SET " + ",".join(f"`{n}`=%s" for n in names) + " WHERE id=%s",
                            [*values.values(), item_id])
                else:
                    execute(f"INSERT INTO {key}(" + ",".join(f"`{n}`" for n in names) + ") VALUES("
                            + ",".join(["%s"] * len(names)) + ")", list(values.values()))
                if accept:  # اعتماد العرض يحدّد قيمة العقد ويبدأ المشروع.
                    execute("UPDATE quotes SET status='مرفوض' WHERE project_id=%s AND status='قيد الانتظار'",
                            (project_id,))
                    execute("UPDATE projects SET contract_value=%s,status='جارٍ' WHERE id=%s",
                            (values.get("amount") or row["amount"], project_id))
                if saved and row:
                    (saved.parent / row["file"]).unlink(missing_ok=True)
                log("تعديل" if item_id else "إضافة", module,
                    values.get("name") or (row or {}).get("name") or f"#{item_id}")
                flash("تم الحفظ.")
                return redirect(url_for("records", key=key), code=303)
            except (ValueError, pymysql.DataError) as exc:
                if saved:
                    saved.unlink(missing_ok=True)
                error = str(exc) if isinstance(exc, ValueError) else "إحدى القيم خارج الحدود المسموحة."
            row = request.form
        return render_template("form.html", key=key, module=module, row=row or request.args, refs=refs, fields=fields,
                               item_id=item_id, error=error)

    @app.post("/m/<key>/<int:item_id>/delete")
    def delete(key, item_id):
        if not item_id:
            abort(404)
        module, row = find(key, item_id, "delete")
        if g.user["role"] in ("contractor", "client") and row.get("status") not in ("قيد الانتظار", "قيد التخطيط", None):
            abort(403, "لا يمكن حذف هذا السجل بعد اعتماده.")
        try:
            execute(f"DELETE FROM {key} WHERE id=%s", (item_id,))
        except pymysql.IntegrityError:
            flash("لا يمكن الحذف لوجود سجلات مرتبطة به. احذفها أو انقلها أولًا.")
        else:
            if row.get("file"):
                (Path(app.config["UPLOAD_DIR"]) / row["file"]).unlink(missing_ok=True)
            log("حذف", module, row.get("name") or f"#{item_id}")
            flash("تم الحذف.")
        return redirect(url_for("records", key=key), code=303)

    @app.get("/file/<name>")
    def file(name):
        need("documents")
        where, args = scope(g.user, "documents")
        if not query(f"SELECT id FROM documents WHERE file=%s AND {where}", (name, *args), one=True):
            abort(404, "الملف غير موجود.")
        return send_from_directory(app.config["UPLOAD_DIR"], name, as_attachment=True)

    @app.get("/reports")
    def reports():
        need("reports")
        rows = summary()
        if "csv" not in request.args:
            return render_template("reports.html", projects=rows)
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["المشروع", "العميل", "الحالة", "الإنجاز %", "قيمة العقد", "الميزانية",
                         "المصروف", "المقبوض", "المتبقي على العميل"])
        for p in rows:
            cells = [p["name"], p["client"], p["status"], p["progress"], p["contract_value"], p["budget"],
                     p["spent"], p["received"], p["contract_value"] - p["received"]]
            # منع تنفيذ الصيغ عند فتح الملف في Excel.
            writer.writerow(["'" + c if str(c).startswith(("=", "+", "-", "@")) and isinstance(c, str) else c
                             for c in cells])
        return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": "attachment; filename=report.csv"})

    @app.get("/guide")
    def guide():
        return send_file(Path(app.root_path) / "README.html")

    @app.errorhandler(pymysql.MySQLError)
    def database_error(exc):
        app.logger.error("Database error: %s", exc)
        return render_template("error.html", title="تعذّر استخدام قاعدة البيانات",
                               message="شغّل MySQL، استورد database.sql وراجع config.py."), 503

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(413)
    def page_error(exc):
        if isinstance(exc, SecurityError):
            return "عنوان المضيف غير مسموح. افتح http://127.0.0.1:5000 محليًا.", 400
        return render_template("error.html", title="تعذّر تنفيذ الطلب", message=exc.description), exc.code

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
