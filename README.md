# ymca-events

Standalone data repo for [Mission Mischief](https://missionmischief.online) — a community discovery game that sends players on real-world missions at real nearby locations.

All US YMCA locations with coordinates, hours, phone, and website. Scraped from ymca.org.

**Live data:** https://mission-mischief.github.io/ymca-events/data/ymcas.json

**Records:** 1,864 — static dataset, no auto-refresh

---

## Schema

```json
{
  "id": "ymca_fl_n_miami_ymca",
  "nid": "8579",
  "slug": "/locations/downtown-miami-ymca",
  "name": "Downtown Miami YMCA",
  "type": "ymca",
  "subtype": "ymca",
  "address": "200 S Biscayne Blvd, Suite 15A",
  "city": "Miami",
  "state": "FL",
  "zip": "33131",
  "lat": 25.7722,
  "lng": -80.188131,
  "phone": "+1 305-779-9622",
  "website": "https://ymcasouthflorida.org/downtownmiamiy/",
  "hours": "Hours of Operation | Mon - Sun: | Closed",
  "hasEvents": false,
  "lastUpdated": "2026-12-20"
}
```

| Field | Type | Notes |
|---|---|---|
| `id` | string | `ymca_{state}_{name_slug}` |
| `nid` | string | YMCA internal node ID |
| `slug` | string | ymca.org URL path |
| `name` | string | |
| `type` | string | Always `ymca` |
| `subtype` | string | Always `ymca` |
| `address` | string\|null | |
| `city` | string\|null | |
| `state` | string\|null | |
| `zip` | string\|null | |
| `lat` | number | |
| `lng` | number | |
| `phone` | string\|null | |
| `website` | string\|null | |
| `hours` | string\|null | Raw hours string from ymca.org |
| `hasEvents` | boolean | Always `false` |
| `lastUpdated` | string | ISO date |

---

## Data source

Scraped from [ymca.org](https://www.ymca.org/find-your-y) using Selenium. Static dataset — re-scrape manually if needed using `scripts/fetch_ymca_locations.py`.

---

## License

MIT © 2026 Loyal9 LLC
