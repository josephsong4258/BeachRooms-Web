"""
Scrape CSULB class schedule pages and populate the Supabase database
with buildings, classrooms, and class schedules.

Usage:
    python scrape_schedules.py                # Insert into database
    python scrape_schedules.py --dry-run      # Parse only, no DB writes
"""

import argparse
import os
import re
import sys
import time
from datetime import time as dt_time

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

SEMESTER = "Fall 2026"
BASE_URL = (
    "https://web.csulb.edu/depts/enrollment/registration/class_schedule/"
    f"{SEMESTER.replace(' ', '_')}/By_Subject/"
)
BATCH_SIZE = 200
REQUEST_DELAY = 1.0
REQUEST_TIMEOUT = 30
DEFAULT_CAPACITY = 30
BUILDING_OPEN = "08:00:00"
BUILDING_CLOSE = "22:00:00"

SKIP_LOCATIONS = {"ONLINE-ONLY", "OFF-CAMP", "TBA", "NA", ""}
SKIP_BUILDING_CODES = {"CTS", "FLD", "RNG", "SWM", "OFF"}
NO_SCHEDULE = {"NA", "TBA", ""}

DAY_MAP = {"Su": 0, "M": 1, "Tu": 2, "W": 3, "Th": 4, "F": 5, "Sa": 6}
TIME_RE = re.compile(r"(\d{1,2})(?::(\d{2}))?-(\d{1,2})(?::(\d{2}))?(AM|PM)")
DIGITS_RE = re.compile(r"\d+")


def parse_days(day_str: str) -> list[int]:
    days = []
    i = 0
    while i < len(day_str):
        if day_str[i : i + 2] in DAY_MAP:
            days.append(DAY_MAP[day_str[i : i + 2]])
            i += 2
        elif day_str[i] in DAY_MAP:
            days.append(DAY_MAP[day_str[i]])
            i += 1
        else:
            raise ValueError(f"Unknown day character at position {i} in '{day_str}'")
    return days


def to_24h(hour: int, period: str) -> int:
    if period == "PM" and hour != 12:
        return hour + 12
    if period == "AM" and hour == 12:
        return 0
    return hour


def parse_time_range(time_str: str) -> tuple[dt_time, dt_time]:
    match = TIME_RE.match(time_str.strip())
    if not match:
        raise ValueError(f"Cannot parse time: '{time_str}'")

    period = match.group(5)
    start_h = to_24h(int(match.group(1)), period)
    start_m = int(match.group(2) or 0)
    end_h = to_24h(int(match.group(3)), period)
    end_m = int(match.group(4) or 0)

    if (start_h, start_m) >= (end_h, end_m):
        start_h -= 12

    return dt_time(start_h, start_m), dt_time(end_h, end_m)


def extract_floor(room_number: str) -> int | None:
    digits = DIGITS_RE.search(room_number)
    if not digits:
        return None
    num = int(digits.group())
    return 0 if num < 100 else num // 100


def make_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
    )
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session


def get_subject_urls(session: requests.Session) -> list[str]:
    resp = session.get(BASE_URL + "index.html", timeout=REQUEST_TIMEOUT)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    hrefs = (a["href"] for a in soup.find_all("a", href=True))
    subjects = dict.fromkeys(
        href for href in hrefs
        if href.endswith(".html") and href != "index.html" and "/" not in href
    )
    return [BASE_URL + href for href in subjects]


def parse_subject_page(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    sections = []

    for course_block in soup.find_all("div", class_="courseBlock"):
        h4 = course_block.find("h4")
        if not h4:
            continue

        code_span = h4.find("span", class_="courseCode")
        title_span = h4.find("span", class_="courseTitle")
        course_code = code_span.get_text(strip=True) if code_span else ""
        course_title = title_span.get_text(strip=True) if title_span else ""

        for table in course_block.find_all("table", class_="sectionTable"):
            for row in table.find_all("tr"):
                cells = row.find_all(["td", "th"])
                if len(cells) < 12 or cells[0].get("scope") == "col":
                    continue

                sections.append(
                    {
                        "course_code": course_code,
                        "course_title": course_title,
                        "days": cells[6].get_text(strip=True),
                        "time": cells[7].get_text(strip=True),
                        "location": cells[9].get_text(strip=True),
                        "instructor": cells[10].get_text(strip=True),
                    }
                )
    return sections


def scrape_sections(session: requests.Session) -> list[dict]:
    print("Fetching subject index...")
    subject_urls = get_subject_urls(session)
    print(f"Found {len(subject_urls)} subject pages\n")

    all_sections: list[dict] = []
    for i, url in enumerate(subject_urls):
        if i:
            time.sleep(REQUEST_DELAY)
        subject = url.rsplit("/", 1)[-1].removesuffix(".html")
        print(f"  [{i + 1}/{len(subject_urls)}] {subject}...", end=" ", flush=True)
        try:
            resp = session.get(url, timeout=REQUEST_TIMEOUT)
            resp.raise_for_status()
            sections = parse_subject_page(resp.text)
        except Exception as e:
            print(f"ERROR: {e}")
            continue
        all_sections.extend(sections)
        print(f"{len(sections)} sections")

    return all_sections


def build_schedule(
    sections: list[dict],
) -> tuple[list[tuple[str, str]], list[tuple[tuple[str, str], dict]], int, int]:
    rooms: dict[tuple[str, str], None] = {}
    rows: list[tuple[tuple[str, str], dict]] = []
    seen: set[tuple] = set()
    skipped = 0
    duplicates = 0

    for section in sections:
        location = section["location"]
        days_str = section["days"]
        time_str = section["time"]

        if (
            location.upper() in SKIP_LOCATIONS
            or not location.strip()
            or days_str in NO_SCHEDULE
            or time_str in NO_SCHEDULE
        ):
            skipped += 1
            continue

        if "-" not in location:
            print(f"  WARN: unusual location format: {location}")
            skipped += 1
            continue

        building_code, room_number = location.split("-", 1)
        if building_code in SKIP_BUILDING_CODES:
            skipped += 1
            continue

        try:
            day_indices = parse_days(days_str)
            start_time, end_time = parse_time_range(time_str)
        except ValueError as e:
            print(f"  WARN: parse error: {e} (section: {section})")
            skipped += 1
            continue

        room = (building_code, room_number)
        rooms[room] = None
        start, end = start_time.isoformat(), end_time.isoformat()

        for day in day_indices:
            key = (room, day, start, end, section["course_code"])
            if key in seen:
                duplicates += 1
                continue
            seen.add(key)
            rows.append(
                (
                    room,
                    {
                        "semester": SEMESTER,
                        "day_of_week": day,
                        "start_time": start,
                        "end_time": end,
                        "course_code": section["course_code"],
                        "course_title": section["course_title"],
                        "instructor_name": section["instructor"],
                    },
                )
            )

    return list(rooms), rows, skipped, duplicates


def chunked(items: list, size: int = BATCH_SIZE):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def upsert_rooms(supabase_client, rooms: list[tuple[str, str]]) -> dict[tuple[str, str], str]:
    building_codes = list(dict.fromkeys(code for code, _ in rooms))
    building_ids: dict[str, str] = {}
    for chunk in chunked(building_codes):
        result = (
            supabase_client.table("buildings")
            .upsert(
                [
                    {"code": code, "weekday_open": BUILDING_OPEN, "weekday_close": BUILDING_CLOSE}
                    for code in chunk
                ],
                on_conflict="code",
            )
            .execute()
        )
        building_ids.update({row["code"]: row["id"] for row in result.data})

    building_codes_by_id = {v: k for k, v in building_ids.items()}
    classroom_ids: dict[tuple[str, str], str] = {}
    for chunk in chunked(rooms):
        result = (
            supabase_client.table("classrooms")
            .upsert(
                [
                    {
                        "building_id": building_ids[code],
                        "room_number": room_number,
                        "capacity": DEFAULT_CAPACITY,
                        "floor": extract_floor(room_number),
                    }
                    for code, room_number in chunk
                ],
                on_conflict="building_id,room_number",
            )
            .execute()
        )
        classroom_ids.update(
            {
                (building_codes_by_id[row["building_id"]], row["room_number"]): row["id"]
                for row in result.data
            }
        )

    return classroom_ids


def load_schedule(supabase_client, rooms, rows) -> None:
    classroom_ids = upsert_rooms(supabase_client, rooms)
    records = [{"classroom_id": classroom_ids[room], **row} for room, row in rows]

    print("Clearing all existing schedules...")
    supabase_client.table("class_schedules").delete().gte("created_at", "1970-01-01").execute()

    for chunk in chunked(records):
        supabase_client.table("class_schedules").insert(chunk).execute()


def request_revalidation():
    url = os.environ.get("REVALIDATE_URL")
    secret = os.environ.get("REVALIDATE_SECRET")
    if not url or not secret:
        print("  (REVALIDATE_URL/REVALIDATE_SECRET not set — app cache expires on its own within an hour)")
        return
    try:
        resp = requests.post(url, headers={"x-revalidate-secret": secret}, timeout=10)
        resp.raise_for_status()
        print("  Web app cache revalidated")
    except Exception as e:
        print(f"  WARN: cache revalidation failed: {e}")


def main():
    parser = argparse.ArgumentParser(description="Scrape CSULB class schedules")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse pages and print stats without writing to the database",
    )
    args = parser.parse_args()

    supabase_client = None
    if not args.dry_run:
        load_dotenv()
        url = os.environ.get("SUPABASE_URL")
        key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        if not url or not key:
            print("ERROR: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set in .env")
            sys.exit(1)

        from supabase import create_client

        supabase_client = create_client(url, key)

    with make_session() as session:
        all_sections = scrape_sections(session)
    print(f"\nParsed {len(all_sections)} total sections")

    if not all_sections:
        print("ERROR: no sections parsed — leaving existing data untouched")
        sys.exit(1)

    rooms, rows, skipped, duplicates = build_schedule(all_sections)

    if not args.dry_run:
        print("\nInserting...")
        load_schedule(supabase_client, rooms, rows)
        request_revalidation()

    print("\nDone!")
    print(f"  Buildings: {len({code for code, _ in rooms})}")
    print(f"  Classrooms: {len(rooms)}")
    print(f"  Schedule rows {'would insert' if args.dry_run else 'inserted'}: {len(rows)}")
    print(f"  Duplicate sections collapsed (same room/day/time): {duplicates}")
    print(f"  Sections skipped (online/TBA/unknown): {skipped}")


if __name__ == "__main__":
    main()
