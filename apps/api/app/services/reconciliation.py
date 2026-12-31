"""Statement (CSV) reconciliation against recorded ledger payments; pure Python rules."""
import csv
from datetime import timezone
import io
from hashlib import sha256
from sqlalchemy import select
from app.db.models import LedgerPayment, LedgerReconciliation, Event
from app.services import booking, role_mapping

MAX_ROWS = 1000
MAX_AMOUNT_FEN = 100_000_000


def _derived_id(store, key):
    if key:
        digest = sha256(f'{store}|{key}'.encode('utf-8')).hexdigest()[:24]
        return f'REC-{digest}'
    return f'REC-{booking.uid()[:24]}'


def _bad(message):
    booking.fail('RECONCILIATION_INVALID', message, 422)


def parse_statement(text):
    if not isinstance(text, str) or not text.strip():
        _bad('对账文件为空')
    source = text.lstrip('\ufeff').strip()
    reader = csv.DictReader(io.StringIO(source), strict=True)
    headers = {h.strip(): h for h in (reader.fieldnames or []) if isinstance(h, str)}
    voucher_key = headers.get('voucher')
    amount_key = headers.get('amountFen')
    if not voucher_key or not amount_key:
        _bad('对账 CSV 必须包含 voucher 与 amountFen 两列')
    channel_key = headers.get('channel')
    entries = {}
    ordered = []
    duplicates = []
    row_count = 0
    try:
        for row in reader:
            row_count += 1
            if row_count > MAX_ROWS:
                _bad(f'对账明细超过 {MAX_ROWS} 行上限')
            voucher = (row.get(voucher_key) or '').strip()
            if not voucher or len(voucher) > 64:
                _bad(f'第 {row_count} 行凭证号无效')
            raw = (row.get(amount_key) or '').strip()
            try:
                if not raw or '.' in raw:
                    raise ValueError
                amount = int(raw)
            except ValueError:
                _bad(f'第 {row_count} 行金额不是整数分')
            if amount <= 0 or amount > MAX_AMOUNT_FEN:
                _bad(f'第 {row_count} 行金额超出范围')
            if voucher in entries:
                duplicates.append(voucher)
                continue
            channel = ((row.get(channel_key) or '').strip() or None) if channel_key else None
            entries[voucher] = {'voucher': voucher, 'amountFen': amount, 'channel': channel}
            ordered.append(voucher)
    except csv.Error as exc:
        _bad(f'对账 CSV 格式错误：{exc}')
    if row_count == 0:
        _bad('对账文件没有数据行')
    return {'rows': row_count, 'entries': [entries[v] for v in ordered], 'duplicates': sorted(set(duplicates))}


def recon_view(row):
    data = dict(row.data or {})
    data.pop('requestKey', None)
    data.pop('operator', None)
    return {'id': row.id, 'store': row.store, 'sourceName': row.source_name,
            'createdAt': row.created_at.astimezone(timezone.utc).isoformat() if row.created_at else None, **data}


def import_statement(s, actor, data):
    booking.lock_store(s, actor)
    role_mapping.require_permission(s, actor, 'ledger.write')
    key = (data.get('requestKey') or '').strip() or None
    rid = _derived_id(actor.store, key)
    existing = s.get(LedgerReconciliation, rid)
    if existing:
        return recon_view(existing)
    parsed = parse_statement(data.get('csvText'))
    statement = {e['voucher']: e for e in parsed['entries']}
    ledger = {p.voucher: p for p in s.scalars(select(LedgerPayment).where(LedgerPayment.store == actor.store)) if p.voucher}
    matched, mismatched = [], []
    for voucher, entry in statement.items():
        payment = ledger.get(voucher)
        if not payment:
            continue
        if payment.amount_fen == entry['amountFen']:
            matched.append({'voucher': voucher, 'amountFen': entry['amountFen'], 'paymentId': payment.id})
        else:
            mismatched.append({'voucher': voucher, 'statementFen': entry['amountFen'],
                               'ledgerFen': payment.amount_fen, 'paymentId': payment.id})
    missing_in_ledger = [e for v, e in statement.items() if v not in ledger]
    missing_in_statement = [{'voucher': v, 'amountFen': p.amount_fen, 'paymentId': p.id}
                            for v, p in ledger.items() if v not in statement]
    summary = {'rows': parsed['rows'], 'uniqueVouchers': len(statement), 'duplicates': parsed['duplicates'],
               'matched': matched, 'mismatched': mismatched,
               'missingInLedger': missing_in_ledger, 'missingInStatement': missing_in_statement,
               'matchedFen': sum(x['amountFen'] for x in matched),
               'statementTotalFen': sum(e['amountFen'] for e in statement.values()),
               'ledgerTotalFen': sum(p.amount_fen for p in ledger.values())}
    source_name = (data.get('sourceName') or '').strip()[:80] or '收银对账'
    row = LedgerReconciliation(id=rid, store=actor.store, source_name=source_name,
                               data={'requestKey': key, 'operator': actor.id, **summary},
                               created_at=booking.now())
    s.add(row)
    s.flush()
    s.add(Event(id=booking.uid(), actor=actor.id, kind='ledger.reconciled', store=actor.store,
                data={'reconciliation': rid, 'matched': len(matched), 'mismatched': len(mismatched),
                      'missingInLedger': len(missing_in_ledger), 'missingInStatement': len(missing_in_statement)}))
    return recon_view(row)


def list_reconciliations(s, actor):
    rows = s.scalars(select(LedgerReconciliation).where(LedgerReconciliation.store == actor.store)
                     .order_by(LedgerReconciliation.created_at.desc(), LedgerReconciliation.id.desc()).limit(50))
    return [recon_view(r) for r in rows]


def get_reconciliation(s, actor, rid):
    row = s.get(LedgerReconciliation, rid)
    if not row or row.store != actor.store:
        booking.fail('NOT_FOUND', '对账记录不存在', 404)
    return recon_view(row)
