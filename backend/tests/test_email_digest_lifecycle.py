from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.services.email_digest_service import EmailDigestService
from app.services.email_provider import EmailDeliveryError


def _make_user():
    return SimpleNamespace(
        id=uuid4(),
        email="user@example.com",
        full_name="Test User",
        is_active=True,
    )


def _make_pref(user_id):
    return SimpleNamespace(
        id=uuid4(),
        user_id=user_id,
        enabled=True,
        frequency="daily",
        delivery_time="17:00",
        timezone="Asia/Kolkata",
        weekly_day="monday",
        max_recommendations=5,
        minimum_relevance_score=50.0,
        unsubscribe_token="tok-123",
    )


def _make_rec(ep_id, title="Episode A"):
    return SimpleNamespace(
        id=uuid4(),
        episode_id=ep_id,
        episode_title=title,
        source_name="Podcast A",
        source_type="rss",
        episode_summary="Summary text",
        relevance_score=85.0,
        matched_interests=["AI"],
        matched_topics=["AI"],
        recommendation_reason="Matches AI",
        status="active",
        highlights=[],
        media_url="https://example.com/ep.mp3",
    )


def _make_clip(ep_id, start=60.0, end=120.0):
    return SimpleNamespace(
        episode_id=ep_id,
        episode_title="Episode A",
        source_name="Podcast A",
        source_type="rss",
        clip_title="AI Clip",
        what_you_will_learn="Key AI insight",
        matched_interest="AI",
        relevance_score=88.0,
        start_seconds=start,
        end_seconds=end,
        watch_url=None,
    )


# 1. No active subscriptions -> no email
def test_no_active_subscriptions_skips_digest():
    svc = EmailDigestService()
    user = _make_user()
    pref = _make_pref(user.id)
    db = MagicMock()
    db.execute.return_value.all.return_value = []

    recs = svc.get_eligible_recommendations(db, user, pref)
    assert recs == []

    with patch.object(svc, "get_eligible_recommendations", return_value=[]):
        outbox = svc.enqueue_digest_for_user(db, user, pref, "daily:2026-12-21")
    assert outbox is None


# 2. Prospective subscription filtering includes followed_at boundary in SQL query
def test_prospective_subscription_filter_uses_followed_at():
    svc = EmailDigestService()
    user = _make_user()
    pref = _make_pref(user.id)
    ch_id = uuid4()
    feed_id = uuid4()
    followed_at = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)

    db = MagicMock()
    db.execute.side_effect = [
        MagicMock(all=MagicMock(return_value=[(ch_id, followed_at)])),
        MagicMock(all=MagicMock(return_value=[(feed_id, followed_at)])),
    ]
    db.scalars.side_effect = [
        MagicMock(all=MagicMock(return_value=[])),  # already_sent_ep_ids
        MagicMock(unique=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[])))),
    ]

    recs = svc.get_eligible_recommendations(db, user, pref)
    assert recs == []
    # Verify the compiled SQL includes prospective created_at / published_at checks
    stmt = db.scalars.call_args_list[1].args[0]
    sql_str = str(stmt)
    assert "episodes.created_at >=" in sql_str
    assert "episodes.published_at >=" in sql_str


# 3 & 4. Clip-level deduplication excludes previously delivered clips
def test_clip_deduplication_excludes_previously_delivered_clips():
    svc = EmailDigestService()
    user = _make_user()
    ep_id = uuid4()
    rec = _make_rec(ep_id)
    clip_old = _make_clip(ep_id, start=60.0, end=120.0)
    clip_new = _make_clip(ep_id, start=300.0, end=360.0)
    old_key = svc._clip_dedup_key(ep_id, 60.0, 120.0)

    db = MagicMock()
    db.scalars.return_value.all.return_value = [old_key]

    with patch(
        "app.services.email_digest_service.recommendation_service.get_personalized_clips",
        return_value=SimpleNamespace(items=[clip_old, clip_new]),
    ):
        grouped = svc._get_clips_by_episode(db, user, [rec])

    assert ep_id in grouped
    assert len(grouped[ep_id]) == 1
    assert grouped[ep_id][0].start_seconds == 300.0


# 5 & 6. Pre-SMTP revalidation skips email if all sources were unfollowed/removed before 5 PM
def test_pre_smtp_revalidation_skips_when_all_sources_unfollowed():
    svc = EmailDigestService()
    user = _make_user()
    ep_id = uuid4()
    ch_a = uuid4()
    outbox = SimpleNamespace(
        id=uuid4(),
        user_id=user.id,
        digest_history_id=uuid4(),
        recipient_email=user.email,
        subject="Digest",
        html_body="<p>Body</p>",
        text_body="Body",
        status="pending",
        retry_count=0,
        next_retry_at=None,
        error_message=None,
        sent_at=None,
    )
    history = SimpleNamespace(
        id=outbox.digest_history_id,
        period_key="daily:2026-12-21",
        status="pending",
        recommendation_count=1,
        error_message=None,
    )
    reserved = SimpleNamespace(
        episode_id=ep_id, content_type="episode", dedup_key=f"episode:{ep_id}", status="reserved"
    )
    ep = SimpleNamespace(id=ep_id, channel_id=ch_a, feed_id=None)

    db = MagicMock()
    db.get.return_value = history
    db.scalars.side_effect = [
        MagicMock(all=MagicMock(return_value=[reserved])),
        MagicMock(all=MagicMock(return_value=[ep])),
        MagicMock(all=MagicMock(return_value=[])),  # watched_clip_keys
    ]
    # User now has NO active channel or feed subscriptions (unfollowed Channel A)
    db.execute.side_effect = [
        MagicMock(all=MagicMock(return_value=[])),  # active channels
        MagicMock(all=MagicMock(return_value=[])),  # active feeds
        MagicMock(),  # delete reserved delivery items
    ]

    with patch("app.services.email_digest_service.email_provider.send_email") as mock_smtp:
        result = svc.deliver_outbox_item(db, outbox)

    assert result == "skipped"
    assert outbox.status == "skipped"
    assert history.status == "skipped"
    assert history.recommendation_count == 0
    mock_smtp.assert_not_called()


# 9 & 10. SMTP failure does not mark items delivered; retry succeeds idempotently
def test_smtp_failure_keeps_items_undelivered_and_retry_succeeds_without_duplicates():
    svc = EmailDigestService()
    user = _make_user()
    outbox = SimpleNamespace(
        id=uuid4(),
        user_id=user.id,
        digest_history_id=uuid4(),
        recipient_email=user.email,
        subject="Digest",
        html_body="<p>Body</p>",
        text_body="Body",
        status="pending",
        retry_count=0,
        next_retry_at=None,
        error_message=None,
        sent_at=None,
    )
    history = SimpleNamespace(
        id=outbox.digest_history_id,
        period_key="daily:2026-12-21",
        status="pending",
        recommendation_count=1,
        provider_message_id=None,
        sent_at=None,
        error_message=None,
    )
    db = MagicMock()
    db.get.return_value = history

    # Attempt 1: transient SMTP failure
    with (
        patch.object(svc, "_revalidate_outbox_subscriptions", return_value=True),
        patch(
            "app.services.email_digest_service.email_provider.send_email",
            side_effect=EmailDeliveryError("Temporary SMTP 421", permanent=False),
        ),
    ):
        st1 = svc.deliver_outbox_item(db, outbox)

    assert st1 == "pending"
    assert outbox.retry_count == 1
    assert outbox.sent_at is None
    assert history.status == "pending"

    # Attempt 2: retry succeeds
    with (
        patch.object(svc, "_revalidate_outbox_subscriptions", return_value=True),
        patch(
            "app.services.email_digest_service.email_provider.send_email",
            return_value="msg-id-42",
        ) as mock_smtp,
    ):
        st2 = svc.deliver_outbox_item(db, outbox)
        # Attempt 3: duplicate call on already-sent outbox is idempotent no-op
        st3 = svc.deliver_outbox_item(db, outbox)

    assert st2 == "sent"
    assert st3 == "sent"
    assert outbox.status == "sent"
    assert history.provider_message_id == "msg-id-42"
    assert mock_smtp.call_count == 1


# 11 & 12. Timezone 5:00 PM Asia/Kolkata schedule check (stateless across restarts)
def test_asia_kolkata_5pm_schedule_and_restart_safety():
    user = _make_user()
    pref = _make_pref(user.id)
    # 11:29 UTC == 16:59 IST -> not due yet
    before = datetime(2026, 12, 21, 11, 29, tzinfo=timezone.utc)
    due_before, _ = EmailDigestService.is_due_for_delivery(pref, before)
    assert due_before is False

    # 11:30 UTC == 17:00 IST -> due!
    at_5pm = datetime(2026, 12, 21, 11, 30, tzinfo=timezone.utc)
    due_at, period_key = EmailDigestService.is_due_for_delivery(pref, at_5pm)
    assert due_at is True
    assert period_key == "daily:2026-12-21"


def test_multi_user_independent_timezones_daily_and_weekly_schedules():
    # User A: Daily 17:00 Asia/Kolkata (UTC+5:30) -> due at 11:30 UTC
    pref_a = _make_pref(uuid4())
    pref_a.frequency = "daily"
    pref_a.delivery_time = "17:00"
    pref_a.timezone = "Asia/Kolkata"

    # User B: Daily 08:00 America/New_York (EST UTC-5 in Dec) -> due at 13:00 UTC
    pref_b = _make_pref(uuid4())
    pref_b.frequency = "daily"
    pref_b.delivery_time = "08:00"
    pref_b.timezone = "America/New_York"

    # User C: Weekly Monday 21:30 Europe/London (GMT UTC+0 in Dec) -> due Mon 21:30 UTC
    pref_c = _make_pref(uuid4())
    pref_c.frequency = "weekly"
    pref_c.weekly_day = "monday"
    pref_c.delivery_time = "21:30"
    pref_c.timezone = "Europe/London"

    # At Monday 12:00 UTC: A is due (17:30 IST), B is NOT due (07:00 EST), C is NOT due (12:00 GMT)
    t1 = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
    assert EmailDigestService.is_due_for_delivery(pref_a, t1)[0] is True
    assert EmailDigestService.is_due_for_delivery(pref_b, t1)[0] is False
    assert EmailDigestService.is_due_for_delivery(pref_c, t1)[0] is False

    # At Monday 21:30 UTC: A, B, and C are all due; C gets ISO week key
    t2 = datetime(2026, 12, 21, 21, 30, tzinfo=timezone.utc)
    assert EmailDigestService.is_due_for_delivery(pref_b, t2)[0] is True
    due_c, key_c = EmailDigestService.is_due_for_delivery(pref_c, t2)
    assert due_c is True
    assert key_c.startswith("weekly:2026-W")

    # At Tuesday 21:30 UTC: Weekly Monday user C is NOT due
    t3 = datetime(2026, 12, 22, 21, 30, tzinfo=timezone.utc)
    assert EmailDigestService.is_due_for_delivery(pref_c, t3)[0] is False
