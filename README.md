# missionmischief-ymca

YMCA locations + community events. Scraped monthly from ymca.net and individual YMCA websites.

## Data

- `data/ymcas.json` — all US YMCA locations with lat/lng/website
- `data/events.json` — upcoming events, schema matches city-events

## Schema — events.json

```json
{
  "id": "ymcaevt_ymca_tx_..._00001",
  "ymca_id": "ymca_tx_...",
  "name": "Free Family Swim Night",
  "startDate": "2025-08-01T18:00:00",
  "endDate": "2025-08-01T20:00:00",
  "location": "Main Pool",
  "address": "Main Pool",
  "lat": 30.2672,
  "lng": -97.7431,
  "city": "Austin",
  "state": "TX",
  "ymca_name": "Austin YMCA",
  "maps_url": "https://www.google.com/maps/search/?api=1&query=...",
  "event_url": "https://...",
  "source": "daxko_api"
}
```

## Refresh

Monthly via GitHub Actions. Manual trigger available in Actions tab.

## Scripts

```bash
pip install requests beautifulsoup4 lxml
python scripts/fetch_ymca_locations.py   # scrape ymca.net → data/ymcas.json
python scripts/fetch_ymca_events.py      # scrape each YMCA site → ymca_events_raw.csv
python scripts/transform.py              # → data/events.json
```
