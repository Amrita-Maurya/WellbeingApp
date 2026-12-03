"""Everything that belongs to one user, discovered automatically.

user_owned_relations() finds every model with a foreign key to the user (check-ins,
assessments, exercise sessions, safety events, anything added later), so the data
download and the "nothing remains after deletion" test cover new models without
edits. Only apps that hold user content are considered.
"""
import json
from datetime import date

from django.contrib.auth import get_user_model
from django.core.serializers.json import DjangoJSONEncoder
from django.utils import timezone

# Framework apps whose user links are not "user content".
FRAMEWORK_APPS = {"admin", "auth", "contenttypes", "sessions", "messages"}


def user_owned_relations():
    """Reverse one-to-many / one-to-one relations from User to project models."""
    User = get_user_model()
    return [
        rel
        for rel in User._meta.related_objects
        if (rel.one_to_many or rel.one_to_one)
        and rel.related_model._meta.app_label not in FRAMEWORK_APPS
    ]


def _row(obj, user_field_name):
    data = {}
    for field in obj._meta.concrete_fields:
        if field.name == user_field_name:
            continue  # it is the user's own export; no need to repeat the link
        data[field.name] = field.value_from_object(obj)
    return data


def build_export(user):
    """Dict of the user's own data only. Every query is filtered by `user`."""
    export = {
        "exported_at": timezone.now(),
        "account": {
            "username": user.get_username(),
            "email": user.email,
            "date_joined": user.date_joined,
            "is_adult_confirmed": user.is_adult_confirmed,
        },
    }
    for rel in user_owned_relations():
        model = rel.related_model
        rows = model._default_manager.filter(**{rel.field.name: user}).order_by("pk")
        key = f"{model._meta.app_label}.{model._meta.model_name}"
        export[key] = [_row(obj, rel.field.name) for obj in rows]
    return export


def export_json(user):
    return json.dumps(build_export(user), cls=DjangoJSONEncoder, indent=2, ensure_ascii=False)


def export_filename():
    return f"wellbeing-data-{date.today().isoformat()}.json"
