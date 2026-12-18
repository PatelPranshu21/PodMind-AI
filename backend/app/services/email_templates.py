import html
from urllib.parse import quote
from uuid import UUID

from app.core.config import get_settings
from app.schemas.recommendation import PersonalizedClipRead, RecommendationRead


def _format_ts(sec: float | None) -> str | None:
    if sec is None:
        return None
    total = max(0, int(sec))
    h = total // 3600
    m = (total % 3600) // 60
    s = total % 60
    if h > 0:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def _build_episode_link(media_url: str | None, start_seconds: float | None = None) -> str | None:
    if not media_url:
        return None
    if start_seconds is not None and ("youtube.com" in media_url or "youtu.be" in media_url):
        sep = "&" if "?" in media_url else "?"
        return f"{media_url}{sep}t={int(start_seconds)}s"
    return media_url


def render_digest_email(
    *,
    recipient_name: str | None,
    frequency: str,
    recommendations: list[RecommendationRead],
    unsubscribe_token: str,
    clips_by_episode: dict[UUID, list[PersonalizedClipRead]] | None = None,
) -> tuple[str, str, str]:
    """Render (subject, html_body, text_body) with full HTML escaping."""
    settings = get_settings()
    base_url = settings.FRONTEND_BASE_URL.rstrip("/")
    preferences_url = f"{base_url}/email-preferences"
    unsubscribe_url = f"{base_url}/unsubscribe?token={quote(unsubscribe_token)}"

    subject = (
        "Your Daily Podcast Intelligence Digest — PodMind AI"
        if frequency == "daily"
        else "Your Weekly Podcast Highlights — PodMind AI"
    )

    greeting_name = html.escape(recipient_name.strip()) if recipient_name else "there"
    plain_name = recipient_name.strip() if recipient_name else "there"

    # Build HTML cards
    html_cards: list[str] = []
    text_items: list[str] = []

    for idx, rec in enumerate(recommendations, start=1):
        esc_title = html.escape(rec.episode_title)
        esc_source = html.escape(rec.source_name)
        esc_summary = html.escape(rec.episode_summary)
        esc_reason = html.escape(rec.recommendation_reason)
        score_pct = int(round(rec.relevance_score))

        interests_html = "".join(
            f'<span style="display:inline-block;background:#312e81;color:#c7d2fe;padding:2px 8px;border-radius:999px;font-size:11px;margin-right:6px;">{html.escape(i)}</span>'
            for i in rec.matched_interests
        )

        highlights_html = ""
        text_highlights: list[str] = []
        if rec.highlights:
            hl_rows = []
            for h in rec.highlights[:3]:
                ts_label = _format_ts(h.start_seconds)
                ts_url = _build_episode_link(rec.media_url, h.start_seconds)
                ts_html = ""
                if ts_label and ts_url:
                    ts_html = f' <a href="{html.escape(ts_url)}" style="color:#818cf8;text-decoration:none;">[{ts_label}]</a>'
                elif ts_label:
                    ts_html = f" [{ts_label}]"
                hl_rows.append(
                    f'<li style="margin-bottom:6px;color:#cbd5e1;font-size:13px;">'
                    f'<strong style="color:#ffffff;">{html.escape(h.title)}</strong>{ts_html}: '
                    f"{html.escape(h.key_takeaway)}</li>"
                )
                text_highlights.append(
                    f"  * {h.title}" + (f" [{ts_label}]" if ts_label else "") + f": {h.key_takeaway}"
                )
            highlights_html = (
                '<div style="margin-top:10px;border-top:1px solid #1e293b;padding-top:8px;">'
                '<p style="margin:0 0 6px;font-size:11px;text-transform:uppercase;color:#94a3b8;">Highlights</p>'
                f'<ul style="margin:0;padding-left:18px;">{"".join(hl_rows)}</ul></div>'
            )

        ep_clips = (clips_by_episode or {}).get(rec.episode_id, [])[:3]
        text_clips: list[str] = []
        if ep_clips:
            clip_rows: list[str] = []
            for clip in ep_clips:
                st_int = max(0, int(clip.start_seconds))
                en_int = max(st_int + 1, int(clip.end_seconds))
                st_lbl = _format_ts(st_int) or "0:00"
                en_lbl = _format_ts(en_int) or "0:00"
                clip_url = f"{base_url}/episodes/{rec.episode_id}/play?t={st_int}&end={en_int}"
                clip_rows.append(
                    '<li style="margin-bottom:10px;color:#cbd5e1;font-size:13px;">'
                    f'<strong style="color:#ffffff;">{html.escape(clip.clip_title)}</strong> '
                    f'<span style="color:#34d399;font-size:12px;">[{st_lbl} &ndash; {en_lbl}]</span>'
                    f'<div style="margin-top:3px;color:#94a3b8;font-size:12px;">{html.escape(clip.what_you_will_learn)}</div>'
                    f'<div style="margin-top:4px;"><a href="{html.escape(clip_url)}" style="color:#818cf8;font-size:12px;font-weight:600;text-decoration:none;">Watch This Clip &rarr;</a></div>'
                    "</li>"
                )
                text_clips.append(
                    f"  * {clip.clip_title} [{st_lbl} - {en_lbl}]: {clip.what_you_will_learn}\n    Watch This Clip: {clip_url}"
                )
            clips_html = (
                '<div style="margin-top:12px;border-top:1px solid #1e293b;padding-top:10px;">'
                '<p style="margin:0 0 8px;font-size:11px;text-transform:uppercase;color:#34d399;font-weight:600;">Useful Clips From This Episode</p>'
                f'<ul style="margin:0;padding-left:18px;">{"".join(clip_rows)}</ul></div>'
            )
        else:
            clips_html = (
                '<div style="margin-top:12px;border-top:1px solid #1e293b;padding-top:10px;">'
                '<p style="margin:0 0 4px;font-size:11px;text-transform:uppercase;color:#94a3b8;font-weight:600;">Useful Clips From This Episode</p>'
                '<p style="margin:0;font-size:12px;color:#64748b;">No useful clips available for this episode yet.</p></div>'
            )

        link_html = ""
        if rec.media_url:
            link_html = (
                f'<p style="margin:12px 0 0;">'
                f'<a href="{html.escape(rec.media_url)}" style="display:inline-block;background:#4f46e5;color:#ffffff;padding:8px 14px;border-radius:8px;font-size:12px;font-weight:600;text-decoration:none;">Watch / Listen</a>'
                "</p>"
            )

        html_cards.append(
            f"""
            <div style="background:#0f172a;border:1px solid #1e293b;border-radius:12px;padding:18px;margin-bottom:16px;">
              <div style="font-size:12px;color:#818cf8;margin-bottom:4px;">{esc_source} &bull; <strong style="color:#34d399;">{score_pct}% match</strong></div>
              <h2 style="margin:0 0 8px;font-size:17px;color:#ffffff;">{esc_title}</h2>
              <p style="margin:0 0 10px;font-size:12px;color:#c7d2fe;background:#1e1b4b;padding:8px 10px;border-radius:8px;">{esc_reason}</p>
              <div style="margin-bottom:10px;">{interests_html}</div>
              <p style="margin:0;font-size:13px;line-height:1.5;color:#cbd5e1;">{esc_summary}</p>
              {highlights_html}
              {clips_html}
              {link_html}
            </div>
            """
        )

        text_block = [
            f"{idx}. {rec.episode_title} ({rec.source_name}) — {score_pct}% match",
            f"Why: {rec.recommendation_reason}",
            f"Interests: {', '.join(rec.matched_interests)}",
            f"Summary: {rec.episode_summary}",
        ]
        if text_highlights:
            text_block.append("Highlights:")
            text_block.extend(text_highlights)
        if text_clips:
            text_block.append("Useful Clips From This Episode:")
            text_block.extend(text_clips)
        else:
            text_block.append("Useful Clips From This Episode: No useful clips available for this episode yet.")
        if rec.media_url:
            text_block.append(f"Listen/Watch: {rec.media_url}")
        text_items.append("\n".join(text_block))

    html_body = f"""<!doctype html>
<html>
  <body style="margin:0;padding:24px;background:#020617;font-family:Inter,Arial,sans-serif;color:#e2e8f0;">
    <div style="max-width:640px;margin:0 auto;">
      <div style="margin-bottom:20px;border-bottom:1px solid #1e293b;padding-bottom:14px;">
        <h1 style="margin:0;font-size:22px;color:#ffffff;">PodMind AI</h1>
        <p style="margin:4px 0 0;font-size:13px;color:#94a3b8;">Personalized Podcast Intelligence Digest</p>
      </div>
      <p style="font-size:14px;color:#e2e8f0;">Hi {greeting_name},</p>
      <p style="font-size:14px;color:#94a3b8;">Here are your top {len(recommendations)} personalized podcast recommendations based on your interests.</p>
      {"".join(html_cards)}
      <div style="margin-top:24px;border-top:1px solid #1e293b;padding-top:14px;font-size:12px;color:#64748b;">
        <p style="margin:0 0 6px;">
          <a href="{html.escape(preferences_url)}" style="color:#818cf8;text-decoration:none;">Manage email preferences</a>
          &nbsp;&bull;&nbsp;
          <a href="{html.escape(unsubscribe_url)}" style="color:#94a3b8;text-decoration:none;">Unsubscribe from digest emails</a>
        </p>
        <p style="margin:0;">You are receiving this email because you enabled PodMind AI digests.</p>
      </div>
    </div>
  </body>
</html>"""

    text_body = "\n\n".join(
        [
            "PodMind AI — Personalized Podcast Intelligence Digest",
            f"Hi {plain_name},",
            f"Here are your top {len(recommendations)} personalized podcast recommendations:",
            "\n\n---\n\n".join(text_items),
            f"Manage preferences: {preferences_url}\nUnsubscribe: {unsubscribe_url}",
        ]
    )

    return subject, html_body, text_body
