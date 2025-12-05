import csv
import os
import sys
import time
from typing import Dict, List, Optional

import requests

PLACES_SEARCH_URL = "https://maps.googleapis.com/maps/api/place/textsearch/json"
PLACES_DETAILS_URL = "https://maps.googleapis.com/maps/api/place/details/json"
DEFAULT_REGION = "dz"  # country code for Algeria
OUTPUT_PATH = "google_clinics_best.csv"

# Keywords in French and Arabic for comprehensive search
SEARCH_QUERIES = [
    "clinique Algérie",
    "clinique privée Algérie",
    "dentiste Algérie",
    "chirurgien dentiste Algérie",
    "cabinet médical Algérie",
    "polyclinique Algérie",
    "hôpital privé Algérie",
    "مستشفى خاص الجزائر",  # private hospital Algeria (Arabic)
    "عيادة طبية الجزائر",  # medical clinic Algeria (Arabic)
    "طبيب أسنان الجزائر",  # dentist Algeria (Arabic)
    "مستوصف الجزائر",  # dispensary Algeria (Arabic)
]


def get_api_key() -> str:
    api_key = os.getenv("GOOGLE_PLACES_API_KEY")
    if not api_key:
        raise SystemExit("Veuillez definir la variable d'environnement GOOGLE_PLACES_API_KEY.")
    return api_key


def text_search(api_key: str, query: str, region: str) -> List[Dict]:
    results: List[Dict] = []
    params = {
        "key": api_key,
        "query": query,
        "region": region,
        "type": "hospital",  # type proche; Google n'a pas un type explicite "clinic"
        "language": "fr",
    }
    next_page_token: Optional[str] = None

    while True:
        if next_page_token:
            params["pagetoken"] = next_page_token
            # Le token met ~2 s avant d'etre actif
            time.sleep(2.1)
        resp = requests.get(PLACES_SEARCH_URL, params=params, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        status = data.get("status")
        if status not in ("OK", "ZERO_RESULTS", "INVALID_REQUEST"):
            raise SystemExit(f"Places TextSearch status: {status} -> {data}")
        results.extend(data.get("results", []))
        next_page_token = data.get("next_page_token")
        if not next_page_token:
            break
    return results


def get_details(api_key: str, place_id: str) -> Dict:
    params = {
        "key": api_key,
        "place_id": place_id,
        "language": "fr",
        "fields": "formatted_phone_number,international_phone_number,website",  # email non fourni
    }
    resp = requests.get(PLACES_DETAILS_URL, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    if data.get("status") not in ("OK", "ZERO_RESULTS", "NOT_FOUND"):
        raise SystemExit(f"Places Details status: {data.get('status')} for {place_id}")
    return data.get("result", {})


def normalize_rows(search_results: List[Dict], api_key: str, fetch_details: bool = True) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    total = len(search_results)
    print(f"[*] Fetching details for {total} places...")
    for idx, item in enumerate(search_results):
        if (idx + 1) % 10 == 0:
            print(f"    [{idx + 1}/{total}] details fetched...")
        place_id = item.get("place_id", "")
        details: Dict[str, str] = {}
        if fetch_details and place_id:
            details = get_details(api_key, place_id)
            # petite pause pour ne pas spammer
            time.sleep(0.1)

        phone = details.get("international_phone_number") or details.get("formatted_phone_number") or ""
        website = details.get("website", "")
        location = item.get("geometry", {}).get("location", {})

        rows.append(
            {
                "name": item.get("name", ""),
                "rating": str(item.get("rating", "")),
                "user_ratings_total": str(item.get("user_ratings_total", "")),
                "formatted_address": item.get("formatted_address", ""),
                "phone": phone,
                "website": website,
                "place_id": place_id,
                "business_status": item.get("business_status", ""),
                "latitude": str(location.get("lat", "")),
                "longitude": str(location.get("lng", "")),
            }
        )
    print(f"[+] All details fetched successfully")


def save_sorted(rows: List[Dict[str, str]], path: str) -> None:
    if not rows:
        print("[!] No data to write.")
        return
    print(f"[*] Sorting {len(rows)} unique places by rating...\"\"\"")
    rows.sort(
        key=lambda r: (
            -(float(r["rating"]) if r.get("rating") else -1),
            -(int(r["user_ratings_total"]) if r.get("user_ratings_total") else -1),
            r.get("name", ""),
        )
    )
    print(f"[+] Sorting complete\"\"\"")
    fieldnames = list(rows[0].keys())
    print(f"[*] Writing CSV to {path}...\"\"\"")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    print(f"[+] Successfully saved {len(rows)} rows to {path}\"\"\")")


def main(argv: List[str]) -> None:
    api_key = get_api_key()
    out_path = argv[1] if len(argv) > 1 else OUTPUT_PATH

    print("\n" + "="*60)
    print("Google Places Clinics Scraper - Best Rated")
    print("="*60)
    print(f"[*] Output file: {out_path}")
    print(f"[*] Search queries: {len(SEARCH_QUERIES)}")
    print()

    all_results: List[Dict] = []
    for idx, query in enumerate(SEARCH_QUERIES, 1):
        print(f"[{idx}/{len(SEARCH_QUERIES)}] Searching: '{query}'")
        search_results = text_search(api_key, query=query, region=DEFAULT_REGION)
        print(f"    -> Found {len(search_results)} places")
        all_results.extend(search_results)
        time.sleep(1)  # petite pause entre chaque requete

    # Déduplicate par place_id
    print(f"\n[*] Deduplicating {len(all_results)} results by place_id...")
    unique_results = {}
    for place in all_results:
        pid = place.get("place_id")
        if pid not in unique_results:
            unique_results[pid] = place
    all_results = list(unique_results.values())
    print(f"[+] Total unique places: {len(all_results)}")

    rows = normalize_rows(all_results, api_key, fetch_details=True)
    save_sorted(rows, out_path)
    print(f"[+] Script complete!\n")


if __name__ == "__main__":
    main(sys.argv)
