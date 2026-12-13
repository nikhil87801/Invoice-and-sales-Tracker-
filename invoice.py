"""
Invoice Software for small traders (Python + Tkinter + SQLite)
Run:  python invoice_app.py
No extra installs needed (tkinter + sqlite3 are built into Python).
Setup: copy config_example.py to config.py and enter your company details there.
Default admin password: admin123  (change it inside the Admin Panel)
"""
import sqlite3, hashlib, hmac, os, shutil, sys, webbrowser, datetime, html
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

# ---------------------------------------------------------------- settings
# Put your REAL details in config.py (copy config_example.py). config.py is never uploaded to GitHub.
COMPANY = "ENTER YOUR COMPANY NAME"
PHONE = "ENTER YOUR PHONE"
EMAIL = "ENTER YOUR EMAIL"
PAN = "ENTER YOUR PAN NUMBER"
ADDRESS = "ENTER YOUR ADDRESS"
DEFAULT_DEPARTURE = "ENTER YOUR DEPARTURE LOCATION"
INVOICE_PREFIX = "INV"   # invoice numbers look like INV-0001
VAT_RATE = 13.0          # VAT %, can be switched off per invoice
try:
    from config import *  # noqa: F401,F403  (overrides the placeholders above)
except ImportError:
    pass

if getattr(sys, "frozen", False):  # running as a packaged app (.exe / .app): keep data in a stable folder
    BASE = (os.path.join(os.path.expanduser("~"), "Documents", "InvoiceData") if sys.platform == "darwin"
            else os.path.dirname(sys.executable))
else:
    BASE = os.path.dirname(os.path.abspath(__file__))
os.makedirs(BASE, exist_ok=True)
DB_PATH = os.path.join(BASE, "invoice_data.db")
OUT_DIR = os.path.join(BASE, "invoices")
os.makedirs(OUT_DIR, exist_ok=True)


# ---------------------------------------------------------------- database
def db(sql, args=(), fetch=False):
    con = sqlite3.connect(DB_PATH)
    try:
        cur = con.execute(sql, args)
        rows = cur.fetchall() if fetch else None
        con.commit()
        return rows
    finally:
        con.close()


def hash_pw(password, salt=None):
    salt = salt or os.urandom(16).hex()
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 120000).hex()
    return salt, h


def init_db():
    db("CREATE TABLE IF NOT EXISTS items(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, rate REAL NOT NULL)")
    db("CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, company TEXT NOT NULL, pan TEXT UNIQUE NOT NULL, address TEXT, phone TEXT)")
    db("CREATE TABLE IF NOT EXISTS invoices(id INTEGER PRIMARY KEY, inv_no TEXT, date TEXT, company TEXT, pan TEXT, total REAL)")
    db("CREATE TABLE IF NOT EXISTS sales(id INTEGER PRIMARY KEY, inv_no TEXT, date TEXT, item TEXT, qty REAL, "
       "list_rate REAL, rate REAL, amount REAL, edited INTEGER DEFAULT 0)")
    db("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)")
    if not db("SELECT 1 FROM settings WHERE key='salt'", fetch=True):
        salt, h = hash_pw("admin123")
        db("INSERT INTO settings VALUES('salt',?)", (salt,))
        db("INSERT INTO settings VALUES('hash',?)", (h,))


def check_password(pw):
    salt = db("SELECT value FROM settings WHERE key='salt'", fetch=True)[0][0]
    stored = db("SELECT value FROM settings WHERE key='hash'", fetch=True)[0][0]
    return hmac.compare_digest(hash_pw(pw, salt)[1], stored)


def set_password(pw):
    salt, h = hash_pw(pw)
    db("UPDATE settings SET value=? WHERE key='salt'", (salt,))
    db("UPDATE settings SET value=? WHERE key='hash'", (h,))


# ---------------------------------------------------------------- invoice html
ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven",
        "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two(n):
    return ONES[n] if n < 20 else TENS[n // 10] + (" " + ONES[n % 10] if n % 10 else "")


def _three(n):
    h, r = divmod(n, 100)
    s = ONES[h] + " Hundred" if h else ""
    if r:
        s += (" " if s else "") + _two(r)
    return s


def amount_in_words(amount):
    """Rupee amount in words (lakh/crore system used in Nepal)."""
    rupees, paisa = divmod(round(amount * 100), 100)
    if rupees == 0 and paisa == 0:
        return "Zero Only"
    crore, rem = divmod(rupees, 10000000)
    lakh, rem = divmod(rem, 100000)
    thousand, rem = divmod(rem, 1000)
    parts = []
    if crore:
        parts.append(_three(crore) + " Crore")
    if lakh:
        parts.append(_two(lakh) + " Lakh")
    if thousand:
        parts.append(_two(thousand) + " Thousand")
    if rem:
        parts.append(_three(rem))
    words = "Rupees " + " ".join(parts) if rupees else ""
    if paisa:
        words += (" and " if words else "") + _two(paisa) + " Paisa"
    return words + " Only"


def build_invoice_html(inv_no, date, cust, cart, vat_on, departure="", autoprint=False):
    rows, subtotal = "", 0.0
    for i, (name, rate, qty) in enumerate(cart, 1):
        amt = rate * qty
        subtotal += amt
        rows += (f"<tr><td>{i}</td><td>{html.escape(name)}</td><td class='r'>{qty:g}</td>"
                 f"<td class='r'>{rate:,.2f}</td><td class='r'>{amt:,.2f}</td></tr>")
    vat = subtotal * VAT_RATE / 100 if vat_on else 0.0
    total = subtotal + vat
    vat_row = (f"<tr class='tot'><td colspan='4' class='r'>VAT ({VAT_RATE:g}%)</td>"
               f"<td class='r'>{vat:,.2f}</td></tr>") if vat_on else ""
    auto = "<script>window.onload=function(){setTimeout(function(){window.print()},400)}</script>" if autoprint else ""
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Invoice {inv_no}</title>
<style>
@page{{size:A4;margin:12mm}}
*{{box-sizing:border-box}}
body{{font-family:'Segoe UI',Arial,sans-serif;color:#1d2433;font-size:13px;margin:0;background:#eef1f6}}
.sheet{{max-width:794px;margin:20px auto;background:#fff;padding:32px;box-shadow:0 2px 12px rgba(0,0,0,.15)}}
.head{{display:flex;justify-content:space-between;align-items:flex-start;border-bottom:3px solid #1f3a5f;padding-bottom:14px}}
.brand h1{{margin:0;color:#1f3a5f;font-size:26px}}
.brand p{{margin:4px 0 0;color:#555;line-height:1.5}}
.meta{{text-align:right;line-height:1.6}}
.meta h2{{margin:0 0 4px;letter-spacing:3px;color:#1f3a5f}}
.info{{display:flex;gap:16px;margin-top:18px}}
.box{{flex:1;border:1px solid #cfd6e4;border-radius:6px;padding:10px 12px;line-height:1.6}}
.box h3{{margin:0 0 4px;font-size:11px;text-transform:uppercase;color:#6b7690;letter-spacing:1px}}
table{{width:100%;border-collapse:collapse;margin-top:20px}}
th{{background:#1f3a5f;color:#fff;padding:8px;text-align:left;font-size:12px;
-webkit-print-color-adjust:exact;print-color-adjust:exact}}
td{{padding:8px;border-bottom:1px solid #dde3ee}}
.r{{text-align:right}}
tr.tot td{{border:none;padding:4px 8px}}
tr.grand td{{font-size:15px;font-weight:bold;border-top:2px solid #1f3a5f;color:#1f3a5f}}
.words{{margin-top:14px;padding:10px 12px;background:#f0f4fa;border-radius:6px;
-webkit-print-color-adjust:exact;print-color-adjust:exact}}
.sign{{display:flex;justify-content:space-between;margin-top:70px}}
.sign div{{width:210px;border-top:1px solid #333;text-align:center;padding-top:6px;font-size:12px}}
.thanks{{text-align:center;margin-top:28px;color:#6b7690}}
.bar{{text-align:center;margin:16px}}
.bar button{{padding:10px 26px;font-size:14px;background:#1f3a5f;color:#fff;border:0;border-radius:6px;cursor:pointer}}
@media print{{body{{background:#fff}}.sheet{{box-shadow:none;margin:0;padding:0;max-width:none}}.bar{{display:none}}}}
</style></head><body>
<div class="bar"><button onclick="window.print()">Print / Save as PDF</button></div>
<div class="sheet">
<div class="head">
 <div class="brand"><h1>{COMPANY}</h1><p>{html.escape(ADDRESS)}<br>PAN: {PAN} &nbsp;|&nbsp; Phone: {PHONE}<br>Email: {EMAIL}</p></div>
 <div class="meta"><h2>INVOICE</h2><b>Invoice No:</b> {inv_no}<br><b>Date:</b> {html.escape(date)}</div>
</div>
<div class="info">
 <div class="box"><h3>Bill To</h3><b>{html.escape(cust['company'])}</b><br>{('PAN: ' + html.escape(cust['pan']) + '<br>') if cust['pan'] else ''}
 {html.escape(cust['address'] or '')}<br>{html.escape(cust['phone'] or '')}</div>
 <div class="box"><h3>Departure From</h3>{html.escape(departure) or '-'}</div>
</div>
<table><tr><th style="width:40px">#</th><th>Item</th><th class="r">Qty</th><th class="r">Rate</th><th class="r">Amount</th></tr>
{rows}
<tr class="tot"><td colspan="4" class="r">Subtotal</td><td class="r">{subtotal:,.2f}</td></tr>
{vat_row}
<tr class="tot grand"><td colspan="4" class="r">TOTAL</td><td class="r">{total:,.2f}</td></tr>
</table>
<div class="words"><b>Amount in words:</b> {amount_in_words(total)}</div>
<div class="sign"><div>Customer Signature</div><div>Authorized Signature<br>{COMPANY}</div></div>
<p class="thanks">Thank you for your business!</p>
</div>
{auto}
</body></html>"""
    return page, total


# ---------------------------------------------------------------- admin window
class AdminWindow(tk.Toplevel):
    def __init__(self, master, on_close):
        super().__init__(master)
        self.title("Admin")
        self.geometry("720x480")
        self.on_close = on_close
        self.protocol("WM_DELETE_WINDOW", self.close)
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=8, pady=8)
        self.build_items(nb)
        self.build_customers(nb)
        self.build_password(nb)
        self.build_reset(nb)

    def close(self):
        self.on_close()
        self.destroy()

    # ---- items
    def build_items(self, nb):
        f = ttk.Frame(nb)
        nb.add(f, text="Items & Rates")
        self.i_name, self.i_rate = tk.StringVar(), tk.StringVar()
        top = ttk.Frame(f)
        top.pack(fill="x", pady=6)
        ttk.Label(top, text="Item").pack(side="left", padx=4)
        ttk.Entry(top, textvariable=self.i_name, width=30).pack(side="left")
        ttk.Label(top, text="Rate").pack(side="left", padx=4)
        ttk.Entry(top, textvariable=self.i_rate, width=12).pack(side="left")
        ttk.Button(top, text="Save (add/update)", command=self.save_item).pack(side="left", padx=6)
        ttk.Button(top, text="Delete", command=self.del_item).pack(side="left")
        self.i_tree = ttk.Treeview(f, columns=("name", "rate"), show="headings")
        self.i_tree.heading("name", text="Item")
        self.i_tree.heading("rate", text="Rate")
        self.i_tree.pack(fill="both", expand=True)
        self.i_tree.bind("<<TreeviewSelect>>", self.pick_item)
        self.load_items()

    def load_items(self):
        self.i_tree.delete(*self.i_tree.get_children())
        for r in db("SELECT name, rate FROM items ORDER BY name", fetch=True):
            self.i_tree.insert("", "end", values=(r[0], f"{r[1]:.2f}"))

    def pick_item(self, _):
        s = self.i_tree.selection()
        if s:
            n, r = self.i_tree.item(s[0])["values"]
            self.i_name.set(n)
            self.i_rate.set(r)

    def save_item(self):
        name = self.i_name.get().strip()
        try:
            rate = float(self.i_rate.get())
        except ValueError:
            return messagebox.showerror("Error", "Rate must be a number", parent=self)
        if not name or rate < 0:
            return messagebox.showerror("Error", "Enter a valid item and rate", parent=self)
        db("INSERT INTO items(name, rate) VALUES(?,?) ON CONFLICT(name) DO UPDATE SET rate=excluded.rate", (name, rate))
        self.i_name.set("")
        self.i_rate.set("")
        self.load_items()

    def del_item(self):
        name = self.i_name.get().strip()
        if name and messagebox.askyesno("Delete", f"Delete '{name}'?", parent=self):
            db("DELETE FROM items WHERE name=?", (name,))
            self.i_name.set("")
            self.i_rate.set("")
            self.load_items()

    # ---- customers
    def build_customers(self, nb):
        f = ttk.Frame(nb)
        nb.add(f, text="Companies & PAN")
        self.c = {k: tk.StringVar() for k in ("company", "pan", "address", "phone")}
        grid = ttk.Frame(f)
        grid.pack(fill="x", pady=6)
        for i, (k, label) in enumerate([("company", "Company"), ("pan", "PAN No."), ("address", "Address"), ("phone", "Phone")]):
            ttk.Label(grid, text=label).grid(row=i // 2, column=(i % 2) * 2, padx=4, pady=3, sticky="e")
            ttk.Entry(grid, textvariable=self.c[k], width=28).grid(row=i // 2, column=(i % 2) * 2 + 1, padx=4)
        btns = ttk.Frame(f)
        btns.pack(fill="x")
        ttk.Button(btns, text="Save (add/update)", command=self.save_cust).pack(side="left", padx=4)
        ttk.Button(btns, text="Delete", command=self.del_cust).pack(side="left")
        self.c_tree = ttk.Treeview(f, columns=("company", "pan", "phone"), show="headings")
        for col, t in (("company", "Company"), ("pan", "PAN"), ("phone", "Phone")):
            self.c_tree.heading(col, text=t)
        self.c_tree.pack(fill="both", expand=True, pady=6)
        self.c_tree.bind("<<TreeviewSelect>>", self.pick_cust)
        self.load_cust()

    def load_cust(self):
        self.c_tree.delete(*self.c_tree.get_children())
        for r in db("SELECT company, pan, phone FROM customers ORDER BY company", fetch=True):
            self.c_tree.insert("", "end", values=r)

    def pick_cust(self, _):
        s = self.c_tree.selection()
        if s:
            pan = str(self.c_tree.item(s[0])["values"][1])
            r = db("SELECT company, pan, address, phone FROM customers WHERE pan=?", (pan,), fetch=True)
            if r:
                for k, v in zip(("company", "pan", "address", "phone"), r[0]):
                    self.c[k].set(v or "")

    def save_cust(self):
        d = {k: v.get().strip() for k, v in self.c.items()}
        if not d["company"] or not d["pan"]:
            return messagebox.showerror("Error", "Company and PAN are required", parent=self)
        db("INSERT INTO customers(company, pan, address, phone) VALUES(?,?,?,?) "
           "ON CONFLICT(pan) DO UPDATE SET company=excluded.company, address=excluded.address, phone=excluded.phone",
           (d["company"], d["pan"], d["address"], d["phone"]))
        for v in self.c.values():
            v.set("")
        self.load_cust()

    def del_cust(self):
        pan = self.c["pan"].get().strip()
        if pan and messagebox.askyesno("Delete", f"Delete company with PAN {pan}?", parent=self):
            db("DELETE FROM customers WHERE pan=?", (pan,))
            for v in self.c.values():
                v.set("")
            self.load_cust()

    # ---- reset sales
    def build_reset(self, nb):
        f = ttk.Frame(nb)
        nb.add(f, text="Reset Sales")
        self.r_info, self.r_confirm = tk.StringVar(), tk.StringVar()
        ttk.Label(f, text="Start fresh: clear all invoices and sales history", font=("Segoe UI", 12, "bold")).pack(pady=(24, 6))
        ttk.Label(f, justify="center",
                  text="Items, rates, companies and PAN numbers are KEPT.\n"
                       "A backup of the database and your old invoice pages are saved first.\n"
                       "Invoice numbering restarts from 0001.").pack()
        ttk.Label(f, textvariable=self.r_info, foreground="#b00020", font=("Segoe UI", 10, "bold")).pack(pady=14)
        ttk.Label(f, text="Type  RESET  to confirm").pack()
        ttk.Entry(f, textvariable=self.r_confirm, width=16, justify="center").pack(pady=4)
        ttk.Button(f, text="Reset all sales", command=self.reset_sales).pack(pady=12)
        self.refresh_reset_info()

    def refresh_reset_info(self):
        n, tot = db("SELECT COUNT(*), COALESCE(SUM(total),0) FROM invoices", fetch=True)[0]
        lines = db("SELECT COUNT(*) FROM sales", fetch=True)[0][0]
        self.r_info.set(f"Stored now: {n} invoices, {lines} sale lines, total {tot:,.2f}")

    def reset_sales(self):
        if self.r_confirm.get().strip() != "RESET":
            return messagebox.showerror("Confirm", "Type RESET (capital letters) to confirm", parent=self)
        if not messagebox.askyesno("Reset sales", "Really delete ALL invoices and sales history?\nA backup is saved first.", parent=self):
            return
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_dir = os.path.join(BASE, "backups")
        os.makedirs(backup_dir, exist_ok=True)
        shutil.copy2(DB_PATH, os.path.join(backup_dir, f"invoice_data_{stamp}.db"))
        archive = os.path.join(OUT_DIR, f"archive_{stamp}")
        os.makedirs(archive, exist_ok=True)
        for fn in os.listdir(OUT_DIR):
            p = os.path.join(OUT_DIR, fn)
            if os.path.isfile(p) and fn.lower().endswith(".html"):
                shutil.move(p, os.path.join(archive, fn))
        db("DELETE FROM sales")
        db("DELETE FROM invoices")
        self.r_confirm.set("")
        self.refresh_reset_info()
        self.master.after_reset()
        messagebox.showinfo("Done", "All sales cleared.\nBackup saved in the 'backups' folder.\n"
                            f"Old invoice pages moved to 'invoices/archive_{stamp}'.", parent=self)

    # ---- password
    def build_password(self, nb):
        f = ttk.Frame(nb)
        nb.add(f, text="Change Password")
        self.p1, self.p2 = tk.StringVar(), tk.StringVar()
        ttk.Label(f, text="New password").pack(pady=(30, 2))
        ttk.Entry(f, textvariable=self.p1, show="*", width=30).pack()
        ttk.Label(f, text="Repeat password").pack(pady=(10, 2))
        ttk.Entry(f, textvariable=self.p2, show="*", width=30).pack()
        ttk.Button(f, text="Update", command=self.change_pw).pack(pady=15)

    def change_pw(self):
        if len(self.p1.get()) < 4:
            return messagebox.showerror("Error", "Use at least 4 characters", parent=self)
        if self.p1.get() != self.p2.get():
            return messagebox.showerror("Error", "Passwords do not match", parent=self)
        set_password(self.p1.get())
        self.p1.set("")
        self.p2.set("")
        messagebox.showinfo("Done", "Password updated", parent=self)


# ---------------------------------------------------------------- main app
from pathlib import Path

PRIMARY, ACCENT, BG = "#1f3a5f", "#2e7d32", "#f4f6fa"


def today():
    return datetime.date.today().strftime("%Y-%m-%d")


# ---------------------------------------------------------------- sales report
SALE_DETAIL = (("date", "Date", 95, "w", "txt"), ("inv", "Invoice", 90, "w", "txt"),
               ("cust", "Customer", 170, "w", "txt"), ("pan", "PAN", 95, "w", "txt"),
               ("item", "Item", 190, "w", "txt"), ("qty", "Qty", 60, "e", "qty"),
               ("rate", "Selling rate", 95, "e", "money"), ("amt", "Amount", 100, "e", "money"),
               ("edited", "Rate edited", 85, "center", "flag"))
SALE_SUMMARY = (("item", "Item", 300, "w", "txt"), ("qty", "Total qty", 100, "e", "qty"),
                ("rate", "Avg rate", 110, "e", "money"), ("low", "Lowest rate", 110, "e", "money"),
                ("high", "Highest rate", 110, "e", "money"), ("amt", "Total amount", 130, "e", "money"))
SALE_RATE = (("item", "Item", 320, "w", "txt"), ("qty", "Quantity", 120, "e", "qty"),
             ("rate", "Rate", 120, "e", "money"), ("amt", "Amount (Qty x Rate)", 160, "e", "money"))
KINDS = {"All invoices": "", "PAN invoices": "pan", "Name invoices": "name"}


def _fmt(kind, v):
    if v is None:
        return ""
    if kind == "qty":
        return f"{v:g}"
    if kind == "money":
        return f"{v:,.2f}"
    if kind == "flag":
        return "Yes" if v else ""
    return v


def sales_rows(mode, q="", d1="", d2="", kind=""):
    where, args = [], []
    if q:
        where.append("s.item LIKE ?")
        args.append(f"%{q}%")
    if d1:
        where.append("s.date >= ?")
        args.append(d1)
    if d2:
        where.append("s.date <= ?")
        args.append(d2)
    if kind == "pan":
        where.append("COALESCE(i.pan,'') <> ''")
    elif kind == "name":
        where.append("COALESCE(i.pan,'') = ''")
    w = (" WHERE " + " AND ".join(where)) if where else ""
    src = (" FROM sales s LEFT JOIN (SELECT inv_no, MAX(company) AS company, MAX(pan) AS pan "
           "FROM invoices GROUP BY inv_no) i ON i.inv_no = s.inv_no")
    if mode == "rate":
        return db("SELECT s.item, SUM(s.qty), s.rate, SUM(s.amount)" + src + w + " GROUP BY s.item, s.rate",
                  tuple(args), fetch=True)
    if mode == "item":
        return db("SELECT s.item, SUM(s.qty), SUM(s.amount)*1.0/SUM(s.qty), MIN(s.rate), MAX(s.rate), SUM(s.amount)"
                  + src + w + " GROUP BY s.item", tuple(args), fetch=True)
    return db("SELECT s.date, s.inv_no, COALESCE(i.company,''), COALESCE(i.pan,''), s.item, s.qty, s.rate, "
              "s.amount, s.edited" + src + w, tuple(args), fetch=True)


def build_sales_report_html(title, subtitle, cols, rows, totals_text, landscape):
    def cls(c):
        return {"e": "r", "center": "c"}.get(c[3], "")
    head = "".join(f"<th class='{cls(c)}'>{html.escape(c[1])}</th>" for c in cols)
    body = "".join("<tr>" + "".join(f"<td class='{cls(c)}'>{html.escape(str(_fmt(c[4], v)))}</td>"
                                    for c, v in zip(cols, r)) + "</tr>" for r in rows)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>
@page{{size:{'A4 landscape' if landscape else 'A4'};margin:12mm}}
*{{box-sizing:border-box}}
body{{font-family:'Segoe UI',Arial,sans-serif;color:#1d2433;font-size:12px;margin:0;background:#eef1f6}}
.sheet{{max-width:{'1080px' if landscape else '794px'};margin:20px auto;background:#fff;padding:28px;box-shadow:0 2px 12px rgba(0,0,0,.15)}}
.head{{display:flex;justify-content:space-between;align-items:flex-end;border-bottom:3px solid #1f3a5f;padding-bottom:10px}}
h1{{margin:0;color:#1f3a5f;font-size:22px}} h2{{margin:0;color:#1f3a5f;font-size:16px;text-align:right}}
.sub{{color:#555;margin-top:4px}}
.filters{{margin:12px 0 4px;color:#444}}
table{{width:100%;border-collapse:collapse;margin-top:10px}}
th{{background:#1f3a5f;color:#fff;padding:7px;text-align:left;-webkit-print-color-adjust:exact;print-color-adjust:exact}}
td{{padding:6px 7px;border-bottom:1px solid #dde3ee}}
tr:nth-child(even) td{{background:#f7f9fc;-webkit-print-color-adjust:exact;print-color-adjust:exact}}
.r{{text-align:right}} .c{{text-align:center}}
.tot{{margin-top:14px;padding:10px 12px;background:#f0f4fa;border-radius:6px;font-weight:bold;
-webkit-print-color-adjust:exact;print-color-adjust:exact}}
.bar{{text-align:center;margin:16px}}
.bar button{{padding:10px 26px;font-size:14px;background:#1f3a5f;color:#fff;border:0;border-radius:6px;cursor:pointer}}
@media print{{body{{background:#fff}}.sheet{{box-shadow:none;margin:0;padding:0;max-width:none}}.bar{{display:none}}}}
</style></head><body>
<div class="bar"><button onclick="window.print()">Print / Save as PDF</button></div>
<div class="sheet">
<div class="head"><div><h1>{COMPANY}</h1><div class="sub">{html.escape(ADDRESS)} | PAN: {PAN} | Phone: {PHONE}</div></div>
<div><h2>{html.escape(title)}</h2><div class="sub" style="text-align:right">Printed: {today()}</div></div></div>
<div class="filters"><b>Filters:</b> {html.escape(subtitle)}</div>
<table><tr>{head}</tr>{body}</table>
<div class="tot">{html.escape(totals_text)}</div>
</div>
<script>window.onload=function(){{setTimeout(function(){{window.print()}},400)}}</script>
</body></html>"""


def build_sale_summary_html(subtitle, rows, totals_text):
    """Sale Summary page: every item is a column, with 'Quantity x Rate' lines under it."""
    groups = {}
    for item, qty, rate, amt in rows:
        groups.setdefault(item, []).append((qty, rate, amt))
    cols = ""
    for item, lines in groups.items():
        li = "".join(f"<div class='ln'><span>{q:g} x {r:,.2f}</span><span class='a'>{a:,.2f}</span></div>"
                     for q, r, a in lines)
        tq, ta = sum(x[0] for x in lines), sum(x[2] for x in lines)
        cols += (f"<div class='col'><h3>{html.escape(item)}</h3><div class='sub'>Quantity x Rate</div>{li}"
                 f"<div class='ln tt'><span>Total: {tq:g}</span><span class='a'>{ta:,.2f}</span></div></div>")
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Sale Summary</title>
<style>
@page{{size:A4;margin:12mm}}
*{{box-sizing:border-box}}
body{{font-family:'Segoe UI',Arial,sans-serif;color:#1d2433;font-size:13px;margin:0;background:#eef1f6}}
.sheet{{max-width:794px;margin:20px auto;background:#fff;padding:30px;box-shadow:0 2px 12px rgba(0,0,0,.15)}}
.co{{text-align:center;color:#555;font-size:12px}}
h1{{text-align:center;margin:6px 0 4px;font-size:26px;color:#1f3a5f;display:table;border-bottom:2px solid #1f3a5f;
padding:0 18px 4px;margin-left:auto;margin-right:auto}}
.filters{{text-align:center;color:#555;margin:8px 0 22px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:26px 28px}}
.col{{break-inside:avoid}}
.col h3{{margin:0;font-size:16px;color:#1f3a5f;border-bottom:2px solid #1f3a5f;padding-bottom:3px}}
.sub{{margin:5px 0 4px;font-weight:600;color:#444}}
.ln{{display:flex;justify-content:space-between;gap:10px;padding:5px 0;border-bottom:1px solid #d9dee8}}
.a{{color:#555}} .tt{{font-weight:bold;border-bottom:none;border-top:2px solid #1f3a5f;margin-top:2px}}
.grand{{margin-top:26px;padding:10px 12px;background:#f0f4fa;border-radius:6px;font-weight:bold;
-webkit-print-color-adjust:exact;print-color-adjust:exact}}
.bar{{text-align:center;margin:16px}}
.bar button{{padding:10px 26px;font-size:14px;background:#1f3a5f;color:#fff;border:0;border-radius:6px;cursor:pointer}}
@media print{{body{{background:#fff}}.sheet{{box-shadow:none;margin:0;padding:0;max-width:none}}.bar{{display:none}}}}
</style></head><body>
<div class="bar"><button onclick="window.print()">Print / Save as PDF</button></div>
<div class="sheet">
<div class="co">{COMPANY} | {html.escape(ADDRESS)} | PAN: {PAN} | Phone: {PHONE}</div>
<h1>Sale Summary</h1>
<div class="filters">{html.escape(subtitle)} &nbsp;|&nbsp; Printed: {today()}</div>
<div class="grid">{cols}</div>
<div class="grand">{html.escape(totals_text)}</div>
</div>
<script>window.onload=function(){{setTimeout(function(){{window.print()}},400)}}</script>
</body></html>"""


class SalesWindow(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title("Sales report")
        self.geometry("1080x620")
        self.mode = tk.StringVar(value="item")
        self.kind_var = tk.StringVar(value="All invoices")
        self.q, self.d1, self.d2 = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.rows, self.view, self.sort_col, self.sort_rev = [], [], 1, True
        top = ttk.Frame(self, padding=(8, 8, 8, 2))
        top.pack(fill="x")
        for text, val in (("By item (summary)", "item"), ("Rate summary (qty x rate)", "rate"), ("Every sale", "sale")):
            ttk.Radiobutton(top, text=text, value=val, variable=self.mode, command=self.switch_mode).pack(side="left", padx=4)
        ttk.Label(top, text="Show").pack(side="left", padx=(14, 2))
        kc = ttk.Combobox(top, textvariable=self.kind_var, values=list(KINDS), state="readonly", width=14)
        kc.pack(side="left")
        kc.bind("<<ComboboxSelected>>", lambda ev: self.load())
        ttk.Button(top, text="Print report", style="Accent.TButton", command=self.print_report).pack(side="right")
        f = ttk.Frame(self, padding=(8, 2, 8, 2))
        f.pack(fill="x")
        ttk.Label(f, text="Item").pack(side="left", padx=(4, 2))
        e = ttk.Entry(f, textvariable=self.q, width=18)
        e.pack(side="left")
        e.bind("<Return>", lambda ev: self.load())
        ttk.Label(f, text="From").pack(side="left", padx=(10, 2))
        ttk.Entry(f, textvariable=self.d1, width=11).pack(side="left")
        ttk.Label(f, text="To").pack(side="left", padx=(10, 2))
        ttk.Entry(f, textvariable=self.d2, width=11).pack(side="left")
        ttk.Button(f, text="Apply", command=self.load).pack(side="left", padx=6)
        ttk.Button(f, text="Reset", command=self.reset).pack(side="left")
        ttk.Label(self, text="Click any column heading to sort (click again to reverse). Dates: YYYY-MM-DD.",
                  padding=(12, 2)).pack(anchor="w")
        frame = ttk.Frame(self)
        frame.pack(fill="both", expand=True, padx=8, pady=6)
        self.tree = ttk.Treeview(frame, show="headings")
        sb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.tag_configure("odd", background="#f3f6fb")
        self.total = ttk.Label(self, anchor="w", padding=8, font=("Segoe UI", 10, "bold"))
        self.total.pack(fill="x")
        self.load()

    def switch_mode(self):
        self.sort_col, self.sort_rev = {"item": (1, True), "sale": (0, True), "rate": (0, False)}[self.mode.get()]
        self.load()

    def reset(self):
        for v in (self.q, self.d1, self.d2):
            v.set("")
        self.kind_var.set("All invoices")
        self.switch_mode()

    def load(self):
        d1, d2 = self.d1.get().strip(), self.d2.get().strip()
        for d in (d1, d2):
            if d:
                try:
                    datetime.datetime.strptime(d, "%Y-%m-%d")
                except ValueError:
                    return messagebox.showerror("Date", "Use dates like 2026-12-12", parent=self)
        self.rows = sales_rows(self.mode.get(), self.q.get().strip(), d1, d2, KINDS[self.kind_var.get()])
        self.render()

    def sort_by(self, i):
        self.sort_rev = (not self.sort_rev) if self.sort_col == i else False
        self.sort_col = i
        self.render()

    def render(self):
        mode = self.mode.get()
        cols = {"item": SALE_SUMMARY, "sale": SALE_DETAIL, "rate": SALE_RATE}[mode]
        self.tree.delete(*self.tree.get_children())
        self.tree["columns"] = [c[0] for c in cols]
        for i, (cid, title, w, anc, kind) in enumerate(cols):
            mark = (" \u25bc" if self.sort_rev else " \u25b2") if i == self.sort_col else ""
            self.tree.heading(cid, text=title + mark, command=lambda i=i: self.sort_by(i))
            self.tree.column(cid, width=w, anchor=anc)
        k = self.sort_col
        numeric = cols[k][4] in ("qty", "money")
        key = (lambda r: r[k] or 0) if numeric else (lambda r: str(r[k]).lower())
        self.view = sorted(self.rows, key=key, reverse=self.sort_rev)
        for n, r in enumerate(self.view):
            self.tree.insert("", "end", values=[_fmt(c[4], v) for c, v in zip(cols, r)],
                             tags=("odd",) if n % 2 else ())
        qi, ai = {"item": (1, 5), "sale": (5, 7), "rate": (1, 3)}[mode]
        word = {"item": "items", "sale": "sales", "rate": "lines"}[mode]
        qty = sum(r[qi] or 0 for r in self.view)
        amt = sum(r[ai] or 0 for r in self.view)
        self.total.config(text=f"{len(self.view)} {word}   |   "
                               f"Total qty: {qty:g}   |   Total amount: {amt:,.2f}")

    def print_report(self):
        if not self.view:
            return messagebox.showinfo("Print", "Nothing to print for these filters", parent=self)
        mode = self.mode.get()
        parts = []
        if self.q.get().strip():
            parts.append(f"Item: {self.q.get().strip()}")
        if self.d1.get().strip() or self.d2.get().strip():
            parts.append(f"Date: {self.d1.get().strip() or 'start'} to {self.d2.get().strip() or 'today'}")
        if self.kind_var.get() != "All invoices":
            parts.append(self.kind_var.get())
        filt = "   |   ".join(parts) or "all sales"
        if mode == "rate":
            page = build_sale_summary_html(filt, self.view, self.total.cget("text"))
        else:
            page = build_sales_report_html("Sales Report - " + ("By item" if mode == "item" else "Every sale"),
                                           filt, SALE_SUMMARY if mode == "item" else SALE_DETAIL, self.view,
                                           self.total.cget("text"), mode == "sale")
        folder = Path(OUT_DIR) / "reports"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"sales_report_{datetime.datetime.now():%Y%m%d_%H%M%S}.html"
        path.write_text(page, encoding="utf-8")
        webbrowser.open(path.resolve().as_uri())


def attach_filter(cb, all_values):
    """Type inside a combobox to filter its dropdown list."""
    def on_key(e):
        if e.keysym in ("Up", "Down", "Left", "Right", "Return", "Tab", "Escape", "Shift_L", "Shift_R"):
            return
        t = cb.get().lower()
        cb["values"] = [v for v in all_values() if t in v.lower()]
    cb.bind("<KeyRelease>", on_key)
    cb.bind("<<ComboboxSelected>>", lambda e: cb.configure(values=all_values()), add="+")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{COMPANY} - Invoice")
        self.geometry("1040x740")
        self.minsize(920, 620)
        self.configure(bg=BG)
        self.cart = []
        self.customers, self.cust_map, self.items = [], {}, {}
        self.vat_on = tk.BooleanVar(value=True)
        self.inv_var = tk.StringVar()
        self.type_var = tk.StringVar(value="pan")
        self.name_var, self.addr_var = tk.StringVar(), tk.StringVar()
        self.date_var = tk.StringVar(value=today())
        self.depart_var = tk.StringVar(value=DEFAULT_DEPARTURE)
        self.rate_var = tk.StringVar()
        self.qty_var = tk.StringVar(value="1")
        self.status = tk.StringVar(value="Ready")
        self.setup_style()
        self.build_ui()
        self.refresh()
        self.redraw()
        self.bind("<Control-n>", lambda e: self.new_invoice())
        self.bind("<Control-s>", lambda e: self.generate(False))
        self.bind("<Control-p>", lambda e: self.generate(True))
        self.bind("<Delete>", lambda e: self.remove_line() if self.focus_get() is self.tree else None)
        self.after(200, lambda: self.cust_cb.focus_set())

    # ---- look & feel
    def setup_style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", font=("Segoe UI", 10), background=BG)
        s.configure("TLabelframe", background=BG, bordercolor="#cfd6e4")
        s.configure("TLabelframe.Label", background=BG, foreground=PRIMARY, font=("Segoe UI", 10, "bold"))
        s.configure("TButton", padding=6)
        s.configure("Accent.TButton", background=ACCENT, foreground="white", font=("Segoe UI", 11, "bold"), padding=10)
        s.map("Accent.TButton", background=[("active", "#256428")])
        s.configure("Primary.TButton", background=PRIMARY, foreground="white", font=("Segoe UI", 10, "bold"), padding=10)
        s.map("Primary.TButton", background=[("active", "#16294a")])
        s.configure("Treeview", rowheight=26, fieldbackground="white")
        s.configure("Treeview.Heading", background=PRIMARY, foreground="white", font=("Segoe UI", 10, "bold"))
        s.map("Treeview.Heading", background=[("active", PRIMARY)])
        s.configure("Total.TLabel", font=("Segoe UI", 16, "bold"), foreground=PRIMARY)
        s.configure("InvNo.TLabel", font=("Segoe UI", 11, "bold"), foreground=PRIMARY)

    def build_ui(self):
        # header bar
        header = tk.Frame(self, bg=PRIMARY)
        header.pack(fill="x")
        left = tk.Frame(header, bg=PRIMARY)
        left.pack(side="left", padx=16, pady=10)
        tk.Label(left, text=COMPANY, bg=PRIMARY, fg="white", font=("Segoe UI", 20, "bold")).pack(anchor="w")
        tk.Label(left, text=f"{ADDRESS}   |   {PHONE}   |   {EMAIL}", bg=PRIMARY, fg="#c9d6ea").pack(anchor="w")
        ttk.Button(header, text="Admin Panel", command=self.open_admin).pack(side="right", padx=(6, 16))
        ttk.Button(header, text="Sales Report", command=lambda: SalesWindow(self)).pack(side="right", padx=6)
        self.stats_lbl = tk.Label(header, bg=PRIMARY, fg="#c9d6ea", font=("Segoe UI", 10, "bold"))
        self.stats_lbl.pack(side="right", padx=14)

        sbar = ttk.Frame(self, relief="sunken", borderwidth=1)
        sbar.pack(side="bottom", fill="x")
        self.status_lbl = ttk.Label(sbar, textvariable=self.status, anchor="w", padding=5)
        self.status_lbl.pack(side="left", fill="x", expand=True)
        ttk.Label(sbar, text="Ctrl+N new   |   Ctrl+S save   |   Ctrl+P print   |   Del remove line",
                  foreground="#6b7690", padding=5).pack(side="right")
        body = ttk.Frame(self, padding=12)
        body.pack(fill="both", expand=True)

        # invoice details
        d = ttk.LabelFrame(body, text="Invoice details", padding=10)
        d.pack(fill="x")
        d.columnconfigure(1, weight=1)
        ttk.Label(d, text="Invoice No.").grid(row=0, column=0, sticky="e", padx=6, pady=4)
        inv = ttk.Frame(d)
        inv.grid(row=0, column=1, sticky="w")
        ttk.Entry(inv, textvariable=self.inv_var, width=16, font=("Segoe UI", 11, "bold")).pack(side="left")
        ttk.Button(inv, text="Auto", command=lambda: self.inv_var.set(self.next_inv_no())).pack(side="left", padx=4)
        ttk.Label(d, text="Date (YYYY-MM-DD)").grid(row=0, column=2, sticky="e", padx=6)
        dt = ttk.Frame(d)
        dt.grid(row=0, column=3, sticky="w")
        ttk.Entry(dt, textvariable=self.date_var, width=12).pack(side="left")
        ttk.Button(dt, text="Today", command=lambda: self.date_var.set(today())).pack(side="left", padx=4)
        ttk.Label(d, text="Invoice type").grid(row=1, column=0, sticky="e", padx=6, pady=4)
        tp = ttk.Frame(d)
        tp.grid(row=1, column=1, columnspan=3, sticky="w")
        ttk.Radiobutton(tp, text="With PAN (pick company from list)", value="pan",
                        variable=self.type_var, command=self.switch_type).pack(side="left")
        ttk.Radiobutton(tp, text="By name only (no PAN needed)", value="name",
                        variable=self.type_var, command=self.switch_type).pack(side="left", padx=14)
        self.pan_lbl = ttk.Label(d, text="Company (PAN)")
        self.pan_lbl.grid(row=2, column=0, sticky="e", padx=6, pady=4)
        self.cust_cb = ttk.Combobox(d)
        self.cust_cb.grid(row=2, column=1, columnspan=3, sticky="ew", pady=4)
        attach_filter(self.cust_cb, lambda: self.cust_labels)
        self.name_lbl = ttk.Label(d, text="Customer name")
        self.name_lbl.grid(row=2, column=0, sticky="e", padx=6, pady=4)
        self.name_entry = ttk.Entry(d, textvariable=self.name_var)
        self.name_entry.grid(row=2, column=1, columnspan=3, sticky="ew", pady=4)
        self.addr_lbl = ttk.Label(d, text="Address (optional)")
        self.addr_lbl.grid(row=3, column=0, sticky="e", padx=6, pady=4)
        self.addr_entry = ttk.Entry(d, textvariable=self.addr_var)
        self.addr_entry.grid(row=3, column=1, columnspan=3, sticky="ew", pady=4)
        ttk.Label(d, text="Departure from").grid(row=4, column=0, sticky="e", padx=6, pady=4)
        ttk.Entry(d, textvariable=self.depart_var).grid(row=4, column=1, columnspan=3, sticky="ew", pady=4)
        self.switch_type()

        # add item
        a = ttk.LabelFrame(body, text="Add item  (type to search)", padding=10)
        a.pack(fill="x", pady=8)
        self.item_cb = ttk.Combobox(a, width=40)
        self.item_cb.pack(side="left")
        attach_filter(self.item_cb, lambda: list(self.items))
        self.item_cb.bind("<<ComboboxSelected>>", self.show_rate, add="+")
        self.item_cb.bind("<Return>", self.pick_first)
        ttk.Label(a, text="Rate (this invoice only)").pack(side="left", padx=(12, 4))
        ttk.Entry(a, textvariable=self.rate_var, width=11).pack(side="left")
        ttk.Label(a, text="Qty").pack(side="left", padx=(12, 4))
        self.qty_entry = ttk.Entry(a, textvariable=self.qty_var, width=8)
        self.qty_entry.pack(side="left")
        self.qty_entry.bind("<Return>", lambda e: self.add_line())
        ttk.Button(a, text="Add to invoice", style="Primary.TButton", command=self.add_line).pack(side="left", padx=12)

        # cart table
        tf = ttk.Frame(body)
        tf.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(tf, columns=("no", "item", "rate", "qty", "amt"), show="headings")
        for c, t, w, anc in (("no", "#", 40, "center"), ("item", "Item", 380, "w"), ("rate", "Rate", 110, "e"),
                             ("qty", "Qty", 80, "e"), ("amt", "Amount", 130, "e")):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, anchor=anc, stretch=(c == "item"))
        self.tree.tag_configure("odd", background="#f3f6fb")
        self.tree.tag_configure("edited", background="#fff1cc")
        self.empty_lbl = tk.Label(self.tree, bg="white", fg="#8a93a5", font=("Segoe UI", 11), justify="center",
                                  text="No items yet.\nPick an item above, check the rate and quantity, then press Add (or Enter).")
        sb = ttk.Scrollbar(tf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        # bottom: tools + totals + actions
        b = ttk.Frame(body)
        b.pack(fill="x", pady=(10, 0))
        tools = ttk.Frame(b)
        tools.pack(side="left", anchor="n")
        ttk.Button(tools, text="New invoice", command=self.new_invoice).pack(side="left", padx=(0, 6))
        ttk.Button(tools, text="Change rate (once)", command=self.edit_rate).pack(side="left")
        self.tree.bind("<Double-1>", self.edit_rate)
        ttk.Button(tools, text="Remove selected", command=self.remove_line).pack(side="left", padx=(6, 0))
        ttk.Button(tools, text="Clear all", command=self.clear_cart).pack(side="left", padx=6)
        ttk.Checkbutton(tools, text=f"Add VAT {VAT_RATE:g}%", variable=self.vat_on, command=self.update_total).pack(side="left", padx=10)
        right = ttk.Frame(b)
        right.pack(side="right")
        tot = ttk.Frame(right)
        tot.pack(side="left", padx=20)
        self.sub_lbl, self.vat_lbl = ttk.Label(tot, text="0.00"), ttk.Label(tot, text="0.00")
        self.total_lbl = ttk.Label(tot, text="0.00", style="Total.TLabel")
        for r, (t, w) in enumerate((("Subtotal", self.sub_lbl), ("VAT", self.vat_lbl), ("TOTAL", self.total_lbl))):
            ttk.Label(tot, text=t).grid(row=r, column=0, sticky="e", padx=8)
            w.grid(row=r, column=1, sticky="e")
        ttk.Button(right, text="Save & Preview", style="Primary.TButton", command=lambda: self.generate(False)).pack(side="left", padx=4)
        ttk.Button(right, text="Save & Print", style="Accent.TButton", command=lambda: self.generate(True)).pack(side="left", padx=4)

    # ---- data
    def switch_type(self):
        pan = self.type_var.get() == "pan"
        for w in (self.pan_lbl, self.cust_cb):
            w.grid() if pan else w.grid_remove()
        for w in (self.name_lbl, self.name_entry, self.addr_lbl, self.addr_entry):
            w.grid_remove() if pan else w.grid()
        self.say("PAN invoice: a company with a PAN is required. Saved in records." if pan
                 else "Name invoice: PAN not needed. Still saved in records.")

    def next_inv_no(self):
        n = db("SELECT COUNT(*) FROM invoices", fetch=True)[0][0] + 1
        while db("SELECT 1 FROM invoices WHERE inv_no=?", (f"{INVOICE_PREFIX}-{n:04d}",), fetch=True):
            n += 1
        return f"{INVOICE_PREFIX}-{n:04d}"

    def refresh(self):
        self.customers = db("SELECT company, pan, address, phone FROM customers ORDER BY company", fetch=True)
        self.cust_map = {f"{c[0]}  ({c[1]})": {"company": c[0], "pan": c[1], "address": c[2], "phone": c[3]} for c in self.customers}
        self.cust_labels = list(self.cust_map)
        self.items = {n: r for n, r in db("SELECT name, rate FROM items ORDER BY name", fetch=True)}
        self.cust_cb["values"] = self.cust_labels
        self.item_cb["values"] = list(self.items)
        if not self.inv_var.get().strip():
            self.inv_var.set(self.next_inv_no())
        self.update_stats()

    def say(self, msg, kind="info"):
        self.status.set(msg)
        self.status_lbl.configure(foreground={"ok": "#1b7a2b", "warn": "#b00020"}.get(kind, "#1d2433"))

    def update_stats(self):
        n, tot = db("SELECT COUNT(*), COALESCE(SUM(total),0) FROM invoices WHERE date=?", (today(),), fetch=True)[0]
        self.stats_lbl.config(text=f"Today: {n} invoice{'s' if n != 1 else ''}  |  {tot:,.2f}")

    def reset_form(self):
        """Fresh, empty invoice screen (used after every sale and by 'New invoice')."""
        self.cart = []
        self.cust_cb.set("")
        self.name_var.set("")
        self.addr_var.set("")
        self.item_cb.set("")
        self.rate_var.set("")
        self.qty_var.set("1")
        self.date_var.set(today())
        self.depart_var.set(DEFAULT_DEPARTURE)
        self.vat_on.set(True)
        self.inv_var.set(self.next_inv_no())
        self.redraw()
        (self.cust_cb if self.type_var.get() == "pan" else self.name_entry).focus_set()

    def new_invoice(self):
        if self.cart and not messagebox.askyesno("New invoice", "Discard the current invoice and start a new one?"):
            return
        self.reset_form()
        self.say("New invoice ready.")

    def after_reset(self):
        """Called by the Admin Panel after all sales were wiped."""
        self.reset_form()
        self.update_stats()
        self.say("All sales cleared. Invoice numbering restarts.", "ok")

    def pick_first(self, _=None):
        """Enter in the item box: take the typed item, or the first search match."""
        name = self.item_cb.get()
        if name not in self.items:
            vals = self.item_cb["values"]
            if not vals:
                return
            name = vals[0]
            self.item_cb.set(name)
        self.item_cb["values"] = list(self.items)
        self.show_rate()

    def open_admin(self):
        pw = simpledialog.askstring("Admin login", "Enter admin password:", show="*", parent=self)
        if pw is None:
            return
        if check_password(pw):
            AdminWindow(self, self.refresh)
        else:
            messagebox.showerror("Denied", "Wrong password")

    # ---- cart
    def show_rate(self, _=None):
        name = self.item_cb.get()
        if name in self.items:
            self.rate_var.set(f"{self.items[name]:.2f}")
            self.qty_entry.focus_set()
            self.qty_entry.select_range(0, "end")

    def add_line(self):
        name = self.item_cb.get()
        if name not in self.items:
            return messagebox.showwarning("Item", "Pick an item from the list first")
        try:
            qty = float(self.qty_var.get())
            rate = float(self.rate_var.get())
            if qty <= 0 or rate < 0:
                raise ValueError
        except ValueError:
            return messagebox.showerror("Error", "Enter a valid rate and quantity")
        # a different rate here is for THIS invoice line only (uses its one-time change).
        # The real item price in the Admin Panel is never touched.
        self.cart.append([name, rate, qty, abs(rate - self.items[name]) > 1e-9])
        self.item_cb.set("")
        self.rate_var.set("")
        self.qty_var.set("1")
        self.redraw()
        self.say(f"Added: {name}", "ok")
        self.item_cb.focus_set()

    def edit_rate(self, event=None):
        """Change a line's selling rate ONE time, no admin login. After that it is locked."""
        if event is not None and self.tree.identify_region(event.x, event.y) != "cell":
            return
        sel = self.tree.selection()
        if not sel:
            return messagebox.showinfo("Rate", "Select an item line first")
        line = self.cart[self.tree.index(sel[0])]
        if line[3]:
            return messagebox.showwarning("Rate locked", "This line's rate was already changed once.\n"
                                          "To change the item's rate again, use the Admin Panel.")
        new = simpledialog.askfloat("Change selling rate",
                                    f"New selling rate for {line[0]}\n(allowed only ONE time for this line)",
                                    initialvalue=line[1], minvalue=0, parent=self)
        if new is None or new == line[1]:
            return
        line[1], line[3] = new, True
        self.redraw()
        self.say(f"Rate for {line[0]} changed to {new:,.2f} (locked)", "ok")

    def remove_line(self):
        for s in sorted((self.tree.index(i) for i in self.tree.selection()), reverse=True):
            del self.cart[s]
        self.redraw()

    def clear_cart(self):
        if self.cart and messagebox.askyesno("Clear", "Remove all items from this invoice?"):
            self.cart = []
            self.redraw()

    def redraw(self):
        self.tree.delete(*self.tree.get_children())
        for i, (n, r, q, ed) in enumerate(self.cart, 1):
            self.tree.insert("", "end", values=(i, n, f"{r:,.2f}" + (" *" if ed else ""), f"{q:g}", f"{r * q:,.2f}"),
                             tags=("edited",) if ed else (("odd",) if i % 2 == 0 else ()))
        if self.cart:
            self.empty_lbl.place_forget()
        else:
            self.empty_lbl.place(relx=0.5, rely=0.4, anchor="center")
        self.update_total()

    def update_total(self):
        sub = sum(line[1] * line[2] for line in self.cart)
        vat = sub * VAT_RATE / 100 if self.vat_on.get() else 0.0
        self.sub_lbl.config(text=f"{sub:,.2f}")
        self.vat_lbl.config(text=f"{vat:,.2f}")
        self.total_lbl.config(text=f"{sub + vat:,.2f}")

    # ---- invoice
    def generate(self, autoprint):
        date = self.date_var.get().strip()
        try:
            datetime.datetime.strptime(date, "%Y-%m-%d")
        except ValueError:
            return messagebox.showerror("Date", "Date must look like 2026-12-12")
        pan_mode = self.type_var.get() == "pan"
        if pan_mode:
            cust = self.cust_map.get(self.cust_cb.get())
            if not cust or not cust["pan"]:
                return messagebox.showwarning("PAN required", "PAN invoice: select a company that has a PAN number")
        else:
            name = self.name_var.get().strip()
            if not name:
                return messagebox.showwarning("Customer", "Type the customer name")
            cust = {"company": name, "pan": "", "address": self.addr_var.get().strip(), "phone": ""}
        if not self.cart:
            return messagebox.showwarning("Cart", "Add at least one item")
        inv_no = self.inv_var.get().strip()
        if not inv_no:
            return messagebox.showwarning("Invoice No.", "Invoice number cannot be empty")
        if db("SELECT 1 FROM invoices WHERE inv_no=?", (inv_no,), fetch=True):
            return messagebox.showerror("Invoice No.", f"{inv_no} is already used. Pick another number or click Auto.")
        lines = [(n, r, q) for n, r, q, _ in self.cart]
        page, total = build_invoice_html(inv_no, date, cust, lines, self.vat_on.get(),
                                         self.depart_var.get().strip(), autoprint)
        safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in inv_no)
        path = Path(OUT_DIR) / f"{safe}.html"
        path.write_text(page, encoding="utf-8")
        # PAN and Name invoices are both saved as records (name invoices just have no PAN)
        db("INSERT INTO invoices(inv_no, date, company, pan, total) VALUES(?,?,?,?,?)",
           (inv_no, date, cust["company"], cust["pan"], total))
        for n, r, q, ed in self.cart:
            db("INSERT INTO sales(inv_no, date, item, qty, list_rate, rate, amount, edited) VALUES(?,?,?,?,?,?,?,?)",
               (inv_no, date, n, q, self.items.get(n, r), r, r * q, int(ed)))
        webbrowser.open(path.resolve().as_uri())
        self.reset_form()
        self.update_stats()
        self.say(f"Invoice {inv_no} saved in records and in the 'invoices' folder. Ready for the next sale.", "ok")


if __name__ == "__main__":
    init_db()
    App().mainloop()
