"""Read private training receipts and publish aggregate results only."""
import json, os, subprocess, hashlib
from datetime import datetime, timedelta, timezone
from urllib.parse import quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

TITLE = 'XC training updates'
PROVIDER = '//iam.googleapis.com/projects/674737654808/locations/global/workloadIdentityPools/wn3pg-reports/providers/github'
BUCKET = 'wn3-forecast-518402-ridgecast-wn3'


def request(url, token=None, data=None):
    headers = {'Content-Type':'application/json'}
    if token:
        headers['Authorization'] = 'Bearer '+token
    with urlopen(Request(url, json.dumps(data).encode() if data else None, headers), timeout=25) as r:
        return json.load(r)


def reader():
    oidc = request(os.environ['ACTIONS_ID_TOKEN_REQUEST_URL']+'&audience='+quote('https:'+PROVIDER,safe=''),
                   os.environ['ACTIONS_ID_TOKEN_REQUEST_TOKEN'])['value']
    token = request('https://sts.googleapis.com/v1/token', data=dict(
        audience=PROVIDER, subjectToken=oidc, subjectTokenType='urn:ietf:params:oauth:token-type:jwt',
        grantType='urn:ietf:params:oauth:grant-type:token-exchange',
        requestedTokenType='urn:ietf:params:oauth:token-type:access_token',
        scope='https://www.googleapis.com/auth/devstorage.read_only'))['access_token']
    def get(path):
        try:
            return request('https://storage.googleapis.com/storage/v1/b/'+BUCKET+'/o/'+quote('wn3pg/'+path,safe='')+'?alt=media',token)
        except HTTPError as e:
            if e.code!=404:
                raise
    return get


HRRR = {'knn0':'Route KNN D+0','knn1':'Standard KNN D+1',
        'launch0':'Launch D+0','launch1':'Launch D+1'}


def summary(state):
    r = state['receipt']
    latest = r.get("latest_training_flight","Unavailable in older report") or "None beyond baseline"
    scored = max((c.get(k) or "" for c in r.get("comparisons",{}).values()
                  for k in ("latest_preliminary","latest_paired")),default="") or "—"
    lines = [f"### {state['run']} · {r['decision']}",
             f"- Latest recorded flight date used in this training build (Pacific): **{latest}**",
             f"- Latest training date including no-flight days: {max(r.get('dates',[]),default='—')}",
             f"- Latest paired forecast date scored: {scored}",
             f"- Training rows beyond baseline: {int(r['count'])}",
             "- Promoted leads: "+(', '.join('D+'+str(int(i)) for i in r.get('promoted',[])) or 'none'),
             '', 'Preliminary scores start at two days and may change with late uploads. Only finalized days count toward promotion.',
             '', '| Lead | Preliminary days | Final days | Decision | Reason |','|---|---:|---:|---|---|']
    details = []
    for lead, slot in sorted(state['leads'].items()):
        c = r.get('comparisons',{}).get(lead,{})
        groups = c.get('groups',{})
        days = sum(g['covered']['base']['days'] for g in groups.values())
        early = sum(g['covered']['base']['days'] for g in c.get('preliminary',{}).values())
        reason = c.get('reason','Collecting evidence' if slot.get('candidate') else 'No challenger')
        lines.append(f"| D+{int(lead)} | {early} | {days} | {c.get('decision','—')} | {reason} |")
        for field,km,status in [('preliminary',100,'Preliminary'),('groups',100,'Final'),('long_flights',120,'Final')]:
            for g in c.get(field,{}).values():
                for side in ('base','candidate'):
                    m = g['covered'][side]
                    def score(route):
                        v=m[route]
                        return f"{v['hits']}/{v['events']} ({v['false_alerts']})"
                    details.append(f"| D+{lead} | {status} | {km} | {side} | {score('triangle')} | {score('free')} |")
                    if km==100:
                        accuracy = '—' if m['route_accuracy'] is None else f"{m['route_accuracy']:.0%}"
                        mae = '—' if m['launch_mae'] is None else f"{m['launch_mae']:.1f}"
                        details[-1]+=f" {accuracy} | {mae} |"
    if details:
        lines+=['','Hits/events (false alerts). Base is the incumbent.','',
                '| Lead | Status | km | Model | Triangle | One way | Route accuracy | Launch MAE, min |',
                '|---|---|---|---|---|---|---|---|',*details]
    if 'weekly_metrics' in r:
        lines+=['','### Weekly KNN comparison',
                'Each date compares the then-current weekly build with the forecast actually served. These results are monitoring only.']
        if not r['weekly_metrics']:
            lines.append('Waiting for eligible paired forecasts.')
        else:
            lines+=['','| Lead | Status | Days | Model | XC60 average precision | Triangle 100 km hits/events (false alerts) | One way 100 km hits/events (false alerts) |',
                    '|---|---|---:|---|---|---|---|']
        for lead,phases in sorted(r['weekly_metrics'].items()):
            for phase,models in phases.items():
                for name,m in models.items():
                    ap='—' if m['xc60_ap'] is None else f"{m['xc60_ap']:.3f}"
                    counts=[f"{v['hits']}/{v['events']} ({v['false_alerts']})" for v in (m['triangle'],m['free'])]
                    lines.append(f"| D+{int(lead)} | {phase} | {int(m['days'])} | {name} | {ap} | {counts[0]} | {counts[1]} |")
    if r.get('regional'):
        lines+=['','### Regional XC trial · monitoring only',
                'Average precision for 60 XContest points on finalized dates. The hybrid averages the raw WN3 score with regional KNN. No automatic promotions.',
                '', '| Lead | Training dates | Build | Paired dates | Events | Served | WN3 raw | Regional | Hybrid |',
                '|---|---:|---|---:|---:|---:|---:|---:|---:|']
        for lead,m in sorted(r['regional'].items()):
            values=['—' if m[k] is None else f"{float(m[k]):.3f}" for k in ('public','raw','regional','hybrid')]
            status='Ready' if m['ready'] else 'Collecting'
            lines.append(f"| D+{int(lead)} | {int(m['training'])} | {status} | {int(m['days'])} | {int(m['events'])} | "+' | '.join(values)+' |')
    if r.get('route_trial'):
        lines+=['','#### Private HRRR neighbor trial',
                'Results use finalized, published 12 UTC pairs. Availability includes pending flight dates.',
                'Counts in the Excellent column are XC60 hits / all alerts. Triangle columns show hits / events.',
                '', '| Lead | Available | Paired | XC60 days | Model | AP | Excellent | 100 km △ | 120 km △ |',
                '|---|---:|---:|---:|---|---:|---:|---:|---:|']
        names={'control':'Previous model' if r.get('route_live') else 'Displayed','route_30':'Route 30','enhanced_30':'Route + lapse 30','plain_30':'Standard 30'}
        for lead,t in sorted(r['route_trial'].items()):
            for key,name in names.items():
                m=t['scores'][key]
                ap='—' if m['ap'] is None else f"{float(m['ap']):.3f}"
                lines.append(f"| D+{int(lead)} | {t['available']}/{t['eligible']} | {t['days']} | {t['events']} | {name} | {ap} | "
                             f"{m['hits']}/{m['alerts']} | {m['triangle100']}/{t['triangle100']} | {m['triangle120']}/{t['triangle120']} |")
        if r.get('route_live'):
            for lead,name in [('0','Route 30'),('1','Standard 30')]:
                guard=r.get('route_guard',{}).get(lead,{})
                status='Rolled back to previous model' if guard.get('blocked') else f'{name} configured'
                lines.append(f"\nD+{lead} {status}. Consecutive losing reviews {int(guard.get('losses',0))}.")
        ready=[f'D+{int(k)}' for k,t in r['route_trial'].items() if t['review']]
        lines.append('\n'+('Minimum sample met for '+', '.join(ready) if ready else 'Collecting evidence')+
                     '. No automatic promotion from this trial.')
    if r.get('hrrr'):
        lines += ['', '#### HRRR automatic learning',
                  'The headline decision covers WN3. Each HRRR row has its own decision. '
                  'Weekly builds can include newer dates than the frozen challenger.',
                  'Higher average precision (AP) and lower launch error (MAE) are better.',
                  '', '| Model | New rows beyond baseline | Latest flight | Paired / eligible | Current → trial | Decision |',
                  '|---|---:|---|---:|---|---|']
        for name,label in HRRR.items():
            item = r['hrrr'].get(name,{})
            t = item.get('trial',{})
            metric = 'AP' if name.startswith('knn') else 'MAE min'
            score = (f"{t['current']:.3f} → {t['challenger']:.3f} {metric}"
                     if 'current' in t else '—')
            decision = item.get('decision','unavailable')
            if decision == 'collecting' and not item.get('pending'):
                decision = 'waiting for training data'
            lines.append(f"| {label} | {item.get('count',0)} | {item.get('flight') or '—'} | "
                         f"{t.get('days',0)}/{t.get('eligible',0)} | {score} | {decision} |")
            prior = item.get('prior',{})
            if item.get('decision') == 'rollback':
                lines[-1] = lines[-1].replace('rollback |', f"rollback ({prior['current']:.3f} → {prior['challenger']:.3f}) |")
    if r.get('hrrr_error'):
        lines.append('HRRR weekly update failed. Check Cloud Run logs.')
    if r.get('route_error'):
        lines.append('Private HRRR neighbor trial unavailable. Check the frozen model and Cloud Run logs.')
    if r.get('regional_error'):
        lines.append('Regional trial unavailable. Check Cloud Run logs.')
    if r.get('weekly_error'):
        lines.append('Weekly KNN comparison unavailable. Check private training records.')
    return '\n'.join(lines)


def events(state, now, get, seen):
    run=state['run']
    if run not in seen:
        yield run,summary(state)
    local=now.astimezone(ZoneInfo('America/Los_Angeles'))
    sunday=local.date()-timedelta(days=local.isoweekday()%7)
    if local.date()!=sunday or local.hour>=7:
        if not run.endswith(str(sunday)):
            yield 'late-'+str(sunday),f'⚠️ No completed training receipt for {sunday}. Check Cloud Run for a delay or failure.'
    if state.get('paused'):
        yield 'paused-'+run,'⚠️ Automatic releases paused. Check rollback history.'
    pending={}
    for lead,slot in state['leads'].items():
        if slot.get('active'):
            key='live-'+lead+'-'+hashlib.sha256(slot['active'].encode()).hexdigest()[:16]
            if key not in seen:
                pending[lead]=key
    short_pending = {}
    for name,label in HRRR.items():
        slot = state.get('hrrr',{}).get(name,{})
        if 'active' in slot:
            key = 'hrrr-'+name+'-'+hashlib.sha256(slot['active_at'].encode()).hexdigest()[:16]
            if key not in seen:
                short_pending[name] = key
    cycle=now.replace(hour=now.hour//6*6,minute=0,second=0,microsecond=0)
    for i in range(8):
        if not pending and not short_pending:
            break
        init=cycle-timedelta(hours=i*6)
        root=f'daily/v2/{init.date()}/'+('' if init.hour==12 else f'{init.hour:02d}Z/')
        published=get(root+'published.json')
        if not published:
            continue
        if init.hour == 12:
            for name in list(short_pending):
                slot = state['hrrr'][name]
                row = get(root+'d'+name[-1]+'.json') or {}
                audit = row.get('hrrr',{}).get('models',{}).get(name[:-1],{})
                if (init > datetime.fromisoformat(slot['active_at']) and
                        row.get('target') in published and audit.get('served') == slot['active']):
                    yield short_pending.pop(name),f"✅ {HRRR[name]} confirmed in published forecast for {row['target']}."
        for lead in list(pending):
            row=get(root+'d'+str(int(lead))+'.json') or {}
            if row.get('target') in published and row.get('served')==state['leads'][lead]['active']:
                yield pending.pop(lead),f'✅ D+{lead} confirmed in published forecast for {row["target"]} ({init:%Y-%m-%d %HZ}).'


def gh(*args):
    return subprocess.check_output(['gh',*args],text=True).strip()


def main():
    issues=json.loads(gh('issue','list','--author','cjessett','--limit','100','--json','number,title'))
    issue=next((str(x['number']) for x in issues if x['title']==TITLE),None)
    if not issue:
        if os.environ['GITHUB_EVENT_NAME']=='workflow_dispatch':
            raise RuntimeError('Create the XC training updates issue first')
        print('Waiting for owner opt-in')
        return
    comments=gh('api','--paginate',f'repos/cjessett/WN3-PG/issues/{issue}/comments?per_page=100',
                '--jq','.[] | select(.user.login=="github-actions[bot]") | .body')
    seen={line[9:-4] for line in comments.splitlines() if line.startswith('<!-- xc: ') and line.endswith(' -->')}
    try:
        get=reader()
        state=get('retrain/v1/automatic/state.json')
        updates=[(k,b) for k,b in events(state,datetime.now(timezone.utc),get,seen) if k not in seen]
    except Exception:
        key='error-'+str(datetime.now(timezone.utc).date())
        if key not in seen:
            gh('issue','comment',issue,'--body',f'⚠️ Could not verify training status. Check the reporting workflow.\n<!-- xc: {key} -->')
        raise
    if updates:
        gh('issue','comment',issue,'--body','\n\n'.join(f'{b}\n<!-- xc: {k} -->' for k,b in updates))


if __name__=='__main__':
    main()
