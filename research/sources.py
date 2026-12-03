"""The ONLY place that knows other apps' model and field names.

Person B (assessments, safety) and Person C (exercises) own those models. If their
real names differ from SOURCES below, edit this dict, nothing else. Run
`python manage.py research_contract_check` to see what matches.
Missing models/fields never crash the dashboard: that section is just reported as unavailable.
"""
from django.apps import apps

SOURCES = {
    "checkin": dict(app="tracking", model="CheckIn", user="user", when="date"),
    "assessment": dict(app="assessments", model="Assessment", user="user",
                       kind="kind", score="score", when="created_at"),
    "session": dict(app="exercises", model="ExerciseSession", user="user",
                    exercise="exercise", before="mood_before", after="mood_after", when="created_at"),
    "event": dict(app="safety", model="SafetyEvent", user="user",
                  trigger="trigger_type", when="created_at"),
}

# Values written by the demo seeder for Assessment.kind (the dashboard accepts any "phq…"/"gad…").
SEED_KIND = {"phq": "PHQ9", "gad": "GAD7"}


class Source:
    def __init__(self, name, model, cfg):
        self.name, self.model, self.cfg = name, model, cfg

    def rows(self, user_ids, *keys, **extra_filters):
        """values_list of canonical keys for these users. Only the columns asked for are read."""
        cfg = self.cfg
        fields = [cfg[k] for k in keys]
        qs = self.model._default_manager.filter(**{f"{cfg['user']}__in": list(user_ids)}, **extra_filters)
        return list(qs.values_list(*fields))

    def field(self, key):
        return self.model._meta.get_field(self.cfg[key])


def _problem(name):
    cfg = SOURCES[name]
    try:
        model = apps.get_model(cfg["app"], cfg["model"])
    except LookupError:
        return None, f"{cfg['app']}.{cfg['model']} does not exist yet"
    missing = []
    for key, fname in cfg.items():
        if key in ("app", "model"):
            continue
        try:
            model._meta.get_field(fname)
        except Exception:
            missing.append(fname)
    if missing:
        return None, f"{cfg['app']}.{cfg['model']} has no field(s): {', '.join(missing)}"
    return model, None


def source(name):
    model, problem = _problem(name)
    return Source(name, model, SOURCES[name]) if model else None


def problems(names=("assessment", "session", "event")):
    out = []
    for n in names:
        _, p = _problem(n)
        if p:
            out.append(p)
    return out


def create_row(name, user, **vals):
    """Create one row from canonical keys (kind, score, exercise, before, after, trigger, when).

    Timestamps use auto_now_add in most models and ignore what is passed, so `when` is
    forced with an update afterwards.
    """
    src = source(name)
    cfg = src.cfg
    obj = src.model.objects.create(**{cfg["user"]: user}, **{cfg[k]: v for k, v in vals.items()})
    if "when" in vals:
        src.model.objects.filter(pk=obj.pk).update(**{cfg["when"]: vals["when"]})
    return obj
