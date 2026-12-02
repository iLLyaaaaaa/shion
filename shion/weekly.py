"""Weekly counters, report data and configurable titles (no GUI)."""
from datetime import date, datetime, timedelta
import json
from pathlib import Path
import re
from shion.limits import number

from shion.usage import FIELDS, SYNTHETIC, Pricing, model_tokens

ROOT = Path(__file__).resolve().parents[1]
COUNTERS = ('tasks', 'seconds', 'approvals', 'denials', 'pats')  # old saves may still carry 'snacks'; it is ignored
MODEL_FAMILY = r'opus|sonnet|haiku|fable|mythos'
MODEL_VERSION = r'[0-9]{1,2}(?:-[0-9]{1,2})?'


def clean_stats(raw):
    result = {}
    if not isinstance(raw, dict):
        return result
    for day, values in raw.items():
        try:
            date.fromisoformat(day)
        except (TypeError, ValueError):
            continue
        if isinstance(values, dict):
            result[day] = {k: v for k in COUNTERS if type(v := values.get(k)) is int and v >= 0}
            if number(values.get('seven_day_peak')):
                result[day]['seven_day_peak'] = values['seven_day_peak']
    return dict(sorted(result.items())[-56:])


def count(stats, now, key, value=1):
    day = str(now.date())
    stats.setdefault(day, {})[key] = stats.get(day, {}).get(key, 0) + value
    cutoff = str(now.date() - timedelta(days=55))
    for old in list(stats):
        if old < cutoff:
            del stats[old]


class WorkTimer:
    def __init__(self):
        self.starts = {}

    def event(self, kind, session, now, stats):
        if kind == 'prompt' and session:
            self.starts[session] = now
        elif kind == 'stop':
            count(stats, now, 'tasks')
            start = self.starts.pop(session, None)
            if start is not None:
                count(stats, now, 'seconds', min(7200, max(0, int((now - start).total_seconds()))))
        elif kind in ('work_stopped', 'pause_timeout', 'session_end'):
            self.starts.pop(session, None)


def week_start(today):
    return today - timedelta(days=today.weekday())


# Used when the editable title table is missing, broken or has no catch-all rule.
FALLBACK_TITLE = {
    'name': {'zh': '勤劳搭档', 'en': 'Steady Partner', 'ja': '働き者の相棒'},
    'comment': {'zh': '这周也一起走过来了，辛苦啦！', 'en': 'We made it through another week. Good work!',
                'ja': '今週も一緒に乗り越えたね。お疲れさま！'},
    'sprite': 'done',
}


def _title(item, lang):
    name, comment = item['name'], item['comment']
    result = {'name': name.get(lang, name['en']), 'comment': comment.get(lang, comment['en']), 'sprite': item['sprite']}
    if not all(isinstance(v, str) for v in result.values()):
        raise ValueError('Invalid weekly title')
    return result


def title_for(metrics, lang, rules=None):
    try:
        rules = rules if rules is not None else json.loads(
            (ROOT / 'assets/weekly_titles.json').read_text(encoding='utf-8'))
        for item in sorted(rules, key=lambda r: r['priority']):
            conditions = item.get('all', [])
            def matches(c):
                # A missing metric (for example usage when statistics are off) never matches.
                if c['field'] not in metrics:
                    return False
                value = metrics[c['field']]
                return value >= c.get('min', 0) and value <= c.get('max', float('inf'))
            if all(matches(c) for c in conditions) and (not item.get('any') or any(matches(c) for c in item['any'])):
                return _title(item, lang)
    except Exception:
        pass  # An edited title table must never break the weekly report.
    return _title(FALLBACK_TITLE, lang)


def model_label(model):
    base = re.sub(r'-(?:[0-9]{8}|latest)$', '', model)
    if match := re.fullmatch(rf'claude-({MODEL_FAMILY})-({MODEL_VERSION})', base):
        family, version = match.groups()
    elif match := re.fullmatch(rf'claude-({MODEL_VERSION})-({MODEL_FAMILY})', base):
        version, family = match.groups()
    else:
        return None
    return f"{family.capitalize()} {version.replace('-', '.')}"


def model_breakdown(models):
    ranked = sorted((m for name, m in models.items() if name is not None),
                    key=lambda m: (-m['tokens'], m['name']))
    shown, rest = ranked[:3], ranked[3:]
    if None in models:
        rest.append(models[None])
    if rest:
        shown.append({'name': None, 'tokens': sum(m['tokens'] for m in rest),
                      'price': sum(m['price'] for m in rest)})
    return shown


def report(start, stats, usage, lang='zh', enabled=True, pricing=None, today=None):
    # today=None means a finished week (previews, tests of completed weeks).
    days = [str(start + timedelta(days=i)) for i in range(7)]
    elapsed = 7 if today is None else max(0, min(7, (today - start).days))
    ongoing = today is not None and today <= start + timedelta(days=6)
    totals = {k: sum(stats.get(day, {}).get(k, 0) for day in days) for k in COUNTERS}
    selected = {d: usage.get('days', {}).get(d, {}) for d in days} if enabled else {}
    daily = []
    output = 0
    models = {}
    pricing = pricing or Pricing()
    partial = False
    for day in days:
        day_tokens = 0
        for model, tiers in selected.get(day, {}).items():
            if model == SYNTHETIC:
                continue
            tokens = model_tokens(tiers)
            if not tokens:
                continue
            day_tokens += tokens
            output += sum(c.get('out', 0) for c in tiers.values())
            name = model_label(model)
            entry = models.setdefault(name, {'name': name, 'tokens': 0, 'price': 0.0})
            cost, unpriced = pricing.estimate_model(model, tiers)
            entry['tokens'] += tokens
            entry['price'] += cost
            partial |= unpriced
        daily.append(day_tokens)
    activity = {d: usage.get('activity', {}).get(d) for d in days}
    minutes = [m for m in activity.values() if type(m) is int and 0 <= m < 1440]
    latest = max(minutes) if minutes else None
    has_stats = any(totals[k] for k in COUNTERS)
    days_elapsed = min(7, elapsed + 1) if ongoing else 7
    if enabled:
        totals['usage_days'] = sum(v > 0 for v in daily)
    totals.update(total_tokens=sum(daily), output_tokens=output,
                  nights=sum(m >= 1200 for m in minutes),
                  approvals_denials_pats=totals['approvals'] + totals['denials'] + totals['pats'])
    price = sum((m['price'] for m in models.values()), 0.0)
    peaks = [stats.get(day, {}).get('seven_day_peak') for day in days]
    peaks = [v for v in peaks if number(v)]
    if peaks:
        totals['seven_day_peak'] = max(peaks)
        totals['quota'] = max(peaks)
    shown = daily if enabled else [stats.get(d, {}).get('tasks', 0) for d in days]
    # The busiest day is picked from past days plus today (never future days); the card
    # and the highlighted bar both use this one value.
    past = shown[:days_elapsed]
    peak_day = past.index(max(past)) if past and max(past) > 0 else None
    return {'start': str(start), 'end': str(start + timedelta(days=6)), 'totals': totals,
            'daily': shown, 'future': [i > elapsed for i in range(7)] if ongoing else [False] * 7,
            'peak_day': peak_day, 'ongoing': ongoing,
            'day_n': elapsed + 1 if ongoing else None, 'has_stats': has_stats,
            'days_elapsed': days_elapsed,
            'active_days': totals.get('usage_days'),
            'daily_avg': sum(daily) / days_elapsed if enabled else None,
            'latest': f'{(latest + 300) // 60 % 24:02}:{(latest + 300) % 60:02}' if latest is not None else None,
            'title': None if ongoing else title_for(totals, lang), 'price': price, 'partial': partial,
            'models': model_breakdown(models), 'enabled': enabled, 'lang': lang}


def preview(lang='zh', enabled=True):
    start = date(2026, 10, 19)
    stats = {str(start + timedelta(days=i)): dict(tasks=i + 1, seconds=3500 + i * 500,
              approvals=4, denials=1, pats=3) for i in range(7)}
    stats[str(start)]['seven_day_peak'] = 72
    shares = {'claude-opus-5-5': 45, 'claude-fable-5-2': 30, 'claude-sonnet-5-5': 15, 'claude-haiku-4-5': 10}
    days = {}
    for i in range(7):
        counts = (25000, 90000 + i * 20000, 40000, 5000, 2000000 + i * 100000)
        days[str(start + timedelta(days=i))] = {
            model: {'0': {key: value * share // 100 for key, value in zip(FIELDS, counts)}}
            for model, share in shares.items()
        }
    usage = {'days': days, 'activity': {str(start): 1301, str(start + timedelta(days=1)): 1250}}
    return report(start, stats, usage, lang, enabled)
