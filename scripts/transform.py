"""
Transform ymca_events_raw.csv -> data/events.json
Schema matches city-events for game engine compatibility.

Run: python scripts/transform.py
"""

import csv
import json
import os
import re
from urllib.parse import quote_plus

RAW_IN = 'ymca_events_raw.csv'
OUTPUT = 'data/events.json'


def maps_url(location, city, state):
    query = location or f'{city}, {state}'
    return 'https://www.google.com/maps/search/?api=1&query=' + quote_plus(query)


def normalize_date(d):
    if not d:
        return None
    d = d.strip()
    if re.match(r'\d{4}-\d{2}-\d{2}', d):
        return d[:19]
    return d


def main():
    events = []
    seen = set()
    skipped = 0
    skip_reasons = {'no_name_or_date': 0, 'duplicate': 0, 'no_lat_lng': 0}

    with open(RAW_IN, newline='', encoding='utf-8') as f:
        for i, row in enumerate(csv.DictReader(f)):
            name  = row['name'].strip()
            start = normalize_date(row['startDate'])

            if not name or not start:
                skipped += 1
                skip_reasons['no_name_or_date'] += 1
                continue

            key = (row['ymca_id'], name.lower(), start[:10])
            if key in seen:
                skipped += 1
                skip_reasons['duplicate'] += 1
                continue
            seen.add(key)

            try:
                lat = float(row['lat'])
                lng = float(row['lng'])
            except (ValueError, KeyError):
                skipped += 1
                skip_reasons['no_lat_lng'] += 1
                continue

            location = row.get('location', '').strip() or None

            events.append({
                'id':        f"ymcaevt_{row['ymca_id']}_{i:05d}",
                'ymca_id':   row['ymca_id'],
                'name':      name,
                'startDate': start,
                'endDate':   normalize_date(row.get('endDate')) or None,
                'location':  location,
                'address':   location,
                'lat':       lat,
                'lng':       lng,
                'city':      row['city'],
                'state':     row['state'],
                'ymca_name': row['ymca_name'],
                'maps_url':  maps_url(location, row['city'], row['state']),
                'event_url': row.get('event_url', '').strip() or None,
                'source':    row.get('method', 'unknown'),
                'ymca_website': row.get('ymca_website', '').strip() or None,
                'ymca_phone':   row.get('ymca_phone', '').strip() or None,
                'ymca_hours':   row.get('ymca_hours', '').strip() or None,
            })

    os.makedirs('data', exist_ok=True)
    with open(OUTPUT, 'w', encoding='utf-8') as f:
        json.dump(events, f, indent=2)

    print(f'Events written: {len(events):,} -> {OUTPUT}')
    print(f'Skipped:        {skipped:,}')
    for k, v in skip_reasons.items():
        print(f'  {k}: {v:,}')

    methods = {}
    for e in events:
        methods[e['source']] = methods.get(e['source'], 0) + 1
    for method, count in sorted(methods.items(), key=lambda x: -x[1]):
        print(f'  {method}: {count}')


if __name__ == '__main__':
    main()
