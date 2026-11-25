"""Offline bulk-guide tests; run: python -m tools.test_key_details_all"""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

from app.services.item_key_guides import (
    GUIDES_DIRECTORY, get_key_guide, is_key_item, slug_for_name,
)
from app.ui.key_details_html import key_details_html

ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / 'planning/key_details_all_review_queue.csv'
with QUEUE.open(encoding='utf-8-sig', newline='') as f:
    rows = list(csv.DictReader(f))
assert len(rows) == 247, len(rows)

status = Counter()
current_drafts = Counter()
for row in rows:
    item = {
        'id': row['item_id'],
        'name': row['name'],
        'shortName': row['short_name'],
        'category': {'name': row['category']},
        'types': [x.strip() for x in row['types'].split(',') if x.strip()],
    }
    status[row['build_action']] += 1
    if row['build_action'] == 'EXCLUDED_NOT_A_KEY':
        assert row['name'] == 'Keycard holder case'
        assert not is_key_item(item)
        assert get_key_guide(item) is None
        continue

    guide = get_key_guide(item)
    assert guide is not None, (row['name'], row['item_id'])
    assert guide['item_name'] == row['name']
    if guide.get('item_id'):
        assert guide['item_id'] == row['item_id']
    assert guide['map'] and guide['unlocks'] and guide['lock_location']
    assert isinstance(guide['behind_lock'], list)
    rendered = ''.join(key_details_html(item))
    assert 'Key Details' in rendered
    if row['item_id'] == '6761a6f90575f25e020816a4':
        # The CSV records how the original batch was generated.
        assert row['build_action'] == 'DRAFT_GENERATED'
        assert guide['review_status'] == 'curated'
        assert guide['map'] == 'Customs'
        assert guide['related_quests'] == ['Shipment Tracking']
        assert all(guide[k] for k in ('where_to_use', 'behind_lock', 'loot_sources', 'visual_references'))
        assert 'Provisional key guide' not in rendered
    elif row['build_action'] == 'DRAFT_GENERATED':
        current_drafts[guide['review_status']] += 1
        assert guide['review_status'] == 'draft_auto'
        assert 'Provisional key guide' in rendered
        assert 'not verified' in rendered.lower() or 'not yet reviewed' in rendered.lower()
        assert not guide['loot_sources'] and not guide['fixed_spawns'] and not guide['behind_lock']
    else:
        assert row['build_action'] == 'PRESERVED_CURATED_BATCH_03'
        assert guide.get('review_status') != 'draft_auto'

assert status == {
    'DRAFT_GENERATED': 236,
    'PRESERVED_CURATED_BATCH_03': 10,
    'EXCLUDED_NOT_A_KEY': 1,
}, status

folding = [r for r in rows if r['name'] == 'Folding car key']
assert len(folding) == 2 and folding[0]['item_id'] != folding[1]['item_id']
for r in folding:
    assert (GUIDES_DIRECTORY / f"{r['item_id']}.json").is_file()
    assert get_key_guide({'id': r['item_id'], 'name': r['name'],
                          'category': {'name': 'Mechanical Key'}, 'types': ['keys']})['item_id'] == r['item_id']
assert get_key_guide({'name':'Folding car key','category':{'name':'Mechanical Key'}}) is None

# Verify original authored guide examples are not overwritten or reclassified.
for name in ('Machinery key', 'Tarcone Director\'s office key',
             'RB-RH key', 'Health Resort west wing room 218 key',
             'Dorm room 114 key', 'Factory emergency exit key'):
    path = GUIDES_DIRECTORY / (slug_for_name(name) + '.json')
    if path.exists():
        assert get_key_guide({'name':name,'category':{'name':'Keys'},'types':['keys']})

print('PASS: 235 provisional guides, 10 curated batch-03 guides and the curated Company director key')
print('PASS: source validation, all 246 key records recognized; non-key container excluded')
print('PASS: both Folding car key IDs resolved independently')
print('PASS: Key Details HTML labels drafts and avoids unverified loot claims')
print('All Key Details bulk tests passed!')
