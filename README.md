# missionmischief-ymca

All US YMCA locations with coordinates, hours, phone, and website. Scraped from ymca.org.

## Data

`data/ymcas.json` — 1,864 YMCA locations

```json
{
  "id": "ymca_tx_...",
  "nid": "8579",
  "slug": "/locations/...",
  "name": "Austin YMCA",
  "address": "1100 W Caesar Chavez St",
  "city": "Austin",
  "state": "TX",
  "zip": "78703",
  "lat": 30.2672,
  "lng": -97.7431,
  "phone": "+1 512-000-0000",
  "website": "https://austinymca.org/",
  "hours": "Hours of Operation | Mon - Fri: | 5:00am - 9:00pm | ...",
  "lastUpdated": "2026-12-20"
}
```

## Refresh

Manual trigger via GitHub Actions. Run locally:

```bash
pip install requests beautifulsoup4 lxml selenium
python scripts/fetch_ymca_locations.py
```
