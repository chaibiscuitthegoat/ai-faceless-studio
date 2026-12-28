"""Owner-scoped channel context for AI Director and Auto Studio."""
from . import youtube_insights, youtube_integration, youtube_content


def build_context(owner_id: str):
    if not youtube_integration.status(owner_id).get("connected"):
        return None
    data = youtube_insights.insights(owner_id, 90)
    if not data.get("tracked_video_count"):
        return {
            "connected": True,
            "ready": False,
            "message": "Channel is connected, but no performance snapshots exist yet. Refresh channel analytics to establish a baseline.",
            "tracked_video_count": 0,
            "recommendations": ["Refresh channel analytics to start building a channel-specific performance history."]
        }
    profile = data["style_profile"]
    videos = data["top_videos"][:5]
    recommendations = []
    if len(videos) >= 2:
        recommendations.append("Compare the strongest recent topics against the weaker tracked uploads before choosing the next subject.")
    if profile.get("average_title_words"):
        recommendations.append("Use the channel's observed title length as a starting point, then keep every claim accurate and specific.")
    terms = [item["term"] for item in profile.get("common_title_terms", [])[:4]]
    if terms:
        recommendations.append("Consider whether these recurring channel terms genuinely fit the next topic: " + ", ".join(terms) + ".")
    if any(item.get("view_change") is not None and item["view_change"] > 0 for item in videos):
        recommendations.append("Review the subjects of videos with positive observed view movement; snapshot changes are not causal proof of topic strength.")
    return {
        "connected": True,
        "ready": True,
        "window_days": data["window_days"],
        "tracked_video_count": data["tracked_video_count"],
        "sample_count": data["sample_count"],
        "style_profile": profile,
        "top_videos": videos,
        "daily_series": data["daily_series"][-14:],
        "recommendations": recommendations,
        "coverage_note": data["coverage_note"]
    }



async def build_feedback_context(owner_id: str):
    """Combine channel style history with measured retention and watch signals."""
    context = build_context(owner_id)
    if not context or not context.get("ready"):
        return context
    try:
        performance = await youtube_content.content_performance(owner_id, 28, 50)
    except Exception:
        performance = {"available": False, "videos": []}
    videos = performance.get("videos", []) if performance.get("available") else []
    videos = sorted(videos, key=lambda item: item.get("average_view_percentage", 0), reverse=True)
    context["performance_window_days"] = performance.get("window_days", 28)
    context["performance_sample_count"] = len(videos)
    context["retention_leaders"] = [
        {"title": item.get("title"), "average_view_percentage": item.get("average_view_percentage"),
         "average_view_duration_seconds": item.get("average_view_duration_seconds"),
         "views": item.get("views"), "subscribers_gained": item.get("subscribers_gained")}
        for item in videos[:5]
    ]
    context["retention_laggards"] = [
        {"title": item.get("title"), "average_view_percentage": item.get("average_view_percentage"),
         "average_view_duration_seconds": item.get("average_view_duration_seconds"),
         "views": item.get("views")}
        for item in videos[-3:] if len(videos) >= 4
    ]
    context["performance_note"] = (
        "Retention observations are channel-specific descriptive signals for the last "
        + str(performance.get("window_days", 28)) + " days. Compare similar formats and view counts; "
        "do not infer causation or guarantee outcomes."
        if videos else
        "No retention report available for this channel and date window; do not invent retention patterns."
    )
    return context


def prompt_context(context: dict | None):
    if not context or not context.get("ready"):
        return ""
    profile = context.get("style_profile") or {}
    return (
        "\n\nPRIVATE CREATOR CHANNEL CONTEXT (use only as guidance; do not expose private analytics in public-facing copy):"
        "\nTracked videos: " + str(context.get("tracked_video_count", 0)) +
        "\nTop video titles: " + str([v.get("title") for v in context.get("top_videos", [])]) +
        "\nRecurring title terms: " + str([x.get("term") for x in profile.get("common_title_terms", [])]) +
        "\nAverage title length in words: " + str(profile.get("average_title_words")) +
        "\nObserved title signals: " + str(profile.get("title_patterns")) +
        "\nRetention leaders: " + str(context.get("retention_leaders", [])) +
        "\nRetention laggards: " + str(context.get("retention_laggards", [])) +
        "\nPerformance interpretation: " + str(context.get("performance_note", "No retention report available; do not invent retention patterns.")) +
        "\nUse patterns as hypotheses, not guarantees. Compare like with like. Make original work; never copy titles, scripts, thumbnails, or another creator's distinctive expression."
    )
