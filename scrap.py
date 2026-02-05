import requests
from bs4 import BeautifulSoup
import urllib.parse
import json
import os
import re
import time

# =============================
# CONFIG
# =============================
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64)",
    "Accept-Language": "en-US,en;q=0.9",
}

BASE_URL = "https://cinesubz.lk/movies/"
PROGRESS_FILE = "progress.json"
OUTPUT_FILE = "movies_output.ts"

# =============================
# HELPERS
# =============================
def get_soup(url):
    r = requests.get(url, headers=HEADERS, timeout=20)
    r.raise_for_status()
    return BeautifulSoup(r.text, "lxml")


def clean_title(text):
    """Clean title: remove Sinhala, (Year), | NEW"""
    text = text.split("Sinhala")[0]
    text = re.sub(r"\(\d{4}\)", "", text)
    text = re.sub(r"\|\s*NEW", "", text, flags=re.IGNORECASE)
    return text.strip()


def extract_language(soup):
    tag = soup.select_one("span.data-keywords-inline a")
    return tag.text.strip() if tag else "English"


def extract_genre(soup):
    """
    Extract only ONE meaningful genre from <div class="details-genre">
    Skip .NEW, CineSubz, English
    """
    skip_words = {".NEW", "CineSubz", "English","#cineru","#baiscope","#zoom"}
    genre_div = soup.select_one("div.details-genre")
    if genre_div:
        for a in genre_div.find_all("a"):
            g = a.text.strip()
            if g not in skip_words:
                return re.sub(r"[^\w\s-]", "", g)  # clean
    return "Unknown"


def build_download_url(original_url, title, year, language, quality="720p"):
    parsed = urllib.parse.urlparse(original_url)
    parts = parsed.path.split("/")
    server_path = "/".join(parts[1:3])

    filename = f"{title} ({year}) {language} WEB-[CineSubz.co]-{quality}"
    encoded = urllib.parse.quote(filename, safe="[]()-")

    return f"https://bot.sonic-cloud.online/{server_path}/{encoded}?ext=mp4"


def load_progress():
    if os.path.exists(PROGRESS_FILE):
        with open(PROGRESS_FILE, "r") as f:
            return json.load(f)
    return {"page": 1, "movie_index": 0, "id": 1}


def save_progress(page, movie_index, movie_id):
    with open(PROGRESS_FILE, "w") as f:
        json.dump({"page": page, "movie_index": movie_index, "id": movie_id}, f, indent=2)


# =============================
# INIT OUTPUT FILE
# =============================
if not os.path.exists(OUTPUT_FILE):
    with open(OUTPUT_FILE, "w") as f:
        f.write(
"""export interface Movie {
  id: number;
  title: string;
  year: number;
  rating: number;
  genre: string;
  image: string;
  language: string;
  download: string;
}

export const movies: Movie[] = [
"""
        )

# =============================
# START SCRAPING
# =============================
progress = load_progress()
movie_id = progress["id"]
page = progress["page"]

try:
    while True:
        page_url = BASE_URL if page == 1 else f"{BASE_URL}page/{page}/"
        print(f"[PAGE] {page_url}")

        soup = get_soup(page_url)
        boxes = soup.select("div.item-box")
        if not boxes:
            break

        movie_links = []
        for box in boxes:
            a = box.find("a", href=True)
            if a and "Sinhala Subtitles" in a.get("title", ""):
                movie_links.append(a["href"])

        movie_links = list(dict.fromkeys(movie_links))

        for idx, movie_url in enumerate(movie_links):
            if page == progress["page"] and idx < progress["movie_index"]:
                continue

            s = get_soup(movie_url)

            # TITLE
            title_tag = s.select_one("div.gall-item a[title]")
            raw_title = title_tag["title"] if title_tag else s.find("h1").text
            title = clean_title(raw_title)

            # YEAR
            year = None
            for p in s.select("div.info-col p"):
                if "Year:" in p.text:
                    a = p.find("a")
                    if a:
                        year = int(a.text.strip())

            # LANGUAGE
            language = extract_language(s)

            # RATING
            rating = 0.0
            imdb = s.select_one("span.data-imdb")
            if imdb:
                try:
                    rating = float(imdb.text.replace("IMDb:", "").strip())
                except:
                    rating = 0.0

            # GENRE (ONLY FIRST MEANINGFUL)
            genre = extract_genre(s)

            # IMAGE
            poster = s.select_one("img.poster-img")
            image = poster["src"] if poster else ""

            # DOWNLOAD
            final_download = ""
            btn = s.select_one("a.movie-download-button")
            if btn and year:
                d_soup = get_soup(btn["href"])
                link = d_soup.select_one("a#link")
                if link:
                    final_download = build_download_url(
                        link["href"], title, year, language
                    )

            # WRITE OUTPUT
            with open(OUTPUT_FILE, "a") as f:
                f.write(
f"""  {{
    id: {movie_id},
    title: '{title}',
    year: {year},
    rating: {rating},
    genre: '{genre}',
    image: '{image}',
    language: '{language}',
    download: '{final_download}'
  }},\n"""
                )

            print(f"[SAVED] {movie_id} | {title} | {genre}")

            movie_id += 1
            save_progress(page, idx + 1, movie_id)
            time.sleep(1)

        page += 1
        save_progress(page, 0, movie_id)

except KeyboardInterrupt:
    print("\n[STOPPED] Progress saved.")

finally:
    with open(OUTPUT_FILE, "a") as f:
        f.write("];\n")

    print("Done.")
