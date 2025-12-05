import csv
import sys
import time
from typing import Dict, List

import requests

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
USER_AGENT = "clinics-dz-scraper/1.0 (contact: your-email@example.com)"
COMPLETENESS_FIELDS = [
    "name",
    "phone",
    "email",
    "website",
    "street",
    "city",
    "state",
    "postcode",
]

# Keywords in French and Arabic for comprehensive search
FRENCH_KEYWORDS = [
    "clinique", "clinique privée",
    "cabinet dentaire", "dentiste", "chirurgien dentiste",
    "polyclinique privée",
]

ARABIC_KEYWORDS = [
    "عيادة", "عيادة خاصة",  # clinic, private clinic
    "طبيب أسنان", "عيادة الأسنان", "عيادة الأسنان الخاصة",  # dentist, dental clinic, private dental clinic
    "عيادة طبية خاصة",  # private medical clinic
]


def build_query() -> str:
    """Return an Overpass QL query for private clinics and dentists in Algeria."""
    # Build keyword regex for name matching (case-insensitive)
    all_keywords = FRENCH_KEYWORDS + ARABIC_KEYWORDS
    keyword_regex = "|".join(all_keywords)
    
    return f"""
    [out:json][timeout:120];
    area["ISO3166-1"="DZ"][admin_level=2]->.searchArea;
    (
      node["amenity"="clinic"](area.searchArea);
      way["amenity"="clinic"](area.searchArea);
      relation["amenity"="clinic"](area.searchArea);
      node["amenity"="dentist"](area.searchArea);
      way["amenity"="dentist"](area.searchArea);
      relation["amenity"="dentist"](area.searchArea);
      node["name"~"({keyword_regex})", i](area.searchArea);
      way["name"~"({keyword_regex})", i](area.searchArea);
      relation["name"~"({keyword_regex})", i](area.searchArea);
    );
    out center tags;
    """


def fetch_data() -> Dict:
    headers = {"User-Agent": USER_AGENT}
    print("[*] Fetching data from Overpass API...")
    print(f"    URL: {OVERPASS_URL}")
    resp = requests.post(OVERPASS_URL, data={"data": build_query()}, headers=headers, timeout=300)
    resp.raise_for_status()
    print("[+] Overpass API response received successfully")
    return resp.json()


def to_rows(data: Dict) -> List[Dict[str, str]]:
    rows: List[Dict[str, str]] = []
    elements = data.get("elements", [])
    print(f"[*] Processing {len(elements)} elements from API response...")
    for i, el in enumerate(elements):
        tags = el.get("tags", {})
        lat = el.get("lat") or el.get("center", {}).get("lat")
        lon = el.get("lon") or el.get("center", {}).get("lon")
        if (i + 1) % 100 == 0:
            print(f"    [{i + 1}/{len(elements)}] processed...")
        rows.append(
            {
                "name": tags.get("name", ""),
                "phone": tags.get("phone") or tags.get("contact:phone") or "",
                "email": tags.get("email") or tags.get("contact:email") or "",
                "website": tags.get("website") or tags.get("contact:website") or "",
                "street": tags.get("addr:street", ""),
                "city": tags.get("addr:city", ""),
                "state": tags.get("addr:state", ""),
                "postcode": tags.get("addr:postcode", ""),
                "latitude": str(lat) if lat is not None else "",
                "longitude": str(lon) if lon is not None else "",
                "osm_id": str(el.get("id", "")),
                "osm_type": el.get("type", ""),
            }
        )
    return rows


def completeness_score(row: Dict[str, str]) -> int:
    return sum(1 for key in COMPLETENESS_FIELDS if row.get(key, "").strip())


def save_csv(rows: List[Dict[str, str]], path: str) -> None:
    if not rows:
        print("[!] No data to write.")
        return
    fieldnames = list(rows[0].keys())
    print(f"[*] Sorting {len(rows)} rows by completeness...")
    # Sort rows so the most complete (phone/email/adresse/…) appear first.
    rows.sort(key=lambda r: (-completeness_score(r), r.get("name", "")))
    print("[+] Sorting complete")

    # utf-8-sig ajoute le BOM pour un affichage correct de l'arabe dans Excel.
    print(f"[*] Writing CSV to {path}...")
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    print(f"[+] Successfully saved {len(rows)} rows to {path}")


def main(argv: List[str]) -> None:
    out_path = argv[1] if len(argv) > 1 else "clinics_algeria.csv"
    print("\n" + "="*60)
    print("Clinics Algeria Scraper - OpenStreetMap/Overpass")
    print("="*60)
    print(f"[*] Output file: {out_path}")
    print(f"[*] Keywords: {len(FRENCH_KEYWORDS)} French + {len(ARABIC_KEYWORDS)} Arabic")
    print()
    
    try:
        data = fetch_data()
    except requests.HTTPError as exc:
        print(f"[!] HTTP error: {exc}")
        sys.exit(1)
    except requests.RequestException as exc:
        print(f"[!] Network error: {exc}")
        sys.exit(1)

    rows = to_rows(data)
    save_csv(rows, out_path)
    
    print(f"[+] All done! Waiting 1 sec before exit...")
    # Be polite to the API in case the user wraps this in a loop.
    time.sleep(1)
    print("[+] Exit complete.\n")


if __name__ == "__main__":
    main(sys.argv)
