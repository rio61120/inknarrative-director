"""Concurrency-safe monetary reservations, quota accounting and uncertainty journal."""
from datetime import datetime, timezone, date
from decimal import Decimal
import json
from pathlib import Path
import time
import uuid
from .common import VoiceError, atomic_json, canonical, fail, locked, number
from .config import CATALOG, validate_usage


def estimate(cfg, body):
    if cfg.get('USAGE_MODE','FREE_ONLY')=='FREE_ONLY':
        validate_usage(cfg)
        return dict(estimated_usd=0, reservation_usd=0, quota_status='UNKNOWN',
            reservation_basis='User-confirmed billing-disabled project; no paid usage authorized',
            billing_status='USER_CONFIRMED_NOT_INDEPENDENTLY_VERIFIED', confirmed_charge_usd=None)
    model=CATALOG['models'][cfg['MODEL_ID']]
    if date.today()>date.fromisoformat(CATALOG['pricing_valid_until']):
        fail('PRICING_UNVERIFIED','Pricing snapshot expired; verify official pricing before generation')
    inputs=len(canonical(body).encode())
    chars=sum(len(c['text']) for c in body['input'][0]['content'])
    # Deliberately slow delivery plus pauses for planning; reservation uses the entire model output ceiling.
    output_estimate=min(model['output_token_limit'], max(25, int((chars/5+5)*25*2)))
    def cost(outputs):
        return float((Decimal(inputs)*Decimal(str(model['input_usd_per_million']))+
            Decimal(outputs)*Decimal(str(model['output_usd_per_million'])))/Decimal(1000000))
    return dict(estimated_usd=cost(output_estimate), reservation_usd=cost(model['output_token_limit']),
        estimated_input_tokens=inputs, estimated_output_tokens=output_estimate,
        reservation_basis='UTF-8 input bound plus full model output token ceiling',
        pricing_verified_at=CATALOG['verified_at'], pricing_valid_until=CATALOG['pricing_valid_until'])


class Ledger:
    def __init__(self, cache):
        self.path=Path(cache)/'budget-ledger.json'; self.lock=Path(cache)/'.budget.lock'

    def load(self):
        if not self.path.exists(): return {'version':'2.3','entries':{}}
        try:
            data=json.loads(self.path.read_text())
            if not isinstance(data['entries'],dict): raise ValueError()
            return data
        except (OSError,ValueError,KeyError,TypeError):
            fail('BUDGET_UNVERIFIED','Budget ledger is unreadable; reconcile it before generation')

    def reserve(self,cfg,key,video_id,cost):
        mode=validate_usage(cfg)
        if mode=='FREE_ONLY':
            per_video=per_month=Decimal(0)
            amount=Decimal(0)
        else:
            try:
                per_video=Decimal(str(number(cfg['MAX_USD_PER_VIDEO'],'MAX_USD_PER_VIDEO',.000001)))
                per_month=Decimal(str(number(cfg['MAX_USD_PER_MONTH'],'MAX_USD_PER_MONTH',.000001)))
            except VoiceError:
                fail('BUDGET_EXCEEDED','Set positive per-video and per-month USD caps')
            amount=Decimal(str(cost['reservation_usd']))
        month=datetime.now(timezone.utc).strftime('%Y-%m')
        with locked(self.lock):
            data=self.load(); rows=list(data['entries'].values())
            if any(r.get('key')==key and r.get('state') in ('reserved','uncertain') for r in rows):
                fail('OUTCOME_UNCERTAIN','Prior request is unresolved; inspect project usage and reconcile ledger before regeneration')
            active=[r for r in rows if r['state']!='released']
            used_video=sum(Decimal(str(r['accounted_usd'])) for r in active if r['video_id']==video_id)
            used_month=sum(Decimal(str(r['accounted_usd'])) for r in active if r['month']==month)
            if used_video+amount>per_video or used_month+amount>per_month:
                fail('BUDGET_EXCEEDED','Conservative reservation exceeds authorized USD cap; pinned model unchanged',
                     reservation_usd=float(amount), estimated_usd=cost['estimated_usd'])
            token=uuid.uuid4().hex
            data['entries'][token]=dict(key=key,video_id=video_id,project_id=cfg.get('PROJECT_ID') or 'UNKNOWN',
                model_id=cfg['MODEL_ID'],month=month,state='reserved',created_at=time.time(),
                accounted_usd=float(amount),reserved_usd=float(amount),tier='free' if mode=='FREE_ONLY' else 'paid',
                quota_status='UNKNOWN',
                estimated_usd=cost['estimated_usd'],confirmed_charge_usd=None)
            atomic_json(self.path,data)
            return token

    def finish(self,token,state,usage=None,cfg=None):
        with locked(self.lock):
            data=self.load(); row=data['entries'][token]
            row.update(state=state,finished_at=time.time())
            if state=='released': row['accounted_usd']=0
            if usage is not None:
                row['usage']=usage
                if cfg and row['tier']=='paid':
                    model=CATALOG['models'][cfg['MODEL_ID']]
                    ins=usage.get('total_input_tokens'); outs=usage.get('total_output_tokens')
                    if all(type(v) is int and v>=0 for v in (ins,outs)):
                        derived=(ins*model['input_usd_per_million']+outs*model['output_usd_per_million'])/1000000
                        # Usage-derived cost is an estimate, never a confirmed charge.
                        row['usage_derived_estimated_usd']=derived
                        row['accounted_usd']=max(derived,0)
            atomic_json(self.path,data)

    def reconcile(self,token,evidence_path):
        # Explicit operator investigation only; elapsed time is never proof of no charge.
        try:
            evidence=json.loads(Path(evidence_path).read_text())
            if (evidence['reservation_id']!=token or not evidence.get('source') or
                    not 0<=time.time()-float(evidence['verified_at'])<=86400 or
                    evidence['outcome'] not in ('not_submitted','rejected','completed')):
                raise ValueError()
        except (OSError,ValueError,KeyError,TypeError):
            fail('BUDGET_UNVERIFIED','Reconciliation needs dated investigation evidence tied to the reservation')
        with locked(self.lock):
            data=self.load(); row=data['entries'].get(token)
            if not row or row['state'] not in ('reserved','uncertain'):
                fail('INVALID_CONFIG','Only unresolved reservations can be reconciled')
            if float(evidence['verified_at'])<row['created_at']:
                fail('BUDGET_UNVERIFIED','Evidence predates the request')
            if evidence['outcome'] in ('not_submitted','rejected'):
                row.update(state='released',accounted_usd=0)
            else:
                row['state']='reconciled_completed'
                if evidence.get('confirmed_charge_usd') is not None:
                    actual=number(evidence['confirmed_charge_usd'],'confirmed_charge_usd',0)
                    row.update(confirmed_charge_usd=actual,accounted_usd=actual)
            row['reconciliation']=evidence
            atomic_json(self.path,data)
            return row
