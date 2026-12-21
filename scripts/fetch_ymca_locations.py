"""
Phase 1 — Scrape ymca.org using Selenium (bypasses Cloudflare)
Output: data/ymcas.json

Two-phase with independent resume:
  Phase 1: grid sweep → data/ymca_slugs.json  (slug + listing data)
  Phase 2: detail pages → data/ymcas.json     (adds website/hours/email)

Run: python scripts/fetch_ymca_locations.py
"""

import json, re, time, os
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options

OUTPUT      = 'data/ymcas.json'
SLUG_CACHE  = 'data/ymca_slugs.json'
BASE        = 'https://www.ymca.org'
DELAY       = 1.2
DETAIL_DELAY = 0.8

GRID_POINTS = []
for lat_10 in range(250, 500, 5):
    for lng_10 in range(-1250, -650, 6):
        GRID_POINTS.append((lat_10 / 10, lng_10 / 10))
GRID_POINTS += [(61.0,-149.0),(61.0,-162.0),(64.5,-147.0),(21.3,-157.8),(20.8,-156.3),(18.2,-66.5),(18.4,-67.1)]


def slugify(s):
    return re.sub(r'[^a-z0-9]+', '_', (s or '').lower()).strip('_')


def make_driver():
    opts = Options()
    opts.add_argument('--window-size=1280,900')
    opts.add_experimental_option('excludeSwitches', ['enable-automation'])
    opts.add_experimental_option('useAutomationExtension', False)
    opts.add_argument('--disable-blink-features=AutomationControlled')
    driver = webdriver.Chrome(options=opts)
    driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {
        'source': 'Object.defineProperty(navigator, "webdriver", {get: () => undefined})'
    })
    return driver


def wait_for_cloudflare(driver, timeout=60):
    """If Cloudflare challenge is showing, wait until it clears (user solves it or auto-passes)."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if 'Just a moment' not in driver.title and 'challenge' not in driver.current_url:
            return True
        print('  [Cloudflare] waiting for challenge to clear...')
        time.sleep(3)
    print('  [Cloudflare] timed out — continuing anyway')
    return False


def parse_listing_page(driver):
    soup = BeautifulSoup(driver.page_source, 'lxml')
    results = []

    coords = {}
    for m in soup.select('.geolocation-location[data-lat]'):
        nid = m.get('data-marker-zoom-anchor-id', '').replace('marker-', '')
        try:
            coords[nid] = (float(m['data-lat']), float(m['data-lng']))
        except (ValueError, KeyError):
            pass

    for article in soup.select('article.node--type-branch'):
        nid  = article.get('data-entity-id', '')
        slug = article.get('about', '')
        name_el = article.select_one('.field--name-title')
        name = name_el.get_text(strip=True) if name_el else ''
        if not name or not slug.startswith('/locations/'):
            continue

        street  = article.select_one('.address-line1')
        street2 = article.select_one('.address-line2')
        city_el = article.select_one('.locality')
        state_el = article.select_one('.administrative-area')
        zip_el  = article.select_one('.postal-code')
        phone_el = article.select_one('.node__phone a')

        street_val = street.get_text(strip=True) if street else ''
        if street2:
            s2 = street2.get_text(strip=True)
            if s2 and s2.upper() != 'N/A':
                street_val = f'{street_val}, {s2}'

        lat, lng = coords.get(nid, (None, None))
        results.append({
            'nid':     nid,
            'slug':    slug,
            'name':    name,
            'address': street_val or None,
            'city':    city_el.get_text(strip=True) if city_el else None,
            'state':   state_el.get_text(strip=True) if state_el else None,
            'zip':     zip_el.get_text(strip=True) if zip_el else None,
            'lat':     lat,
            'lng':     lng,
            'phone':   phone_el.get_text(strip=True) if phone_el else None,
        })
    return results


def fetch_listing(driver, lat, lng, radius=25):
    url = f'{BASE}/find-your-y?distance={radius}&lat={lat}&lng={lng}&geolocation_geocoder_address={lat},{lng}&type=branch'
    driver.get(url)
    wait_for_cloudflare(driver)
    try:
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, '.view-locations__list-wrapper'))
        )
        time.sleep(0.4)
    except Exception:
        pass
    return parse_listing_page(driver)


def fetch_detail(driver, slug):
    if not slug.startswith('/locations/'):
        return {}
    driver.get(BASE + slug)
    wait_for_cloudflare(driver)
    try:
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, 'article, main'))
        )
    except Exception:
        return {}

    soup = BeautifulSoup(driver.page_source, 'lxml')
    result = {}

    for sel in ['.field--name-field-location-website a', '.field--name-field-website a', '.field--name-field-link a']:
        el = soup.select_one(sel)
        if el:
            href = el.get('href', '')
            # Skip self-links back to ymca.org/locations/...
            if href.startswith('http') and 'www.ymca.org/locations' not in href and 'www.ymca.org' not in href:
                result['website'] = href.strip()
                break

    # Fallback: any external link in main content that looks like a YMCA org site
    if not result.get('website'):
        SKIP = {'google.com', 'maps.google', 'facebook.com', 'twitter.com', 'instagram.com',
                'youtube.com', 'linkedin.com', 'convio.net', 'accessibe.com', 'formstack.io',
                'tiktok.com', 'www.ymca.org'}
        for a in soup.select('main a[href^="http"]'):
            href = a['href']
            if not any(s in href for s in SKIP):
                result['website'] = href.strip()
                break

    for a in soup.select('a[href^="mailto:"]'):
        href = a['href']
        if 'subject=' not in href and 'body=' not in href:
            result['email'] = href.replace('mailto:', '').strip()
            break

    for sel in ['.field--name-field-location-hours', '.field--name-field-hours', '[class*="hours"]']:
        el = soup.select_one(sel)
        if el:
            text = el.get_text(separator=' | ', strip=True)
            if text:
                result['hours'] = text
                break

    for tag in soup.find_all('script', type='application/ld+json'):
        try:
            ld = json.loads(tag.string or '')
            if isinstance(ld, list):
                ld = next((x for x in ld if isinstance(x, dict)), {})
            if not isinstance(ld, dict):
                continue
            if not result.get('website') and ld.get('url') and 'www.ymca.org' not in ld['url']:
                result['website'] = ld['url']
            if not result.get('hours') and ld.get('openingHours'):
                oh = ld['openingHours']
                result['hours'] = ' | '.join(oh) if isinstance(oh, list) else oh
            if not result.get('email') and '@' in str(ld.get('email', '')):
                result['email'] = ld['email']
        except Exception:
            continue

    return result


def phase1(driver):
    """Sweep grid, collect slugs+listing data into SLUG_CACHE."""
    os.makedirs('data', exist_ok=True)

    # Load existing slug cache
    slug_cache = {}
    try:
        slug_cache = {y['slug']: y for y in json.load(open(SLUG_CACHE, encoding='utf-8'))}
        print(f'Phase 1 resuming — {len(slug_cache)} slugs already collected')
    except FileNotFoundError:
        pass

    # Track which grid points are done via a separate index file
    done_points = set()
    try:
        done_points = set(map(tuple, json.load(open('data/ymca_grid_done.json', encoding='utf-8'))))
    except FileNotFoundError:
        pass

    print(f'Sweeping {len(GRID_POINTS)} grid points ({len(done_points)} already done)...')

    for i, (lat, lng) in enumerate(GRID_POINTS):
        if (lat, lng) in done_points:
            continue

        results = fetch_listing(driver, lat, lng)
        new = 0
        for y in results:
            if y['slug'] not in slug_cache:
                slug_cache[y['slug']] = y
                new += 1

        done_points.add((lat, lng))

        if new or results:
            print(f'  [{i+1}/{len(GRID_POINTS)}] ({lat},{lng}) +{new} new | total: {len(slug_cache)}')

        # Checkpoint every 100 points
        if (i + 1) % 100 == 0:
            json.dump(list(slug_cache.values()), open(SLUG_CACHE, 'w', encoding='utf-8'), indent=2)
            json.dump([list(p) for p in done_points], open('data/ymca_grid_done.json', 'w', encoding='utf-8'))
            print(f'  [checkpoint] {len(slug_cache)} slugs, {len(done_points)} points done')

        time.sleep(DELAY if results else 0.3)

    json.dump(list(slug_cache.values()), open(SLUG_CACHE, 'w', encoding='utf-8'), indent=2)
    json.dump([list(p) for p in done_points], open('data/ymca_grid_done.json', 'w', encoding='utf-8'))
    print(f'\nPhase 1 done — {len(slug_cache)} total unique YMCAs found')
    return list(slug_cache.values())


def phase2(driver, all_slugs):
    """Fetch detail pages for any slug not yet in OUTPUT."""
    os.makedirs('data', exist_ok=True)
    today = __import__('datetime').date.today().isoformat()

    done = {}
    try:
        done = {y['slug']: y for y in json.load(open(OUTPUT, encoding='utf-8'))}
        print(f'Phase 2 resuming — {len(done)} detail pages already done')
    except FileNotFoundError:
        pass

    todo = [y for y in all_slugs if y['slug'] not in done]
    print(f'Phase 2: {len(todo)} detail pages to fetch')

    for i, y in enumerate(todo):
        detail = fetch_detail(driver, y['slug'])
        y.update(detail)
        y['id'] = f"ymca_{slugify(y.get('state','xx'))}_{slugify(y['name'])[-12:]}"
        y['lastUpdated'] = today
        done[y['slug']] = y

        if (i + 1) % 50 == 0:
            json.dump(list(done.values()), open(OUTPUT, 'w', encoding='utf-8'), indent=2)
            print(f'  [checkpoint] {len(done)} detail pages done')
        else:
            print(f'  [{i+1}/{len(todo)}] {y["name"]} | website={bool(y.get("website"))} hours={bool(y.get("hours"))}')

        time.sleep(DETAIL_DELAY)

    all_ymcas = [y for y in done.values() if y.get('lat') and y.get('lng')]
    json.dump(all_ymcas, open(OUTPUT, 'w', encoding='utf-8'), indent=2)
    print(f'\nWrote {len(all_ymcas)} YMCAs to {OUTPUT}')
    print(f'  website: {sum(1 for y in all_ymcas if y.get("website"))}')
    print(f'  hours:   {sum(1 for y in all_ymcas if y.get("hours"))}')
    print(f'  email:   {sum(1 for y in all_ymcas if y.get("email"))}')


def main():
    driver = make_driver()
    try:
        print('Loading ymca.org...')
        driver.get(f'{BASE}/find-your-y')
        wait_for_cloudflare(driver, timeout=120)
        time.sleep(2)

        all_slugs = phase1(driver)
        phase2(driver, all_slugs)
    finally:
        driver.quit()


if __name__ == '__main__':
    main()
