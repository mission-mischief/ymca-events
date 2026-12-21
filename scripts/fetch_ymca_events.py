"""
Phase 2 — Scrape YMCA websites for events
Detects calendar platforms:
  - Daxko (daxko.com) — most common YMCA platform
  - ActiveNetwork / Active.com
  - TeamUp (teamup.com)
  - ld+json / microdata fallback
  - /events /calendar /programs link follow

Input:  data/ymcas.json
Output: ymca_events_raw.csv, ymca_events_no_signal.csv

Run: python scripts/fetch_ymca_events.py
"""

import csv
import json
import re
import time
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

INPUT    = 'data/ymcas.json'
OUTPUT   = 'ymca_events_raw.csv'
NO_SIG   = 'ymca_events_no_signal.csv'
TIMEOUT  = 12
DELAY    = 0.5

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (compatible; MissionMischief-Crawler/1.0; +https://missionmischief.online)'
}

OUTPUT_FIELDS = [
    'ymca_id', 'ymca_name', 'city', 'state', 'lat', 'lng',
    'name', 'startDate', 'endDate', 'location', 'event_url', 'method',
    'ymca_website', 'ymca_phone', 'ymca_hours',
]
NO_SIG_FIELDS = ['ymca_id', 'ymca_name', 'city', 'state', 'website', 'status']


# ── Platform detectors ────────────────────────────────────────────────────────

def detect_platform(html):
    if 'daxko.com' in html:
        return 'daxko'
    if 'activenetwork.com' in html or 'active.com' in html:
        return 'activenetwork'
    if 'teamup.com' in html:
        return 'teamup'
    if 'perfectmind.com' in html:
        return 'perfectmind'
    return None


# ── Daxko ─────────────────────────────────────────────────────────────────────

DAXKO_CLIENT = re.compile(r'operations\.daxko\.com/[Oo]nline/([0-9]+)/', re.I)
DAXKO_SUBDOMAIN = re.compile(r'https?://([a-z0-9\-]+)\.daxko\.com', re.I)

_driver = None

def get_driver():
    global _driver
    if _driver is None:
        opts = Options()
        opts.add_argument('--window-size=1280,900')
        opts.add_experimental_option('excludeSwitches', ['enable-automation'])
        opts.add_experimental_option('useAutomationExtension', False)
        opts.add_argument('--disable-blink-features=AutomationControlled')
        _driver = webdriver.Chrome(options=opts)
        _driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {
            'source': 'Object.defineProperty(navigator, "webdriver", {get: () => undefined})'
        })
    return _driver

def quit_driver():
    global _driver
    if _driver:
        try:
            _driver.quit()
        except Exception:
            pass
        _driver = None

def parse_daxko_items(soup, base_url):
    events = []
    for item in soup.select('.programResults__list-item'):
        # Text layout: "Category | Name | Location | Date | Days @ Time"
        parts = [p.strip() for p in item.get_text(separator='|', strip=True).split('|') if p.strip()]
        if len(parts) < 2:
            continue
        name = parts[1] if len(parts) > 1 else parts[0]
        location = ''
        start_date = end_date = ''
        # Find date range element
        date_el = item.select_one('.programResults__date-details, [class*="date"]')
        if date_el:
            date_text = date_el.get_text(strip=True)
            # Format: "Dec 22, 2026 - Jan 5, 2027" or "Jan 14, 2027"
            dates = re.findall(r'[A-Z][a-z]{2}\s+\d+,\s+\d{4}', date_text)
            if dates:
                start_date = dates[0]
                end_date = dates[1] if len(dates) > 1 else dates[0]
        # Location from text
        loc_el = item.select_one('[class*="location"], [class*="branch"]')
        if loc_el:
            location = loc_el.get_text(strip=True)
        link = item.select_one('a.program-link, a[href*="OfferingDetails"]')
        href = urljoin(base_url, link['href']) if link else ''
        if name and start_date:
            events.append({
                'name':      name,
                'startDate': start_date,
                'endDate':   end_date,
                'location':  location,
                'event_url': href,
                'method':    'daxko_operations',
            })
    return events

def scrape_daxko_operations(client_id):
    """Scrape operations.daxko.com/Online/{client_id}/ProgramsV2/Search.mvc with pagination."""
    events = []
    driver = get_driver()
    url = f'https://operations.daxko.com/Online/{client_id}/ProgramsV2/Search.mvc'
    try:
        driver.get(url)
        WebDriverWait(driver, 12).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, '.programResults__list-item, .programSearch__matched'))
        )
        time.sleep(1.5)
        # Click "Load more" up to 4 times (max ~100 results per YMCA org)
        for _ in range(4):
            try:
                btn = driver.find_element(By.XPATH, "//*[contains(text(),'Load more')]")
                driver.execute_script('arguments[0].click()', btn)
                time.sleep(1.5)
            except Exception:
                break
        soup = BeautifulSoup(driver.page_source, 'lxml')
        events = parse_daxko_items(soup, url)
    except Exception as e:
        pass
    return events

def scrape_daxko(html, base_url):
    # Prefer operations.daxko.com with client_id (most YMCAs)
    m = DAXKO_CLIENT.search(html)
    if m:
        return scrape_daxko_operations(m.group(1))
    # Legacy: unique subdomain
    m2 = DAXKO_SUBDOMAIN.search(html)
    if not m2 or m2.group(1) == 'operations':
        return []
    subdomain = m2.group(1)
    try:
        r = requests.get(f'https://{subdomain}.daxko.com/api/2/programs/search', headers=HEADERS, timeout=TIMEOUT)
        if r.status_code == 200 and 'json' in r.headers.get('content-type', ''):
            data = r.json()
            return [{
                'name':      i.get('name', i.get('title', '')).strip(),
                'startDate': i.get('start_date', i.get('startDate', '')),
                'endDate':   i.get('end_date', i.get('endDate', '')),
                'location':  i.get('location', i.get('facility', '')),
                'event_url': i.get('url', i.get('link', '')),
                'method':    'daxko_api',
            } for i in data.get('programs', data.get('results', []))[:50]]
    except Exception:
        pass
    return []


# ── ActiveNetwork ─────────────────────────────────────────────────────────────

ACTIVE_ORG = re.compile(r'activenetwork\.com/[^"\']*org[_\-]?id[=:]([a-z0-9\-]+)', re.I)

def scrape_activenetwork(html, base_url):
    events = []
    # ActiveNetwork embeds are hard to API — fall through to ld+json
    return events


# ── TeamUp ────────────────────────────────────────────────────────────────────

TEAMUP_CAL = re.compile(r'teamup\.com/([a-zA-Z0-9]+)', re.I)

def scrape_teamup(html, base_url):
    events = []
    m = TEAMUP_CAL.search(html)
    if not m:
        return events
    cal_key = m.group(1)

    import datetime
    today = datetime.date.today().isoformat()
    end   = (datetime.date.today() + datetime.timedelta(days=60)).isoformat()

    api = f'https://api.teamup.com/{cal_key}/events'
    try:
        r = requests.get(
            api,
            params={'startDate': today, 'endDate': end},
            headers={**HEADERS, 'Teamup-Token': ''},
            timeout=TIMEOUT
        )
        if r.status_code != 200:
            return events
        data = r.json()
        for ev in data.get('events', [])[:50]:
            events.append({
                'name':      ev.get('title', '').strip(),
                'startDate': ev.get('start_dt', ''),
                'endDate':   ev.get('end_dt', ''),
                'location':  ev.get('location', ''),
                'event_url': f'https://teamup.com/{cal_key}',
                'method':    'teamup_api',
            })
    except Exception:
        pass
    return events


# ── ld+json fallback ──────────────────────────────────────────────────────────

EVENT_TYPES = {
    'Event', 'SocialEvent', 'Festival', 'MusicEvent',
    'TheaterEvent', 'EducationEvent', 'ChildrensEvent', 'SportsEvent'
}

def scrape_ldjson(soup, base_url):
    events = []
    for tag in soup.find_all('script', type='application/ld+json'):
        try:
            data = json.loads(tag.string or '')
            items = data if isinstance(data, list) else [data]
            for item in items:
                if isinstance(item, dict) and item.get('@type') == 'WebPage':
                    items = item.get('@graph', [])
                for it in (items if isinstance(items, list) else [item]):
                    if not isinstance(it, dict) or it.get('@type') not in EVENT_TYPES:
                        continue
                    loc = it.get('location', {})
                    if isinstance(loc, list):
                        loc = loc[0] if loc else {}
                    loc_name = loc.get('name', '') if isinstance(loc, dict) else ''
                    events.append({
                        'name':      it.get('name', '').strip(),
                        'startDate': it.get('startDate', ''),
                        'endDate':   it.get('endDate', ''),
                        'location':  loc_name,
                        'event_url': it.get('url', it.get('@id', '')),
                        'method':    'ldjson',
                    })
        except Exception:
            continue
    return events


def scrape_microdata(soup, base_url):
    events = []
    for start in soup.find_all(itemprop='startDate'):
        node = start
        name = loc = end_el = link = None
        for _ in range(8):
            node = node.parent
            if node is None:
                break
            if not name:
                name = node.find(itemprop='name')
            if not loc:
                loc = node.find(itemprop='location') or node.find(itemprop='address')
            if not end_el:
                end_el = node.find(itemprop='endDate')
            if not link:
                link = node.find('a', href=True)
            if name:
                break
        if not name:
            continue
        href = link['href'] if link else ''
        if href and not href.startswith('http'):
            href = urljoin(base_url, href)
        events.append({
            'name':      name.get_text(strip=True),
            'startDate': start.get('datetime') or start.get_text(strip=True),
            'endDate':   (end_el.get('datetime') or end_el.get_text(strip=True)) if end_el else '',
            'location':  loc.get_text(separator=' ', strip=True) if loc else '',
            'event_url': href,
            'method':    'microdata',
        })
    return events


# ── Find events page ──────────────────────────────────────────────────────────

def find_events_url(soup, base_url):
    for a in soup.find_all('a', href=True):
        href = a['href'].lower()
        if any(kw in href for kw in ['/events', '/calendar', '/programs', '/classes', '/schedule']):
            full = urljoin(base_url, a['href'])
            if urlparse(full).netloc == urlparse(base_url).netloc:
                return full
    return None


# ── Resume helpers ────────────────────────────────────────────────────────────

def already_done(filepath):
    done = set()
    try:
        with open(filepath, newline='', encoding='utf-8') as f:
            for row in csv.DictReader(f):
                done.add(row['ymca_id'])
    except FileNotFoundError:
        pass
    return done


# ── Scrape one YMCA ───────────────────────────────────────────────────────────

def scrape_url(url):
    """Fetch url, return (html, soup) or (None, None)."""
    try:
        r = requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
        if r.status_code == 200:
            return r.text, BeautifulSoup(r.text, 'html.parser')
    except Exception:
        pass
    return None, None

def try_scrape(html, soup, url):
    """Try all scrapers on a page, return events list."""
    platform = detect_platform(html)
    events = []
    if platform == 'daxko':
        events = scrape_daxko(html, url)
    elif platform == 'teamup':
        events = scrape_teamup(html, url)
    if not events:
        events = scrape_ldjson(soup, url)
    if not events:
        events = scrape_microdata(soup, url)
    return events

def collect_same_domain_links(soup, base_url, limit=30):
    """Collect up to `limit` same-domain links, prioritising nav/program keywords."""
    base_netloc = urlparse(base_url).netloc
    PRIORITY = ['program', 'class', 'schedule', 'event', 'calendar', 'join', 'member', 'activity']
    seen, priority, rest = set(), [], []
    for a in soup.find_all('a', href=True):
        full = urljoin(base_url, a['href'])
        p = urlparse(full)
        if p.netloc != base_netloc or p.scheme not in ('http', 'https'):
            continue
        url = p._replace(fragment='').geturl()
        if url in seen or url == base_url:
            continue
        seen.add(url)
        if any(kw in url.lower() for kw in PRIORITY):
            priority.append(url)
        else:
            rest.append(url)
    return (priority + rest)[:limit]

def find_daxko_client_id(soup, base_url):
    """Crawl same-domain links up to depth 2 to find a Daxko client_id."""
    # depth 1
    for url in collect_same_domain_links(soup, base_url, limit=30):
        h, s = scrape_url(url)
        if not h:
            continue
        m = DAXKO_CLIENT.search(h)
        if m:
            return m.group(1)
        # depth 2 — only follow priority links
        if s:
            for url2 in collect_same_domain_links(s, url, limit=10):
                h2, _ = scrape_url(url2)
                if h2:
                    m2 = DAXKO_CLIENT.search(h2)
                    if m2:
                        return m2.group(1)
    return None

def scrape_ymca(ymca):
    if ymca.get('no_website') or not ymca.get('website'):
        return None, 'no_website'
    website = ymca['website']

    html, soup = scrape_url(website)
    if html is None:
        try:
            r = requests.get(website, headers=HEADERS, timeout=TIMEOUT, allow_redirects=True)
            return None, f'HTTP {r.status_code}'
        except Exception as e:
            return None, f'error: {e}'

    events = try_scrape(html, soup, website)

    # Deep crawl: find Daxko client_id anywhere on the site
    if not events and 'daxko.com' in html and not DAXKO_CLIENT.search(html):
        client_id = find_daxko_client_id(soup, website)
        if client_id:
            events = scrape_daxko_operations(client_id)

    # Follow events/programs/calendar link as last resort
    if not events:
        events_url = find_events_url(soup, website)
        if events_url and events_url != website:
            h2, s2 = scrape_url(events_url)
            if h2:
                events = try_scrape(h2, s2, events_url)
                if not events and 'daxko.com' in h2 and not DAXKO_CLIENT.search(h2):
                    client_id = find_daxko_client_id(s2, events_url)
                    if client_id:
                        events = scrape_daxko_operations(client_id)

    if not events:
        return None, 'no_signal'
    return events, None


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    ymcas = json.load(open(INPUT, encoding='utf-8'))
    print(f'{len(ymcas)} YMCAs loaded')

    done_raw   = already_done(OUTPUT)
    done_nosig = already_done(NO_SIG)
    done       = done_raw | done_nosig

    raw_new   = len(done_raw) > 0
    nosig_new = len(done_nosig) > 0

    raw_f   = open(OUTPUT, 'a', newline='', encoding='utf-8')
    nosig_f = open(NO_SIG, 'a', newline='', encoding='utf-8')
    raw_w   = csv.DictWriter(raw_f,   fieldnames=OUTPUT_FIELDS)
    nosig_w = csv.DictWriter(nosig_f, fieldnames=NO_SIG_FIELDS)

    if not raw_new:
        raw_w.writeheader()
    if not nosig_new:
        nosig_w.writeheader()

    total_events = total_nosig = 0

    for i, ymca in enumerate(ymcas):
        if ymca['id'] in done:
            continue

        print(f"[{i+1}/{len(ymcas)}] {ymca['name']} — {ymca.get('city')}, {ymca.get('state')}")

        events, err = scrape_ymca(ymca)

        if err:
            nosig_w.writerow({
                'ymca_id':   ymca['id'],
                'ymca_name': ymca['name'],
                'city':      ymca.get('city', ''),
                'state':     ymca.get('state', ''),
                'website':   ymca.get('website', ''),
                'status':    err,
            })
            nosig_f.flush()
            print(f'  — {err}')
            total_nosig += 1
        else:
            for ev in events:
                if not ev['name'] or not ev['startDate']:
                    continue
                raw_w.writerow({
                    'ymca_id':      ymca['id'],
                    'ymca_name':    ymca['name'],
                    'city':         ymca.get('city', ''),
                    'state':        ymca.get('state', ''),
                    'lat':          ymca.get('lat', ''),
                    'lng':          ymca.get('lng', ''),
                    'ymca_website': ymca.get('website', ''),
                    'ymca_phone':   ymca.get('phone', ''),
                    'ymca_hours':   ymca.get('hours', ''),
                    **ev,
                })
            raw_f.flush()
            print(f"  + {len(events)} events ({events[0]['method']})")
            total_events += len(events)

        time.sleep(DELAY)

    raw_f.close()
    nosig_f.close()
    quit_driver()
    print(f'\nDone. {total_events} events. {total_nosig} YMCAs with no signal.')


if __name__ == '__main__':
    main()
