"""Persian web app: live dashboard, inspection entry, NCR/CAPA tracking.

Standard library only, so a factory can run it with a single command:
    python3 server.py            # http://localhost:8765
Data lives in quality.db (SQLite) next to this file.
"""

from __future__ import annotations

import html
import os
import sys
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from dashboard import DEFECT_FA, LINE_FA, render_dashboard
from main import build_report, load_inspection_log
from store import Store

DB_PATH = os.environ.get("QUALITY_DB", "quality.db")
STATUS_FA = {
    "open": "باز", "under_review": "در بررسی",
    "capa_in_progress": "اقدام اصلاحی در جریان",
    "verification": "راستی‌آزمایی", "closed": "بسته‌شده",
}
SEVERITY_FA = {"minor": "جزئی", "major": "عمده", "critical": "بحرانی"}

NAV = ('<nav style="background:#1e3a8a;padding:12px 24px">'
       '<a style="color:#fff;margin-left:18px;text-decoration:none" href="/">داشبورد</a>'
       '<a style="color:#fff;margin-left:18px;text-decoration:none" href="/entry">ثبت بازرسی</a>'
       '<a style="color:#fff;margin-left:18px;text-decoration:none" href="/ncr">عدم انطباق‌ها (NCR)</a>'
       '<a style="color:#fff;margin-left:18px;text-decoration:none" href="/users">مدیریت کاربران</a>'
       '<a style="color:#fff;text-decoration:none" href="/logout">خروج</a></nav>')

ROLE_FA = {"admin": "مدیر سیستم", "quality": "کارشناس کیفیت",
           "inspector": "بازرس", "viewer": "مشاهده‌گر"}


def login_page(error=""):
    note = f'<p class="err">{html.escape(error)}</p>' if error else ""
    return _page("ورود", f"""
<section class="card" style="max-width:420px;margin:60px auto">
<h2>ورود به کیفیت‌پرو</h2>{note}
<form method="post" action="/login"><div class="grid">
<label>نام کاربری <input name="username" required autocomplete="username"></label>
<label>رمز عبور <input name="password" type="password" required
autocomplete="current-password"></label>
</div><button type="submit">ورود</button></form></section>""")


def _page(title, body):
    return (f'<!DOCTYPE html><html lang="fa" dir="rtl"><head>'
            f'<meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width, initial-scale=1">'
            f'<title>{html.escape(title)}</title><style>'
            'body{font-family:Tahoma,system-ui,sans-serif;margin:0;'
            'background:#f3f4f6;color:#111827}'
            'main{max-width:960px;margin:20px auto;padding:0 16px 32px}'
            '.card{background:#fff;border-radius:14px;padding:18px;'
            'margin-bottom:18px;box-shadow:0 1px 3px rgba(0,0,0,.08)}'
            'label{display:flex;flex-direction:column;gap:5px;font-size:14px}'
            'input,select,textarea{padding:8px;border:1px solid #d1d5db;'
            'border-radius:8px;font-family:inherit}'
            '.grid{display:grid;grid-template-columns:repeat(auto-fit,'
            'minmax(180px,1fr));gap:14px}'
            'button{background:#1e3a8a;color:#fff;border:0;border-radius:8px;'
            'padding:10px 26px;font-family:inherit;cursor:pointer;margin-top:14px}'
            'table{width:100%;border-collapse:collapse}'
            'th,td{padding:8px;text-align:right;border-bottom:1px solid #e5e7eb}'
            '.err{color:#dc2626}.ok{color:#16a34a}'
            f'</style></head><body>{NAV}<main>{body}</main></body></html>')


def _options(mapping, selected=""):
    return "".join(
        f'<option value="{html.escape(k)}"'
        f'{" selected" if k == selected else ""}>{html.escape(v)}</option>'
        for k, v in mapping.items()
    )


def entry_page(message="", error=""):
    note = (f'<p class="ok">{html.escape(message)}</p>' if message else
            f'<p class="err">{html.escape(error)}</p>' if error else "")
    return _page("ثبت بازرسی", f"""
<section class="card"><h2>ثبت رکورد بازرسی</h2>{note}
<form method="post" action="/entry"><div class="grid">
<label>تاریخ <input name="date" type="date" required></label>
<label>خط تولید <select name="line">{_options(LINE_FA)}</select></label>
<label>نام قطعه <input name="part_name" required></label>
<label>شیفت <input name="shift"></label>
<label>اپراتور <input name="operator"></label>
<label>تعداد بازرسی‌شده <input name="total_inspected" type="number" min="1" required></label>
<label>تعداد معیوب <input name="defective_parts" type="number" min="0" required></label>
<label>نوع عیب <select name="defect_type">{_options(DEFECT_FA)}</select></label>
</div><button type="submit">ثبت</button></form></section>""")


def ncr_page(store, message="", error=""):
    note = (f'<p class="ok">{html.escape(message)}</p>' if message else
            f'<p class="err">{html.escape(error)}</p>' if error else "")
    summary = store.ncr_summary()
    rows = ""
    for ncr in store.list_ncrs():
        rows += (
            f'<tr><td>{html.escape(ncr["number"])}</td>'
            f'<td>{html.escape(LINE_FA.get(ncr["line"], ncr["line"]))}</td>'
            f'<td>{html.escape(ncr["part_name"])}</td>'
            f'<td>{html.escape(DEFECT_FA.get(ncr["defect_type"], ncr["defect_type"]))}</td>'
            f'<td>{SEVERITY_FA.get(ncr["severity"], ncr["severity"])}</td>'
            f'<td>{STATUS_FA.get(ncr["status"], ncr["status"])}</td>'
            f'<td>{html.escape(ncr["owner"] or "—")}</td>'
            f'<td>{html.escape(ncr["due_date"] or "—")}</td></tr>'
        )
    return _page("عدم انطباق‌ها", f"""
<section class="card"><h2>عدم انطباق‌ها (NCR)</h2>{note}
<p>باز: {summary['open']} · اقدام اصلاحی در جریان: {summary['capa_in_progress']}
· بسته‌شده: {summary['closed']} · <strong>سررسید گذشته: {summary['overdue']}</strong></p>
<table><thead><tr><th>شماره</th><th>خط</th><th>قطعه</th><th>عیب</th>
<th>شدت</th><th>وضعیت</th><th>مسئول</th><th>سررسید</th></tr></thead>
<tbody>{rows or '<tr><td colspan="8">هنوز عدم انطباقی ثبت نشده است.</td></tr>'}</tbody>
</table></section>
<section class="card"><h2>ثبت عدم انطباق جدید</h2>
<form method="post" action="/ncr"><div class="grid">
<label>خط تولید <select name="line">{_options(LINE_FA)}</select></label>
<label>نام قطعه <input name="part_name" required></label>
<label>نوع عیب <select name="defect_type">{_options(DEFECT_FA)}</select></label>
<label>تعداد درگیر <input name="quantity_affected" type="number" min="0" value="0"></label>
<label>شدت <select name="severity">{_options(SEVERITY_FA, "major")}</select></label>
<label>مسئول <input name="owner"></label>
<label>سررسید <input name="due_date" type="date"></label>
<label>توضیح <input name="description"></label>
</div><button type="submit">ثبت NCR</button></form></section>""")


def users_page(store, current_user, message="", error=""):
    note = (f'<p class="ok">{html.escape(message)}</p>' if message else
            f'<p class="err">{html.escape(error)}</p>' if error else "")
    rows = ""
    for user in store.list_users():
        me = " (شما)" if user["id"] == current_user["id"] else ""
        active_fa = "فعال" if user["active"] else "غیرفعال"
        toggle = "غیرفعال‌کردن" if user["active"] else "فعال‌کردن"
        rows += f"""
<tr><td>{html.escape(user["username"])}{me}</td>
<td><form method="post" action="/users/role" style="display:flex;gap:6px">
<input type="hidden" name="user_id" value="{user["id"]}">
<select name="role">{_options(ROLE_FA, user["role"])}</select>
<button type="submit" style="margin:0;padding:6px 14px">ثبت نقش</button></form></td>
<td>{active_fa}</td>
<td><form method="post" action="/users/toggle">
<input type="hidden" name="user_id" value="{user["id"]}">
<button type="submit" style="margin:0;padding:6px 14px">{toggle}</button></form></td>
<td><form method="post" action="/users/password" style="display:flex;gap:6px">
<input type="hidden" name="user_id" value="{user["id"]}">
<input name="password" type="password" placeholder="رمز جدید" required>
<button type="submit" style="margin:0;padding:6px 14px">تغییر رمز</button></form></td></tr>"""
    return _page("مدیریت کاربران", f"""
<section class="card"><h2>مدیریت کاربران</h2>{note}
<table><thead><tr><th>نام کاربری</th><th>نقش</th><th>وضعیت</th>
<th>فعال/غیرفعال</th><th>بازنشانی رمز</th></tr></thead>
<tbody>{rows}</tbody></table>
<p style="color:#6b7280;font-size:13px">غیرفعال‌کردن کاربر یا تغییر رمز او،
نشست‌های فعالش را همان لحظه باطل می‌کند.</p></section>
<section class="card"><h2>کاربر جدید</h2>
<form method="post" action="/users"><div class="grid">
<label>نام کاربری <input name="username" required></label>
<label>رمز عبور (حداقل ۸ نویسه) <input name="password" type="password" required></label>
<label>نقش <select name="role">{_options(ROLE_FA, "inspector")}</select></label>
</div><button type="submit">ساختن کاربر</button></form></section>""")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep console clean
        pass

    def _send(self, body, status=200, headers=None):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def _redirect(self, location, headers=None):
        self.send_response(303)
        self.send_header("Location", location)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()

    def _session_token(self):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        morsel = cookie.get("session")
        return morsel.value if morsel else None

    def _current_user(self, store):
        return store.user_for_session(self._session_token())

    def _require(self, store, permission):
        """Return the user, or None after sending login/403 response."""
        user = self._current_user(store)
        if user is None:
            self._redirect("/login")
            return None
        if not Store.can(user["role"], permission):
            self._send(_page("دسترسی ندارید",
                             "<p>نقش شما اجازه‌ی این کار را نمی‌دهد.</p>"),
                       403)
            return None
        return user

    def _form(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length).decode("utf-8")
        return {k: v[0] for k, v in parse_qs(raw).items()}

    def do_GET(self):
        path = urlparse(self.path).path
        store = Store(DB_PATH)
        try:
            if path == "/login":
                self._send(login_page())
            elif path == "/logout":
                store.delete_session(self._session_token())
                self._redirect("/login", {
                    "Set-Cookie": "session=; Path=/; Max-Age=0; HttpOnly"})
            elif path == "/":
                if self._require(store, "view") is None:
                    return
                rows = store.inspection_rows()
                if not rows:
                    rows = load_inspection_log("inspection_log.csv")
                    store.import_csv_rows(rows)
                overall, line_rows, pareto_rows = build_report(rows)
                doc = render_dashboard(rows, overall, line_rows, pareto_rows)
                doc = doc.replace("<main>", NAV + "<main>", 1)
                self._send(doc)
            elif path == "/entry":
                if self._require(store, "entry") is None:
                    return
                self._send(entry_page())
            elif path == "/ncr":
                if self._require(store, "view") is None:
                    return
                self._send(ncr_page(store))
            elif path == "/users":
                user = self._require(store, "admin")
                if user is None:
                    return
                self._send(users_page(store, user))
            else:
                self._send(_page("پیدا نشد", "<p>صفحه پیدا نشد.</p>"), 404)
        finally:
            store.close()

    def do_POST(self):
        path = urlparse(self.path).path
        form = self._form()
        store = Store(DB_PATH)
        try:
            if path == "/login":
                user = store.authenticate(form.get("username", ""),
                                          form.get("password", ""))
                if user is None:
                    self._send(login_page("نام کاربری یا رمز عبور نادرست است."),
                               401)
                    return
                token = store.create_session(user["id"])
                self._redirect("/", {
                    "Set-Cookie": f"session={token}; Path=/; HttpOnly; "
                                  "SameSite=Lax; Max-Age=604800"})
            elif path == "/entry":
                if self._require(store, "entry") is None:
                    return
                try:
                    store.add_inspection(
                        form["date"], form["line"], form["part_name"],
                        int(form["total_inspected"]),
                        int(form["defective_parts"]), form["defect_type"],
                        form.get("shift", ""), form.get("operator", ""))
                    self._send(entry_page(message="رکورد بازرسی ثبت شد."))
                except (ValueError, KeyError) as exc:
                    self._send(entry_page(error=f"خطا: {exc}"), 400)
            elif path == "/ncr":
                if self._require(store, "ncr") is None:
                    return
                try:
                    ncr = store.create_ncr(
                        form["line"], form["part_name"], form["defect_type"],
                        int(form.get("quantity_affected") or 0),
                        form.get("severity", "major"),
                        form.get("description", ""), form.get("owner", ""),
                        form.get("due_date", ""))
                    self._send(ncr_page(
                        store, message=f'{ncr["number"]} ثبت شد.'))
                except (ValueError, KeyError) as exc:
                    self._send(ncr_page(store, error=f"خطا: {exc}"), 400)
            elif path in ("/users", "/users/role", "/users/toggle",
                          "/users/password"):
                user = self._require(store, "admin")
                if user is None:
                    return
                try:
                    if path == "/users":
                        store.create_user(form["username"], form["password"],
                                          form.get("role", "viewer"))
                        msg = f'کاربر {form["username"]} ساخته شد.'
                    else:
                        target_id = int(form["user_id"])
                        target = next((u for u in store.list_users()
                                       if u["id"] == target_id), None)
                        if target is None:
                            raise ValueError("کاربر پیدا نشد.")
                        last_admin = (target["role"] == "admin"
                                      and target["active"]
                                      and store.active_admin_count() <= 1)
                        if path == "/users/toggle":
                            if target_id == user["id"]:
                                raise ValueError(
                                    "نمی‌توانید خودتان را غیرفعال کنید.")
                            if last_admin and target["active"]:
                                raise ValueError(
                                    "آخرین مدیر سیستم را نمی‌توان غیرفعال کرد.")
                            store.set_user_active(target_id,
                                                  not target["active"])
                            msg = f'وضعیت {target["username"]} تغییر کرد.'
                        elif path == "/users/role":
                            if last_admin and form["role"] != "admin":
                                raise ValueError(
                                    "نقش آخرین مدیر سیستم را نمی‌توان کم کرد.")
                            store.set_user_role(target_id, form["role"])
                            msg = f'نقش {target["username"]} به‌روز شد.'
                        else:
                            store.set_user_password(target_id,
                                                    form["password"])
                            msg = f'رمز {target["username"]} تغییر کرد.'
                    self._send(users_page(store, user, message=msg))
                except (ValueError, KeyError) as exc:
                    self._send(users_page(store, user, error=f"خطا: {exc}"),
                               400)
            else:
                self._send(_page("پیدا نشد", "<p>صفحه پیدا نشد.</p>"), 404)
        finally:
            store.close()


def main(port=8765):
    if len(sys.argv) > 1 and sys.argv[1] == "create-user":
        # python3 server.py create-user USERNAME PASSWORD ROLE
        _, _, username, password, role = sys.argv
        store = Store(DB_PATH)
        try:
            store.create_user(username, password, role)
            print(f"User {username} created with role {role}")
        finally:
            store.close()
        return
    store = Store(DB_PATH)
    try:
        if store.user_count() == 0:
            password = os.environ.get("QUALITY_ADMIN_PASSWORD")
            if not password:
                print("No users yet. Create the first admin:\n"
                      "  python3 server.py create-user admin YOUR_PASSWORD admin\n"
                      "or set QUALITY_ADMIN_PASSWORD and restart.")
                return
            store.create_user("admin", password, "admin")
            print("Admin user 'admin' created from QUALITY_ADMIN_PASSWORD")
    finally:
        store.close()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Quality app running at http://localhost:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
