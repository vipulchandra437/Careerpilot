import csv, io, re, sys
from collections import Counter

ORIG = 'docs/audit/2026-12-21-1b1646c/02_ISSUE_REGISTRY.csv'
TRACKER = 'docs/remediation/REMEDIATION_TRACKER.md'
ALLOWED = {'OPEN','PARTIALLY_RESOLVED','VERIFIED_RESOLVED','UNVERIFIED'}

orig = list(csv.DictReader(open(ORIG, encoding='utf-8')))
orig_ids = [r['ID'] for r in orig]
if len(orig_ids) != 28:
    print(f'FAIL: original IDs = {len(orig_ids)} (expected 28)'); sys.exit(1)
if len(set(orig_ids)) != len(orig_ids):
    print('FAIL: duplicate original IDs'); sys.exit(1)

s = io.open(TRACKER, encoding='utf-8').read()
rows = []
for line in s.splitlines():
    if re.match(r'^\|\s*[A-Z]+-\d+\s*\|', line):
        parts = [p.strip() for p in line.strip().strip('|').split('|')]
        if len(parts) < 6: continue
        rows.append({'id': parts[0], 'title': parts[1], 'severity': parts[2], 'orig_status': parts[3], 'status': parts[4], 'parts': parts})

ids = [r['id'] for r in rows]
problems = []
if len(ids) != 28: problems.append(f'tracker row count {len(ids)} != 28')
if len(set(ids)) != len(ids): problems.append(f'duplicate IDs: {[x for x in ids if ids.count(x)>1]}')
missing = [i for i in orig_ids if i not in ids]
extra = [i for i in ids if i not in orig_ids]
if missing: problems.append(f'missing IDs: {missing}')
if extra: problems.append(f'extra IDs: {extra}')

bad_status = [(r['id'], r['status']) for r in rows if r['status'] not in ALLOWED]
if bad_status: problems.append(f'invalid statuses: {bad_status}')

counts = Counter(r['status'] for r in rows)
print('original_ids=', len(orig_ids))
print('tracker_rows=', len(rows))
print('missing=', missing)
print('extra=', extra)
print('status_counts=', dict(counts))
print('sum=', sum(counts.values()))
for k in ALLOWED:
    print(f'  {k}={counts.get(k,0)}')

if sum(counts.values()) != 28: problems.append(f'status sum {sum(counts.values())} != 28')

if problems:
    print('RESULT: FAIL')
    for p in problems: print('-', p)
    sys.exit(1)
print('RESULT: OK')
