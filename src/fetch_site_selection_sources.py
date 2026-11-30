"""Fetch the official Census sources for H3 site-selection Phase 1.

Downloads (all U.S. Census Bureau, public domain) into data/raw/geo/
(gitignored -- these files are large and must not be committed):

  1. TIGER/Line 2020 ZCTA5 polygons (national; ~528 MB zip)
       https://www2.census.gov/geo/tiger/TIGER2020/ZCTA520/tl_2020_us_zcta520.zip
  2. TIGER/Line 2020 tabulation blocks for Colorado (state FIPS 08; ~219 MB zip)
       https://www2.census.gov/geo/tiger/TIGER2020/TABBLOCK20/tl_2020_08_tabblock20.zip
  3. 2020 Census Redistricting Data (PL 94-171), block level, every Colorado
     county: P1_001N (total population), H1_001N (housing units),
     H1_002N (occupied housing units), H1_003N (vacant housing units).
       https://api.census.gov/data/2020/dec/pl
  4. 2020 Census DHC, ZCTA level (national), for cross-checking block sums:
     P1_001N, H1_001N, H3_001N, H3_002N (occupied), H3_003N (vacant).
       https://api.census.gov/data/2020/dec/dhc

Note: H1_002N ("Occupied") is a PL 94-171 variable. In the DHC product the
same concept is H3_002N (DHC H1 is "Housing Units" with only H1_001N).

A provenance record (URLs, retrieval time, byte sizes, SHA-256, HTTP
Last-Modified, row counts) is written to data/raw/geo/site_selection_sources.json.
The pilot pipeline copies it, key-free, into the committed QA report.

The Census API key is read from CENSUS_API_KEY (.env or exported) and is never
printed, logged, or written. Failures raise; no placeholder data is written.

Usage (from the repository root):

    python src/fetch_site_selection_sources.py            # skip files already present
    python src/fetch_site_selection_sources.py --force    # re-download everything
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
RAW_GEO = ROOT / 'data' / 'raw' / 'geo'

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / '.env', override=False)
except ImportError:
    pass

STATE_FIPS = '08'
TIGER_FILES = {
    'tiger_zcta520_2020': {
        'url': 'https://www2.census.gov/geo/tiger/TIGER2020/ZCTA520/tl_2020_us_zcta520.zip',
        'file': 'tl_2020_us_zcta520.zip',
        'description': 'TIGER/Line 2020 ZIP Code Tabulation Areas (ZCTA5), national',
    },
    'tiger_tabblock20_co_2020': {
        'url': 'https://www2.census.gov/geo/tiger/TIGER2020/TABBLOCK20/tl_2020_08_tabblock20.zip',
        'file': 'tl_2020_08_tabblock20.zip',
        'description': 'TIGER/Line 2020 tabulation blocks, Colorado (with POP20/HOUSING20)',
    },
}
PL_URL = 'https://api.census.gov/data/2020/dec/pl'
PL_VARS = ['P1_001N', 'H1_001N', 'H1_002N', 'H1_003N']
PL_FILE = 'pl_2020_block_co.csv'
DHC_URL = 'https://api.census.gov/data/2020/dec/dhc'
DHC_VARS = ['P1_001N', 'H1_001N', 'H3_001N', 'H3_002N', 'H3_003N']
DHC_FILE = 'dhc_2020_zcta_housing.csv'
PROVENANCE_FILE = 'site_selection_sources.json'
LICENSE = 'U.S. Census Bureau data and TIGER/Line files: U.S. government work, public domain'


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def download(url: str, dest: Path, force: bool = False) -> dict:
    """Stream a public file to dest via a .part file; return provenance."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    head = requests.head(url, allow_redirects=True, timeout=60)
    last_modified = head.headers.get('Last-Modified')
    expected = int(head.headers['Content-Length']) if head.headers.get('Content-Length') else None
    if dest.exists() and not force:
        if expected is not None and dest.stat().st_size != expected:
            raise RuntimeError(f'{dest.name} exists but its size ({dest.stat().st_size}) differs '
                               f'from the server ({expected}); rerun with --force.')
        action = 'existing file verified by size'
    else:
        part = dest.with_suffix(dest.suffix + '.part')
        with requests.get(url, stream=True, timeout=300) as r:
            if r.status_code != 200:
                raise RuntimeError(f'Download of {url} failed with HTTP {r.status_code}.')
            with part.open('wb') as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
        if expected is not None and part.stat().st_size != expected:
            raise RuntimeError(f'Incomplete download of {url}.')
        part.replace(dest)
        action = 'downloaded'
    return {'url': url, 'file': f'data/raw/geo/{dest.name}', 'bytes': dest.stat().st_size,
            'sha256': sha256_file(dest), 'server_last_modified': last_modified,
            'action': action}


def census_get(url: str, params: dict, key: str) -> list:
    """GET a Census API table; return rows (header + data) or raise.

    Same leak guards as src/fetch_urban_affordability.py: transport errors are
    re-raised without the key-bearing URL, non-200 responses raise a status-only
    error, and the response body is never echoed.
    """
    for attempt in range(3):
        try:
            resp = requests.get(url, params={**params, 'key': key}, timeout=180)
        except requests.exceptions.RequestException as exc:
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(f'Census request to {url} failed: {type(exc).__name__} '
                               f'(key redacted from this message).') from None
        if resp.status_code in (429, 500, 502, 503, 504) and attempt < 2:
            time.sleep(2 * (attempt + 1))
            continue
        break
    if resp.status_code != 200:
        raise RuntimeError(f'Census request to {url} failed with HTTP {resp.status_code} '
                           f'(key redacted from this message).')
    try:
        rows = resp.json()
    except ValueError:
        raise RuntimeError(f'Census response from {url} was not valid JSON.') from None
    if not rows or len(rows) < 2:
        raise RuntimeError(f'Empty Census response from {url} for {params.get("for")}.')
    return rows


def write_rows(rows: list, dest: Path) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open('w', newline='', encoding='utf-8') as f:
        csv.writer(f).writerows(rows)
    return len(rows) - 1


def fetch_pl_blocks(key: str, dest: Path) -> dict:
    counties = census_get(PL_URL, {'get': 'NAME', 'for': 'county:*', 'in': f'state:{STATE_FIPS}'}, key)
    county_codes = sorted(r[counties[0].index('county')] for r in counties[1:])
    header, data = None, []
    for c in county_codes:
        rows = census_get(PL_URL, {'get': ','.join(PL_VARS), 'for': 'block:*',
                                   'in': f'state:{STATE_FIPS} county:{c}'}, key)
        if header is None:
            header = rows[0]
        elif rows[0] != header:
            raise RuntimeError(f'PL header changed for county {c}.')
        data.extend(rows[1:])
    n = write_rows([header] + data, dest)
    return {'api': PL_URL, 'product': '2020 Census Redistricting Data (PL 94-171)',
            'variables': PL_VARS, 'geography': f'block, all {len(county_codes)} Colorado counties',
            'rows': n, 'file': f'data/raw/geo/{dest.name}', 'sha256': sha256_file(dest)}


def fetch_dhc_zcta(key: str, dest: Path) -> dict:
    rows = census_get(DHC_URL, {'get': ','.join(DHC_VARS), 'for': 'zip code tabulation area:*'}, key)
    if 'zip code tabulation area' not in rows[0]:
        raise RuntimeError('Unexpected DHC ZCTA response structure.')
    n = write_rows(rows, dest)
    return {'api': DHC_URL, 'product': '2020 Census Demographic and Housing Characteristics (DHC)',
            'variables': DHC_VARS, 'geography': 'ZCTA (national)', 'rows': n,
            'file': f'data/raw/geo/{dest.name}', 'sha256': sha256_file(dest)}


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--force', action='store_true', help='re-download files that already exist')
    p.add_argument('--skip-api', action='store_true',
                   help='only download TIGER/Line files (no Census API key needed)')
    args = p.parse_args()

    prov_path = RAW_GEO / PROVENANCE_FILE
    prov = json.loads(prov_path.read_text()) if prov_path.exists() else {'sources': {}}
    prov['license'] = LICENSE
    for name, spec in TIGER_FILES.items():
        print(f'TIGER/Line: {spec["file"]} ...')
        rec = download(spec['url'], RAW_GEO / spec['file'], force=args.force)
        rec['description'] = spec['description']
        prior = prov['sources'].get(name, {})
        # Keep the original retrieval time when the bytes are unchanged.
        rec['retrieved_utc'] = (prior['retrieved_utc'] if prior.get('sha256') == rec['sha256']
                                and prior.get('retrieved_utc')
                                else datetime.now(timezone.utc).isoformat(timespec='seconds'))
        prov['sources'][name] = rec

    if not args.skip_api:
        key = os.environ.get('CENSUS_API_KEY')
        if not key:
            raise SystemExit('CENSUS_API_KEY required for the PL/DHC tables (free: '
                             'https://api.census.gov/data/key_signup.html). Set it in .env.')
        pl_dest, dhc_dest = RAW_GEO / PL_FILE, RAW_GEO / DHC_FILE
        if args.force or not pl_dest.exists():
            print('PL 94-171 block counts (all Colorado counties) ...')
            rec = fetch_pl_blocks(key, pl_dest)
            rec['retrieved_utc'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
            prov['sources']['pl94171_block_co_2020'] = rec
        if args.force or not dhc_dest.exists():
            print('DHC ZCTA housing counts (national) ...')
            rec = fetch_dhc_zcta(key, dhc_dest)
            rec['retrieved_utc'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
            prov['sources']['dhc_zcta_housing_2020'] = rec

    prov_path.write_text(json.dumps(prov, indent=2) + '\n')
    print(f'Provenance: {prov_path.relative_to(ROOT).as_posix()}')


if __name__ == '__main__':
    main()
