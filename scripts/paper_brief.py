#!/usr/bin/env python3
"""Generate a journal-only paper brief with stacked HTML history."""

from __future__ import annotations

import html
import json
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterable


KST = timezone(timedelta(hours=9))
ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "paper_brief_config.json"
STATE_PATH = ROOT / "data" / "paper_brief_state.json"
REPORT_DIR = ROOT / "reports"

DEFAULT_CONFIG = {
    "journal_name": "Automation in Construction",
    "journal_issn": "1872-7891",
    "journal_query_rows": 12,
    "latest_display_count": 5,
}


@dataclass
class Paper:
    paper_id: str
    title: str
    source: str
    published_date: str
    url: str
    doi: str
    abstract: str
    why_it_matters: str
    is_new: bool


def ensure_config() -> dict:
    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(
            json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return DEFAULT_CONFIG
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def ensure_dirs() -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_DIR.mkdir(parents=True, exist_ok=True)


def load_state() -> dict:
    if not STATE_PATH.exists():
        return {"seen_ids": [], "last_run_at": None, "history": []}
    data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    data.setdefault("seen_ids", [])
    data.setdefault("last_run_at", None)
    data.setdefault("history", [])
    return data


def save_state(seen_ids: Iterable[str], history: list[dict]) -> None:
    payload = {
        "seen_ids": sorted(set(seen_ids)),
        "last_run_at": datetime.now(KST).isoformat(timespec="seconds"),
        "history": history,
    }
    STATE_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def fetch_json(url: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "paper-brief-agent/1.0 (mailto:paper-brief@example.com)",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def clean_text(value: str) -> str:
    if not value:
        return ""
    text = html.unescape(value)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def invert_openalex_abstract(index: dict | None) -> str:
    if not index:
        return ""
    positions: list[tuple[int, str]] = []
    for word, items in index.items():
        for position in items:
            positions.append((position, word))
    positions.sort(key=lambda item: item[0])
    return " ".join(word for _, word in positions)


def normalize_date(parts: list[int] | None, fallback: str = "") -> str:
    if parts:
        year = parts[0]
        month = parts[1] if len(parts) > 1 else 1
        day = parts[2] if len(parts) > 2 else 1
        return f"{year:04d}-{month:02d}-{day:02d}"
    return fallback or "날짜 미상"


def build_reason(source: str) -> str:
    if source == "Automation in Construction":
        return "지정 저널에서 확인된 최신 논문입니다."
    return "지정 저널의 최근 흐름을 보기 위한 참고 논문입니다."


def journal_papers_from_openalex(journal_name: str, journal_issn: str, rows: int, seen_ids: set[str]) -> list[Paper]:
    params = urllib.parse.urlencode(
        {
            "filter": f"primary_location.source.issn:{journal_issn}",
            "sort": "publication_date:desc",
            "per-page": str(rows),
            "mailto": "paper-brief-agent@example.com",
        }
    )
    data = fetch_json(f"https://api.openalex.org/works?{params}")
    items = data.get("results", [])
    papers: list[Paper] = []

    for item in items:
        source = clean_text(
            item.get("primary_location", {}).get("source", {}).get("display_name", "")
        )
        if source.lower() != journal_name.lower():
            continue

        title = clean_text(item.get("display_name", "Untitled"))
        doi = clean_text(item.get("doi", ""))
        paper_id = clean_text(item.get("id", "")) or doi or title
        abstract = clean_text(invert_openalex_abstract(item.get("abstract_inverted_index")))
        published = clean_text(item.get("publication_date", "")) or "날짜 미상"
        url = clean_text(item.get("primary_location", {}).get("landing_page_url", "")) or doi

        papers.append(
            Paper(
                paper_id=paper_id,
                title=title,
                source=source,
                published_date=published,
                url=url,
                doi=doi,
                abstract=abstract,
                why_it_matters=build_reason(source),
                is_new=paper_id not in seen_ids,
            )
        )

    papers.sort(key=lambda paper: paper.published_date, reverse=True)
    return papers


def paper_card_html(paper: Paper) -> str:
    badge = "신규" if paper.is_new else "최근"
    doi_text = paper.doi if paper.doi else "DOI 없음"
    link = paper.url or "#"
    return f"""
    <article class="card">
      <div class="topline">
        <span class="badge">{html.escape(badge)}</span>
        <span class="date">{html.escape(paper.published_date)}</span>
      </div>
      <h3>{html.escape(paper.title)}</h3>
      <p class="source">{html.escape(paper.source)}</p>
      <p class="doi"><strong>DOI</strong> {html.escape(doi_text)}</p>
      <p><strong>의미</strong> {html.escape(paper.why_it_matters)}</p>
      <a href="{html.escape(link)}" target="_blank" rel="noreferrer">논문 링크 열기</a>
    </article>
    """


def build_html_report(today_papers: list[Paper], history: list[dict], config: dict, run_at: str) -> str:
    latest_cards = "".join(paper_card_html(paper) for paper in today_papers)
    history_sections = []

    for entry in reversed(history):
        cards = []
        for raw_paper in entry["papers"]:
            cards.append(
                paper_card_html(
                    Paper(
                        paper_id=raw_paper["paper_id"],
                        title=raw_paper["title"],
                        source=raw_paper["source"],
                        published_date=raw_paper["published_date"],
                        url=raw_paper["url"],
                        doi=raw_paper.get("doi", ""),
                        abstract=raw_paper.get("abstract", ""),
                        why_it_matters=raw_paper.get("why_it_matters", "지정 저널의 최근 흐름입니다."),
                        is_new=False,
                    )
                )
            )
        history_sections.append(
            f"""
            <details class="history-block">
              <summary>{html.escape(entry['run_at'])} 브리핑</summary>
              <div class="grid">{''.join(cards)}</div>
            </details>
            """
        )

    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Automation in Construction 브리핑</title>
  <style>
    :root {{
      --bg: #f4efe6;
      --panel: #fffdf9;
      --ink: #1f1b16;
      --muted: #6c645b;
      --accent: #9f4a00;
      --accent-soft: #fde7c3;
      --border: #e7dece;
      --shadow: 0 18px 46px rgba(62, 41, 13, 0.10);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      color: var(--ink);
      font-family: "Segoe UI", "Malgun Gothic", sans-serif;
      background:
        radial-gradient(circle at top left, #fff8ed 0, transparent 30%),
        linear-gradient(180deg, #faf7f1 0%, var(--bg) 100%);
    }}
    .wrap {{
      max-width: 1080px;
      margin: 0 auto;
      padding: 32px 20px 64px;
    }}
    .hero {{
      padding: 30px;
      border-radius: 28px;
      background: linear-gradient(135deg, #2f2419 0%, #73440c 100%);
      color: #fffdf8;
      box-shadow: var(--shadow);
    }}
    .hero h1 {{
      margin: 0 0 10px;
      font-size: clamp(28px, 5vw, 44px);
      line-height: 1.08;
    }}
    .hero p {{
      margin: 0;
      color: #f4e7d4;
      line-height: 1.7;
    }}
    .status {{
      margin-top: 16px;
      display: inline-flex;
      padding: 8px 12px;
      border-radius: 999px;
      background: rgba(255,255,255,0.12);
      font-size: 13px;
      font-weight: 700;
    }}
    h2 {{
      margin: 28px 0 14px;
      font-size: 24px;
    }}
    .hint {{
      margin: 0 0 18px;
      color: var(--muted);
      line-height: 1.7;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
      gap: 16px;
    }}
    .card {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 22px;
      padding: 18px;
      box-shadow: 0 10px 28px rgba(74, 50, 17, 0.06);
    }}
    .topline {{
      display: flex;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 12px;
      align-items: center;
    }}
    .badge {{
      display: inline-flex;
      align-items: center;
      padding: 6px 10px;
      border-radius: 999px;
      background: #2f2419;
      color: #fff;
      font-size: 12px;
      font-weight: 700;
    }}
    .date, .source, .doi {{
      color: var(--muted);
      font-size: 13px;
    }}
    .card h3 {{
      margin: 0 0 8px;
      font-size: 20px;
      line-height: 1.35;
    }}
    .card p {{
      margin: 10px 0;
      line-height: 1.6;
    }}
    a {{
      display: inline-block;
      margin-top: 10px;
      color: var(--accent);
      font-weight: 700;
      text-decoration: none;
    }}
    a:hover {{
      text-decoration: underline;
    }}
    .history-block {{
      margin-top: 14px;
      border: 1px solid var(--border);
      background: rgba(255,255,255,0.55);
      border-radius: 18px;
      padding: 14px 16px;
    }}
    .history-block summary {{
      cursor: pointer;
      font-weight: 700;
      color: #3d2a12;
      margin-bottom: 14px;
    }}
  </style>
</head>
<body>
  <main class="wrap">
    <section class="hero">
      <h1>Automation in Construction 브리핑</h1>
      <p>모니터링 저널: {html.escape(config['journal_name'])}<br>마지막 갱신: {html.escape(run_at)}</p>
      <div class="status">매일 오전 9시에 자동으로 새 브리핑이 생성됩니다.</div>
    </section>

    <h2>오늘 기준 최신 논문</h2>
    <p class="hint">오전 9시에 자동 실행되며, 새 논문이 없어도 저널의 최신 논문 목록은 계속 표시합니다. 제목은 원문 그대로 두고 DOI와 링크를 함께 보여줍니다.</p>
    <section class="grid">{latest_cards}</section>

    <h2>누적 브리핑 히스토리</h2>
    <p class="hint">지난 브리핑은 사라지지 않고 아래에 계속 쌓입니다.</p>
    {''.join(history_sections)}
  </main>
</body>
</html>
"""


def main() -> int:
    ensure_dirs()
    config = ensure_config()
    state = load_state()
    seen_ids = set(state.get("seen_ids", []))
    history = state.get("history", [])

    journal_papers = journal_papers_from_openalex(
        journal_name=config["journal_name"],
        journal_issn=config["journal_issn"],
        rows=int(config.get("journal_query_rows", 12)),
        seen_ids=seen_ids,
    )

    display_count = int(config.get("latest_display_count", 5))
    today_papers = journal_papers[:display_count]
    run_at = datetime.now(KST).strftime("%Y-%m-%d %H:%M:%S KST")

    history_entry = {
        "run_at": run_at,
        "papers": [
            {
                "paper_id": paper.paper_id,
                "title": paper.title,
                "source": paper.source,
                "published_date": paper.published_date,
                "url": paper.url,
                "doi": paper.doi,
                "abstract": paper.abstract,
                "why_it_matters": paper.why_it_matters,
            }
            for paper in today_papers
        ],
    }

    if not history or history[-1] != history_entry:
        history.append(history_entry)

    html_report = build_html_report(today_papers, history, config, run_at)
    latest_html_path = REPORT_DIR / "latest_paper_brief.html"

    latest_html_path.write_text(html_report, encoding="utf-8")

    save_state(seen_ids | {paper.paper_id for paper in journal_papers}, history)
    print(str(latest_html_path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
