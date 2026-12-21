from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.core.exceptions import AppException
from app.services.clip_watch_service import ClipWatchService, WATCHED_THRESHOLD_RATIO
from app.services.email_digest_service import EmailDigestService


def _make_clip(ep_id, start=60.0, end=160.0):
    return SimpleNamespace(
        episode_id=ep_id,
        episode_title="Episode B",
        source_name="Channel B",
        source_type="youtube",
        clip_title="AI Clip",
        what_you_will_learn="Key insight",
        matched_interest="AI",
        relevance_score=90.0,
        start_seconds=start,
        end_seconds=end,
        watch_url=None,
    )


# 1. Less than 80% playback does NOT mark clip as watched
def test_below_80_percent_does_not_mark_watched():
    svc = ClipWatchService()
    db = MagicMock()
    ep_id = uuid4()
    user_id = uuid4()
    db.get.return_value = SimpleNamespace(id=ep_id)
    db.scalar.return_value = None

    rec = svc.record_progress(
        db,
        user_id=user_id,
        episode_id=ep_id,
        start_seconds=100,
        end_seconds=200,
        played_seconds=79.0,
    )
    assert rec.is_watched is False
    assert rec.watched_at is None
    assert rec.progress_ratio == 0.79


# 2. >= 80% playback marks clip as watched with timestamp
def test_80_percent_threshold_marks_watched():
    svc = ClipWatchService()
    db = MagicMock()
    ep_id = uuid4()
    user_id = uuid4()
    db.get.return_value = SimpleNamespace(id=ep_id)
    db.scalar.return_value = None

    rec = svc.record_progress(
        db,
        user_id=user_id,
        episode_id=ep_id,
        start_seconds=100,
        end_seconds=200,
        played_seconds=80.0,
    )
    assert WATCHED_THRESHOLD_RATIO == 0.80
    assert rec.is_watched is True
    assert rec.watched_at is not None
    assert rec.progress_ratio == 0.8


# 3. Duplicate playback / replay updates existing record without creating duplicates
def test_replay_does_not_create_duplicate_or_unmark_watched():
    svc = ClipWatchService()
    db = MagicMock()
    ep_id = uuid4()
    user_id = uuid4()
    existing = SimpleNamespace(
        user_id=user_id,
        episode_id=ep_id,
        start_seconds=100,
        end_seconds=200,
        clip_key=svc.build_clip_key(ep_id, 100, 200),
        played_seconds=85.0,
        progress_ratio=0.85,
        is_watched=True,
        watched_at="2026-12-21T10:00:00Z",
    )
    db.get.return_value = SimpleNamespace(id=ep_id)
    db.scalar.return_value = existing

    # Replaying from the start (played_seconds=10) must NOT unmark watched or insert duplicate
    rec = svc.record_progress(
        db,
        user_id=user_id,
        episode_id=ep_id,
        start_seconds=100,
        end_seconds=200,
        played_seconds=10.0,
    )
    db.add.assert_not_called()
    assert rec.is_watched is True
    assert rec.played_seconds == 85.0


# 4. Invalid timestamps rejected
def test_invalid_clip_timestamps_rejected():
    svc = ClipWatchService()
    db = MagicMock()
    try:
        svc.record_progress(
            db,
            user_id=uuid4(),
            episode_id=uuid4(),
            start_seconds=200,
            end_seconds=100,
            played_seconds=50.0,
        )
        raise AssertionError("Expected AppException")
    except AppException as exc:
        assert exc.code == "INVALID_CLIP_TIMESTAMPS"


# 5. Watched clip excluded during digest preparation; unwatched (<80%) remains eligible
def test_watched_clip_excluded_in_digest_prep_unwatched_remains():
    digest_svc = EmailDigestService()
    user = SimpleNamespace(id=uuid4(), email="u@example.com", full_name="U")
    ep_id = uuid4()
    rec = SimpleNamespace(episode_id=ep_id)
    clip_watched = _make_clip(ep_id, start=60.0, end=160.0)
    clip_unwatched = _make_clip(ep_id, start=300.0, end=400.0)
    watched_key = ClipWatchService.build_clip_key(ep_id, 60.0, 160.0)

    db = MagicMock()
    db.scalars.return_value.all.return_value = []  # no previously delivered clips

    with (
        patch(
            "app.services.email_digest_service.clip_watch_service.get_watched_clip_keys",
            return_value={watched_key},
        ),
        patch(
            "app.services.email_digest_service.recommendation_service.get_personalized_clips",
            return_value=SimpleNamespace(items=[clip_watched, clip_unwatched]),
        ),
    ):
        grouped = digest_svc._get_clips_by_episode(db, user, [rec])

    assert ep_id in grouped
    assert len(grouped[ep_id]) == 1
    assert grouped[ep_id][0].start_seconds == 300.0


# 6. Same-day scenario + pre-SMTP revalidation excludes unfollowed Channel A AND watched Clip B
def test_pre_smtp_revalidation_removes_unfollowed_channel_a_and_watched_clip_b():
    digest_svc = EmailDigestService()
    user_id = uuid4()
    ch_a, ch_b = uuid4(), uuid4()
    ep_a, ep_b = uuid4(), uuid4()
    watched_clip_b_key = ClipWatchService.build_clip_key(ep_b, 60.0, 160.0)

    outbox = SimpleNamespace(
        id=uuid4(),
        user_id=user_id,
        digest_history_id=uuid4(),
        recipient_email="u@example.com",
        subject="Old Subject",
        html_body="<p>Old</p>",
        text_body="Old",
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
        recommendation_count=2,
        error_message=None,
    )
    reserved_items = [
        SimpleNamespace(episode_id=ep_a, content_type="episode", dedup_key=f"episode:{ep_a}", status="reserved"),
        SimpleNamespace(episode_id=ep_b, content_type="episode", dedup_key=f"episode:{ep_b}", status="reserved"),
        SimpleNamespace(episode_id=ep_b, content_type="clip", dedup_key=watched_clip_b_key, status="reserved"),
    ]
    episodes = [
        SimpleNamespace(id=ep_a, channel_id=ch_a, feed_id=None),
        SimpleNamespace(id=ep_b, channel_id=ch_b, feed_id=None),
    ]

    db = MagicMock()
    db.get.side_effect = lambda model, pk: None  # user/pref not needed when testing pruning
    db.scalars.side_effect = [
        MagicMock(all=MagicMock(return_value=reserved_items)),
        MagicMock(all=MagicMock(return_value=episodes)),
    ]
    # Only Channel B is currently followed (Channel A was unfollowed)
    db.execute.side_effect = [
        MagicMock(all=MagicMock(return_value=[(ch_b, "2026-12-21T09:00:00Z")])),
        MagicMock(all=MagicMock(return_value=[])),
        MagicMock(),  # delete unfollowed ep_a items
        MagicMock(),  # delete watched clip_b item
    ]

    with patch(
        "app.services.email_digest_service.clip_watch_service.get_watched_clip_keys",
        return_value={watched_clip_b_key},
    ):
        keep = digest_svc._revalidate_outbox_subscriptions(db, outbox, history)

    # Channel B still has an eligible episode so email proceeds, with Channel A & watched Clip B deleted
    assert keep is True
    assert db.execute.call_count == 4
