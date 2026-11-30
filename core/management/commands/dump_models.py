"""Write models_report.txt: every project model's structure (no data, nothing private)."""
import inspect

import django
from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand

SKIP_USER_FIELDS = {
    "password", "last_login", "is_superuser", "username", "first_name", "last_name",
    "email", "is_staff", "is_active", "date_joined", "groups", "user_permissions",
}


def describe_field(f):
    bits = [type(f).__name__]
    if f.is_relation and f.related_model is not None:
        bits.append(f"-> {f.related_model._meta.label}")
        on_delete = getattr(f.remote_field, "on_delete", None)
        if on_delete:
            bits.append(f"on_delete={on_delete.__name__}")
    for attr in ("max_length", "max_digits", "decimal_places"):
        if getattr(f, attr, None):
            bits.append(f"{attr}={getattr(f, attr)}")
    if f.null:
        bits.append("null")
    if f.blank:
        bits.append("blank")
    if f.unique and not f.primary_key:
        bits.append("unique")
    if not f.editable:
        bits.append("not-editable")
    if f.has_default():
        bits.append(f"default={getattr(f.default, '__name__', repr(f.default))}")
    if f.choices:
        bits.append("choices=" + "/".join(str(c[0]) for c in f.choices))
    return f"  {f.name}: " + ", ".join(bits)


class Command(BaseCommand):
    help = "Write models_report.txt describing every project model (structure only, no data)."

    def add_arguments(self, parser):
        parser.add_argument("--out", default="models_report.txt")

    def handle(self, *args, **options):
        user_label = settings.AUTH_USER_MODEL.lower()
        lines = [
            f"Django {django.get_version()} | AUTH_USER_MODEL={settings.AUTH_USER_MODEL}",
            "Project apps: " + ", ".join(a.name for a in apps.get_app_configs() if not a.name.startswith("django.")),
        ]
        count = 0
        for app in apps.get_app_configs():
            if app.name.startswith("django."):
                continue
            for model in app.get_models():
                count += 1
                meta = model._meta
                lines.append(f"\n## {meta.label}")
                for f in list(meta.local_fields) + list(meta.local_many_to_many):
                    if meta.label_lower == user_label and f.name in SKIP_USER_FIELDS:
                        continue
                    lines.append(describe_field(f))
                lines += [f"  constraint: {c!r}" for c in meta.constraints]
                lines += [f"  index: {i!r}" for i in meta.indexes]
                if meta.unique_together:
                    lines.append(f"  unique_together: {meta.unique_together}")
                own = sorted(
                    n for n, v in vars(model).items()
                    if not n.startswith("_")
                    and (inspect.isfunction(v) or isinstance(v, (property, classmethod, staticmethod)))
                )
                if own:
                    lines.append("  methods/properties: " + ", ".join(own))
        with open(options["out"], "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        self.stdout.write(self.style.SUCCESS(f"Wrote {options['out']} ({count} models)"))