"""Read-only YouTube channel connection, analytics and public trend research.

OAuth tokens are encrypted at rest. The app requests read-only YouTube scopes only.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from datetime import datetime, timezone
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken

from .storage import connect

GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
YOUTUBE_API = "https://www.googleapis.com/youtube/v3"
ANALYTICS_API = "https://youtubeanalytics.googleapis.com/v2/reports"
SCOPES = "https://www.googleapis.com/auth/youtube.readonly https://www.googleapis.com/auth/yt-analytics.readonly"


class YouTubeNotConfigured(Exception):
    pass


def _config():
    names = ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REDIRECT_URI", "YOUTUBE_TOKEN_ENCRYPTION_KEY", "YOUTUBE_OAUTH_STATE_SECRET")
    missing = [name for name in names if not os.getenv(name, "").strip()]
    if missing:
        raise YouTubeNotConfigured("YouTube channel connection is not configured on the API server.")
    values = {name: os.getenv(name, "").strip() for name in names}
    if len(values["YOUTUBE_OAUTH_STATE_SECRET"]) < 32:
        raise YouTubeNotConfigured("YOUTUBE_OAUTH_STATE_SECRET must contain at least 32 characters.")
    return values


def _fernet():
    cfg = _config()
    try:
        return Fernet(cfg["YOUTUBE_TOKEN_ENCRYPTION_KEY"].encode())
    except Exception as exc:
        raise YouTubeNotConfigured("YOUTUBE_TOKEN_ENCRYPTION_KEY must be a valid Fernet key.") from exc


def _state(owner_id: str):
    cfg = _config()
    now = int(time.time())
    expires_at = now + 600
    payload = {"sub": owner_id, "exp": expires_at, "nonce": secrets.token_urlsafe(24)}
    raw = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode().rstrip("=")
    sig = hmac.new(cfg["YOUTUBE_OAUTH_STATE_SECRET"].encode(), raw.encode(), hashlib.sha256).hexdigest()
    state = raw + "." + sig
    state_hash = hashlib.sha256(state.encode()).hexdigest()
    from .storage import issue_youtube_oauth_state
    issue_youtube_oauth_state(state_hash, owner_id, expires_at, now)
    return state


def _verify_state(state: str):
    cfg = _config()
    try:
        if not isinstance(state, str) or len(state) > 2048:
            raise ValueError()
        raw, signature = state.split(".", 1)
        expected = hmac.new(cfg["YOUTUBE_OAUTH_STATE_SECRET"].encode(), raw.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError()
        payload = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
        owner_id = payload.get("sub")
        now = int(time.time())
        if (not isinstance(owner_id, str) or not owner_id or int(payload["exp"]) < now
                or not isinstance(payload.get("nonce"), str) or len(payload["nonce"]) < 16):
            raise ValueError()
        state_hash = hashlib.sha256(state.encode()).hexdigest()
        from .storage import consume_youtube_oauth_state
        if not consume_youtube_oauth_state(state_hash, owner_id, now):
            raise ValueError()
        return owner_id
    except Exception as exc:
        raise ValueError("OAuth state is invalid, expired, or already used.") from exc


def _save(owner_id: str, token: dict, channel: dict):
    f = _fernet()
    encrypted = f.encrypt(json.dumps(token).encode()).decode()
    with connect() as db:
        db.execute("""INSERT INTO youtube_connections(owner_id, encrypted_token, channel_id, channel_title, thumbnail_url, connected_at)
          VALUES(?,?,?,?,?,?)
          ON CONFLICT(owner_id) DO UPDATE SET encrypted_token=excluded.encrypted_token,
          channel_id=excluded.channel_id, channel_title=excluded.channel_title,
          thumbnail_url=excluded.thumbnail_url, connected_at=excluded.connected_at""",
          (owner_id, encrypted, channel["id"], channel["title"], channel.get("thumbnail"), time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())))


def _connection(owner_id: str):
    with connect() as db:
        row = db.execute("SELECT * FROM youtube_connections WHERE owner_id=?", (owner_id,)).fetchone()
    return dict(row) if row else None


def disconnect(owner_id: str):
    # Stop scheduled collection and remove cached snapshots in the same transaction.
    from . import youtube_monitoring
    youtube_monitoring._ensure_table()
    with connect() as db:
        db.execute("DELETE FROM youtube_connections WHERE owner_id=?", (owner_id,))
        db.execute("DELETE FROM youtube_video_snapshots WHERE owner_id=?", (owner_id,))
        db.execute("""UPDATE youtube_monitoring SET enabled=0,last_error=NULL,updated_at=?
            WHERE owner_id=?""", (datetime.now(timezone.utc).isoformat(), owner_id))


def status(owner_id: str):
    row = _connection(owner_id)
    return {"configured": all(os.getenv(k, "").strip() for k in ("GOOGLE_CLIENT_ID","GOOGLE_CLIENT_SECRET","GOOGLE_REDIRECT_URI","YOUTUBE_TOKEN_ENCRYPTION_KEY","YOUTUBE_OAUTH_STATE_SECRET")), "connected": bool(row), "channel": ({"id":row["channel_id"],"title":row["channel_title"],"thumbnail":row["thumbnail_url"],"connected_at":row["connected_at"]} if row else None), "access":"read-only"}


def authorization_url(owner_id: str):
    cfg = _config()
    params = {"client_id":cfg["GOOGLE_CLIENT_ID"],"redirect_uri":cfg["GOOGLE_REDIRECT_URI"],"response_type":"code","scope":SCOPES,"access_type":"offline","prompt":"consent","include_granted_scopes":"true","state":_state(owner_id)}
    return GOOGLE_AUTH + "?" + urlencode(params)


async def _refresh(owner_id: str):
    cfg = _config()
    row = _connection(owner_id)
    if not row:
        raise LookupError("No YouTube channel is connected.")
    try:
        token = json.loads(_fernet().decrypt(row["encrypted_token"].encode()))
    except (InvalidToken, ValueError) as exc:
        raise YouTubeNotConfigured("Stored YouTube authorization could not be decrypted. Reconnect the channel.") from exc
    if token.get("expires_at", 0) < time.time() + 60:
        if not token.get("refresh_token"):
            raise LookupError("YouTube authorization expired. Reconnect the channel.")
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(GOOGLE_TOKEN, data={"client_id":cfg["GOOGLE_CLIENT_ID"],"client_secret":cfg["GOOGLE_CLIENT_SECRET"],"refresh_token":token["refresh_token"],"grant_type":"refresh_token"})
            response.raise_for_status()
            fresh = response.json()
        token.update(fresh)
        token["refresh_token"] = fresh.get("refresh_token", token["refresh_token"])
        token["expires_at"] = time.time() + int(fresh.get("expires_in", 3600))
        _save(owner_id, token, {"id":row["channel_id"],"title":row["channel_title"],"thumbnail":row["thumbnail_url"]})
    return token["access_token"], row


async def oauth_callback(code: str, state: str):
    cfg = _config()
    owner_id = _verify_state(state)
    async with httpx.AsyncClient(timeout=25) as client:
        response = await client.post(GOOGLE_TOKEN, data={"code":code,"client_id":cfg["GOOGLE_CLIENT_ID"],"client_secret":cfg["GOOGLE_CLIENT_SECRET"],"redirect_uri":cfg["GOOGLE_REDIRECT_URI"],"grant_type":"authorization_code"})
        response.raise_for_status()
        token = response.json()
        if not token.get("refresh_token"):
            raise ValueError("Google did not return offline access. Revoke the app's prior grant and reconnect.")
        token["expires_at"] = time.time() + int(token.get("expires_in",3600))
        channel_response = await client.get(YOUTUBE_API + "/channels", params={"part":"snippet","mine":"true"}, headers={"Authorization":"Bearer "+token["access_token"]})
        channel_response.raise_for_status()
        items = channel_response.json().get("items",[])
        if not items:
            raise ValueError("No YouTube channel was found on this Google account.")
        item = items[0]
        channel = {"id":item["id"],"title":item["snippet"]["title"],"thumbnail":item["snippet"].get("thumbnails",{}).get("default",{}).get("url")}
    _save(owner_id, token, channel)
    return owner_id


async def _youtube_get(path: str, token: str, params: dict):
    async with httpx.AsyncClient(timeout=25) as client:
        response = await client.get(YOUTUBE_API + path, params=params, headers={"Authorization":"Bearer "+token})
        response.raise_for_status()
        return response.json()


async def overview(owner_id: str):
    token, row = await _refresh(owner_id)
    access = token
    channel_id = row["channel_id"]
    uploads = await _youtube_get("/channels", access, {"part":"contentDetails,statistics,snippet","id":channel_id})
    channel_item = (uploads.get("items") or [{}])[0]
    stats = channel_item.get("statistics", {})
    playlist = channel_item.get("contentDetails",{}).get("relatedPlaylists",{}).get("uploads")
    videos = []
    if playlist:
        entries = await _youtube_get("/playlistItems", access, {"part":"snippet,contentDetails","playlistId":playlist,"maxResults":20})
        ids = [x.get("contentDetails",{}).get("videoId") for x in entries.get("items",[]) if x.get("contentDetails",{}).get("videoId")]
        if ids:
            details = await _youtube_get("/videos", access, {"part":"snippet,statistics,contentDetails","id":",".join(ids)})
            videos = [{"id":v["id"],"title":v["snippet"]["title"],"published_at":v["snippet"]["publishedAt"],"thumbnail":v["snippet"].get("thumbnails",{}).get("medium",{}).get("url"),"views":int(v.get("statistics",{}).get("viewCount",0)),"likes":int(v.get("statistics",{}).get("likeCount",0)),"comments":int(v.get("statistics",{}).get("commentCount",0)),"duration":v.get("contentDetails",{}).get("duration")} for v in details.get("items",[])]
    analytics = {}
    try:
        async with httpx.AsyncClient(timeout=25) as client:
            response = await client.get(ANALYTICS_API, params={"ids":"channel==MINE","startDate":time.strftime("%Y-%m-%d",time.gmtime(time.time()-28*86400)),"endDate":time.strftime("%Y-%m-%d",time.gmtime()),"metrics":"views,estimatedMinutesWatched,subscribersGained,likes","dimensions":"day","sort":"day"},headers={"Authorization":"Bearer "+access})
            response.raise_for_status()
            analytics = response.json()
    except httpx.HTTPError:
        analytics = {"unavailable":True,"message":"YouTube Analytics did not return this report. Confirm channel permissions and try again."}
    observed = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with connect() as db:
        for video in videos:
            db.execute("""INSERT INTO youtube_video_snapshots
                (owner_id, video_id, title, published_at, views, likes, comments, observed_at)
                SELECT ?,?,?,?,?,?,?,?
                WHERE EXISTS (SELECT 1 FROM youtube_connections WHERE owner_id=?)
                  AND EXISTS (SELECT 1 FROM youtube_monitoring WHERE owner_id=? AND enabled=1)""",
                (owner_id, video["id"], video["title"], video["published_at"], video["views"],
                 video["likes"], video["comments"], observed, owner_id, owner_id))
        db.execute("DELETE FROM youtube_video_snapshots WHERE owner_id=? AND observed_at < ?", (owner_id, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time()-180*86400))))
    return {"channel":{"id":channel_id,"title":channel_item.get("snippet",{}).get("title",row["channel_title"]),"subscribers":int(stats.get("subscriberCount",0)) if not stats.get("hiddenSubscriberCount") else None,"views":int(stats.get("viewCount",0)),"video_count":int(stats.get("videoCount",0))},"videos":videos,"tracking":tracking(owner_id),"analytics_28d":analytics}


def tracking(owner_id: str):
    with connect() as db:
        rows = db.execute("""SELECT video_id, title, published_at, views, likes, comments, observed_at
            FROM youtube_video_snapshots WHERE owner_id=? ORDER BY observed_at DESC""", (owner_id,)).fetchall()
    grouped = {}
    for row in rows:
        item = dict(row)
        bucket = grouped.setdefault(item["video_id"], [])
        if len(bucket) < 2:
            bucket.append(item)
    result = []
    for video_id, snapshots in grouped.items():
        current = snapshots[0]
        previous = snapshots[1] if len(snapshots) > 1 else None
        result.append({
            "video_id": video_id, "title": current["title"], "views": current["views"],
            "likes": current["likes"], "comments": current["comments"],
            "view_change": current["views"] - previous["views"] if previous else None,
            "like_change": current["likes"] - previous["likes"] if previous else None,
            "last_checked": current["observed_at"],
            "previous_check": previous["observed_at"] if previous else None
        })
    return sorted(result, key=lambda item: item["views"], reverse=True)


async def trends(query: str, region: str = "US"):
    key = os.getenv("YOUTUBE_DATA_API_KEY","").strip()
    if not key:
        raise YouTubeNotConfigured("Set YOUTUBE_DATA_API_KEY to enable public YouTube trend research.")
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(YOUTUBE_API + "/search",params={"part":"snippet","q":query[:100],"type":"video","order":"viewCount","publishedAfter":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(time.time()-30*86400)),"regionCode":region,"maxResults":15,"key":key})
        response.raise_for_status()
        data=response.json()
    items = data.get("items", [])
    ids = [item.get("id", {}).get("videoId") for item in items if item.get("id", {}).get("videoId")]
    stats_by_id = {}
    if ids:
        async with httpx.AsyncClient(timeout=20) as client:
            details = await client.get(YOUTUBE_API + "/videos", params={"part":"statistics","id":",".join(ids),"key":key})
            details.raise_for_status()
            for item in details.json().get("items", []):
                stats_by_id[item["id"]] = item.get("statistics", {})
    now = time.time()
    videos = []
    for item in items:
        video_id = item.get("id", {}).get("videoId")
        snippet = item.get("snippet", {})
        stats = stats_by_id.get(video_id, {})
        published = snippet.get("publishedAt", "")
        try:
            age_days = max(1.0, (now - datetime.fromisoformat(published.replace("Z","+00:00")).timestamp()) / 86400)
        except (ValueError, TypeError):
            age_days = 30.0
        views = int(stats.get("viewCount", 0))
        videos.append({
            "id": video_id, "title": snippet.get("title", ""),
            "channel": snippet.get("channelTitle", ""), "published_at": published,
            "thumbnail": snippet.get("thumbnails", {}).get("medium", {}).get("url"),
            "views": views, "age_days": round(age_days, 1),
            "views_per_day": round(views / age_days, 1),
            "likes": int(stats.get("likeCount", 0)),
            "comments": int(stats.get("commentCount", 0)),
        })
    videos.sort(key=lambda video: video["views_per_day"], reverse=True)
    return {"query":query,"region":region,"window_days":30,"videos":videos,
            "signals":{"sample_size":len(videos),"ranking":"views per day, not lifetime views",
                       "caveat":"Public search samples are not a complete category census; view velocity is descriptive and can be affected by channel size and topic."}}
