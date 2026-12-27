"""Historical YouTube performance summaries derived from owner-scoped snapshots."""
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from .storage import connect

_STOP = {"the","a","an","and","or","to","of","in","on","for","with","how","why","what","is","are","was","your","my","this","that","from","by","at","as","it","we","i"}


def insights(owner_id: str, days: int = 30):
    days = max(7, min(int(days), 90))
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with connect() as db:
        rows = db.execute("""SELECT video_id,title,published_at,views,likes,comments,observed_at
            FROM youtube_video_snapshots WHERE owner_id=? AND observed_at>=?
            ORDER BY observed_at ASC""", (owner_id, cutoff)).fetchall()

    by_video_day = {}
    for raw in rows:
        row = dict(raw)
        day = row["observed_at"][:10]
        by_video_day[(row["video_id"], day)] = row
    by_video = defaultdict(list)
    for (video_id, _), row in by_video_day.items():
        by_video[video_id].append(row)

    daily = defaultdict(lambda: {"views": 0, "likes": 0, "comments": 0, "videos_tracked": 0})
    for (_, day), row in by_video_day.items():
        point = daily[day]
        point["views"] += row["views"]
        point["likes"] += row["likes"]
        point["comments"] += row["comments"]
        point["videos_tracked"] += 1
    series = [{"date": day, **daily[day]} for day in sorted(daily)]

    latest = []
    for video_id, history in by_video.items():
        history.sort(key=lambda item: item["observed_at"])
        current = history[-1]
        previous = history[-2] if len(history) > 1 else None
        latest.append({
            "video_id": video_id, "title": current["title"],
            "published_at": current["published_at"], "views": current["views"],
            "likes": current["likes"], "comments": current["comments"],
            "view_change": current["views"] - previous["views"] if previous else None,
            "observations": len(history), "last_checked": current["observed_at"]
        })
    latest.sort(key=lambda item: item["views"], reverse=True)

    title_rows = sorted(latest, key=lambda item: item["views"], reverse=True)[:10]
    titles = [item["title"] for item in title_rows]
    lengths = [len(title.split()) for title in titles]
    words = Counter()
    for title in titles:
        words.update(token.lower() for token in re.findall(r"[A-Za-z0-9']+", title)
                      if len(token) > 2 and token.lower() not in _STOP)
    punctuation = {
        "question_marks": sum(title.count("?") for title in titles),
        "colons": sum(title.count(":") for title in titles),
        "brackets": sum(title.count("[") + title.count("(") for title in titles),
        "numbers": sum(bool(re.search(r"\\d", title)) for title in titles),
    }
    profile = {
        "based_on_top_videos": len(titles),
        "average_title_words": round(sum(lengths) / len(lengths), 1) if lengths else None,
        "common_title_terms": [{"term": term, "count": count} for term, count in words.most_common(8)],
        "title_patterns": punctuation,
        "sample_titles": titles[:5],
        "note": "Descriptive patterns from your own top-viewed titles; not a guarantee of future performance."
    }
    return {
        "window_days": days,
        "sample_count": len(rows),
        "tracked_video_count": len(latest),
        "daily_series": series,
        "top_videos": latest[:10],
        "style_profile": profile,
        "coverage_note": "Daily totals include videos observed on each date. Missing dates mean no refresh was recorded."
    }
