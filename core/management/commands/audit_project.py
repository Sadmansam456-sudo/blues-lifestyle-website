import io
import os
import platform
import re
import subprocess
import sys
from collections import Counter, defaultdict
from decimal import Decimal

import django
from django.apps import apps
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import connection, models
from django.db.migrations.autodetector import MigrationAutodetector
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.loader import MigrationLoader
from django.db.migrations.state import ProjectState
from django.db.models import Count, F, Q, Sum
from django.utils import timezone

TOL = Decimal("0.01")
LEVELS = ("FAIL", "WARN", "OK", "INFO")


class Report:
    def __init__(self, samples):
        self.lines, self.counts, self.samples = [], Counter(), samples

    def section(self, title):
        self.lines += ["", "=" * 70, title, "=" * 70]

    def add(self, level, msg, ids=None):
        self.counts[level] += 1
        tag = f"[{level}]".ljust(7)
        self.lines.append(f"{tag} {msg}")
        if ids:
            ids = list(ids)
            shown = ", ".join(str(i) for i in ids[: self.samples])
            more = f" (+{len(ids) - self.samples} more)" if len(ids) > self.samples else ""
            self.lines.append(f"        ids: {shown}{more}")

    def text(self):
        head = [
            "BLUES LIFESTYLE PROJECT AUDIT",
            f"Generated: {timezone.now():%Y-%m-%d %H:%M %Z}",
            "Summary: " + "  ".join(f"{k}={self.counts[k]}" for k in LEVELS),
        ]
        return "\n".join(head + self.lines) + "\n"


def safe(report, name):
    def wrap(fn):
        def inner(*a, **kw):
            try:
                fn(*a, **kw)
            except Exception as exc:  # noqa
                report.add("WARN", f"Check '{name}' could not run: {type(exc).__name__}: {str(exc)[:160]}")
        return inner
    return wrap


def model(label):
    try:
        return apps.get_model(label)
    except LookupError:
        return None


def rq(related_model, field_name):
    return related_model._meta.get_field(field_name).related_query_name()


def table_exists(m):
    return m is not None and m._meta.db_table in connection.introspection.table_names()


class Command(BaseCommand):
    help = "Read-only health report: settings, DB, migrations, data integrity, code scan."

    def add_arguments(self, parser):
        parser.add_argument("--out", default=None)
        parser.add_argument("--skip-code", action="store_true")
        parser.add_argument("--samples", type=int, default=5)

    def handle(self, *args, **o):
        r = Report(o["samples"])
        for fn in (
            self.environment, self.security_settings, self.database, self.migrations,
            self.django_checks, self.model_structure, self.data_stock, self.data_sales,
            self.data_catalog, self.data_crm_roles,
        ):
            fn(r)
        if not o["skip_code"]:
            self.code_scan(r)
        out = o["out"] or os.path.join(settings.BASE_DIR, "audit_report.txt")
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(r.text())
        self.stdout.write(r.text())
        self.stdout.write(self.style.SUCCESS(f"Report written to {out}"))

    def environment(self, r):
        r.section("1. ENVIRONMENT")
        r.add("INFO", f"Python {platform.python_version()} | Django {django.get_version()} | OS {platform.system()}")
        if sys.version_info >= (3, 14):
            r.add("FAIL", "Python is newer than the server (3.11) and Django 5.2 support. Recreate venv with Python 3.11.")
        elif sys.version_info[:2] != (3, 11):
            r.add("WARN", "Local Python is not 3.11 (server runs 3.11.18).")
        else:
            r.add("OK", "Python 3.11 matches the server.")
        r.add("INFO", f"AUTH_USER_MODEL = {settings.AUTH_USER_MODEL}")
        r.add("INFO", "Installed project apps: " + ", ".join(
            c.label for c in apps.get_app_configs() if str(c.path).startswith(str(settings.BASE_DIR)) and ".venv" not in str(c.path)))
        r.add("OK" if settings.TIME_ZONE == "Asia/Dhaka" else "WARN", f"TIME_ZONE = {settings.TIME_ZONE} (expected Asia/Dhaka)")
        r.add("OK" if settings.USE_TZ else "FAIL", f"USE_TZ = {settings.USE_TZ}")
        atomic = settings.DATABASES["default"].get("ATOMIC_REQUESTS", False)
        r.add("INFO", f"ATOMIC_REQUESTS = {atomic}")

    def security_settings(self, r):
        r.section("2. SECURITY SETTINGS (values are never printed for secrets)")

        @safe(r, "security settings")
        def run():
            g = lambda n, d=None: getattr(settings, n, d)
            r.add("FAIL" if g("DEBUG") else "OK", f"DEBUG = {g('DEBUG')}")
            key = g("SECRET_KEY", "")
            if str(key).startswith("django-insecure") or len(str(key)) < 50:
                r.add("FAIL", "SECRET_KEY looks default or short. Generate a new one and load it from the environment.")
            else:
                r.add("OK", "SECRET_KEY length and prefix look fine (value not shown).")
            hosts = g("ALLOWED_HOSTS", [])
            r.add("FAIL" if "*" in hosts else ("WARN" if not hosts else "OK"), f"ALLOWED_HOSTS has {len(hosts)} entries (wildcard: {'*' in hosts}).")
            for name in ("SECURE_SSL_REDIRECT", "SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE"):
                r.add("OK" if g(name) else "WARN", f"{name} = {g(name, False)}")
            r.add("OK" if g("SECURE_HSTS_SECONDS", 0) else "WARN", f"SECURE_HSTS_SECONDS = {g('SECURE_HSTS_SECONDS', 0)}")
            r.add("OK" if g("SESSION_COOKIE_HTTPONLY", True) else "WARN", f"SESSION_COOKIE_HTTPONLY = {g('SESSION_COOKIE_HTTPONLY', True)}")
            xf = g("X_FRAME_OPTIONS", "DENY")
            r.add("OK" if xf in ("DENY", "SAMEORIGIN") else "WARN", f"X_FRAME_OPTIONS = {xf}")
            r.add("OK" if g("AUTH_PASSWORD_VALIDATORS") else "WARN", f"Password validators configured: {len(g('AUTH_PASSWORD_VALIDATORS', []))}")
            r.add("INFO", f"EMAIL_BACKEND = {g('EMAIL_BACKEND')}")
            if "console" in str(g("EMAIL_BACKEND", "")):
                r.add("WARN", "Email goes to the console. Owner below-cost alerts will not be delivered until SMTP is set.")
            r.add("INFO", f"Upload limit FILE_UPLOAD_MAX_MEMORY_SIZE = {g('FILE_UPLOAD_MAX_MEMORY_SIZE')}")
            try:
                from django.urls import reverse
                url = reverse("admin:index")
                r.add("WARN" if url == "/admin/" else "OK", f"Admin URL is {url} (default /admin/ is easy to probe).")
            except Exception:
                r.add("INFO", "Admin URL not resolvable.")
            mw = g("MIDDLEWARE", [])
            for m in ("django.middleware.security.SecurityMiddleware", "django.middleware.csrf.CsrfViewMiddleware",
                      "django.middleware.clickjacking.XFrameOptionsMiddleware"):
                r.add("OK" if m in mw else "FAIL", f"Middleware present: {m.split('.')[-1]}")
        run()

    def database(self, r):
        r.section("3. DATABASE")

        @safe(r, "database")
        def run():
            db = settings.DATABASES["default"]
            vendor = connection.vendor
            r.add("INFO", f"Engine = {db['ENGINE']} (vendor: {vendor})")
            if vendor == "sqlite":
                r.add("WARN", "Running on SQLite. Test on MariaDB utf8mb4 before deploying: constraint and collation behaviour differs.")
                return
            r.add("INFO", f"Server version = {'.'.join(map(str, connection.mysql_version))}" if hasattr(connection, "mysql_version") else "Server version n/a")
            charset = db.get("OPTIONS", {}).get("charset")
            r.add("OK" if charset == "utf8mb4" else "WARN", f"DATABASES OPTIONS charset = {charset} (want utf8mb4)")
            with connection.cursor() as c:
                c.execute("SELECT @@character_set_database, @@collation_database")
                cs, col = c.fetchone()
                r.add("OK" if cs == "utf8mb4" else "FAIL", f"Database charset/collation = {cs}/{col} (Bangla text needs utf8mb4)")
                c.execute(
                    "SELECT table_name, table_collation FROM information_schema.tables "
                    "WHERE table_schema = DATABASE() AND table_collation NOT LIKE 'utf8mb4%%'")
                bad = c.fetchall()
                if bad:
                    r.add("FAIL", f"{len(bad)} tables are not utf8mb4", [b[0] for b in bad])
                else:
                    r.add("OK", "All existing tables are utf8mb4.")
        run()

    def migrations(self, r):
        r.section("4. MIGRATIONS")

        @safe(r, "migrations")
        def run():
            loader = MigrationLoader(connection)
            project_apps = [c.label for c in apps.get_app_configs() if str(c.path).startswith(str(settings.BASE_DIR)) and ".venv" not in str(c.path)]
            for label in project_apps:
                has = any(k[0] == label for k in loader.disk_migrations)
                r.add("OK" if has else "WARN", f"App '{label}' has migration files: {has}")
            changes = MigrationAutodetector(loader.project_state(), ProjectState.from_apps(apps)).changes(graph=loader.graph)
            if changes:
                r.add("FAIL", "Model changes without migrations in: " + ", ".join(changes) + ". Run makemigrations.")
            else:
                r.add("OK", "Models and migration files are in sync.")
            try:
                plan = MigrationExecutor(connection).migration_plan(loader.graph.leaf_nodes())
                r.add("INFO", f"Unapplied migrations: {len(plan)}")
            except Exception as exc:
                r.add("INFO", f"Could not read applied state ({type(exc).__name__}). Normal before the first migrate.")
            deps = defaultdict(set)
            for (app, _), mig in loader.disk_migrations.items():
                for dep_app, _n in mig.dependencies:
                    if dep_app != app and dep_app != "__setting__":
                        deps[app].add(dep_app)
            cyc = sorted({tuple(sorted((a, b))) for a in deps for b in deps[a] if a in deps.get(b, ())})
            r.add("WARN" if cyc else "OK", "App-level migration cycles: " + (", ".join("<->".join(c) for c in cyc) if cyc else "none") + ". Cycles are allowed only if migration-level graph is acyclic; test on a scratch DB.")
        run()

    def django_checks(self, r):
        r.section("5. DJANGO SYSTEM CHECKS (check --deploy)")

        @safe(r, "django checks")
        def run():
            buf = io.StringIO()
            try:
                call_command("check", "--deploy", stdout=buf, stderr=buf)
            except Exception as exc:
                buf.write(str(exc))
            lines = [re.sub(r"\x1b\[[0-9;]*m", "", ln).strip() for ln in buf.getvalue().splitlines() if re.search(r"\((\w+\.\w+)\)", ln) or "ERROR" in ln]
            if not lines:
                r.add("OK", "check --deploy reports no issues.")
            for ln in lines[:40]:
                level = "FAIL" if ("ERRORS" in ln or "Error" in ln) else "WARN"
                r.add(level, ln[:200])
        run()

    def model_structure(self, r):
        r.section("6. MODEL STRUCTURE")

        @safe(r, "model structure")
        def run():
            mine = [m for m in apps.get_models() if str(m.__module__).split(".")[0] in {c.name for c in apps.get_app_configs() if str(c.path).startswith(str(settings.BASE_DIR)) and ".venv" not in str(c.path)}]
            r.add("INFO", f"{len(mine)} project models.")
            floats, partial, long_unique, cascade_fin, no_str = [], [], [], [], []
            money_names = ("price", "cost", "amount", "total", "charge", "fee", "budget", "spent", "vat")
            fin_models = {"OrderItem", "Order", "Invoice", "Payment", "StockMovement", "SalesReturn", "ReturnItem"}
            for m in mine:
                for f in m._meta.get_fields():
                    if isinstance(f, models.FloatField):
                        floats.append(f"{m.__name__}.{f.name}")
                    if getattr(f, "unique", False) and isinstance(f, models.CharField) and f.max_length and f.max_length > 191:
                        long_unique.append(f"{m.__name__}.{f.name}")
                    if isinstance(f, models.ForeignKey) and f.remote_field.on_delete is models.CASCADE and m.__name__ in fin_models:
                        cascade_fin.append(f"{m.__name__}.{f.name}")
                    if isinstance(f, models.IntegerField) and not isinstance(f, models.DecimalField) and any(k in f.name for k in money_names):
                        floats.append(f"{m.__name__}.{f.name} (integer money field)")
                for c in m._meta.constraints:
                    if isinstance(c, models.UniqueConstraint) and (c.condition is not None):
                        partial.append(f"{m.__name__}.{c.name}")
                if not any(k in m.__dict__ for k in ("__str__",)) and not m._meta.abstract:
                    no_str.append(m.__name__)
            r.add("FAIL" if floats else "OK", "Float or integer money fields: " + (str(len(floats)) if floats else "none"), floats)
            if connection.vendor == "mysql" and partial:
                r.add("FAIL", "Conditional UniqueConstraints are NOT enforced on MariaDB/MySQL (Django W036). Use null+unique instead.", partial)
            else:
                r.add("OK" if not partial else "INFO", f"Conditional UniqueConstraints: {len(partial)}", partial)
            r.add("WARN" if long_unique else "OK", "Unique CharFields over 191 chars (index length risk): " + (str(len(long_unique)) if long_unique else "none"), long_unique)
            r.add("WARN" if cascade_fin else "OK", "CASCADE foreign keys on financial/stock models (deleting a parent deletes history): " + (str(len(cascade_fin)) if cascade_fin else "none"), cascade_fin)
            r.add("INFO", f"Models without __str__ (admin shows 'Model object (1)'): {len(no_str)}", no_str)
        run()

    def data_stock(self, r):
        r.section("7. DATA: STOCK")
        SL, SM = model("inventory.StockLevel"), model("inventory.StockMovement")
        Loc = model("inventory.Location")

        @safe(r, "stock")
        def run():
            if not (table_exists(SL) and table_exists(SM)):
                r.add("INFO", "Stock tables not created yet. Skipped.")
                return
            r.add("INFO", f"StockLevel rows: {SL.objects.count()} | StockMovement rows: {SM.objects.count()}")
            neg = SL.objects.filter(quantity__lt=0).values_list("pk", flat=True)
            r.add("FAIL" if neg else "OK", f"Negative stock rows: {len(neg)}", neg)
            led = {(v, l): q or 0 for v, l, q in SM.objects.values_list("variant", "location").annotate(q=Sum("quantity"))}
            lev = {(v, l): q for v, l, q in SL.objects.values_list("variant", "location", "quantity")}
            diff = [f"variant {k[0]}@loc {k[1]}: ledger {led.get(k, 0)} vs level {lev.get(k, 0)}" for k in set(led) | set(lev) if led.get(k, 0) != lev.get(k, 0)]
            r.add("FAIL" if diff else "OK", f"Cached stock differs from ledger in {len(diff)} places (assumes signed quantities).", diff)
            wrong = []
            for mt, sign in (("sale", -1), ("transfer_out", -1), ("damaged_write_off", -1), ("receipt", 1), ("opening", 1), ("transfer_in", 1), ("return_to_stock", 1)):
                q = SM.objects.filter(movement_type=mt)
                bad = q.filter(quantity__gt=0) if sign < 0 else q.filter(quantity__lt=0)
                if bad.exists():
                    wrong.append(f"{mt}: {bad.count()} rows with unexpected sign")
            r.add("WARN" if wrong else "OK", "Movement sign conventions: " + ("inconsistent" if wrong else "consistent"), wrong)
            no_ref = SM.objects.filter(movement_type="sale", order_item__isnull=True).values_list("pk", flat=True)
            r.add("WARN" if no_ref else "OK", f"Sale movements without an order item: {len(no_ref)}", no_ref)
            if Loc:
                today = timezone.localdate()
                exp = Loc.objects.filter(location_type="popup", is_active=True, event_end__lt=today).values_list("code", flat=True)
                r.add("WARN" if exp else "OK", f"Expired pop-up locations still active: {len(exp)} (needs the daily cron job)", exp)
                r.add("INFO", "Locations by type: " + str(dict(Loc.objects.values_list("location_type").annotate(c=Count("id")))))
        run()

    def data_sales(self, r):
        r.section("8. DATA: SALES, INVOICES, MONEY")
        Order, Item, Inv = model("sales.Order"), model("sales.OrderItem"), model("sales.Invoice")
        Pay, Ret = model("sales.Payment"), model("sales.ReturnItem")
        BS = model("core.BusinessSettings")

        @safe(r, "sales")
        def run():
            if not table_exists(Order):
                r.add("INFO", "Sales tables not created yet. Skipped.")
                return
            r.add("INFO", f"Orders: {Order.objects.count()} | Items: {Item.objects.count()} | Invoices: {Inv.objects.count()}")
            a_ok = b_ok = bad = 0
            bad_ids = []
            for o in Order.objects.all().iterator():
                base = o.subtotal_ex_vat + o.vat_total + o.delivery_charge + o.other_fees
                a = base - o.coupon_discount
                b = a - o.discount_total
                ma, mb = abs(a - o.grand_total) <= TOL, abs(b - o.grand_total) <= TOL
                a_ok += ma
                b_ok += mb
                if not (ma or mb):
                    bad += 1
                    bad_ids.append(o.pk)
            r.add("FAIL" if bad else ("INFO" if not Order.objects.exists() else "OK"), f"Orders whose grand_total fits neither formula: {bad}. "
                  f"Formula A (packaging excluded; no discount_total deducted) fits {a_ok}, formula B (also deducts discount_total) fits {b_ok}.", bad_ids)
            vat_bad = [i.pk for i in Item.objects.all().iterator() if abs((i.unit_price * i.quantity * i.vat_rate / 100) - i.vat_amount) > TOL * max(1, i.quantity)]
            r.add("WARN" if vat_bad else "OK", f"Items whose vat_amount differs from unit_price x qty x rate: {len(vat_bad)} (ignore if VAT is rounded per order)", vat_bad)
            below = Item.objects.filter(unit_price__lt=F("unit_cost")).exclude(approval_status__in=["pending", "approved", "not_approved"]).values_list("pk", flat=True)
            r.add("FAIL" if below else "OK", f"Below-cost items NOT marked for approval: {len(below)}", below)
            pend = Item.objects.filter(approval_status="pending").count()
            r.add("INFO", f"Pending below-cost approvals: {pend}")
            thr = BS.objects.first().high_discount_percent if table_exists(BS) and BS.objects.exists() else Decimal("40")
            hi = [i.pk for i in Item.objects.filter(list_price__gt=0, high_discount_flag=False).iterator() if i.unit_price < i.list_price * (1 - thr / 100)]
            r.add("WARN" if hi else "OK", f"Items discounted more than {thr}% but not flagged: {len(hi)}", hi)
            noitems = Order.objects.annotate(n=Count(rq(Item, "order"))).filter(n=0).values_list("pk", flat=True)
            r.add("WARN" if noitems else "OK", f"Orders without items: {len(noitems)}", noitems)
            if table_exists(Inv) and Inv.objects.exists():
                serials = list(Inv.objects.order_by("serial_number").values_list("serial_number", flat=True))
                gaps = sorted(set(range(serials[0], serials[-1] + 1)) - set(serials))
                r.add("FAIL" if gaps else "OK", f"Invoice serial gaps: {len(gaps)} (must be unbroken)", gaps)
                mism = []
                for i in Inv.objects.select_related("order").iterator():
                    o = i.order
                    if (i.grand_total - o.grand_total).copy_abs() > TOL or (i.vat_total - o.vat_total).copy_abs() > TOL:
                        mism.append(i.pk)
                r.add("FAIL" if mism else "OK", f"Invoices whose totals differ from their order: {len(mism)}", mism)
                nobin = Inv.objects.filter(business_bin="").values_list("pk", flat=True)
                r.add("WARN" if nobin else "OK", f"Invoices without a BIN: {len(nobin)}", nobin)
                r.add("INFO", f"Cancelled invoices: {Inv.objects.filter(is_cancelled=True).count()}")
                unbilled = Order.objects.filter(**{"status__in": ["confirmed", "dispatched", "completed"], rq(Inv, "order") + "__isnull": True}).values_list("pk", flat=True)
                r.add("WARN" if unbilled else "OK", f"Confirmed/completed orders without an invoice: {len(unbilled)}", unbilled)
            if table_exists(Ret) and Ret.objects.exists():
                over = []
                for item_id, sold, back in (
                    Item.objects.filter(**{rq(Ret, "order_item") + "__isnull": False}).annotate(back=Sum(rq(Ret, "order_item") + "__quantity")).values_list("pk", "quantity", "back")
                ):
                    if back and back > sold:
                        over.append(item_id)
                r.add("FAIL" if over else "OK", f"Order items returned more than sold: {len(over)}", over)
            if table_exists(Pay):
                paid = defaultdict(Decimal)
                for oid, amt in Pay.objects.filter(status="paid").values_list("order", "amount"):
                    paid[oid] += amt
                over = [o.pk for o in Order.objects.filter(pk__in=list(paid)).iterator() if paid[o.pk] > o.grand_total + TOL]
                r.add("WARN" if over else "OK", f"Orders paid more than grand_total: {len(over)}", over)
                dup = Pay.objects.exclude(bkash_trx_id="").values("bkash_trx_id").annotate(c=Count("id")).filter(c__gt=1).values_list("bkash_trx_id", flat=True)
                r.add("FAIL" if dup else "OK", f"Duplicate bKash transaction IDs: {len(dup)} (constraint may not be enforced on MariaDB)")
        run()

    def data_catalog(self, r):
        r.section("9. DATA: CATALOGUE AND MARKETING")
        P, V, Img = model("catalog.Product"), model("catalog.ProductVariant"), model("catalog.ProductImage")
        MS, Loc = model("catalog.MarketingSpend"), model("inventory.Location")

        @safe(r, "catalogue")
        def run():
            if not table_exists(P):
                r.add("INFO", "Catalogue tables not created yet. Skipped.")
                return
            r.add("INFO", f"Products: {P.objects.count()} | Variants: {V.objects.count()} | Images: {Img.objects.count()}")
            nov = P.objects.annotate(n=Count(rq(V, "product"))).filter(n=0).values_list("product_code", flat=True)
            r.add("WARN" if nov else "OK", f"Products with no variants: {len(nov)}", nov)
            noimg = P.objects.filter(is_published=True).annotate(n=Count(rq(Img, "product"))).filter(n=0).values_list("product_code", flat=True)
            r.add("WARN" if noimg else "OK", f"Published products with no image: {len(noimg)}", noimg)
            primary_groups = Img.objects.filter(is_primary=True).values(
                "product_id", "color_id"
            ).annotate(n=Count("id")).filter(n__gt=1)
            prim = []
            for group in primary_groups:
                product_code = P.objects.filter(pk=group["product_id"]).values_list("product_code", flat=True).first()
                prim.append(f"{product_code} color={group['color_id']}: {group['n']} primaries")
            r.add("FAIL" if prim else "OK", f"Product/color groups with more than one primary image: {len(prim)}", prim)
            r.add("WARN" if V.objects.filter(cost_price__gt=F("list_price")).exists() else "OK",
                  f"Variants with cost above list price: {V.objects.filter(cost_price__gt=F('list_price')).count()}")
            zero = V.objects.filter(Q(list_price__lte=0) | Q(cost_price__lte=0)).values_list("sku", flat=True)
            r.add("WARN" if zero else "OK", f"Variants with zero/negative price or cost: {len(zero)}", zero)
            pat = re.compile(r"^[A-Z0-9]+-[A-Z0-9]+-[A-Z0-9]+-[A-Z0-9]+$")
            badsku = [s for s in V.objects.values_list("sku", flat=True) if not pat.match(s or "")]
            r.add("WARN" if badsku else "OK", f"SKUs not in SUPPLIER-PRODUCT-SIZE-COLOR format: {len(badsku)}", badsku)
            drift = []
            for v in V.objects.select_related("product__supplier", "size", "color").iterator():
                try:
                    if v.build_sku() != v.sku:
                        drift.append(v.sku)
                except Exception:
                    break
            r.add("WARN" if drift else "OK", f"SKUs that no longer match their parts (codes edited after creation): {len(drift)}", drift)
            if table_exists(MS):
                sp = dict(MS.objects.filter(product__isnull=False).values_list("product").annotate(s=Sum("amount")))
                bad = [p.product_code for p in P.objects.all().iterator() if (sp.get(p.pk, Decimal("0")) - p.marketing_spent).copy_abs() > TOL]
                r.add("FAIL" if bad else "OK", f"Products whose marketing_spent differs from the spend log: {len(bad)}", bad)
                if Loc:
                    ls = dict(MS.objects.filter(location__isnull=False).values_list("location").annotate(s=Sum("amount")))
                    badl = [l.code for l in Loc.objects.all().iterator() if (ls.get(l.pk, Decimal("0")) - l.event_marketing_spent).copy_abs() > TOL]
                    r.add("FAIL" if badl else "OK", f"Locations whose event_marketing_spent differs from the log: {len(badl)}", badl)
                over = [p.product_code for p in P.objects.filter(marketing_spent__gt=F("marketing_budget"))]
                r.add("INFO", f"Products over marketing budget: {len(over)}", over)
        run()

    def data_crm_roles(self, r):
        r.section("10. DATA: CUSTOMERS AND ROLES")
        C, User = model("crm.Customer"), apps.get_model(settings.AUTH_USER_MODEL)
        Group = apps.get_model("auth", "Group")

        @safe(r, "crm and roles")
        def run():
            if table_exists(C):
                bad = [c.pk for c in C.objects.all().iterator() if not re.fullmatch(r"\+8801[3-9]\d{8}", c.mobile or "")]
                r.add("WARN" if bad else "OK", f"Customers whose mobile is not normalised to +8801XXXXXXXXX: {len(bad)}", bad)
            if table_exists(User):
                roles = dict(User.objects.values_list("role").annotate(c=Count("id")))
                r.add("INFO", f"Users by role: {roles}")
                su = User.objects.filter(is_superuser=True).count()
                r.add("WARN" if su > 1 else "OK", f"Superusers (treated as Owner): {su}")
                owners = User.objects.filter(role="owner", is_active=True).count()
                r.add("FAIL" if owners == 0 and su == 0 else "OK", f"Active owners: {owners}")
                staff_nogrp = User.objects.filter(is_staff=True, is_superuser=False, groups__isnull=True).values_list("pk", flat=True)
                r.add("FAIL" if staff_nogrp else "OK", f"Staff users with no role group (setup_roles/signal not applied?): {len(staff_nogrp)}", staff_nogrp)
                dflt = User.objects.filter(is_active=True, role="store_staff", is_staff=True).count()
                r.add("INFO", f"Active Store Staff: {dflt}")
                noemail = User.objects.filter(role="owner", email="").count()
                r.add("WARN" if noemail else "OK", f"Owner accounts without an email: {noemail}")
            names = list(Group.objects.values_list("name", flat=True))
            r.add("INFO", f"Groups: {names}")
            if not names:
                r.add("WARN", "No groups exist. Run: python manage.py setup_roles")
        run()

    PATTERNS = [
        ("FAIL", r"\bDEBUG\s*=\s*True\b", "DEBUG hard-coded True"),
        ("FAIL", r"(SECRET_KEY|PASSWORD|TOKEN|API_KEY|APP_SECRET)\s*=\s*['\"][^'\"]{6,}['\"]", "possible hard-coded secret (value not shown)"),
        ("FAIL", r"\.raw\(|\.extra\(|cursor\.execute\(.*(%s|\+|f['\"])", "raw SQL; check for string-built queries"),
        ("FAIL", r"\beval\(|\bexec\(|pickle\.loads|yaml\.load\(", "dangerous deserialisation or eval"),
        ("WARN", r"csrf_exempt", "csrf_exempt used"),
        ("WARN", r"mark_safe\(|\|\s*safe\b", "output marked safe (XSS risk if user text)"),
        ("WARN", r"ALLOWED_HOSTS\s*=\s*\[\s*['\"]\*['\"]", "ALLOWED_HOSTS wildcard"),
        ("WARN", r"StockLevel\.objects\.(filter|get|select_for_update)\(.*\)\.(update|delete)\(|StockLevel\([^)]*\)\.save\(", "StockLevel changed outside the stock service?"),
        ("WARN", r"StockMovement\.objects\.(filter|all)\(.*\)\.(update|delete)\(|StockMovement\.objects\.bulk_(create|update)", "ledger bypass (update/delete/bulk on StockMovement)"),
        ("WARN", r"\.objects\.filter\([^)]*\)\.update\(.*(marketing_spent|grand_total|quantity)", "QuerySet.update on denormalised/financial fields"),
        ("WARN", r"float\(", "float() used (money should be Decimal)"),
        ("INFO", r"\bTODO\b|\bFIXME\b", "TODO/FIXME"),
    ]
    SKIP_DIRS = {".venv", "venv", "env", "node_modules", ".git", "__pycache__", "staticfiles", "static_collected", "media", "site-packages"}

    def code_scan(self, r):
        r.section("11. STATIC CODE SCAN (file:line only, no code or values printed)")

        @safe(r, "code scan")
        def run():
            base = str(settings.BASE_DIR)
            hits = defaultdict(list)
            atomic_files, view_files = [], []
            for root, dirs, files in os.walk(base):
                dirs[:] = [d for d in dirs if d not in self.SKIP_DIRS]
                for fn in files:
                    if not fn.endswith((".py", ".html")) or fn in ("audit_project.py", "dump_models.py"):
                        continue
                    path = os.path.join(root, fn)
                    rel = os.path.relpath(path, base)
                    try:
                        with open(path, encoding="utf-8", errors="ignore") as fh:
                            src = fh.read()
                    except OSError:
                        continue
                    if fn.endswith(".py") and "migrations" not in rel:
                        if "transaction.atomic" in src:
                            atomic_files.append(rel)
                        if fn in ("views.py", "api.py", "admin.py"):
                            view_files.append((rel, src))
                    for i, line in enumerate(src.splitlines(), 1):
                        for level, pat, label in self.PATTERNS:
                            if "migrations" in rel and level != "FAIL":
                                continue
                            if re.search(pat, line):
                                hits[(level, label)].append(f"{rel}:{i}")
            for (level, label), locs in sorted(hits.items(), key=lambda k: LEVELS.index(k[0][0])):
                r.add(level, f"{label}: {len(locs)} hit(s)", locs)
            if not hits:
                r.add("OK", "No risky patterns found.")
            r.add("INFO", "Files using transaction.atomic: " + (", ".join(atomic_files) or "none"))
            for rel, src in view_files:
                if rel.endswith("views.py") and "login_required" not in src and "LoginRequiredMixin" not in src and "permission_required" not in src and "def " in src:
                    r.add("WARN", f"{rel}: no login/permission decorator or mixin found. Confirm every view is protected.")
            gi = os.path.join(base, ".gitignore")
            ignore = open(gi, encoding="utf-8").read() if os.path.exists(gi) else ""
            r.add("OK" if ignore else "FAIL", ".gitignore exists" if ignore else ".gitignore is missing")
            for need in (".env", "*.sqlite3", "media/", ".venv", "__pycache__"):
                if ignore and need.strip("*/") not in ignore:
                    r.add("WARN", f".gitignore does not mention {need}")
            for fname in (".env", "db.sqlite3", "models_report.txt"):
                if os.path.exists(os.path.join(base, fname)):
                    r.add("INFO", f"{fname} exists in project folder (make sure it is not committed).")
            try:
                tracked = subprocess.run(["git", "ls-files"], cwd=base, capture_output=True, text=True, timeout=15).stdout.splitlines()
                risky = [t for t in tracked if re.search(r"(^|/)\.env|\.sqlite3$|id_rsa|\.pem$|secrets?\.", t)]
                r.add("FAIL" if risky else "OK", f"Sensitive files tracked by git: {len(risky)}", risky)
                nomig = [a for a in ("core", "accounts", "catalog", "inventory", "sales", "crm")
                         if not any(t.startswith(f"{a}/migrations/0") for t in tracked)]
                if tracked:
                    r.add("WARN" if nomig else "OK", "Apps whose migrations are not committed: " + (", ".join(nomig) or "none"))
            except Exception:
                r.add("INFO", "git not available; repo hygiene via git skipped.")
            req = os.path.join(base, "requirements.txt")
            if os.path.exists(req):
                txt = open(req, encoding="utf-8", errors="ignore").read()
                unpinned = [ln for ln in txt.splitlines() if ln.strip() and not ln.startswith("#") and "==" not in ln]
                r.add("WARN" if unpinned else "OK", f"Unpinned requirements: {len(unpinned)}", unpinned)
            else:
                r.add("WARN", "requirements.txt not found (cPanel deploy needs it).")
        run()