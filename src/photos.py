"""Real photos beside the bullet cards, picked by what each section talks about.

The library in assets/photos/ was chosen by hand and checked by eye: free-licence
photos from Pexels and from Flickr via Openverse (CC BY / CC BY-SA only, so they
may be used on a monetised channel). photos.json keeps each photo's credit.

Rules the picker keeps:
- A photo is only ever "ภาพประกอบ" (an illustration), never presented as a named
  person in the script or as a real case.
- Each video shows 8 to 12 photos, never two sections in a row, never the same
  photo twice, and different videos start from different photos.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "assets" / "photos"

MIN_PHOTOS = 8
MAX_PHOTOS = 12
MIN_SECONDS = 7.0  # shorter sections change too fast for a photo to register
PHOTO_LAYOUTS = {"points", "warning"}

# Words in a section that call for each theme. Heading and on-screen lines count
# double, because they are what the viewer reads while the photo is up.
THEME_WORDS: dict[str, tuple[str, ...]] = {
    "scam": ("มิจฉาชีพ", "หลอก", "รหัส", "OTP", "โอน", "ปลอม", "ลิงก์", "ปลดล็อก", "แอบอ้าง", "กับดัก"),
    "phone": ("โทร", "สาย", "ข้อความ", "ไลน์", "LINE", "แชร์", "โพสต์", "มือถือ", "แอป", "กลุ่มญาติ", "ข่าว"),
    "bank": ("ธนาคาร", "บัญชี", "ถอน", "เงินเข้า", "สลิป", "ATM", "ตู้", "พร้อมเพย์", "โอนเข้า"),
    "office": ("ท้องถิ่น", "อบต", "เทศบาล", "สำนักงาน", "เจ้าหน้าที่", "หน่วยงาน", "ยื่น", "กรม", "เขต", "อำเภอ", "สายด่วน"),
    "documents": ("เอกสาร", "บัตรประชาชน", "ทะเบียนบ้าน", "กรอก", "แบบฟอร์ม", "ลงทะเบียน", "สำเนา", "จด", "หลักฐาน"),
    "house": ("ซ่อมบ้าน", "บ้านไม้", "สภาพบ้าน", "ซ่อม", "หลังคา", "บันได", "ห้องน้ำ", "ราวจับ", "ที่อยู่", "ย้ายทะเบียน"),
    "shop": ("ร้าน", "สินค้า", "ธงฟ้า", "ซื้อ", "ตลาด", "วงเงิน"),
    "transport": ("เดินทาง", "รถ", "ขนส่ง", "รถไฟ", "รถเมล์"),
    "utilities": ("ค่าไฟ", "ค่าน้ำ", "ไฟฟ้า", "ประปา", "ก๊าซ", "มิเตอร์"),
    "health": ("สุขภาพ", "โรงพยาบาล", "พิการ", "ป่วย", "ติดเตียง", "รถเข็น", "หมอ", "ล้ม"),
    "temple": ("ศพ", "ฌาปนกิจ", "เสียชีวิต", "วัด", "งานศพ", "ทำบุญ"),
    "calendar": ("วันที่", "งวด", "ปฏิทิน", "รอบ", "กำหนด", "เดือน"),
    "family": ("ลูก", "หลาน", "ญาติ", "ครอบครัว", "คนในบ้าน", "ผู้ดูแล"),
    "elder": ("ผู้สูงอายุ", "ยาย", "ผู้ใหญ่", "วัย", "เบี้ยยังชีพ", "อายุ"),
}
FALLBACK_THEMES = ("elder", "family")


def load_library() -> list[dict]:
    index = LIBRARY / "photos.json"
    if not index.is_file():
        return []
    photos = json.loads(index.read_text(encoding="utf-8"))
    return [photo for photo in photos if (LIBRARY / photo["file"]).is_file()]


def _scores(piece: dict, narration: str) -> dict[str, int]:
    shown = " ".join([piece.get("heading", ""), *piece.get("lines", [])])
    scores: dict[str, int] = {}
    for theme, words in THEME_WORDS.items():
        score = sum(2 * shown.count(word) + narration.count(word) for word in words)
        if score:
            scores[theme] = score
    return scores


def _seed(text: str) -> int:
    return int(hashlib.sha1(text.encode("utf-8")).hexdigest()[:8], 16)


def choose(pieces: list[dict], script: dict, library: list[dict] | None = None) -> list[dict]:
    """Mark up to MAX_PHOTOS pieces with piece["photo"]; return the photos used."""
    library = load_library() if library is None else library
    if not library:
        return []
    narrations = {section["heading"]: section.get("narration", "") for section in script.get("sections", [])}
    eligible = []
    for index, piece in enumerate(pieces):
        if index == 0 or index == len(pieces) - 1:
            continue  # opening and closing cards stay clean
        if piece.get("layout") not in PHOTO_LAYOUTS or piece["end"] - piece["start"] < MIN_SECONDS:
            continue
        scores = _scores(piece, narrations.get(piece["heading"], ""))
        best = max(scores.items(), key=lambda item: item[1]) if scores else (None, 0)
        eligible.append((index, best[0], best[1], scores))

    # Strongest matches first, keeping a gap of at least one section between photos.
    taken: dict[int, str | None] = {}
    for index, theme, score, _ in sorted(eligible, key=lambda item: -item[2]):
        if len(taken) >= MAX_PHOTOS or not theme:
            continue
        if index - 1 in taken or index + 1 in taken:
            continue
        taken[index] = theme
    # Too few strong matches: fill evenly spaced gaps with everyday photos of older people.
    if len(taken) < MIN_PHOTOS:
        for index, _theme, _score, _ in eligible:
            if len(taken) >= MIN_PHOTOS:
                break
            if index in taken or index - 1 in taken or index + 1 in taken:
                continue
            taken[index] = None

    by_theme: dict[str, list[dict]] = {}
    for photo in library:
        by_theme.setdefault(photo["theme"], []).append(photo)
    seed = _seed(script.get("id") or script.get("title", ""))
    for theme, photos in by_theme.items():
        shift = seed % len(photos)
        by_theme[theme] = photos[shift:] + photos[:shift]
    used: set[str] = set()
    fallback_turn = seed

    def take(theme: str | None, scores: dict[str, int]) -> dict | None:
        nonlocal fallback_turn
        order = [theme] if theme else []
        order += [name for name, _ in sorted(scores.items(), key=lambda item: -item[1]) if name not in order]
        for offset in range(len(FALLBACK_THEMES)):
            order.append(FALLBACK_THEMES[(fallback_turn + offset) % len(FALLBACK_THEMES)])
        for name in order:
            for photo in by_theme.get(name, []):
                if photo["file"] not in used:
                    used.add(photo["file"])
                    if name in FALLBACK_THEMES and name != theme:
                        fallback_turn += 1
                    return photo
        return None

    scores_of = {index: scores for index, _, _, scores in eligible}
    chosen = []
    for index in sorted(taken):
        photo = take(taken[index], scores_of[index])
        if photo:
            pieces[index]["photo"] = photo
            chosen.append(photo)
    return chosen


def credits(photos: list[dict]) -> str:
    """Credit lines for the description. CC BY needs title, author, source and licence."""
    if not photos:
        return ""
    seen: set[str] = set()
    pexels: list[str] = []
    cc: list[str] = []
    for photo in photos:
        if photo["file"] in seen:
            continue
        seen.add(photo["file"])
        if photo["source"] == "Pexels":
            if photo["author"] not in pexels:
                pexels.append(photo["author"])
        else:
            title = photo.get("title") or "ภาพ"
            cc.append(f"- \"{title}\" โดย {photo['author']} ({photo['license']}) {photo['page']}")
    lines = ["ภาพประกอบ (ไม่ใช่บุคคลหรือสถานที่ในเรื่องที่เล่า)"]
    if pexels:
        lines.append("- Pexels: " + ", ".join(pexels))
    lines.extend(cc)
    return "\n".join(lines)
