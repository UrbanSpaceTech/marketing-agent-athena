from datetime import datetime, timedelta, timezone
from athena.db.models import OwnPost
from athena.features.home import _top_post, weekly_kpi


def test_weekly_kpi_sums_last_7_days(session):
    ref = datetime(2026, 7, 8, tzinfo=timezone.utc)
    session.add(OwnPost(source_id="a", platform="facebook", content="", views=100, likes=10,
                        interactions=15, window_date=ref - timedelta(days=1)))
    session.add(OwnPost(source_id="b", platform="instagram", content="", views=50, likes=5,
                        interactions=8, window_date=ref - timedelta(days=6)))
    session.add(OwnPost(source_id="c", platform="facebook", content="", views=999, likes=99,
                        interactions=99, window_date=ref - timedelta(days=10)))  # out of window
    session.commit()
    kpi = weekly_kpi(session, reference=ref)
    assert kpi["posts"] == 2
    assert kpi["views"] == 150
    assert kpi["likes"] == 15
    assert kpi["interactions"] == 23
    assert kpi["previous"] == {"posts": 1, "views": 999, "likes": 99, "interactions": 99}
    assert kpi["view_platforms"] == ["facebook", "instagram"]


def test_weekly_kpi_empty_returns_zeros(session):
    ref = datetime(2026, 7, 8, tzinfo=timezone.utc)
    kpi = weekly_kpi(session, reference=ref)
    none = {"posts": 0, "views": 0, "likes": 0, "interactions": 0}
    assert kpi == {**none, "previous": none, "view_platforms": []}


def test_top_post_tie_goes_to_views_then_likes(session):
    ref = datetime(2026, 7, 8, tzinfo=timezone.utc)
    for source_id, views, likes in [("quiet", 0, 0), ("liked", 0, 3), ("seen", 45, 0),
                                    ("seen-and-liked", 45, 1)]:
        session.add(OwnPost(source_id=source_id, platform="instagram", content="", views=views,
                            likes=likes, interactions=0, window_date=ref - timedelta(days=1)))
    session.commit()
    assert _top_post(session, ref)["source_id"] == "seen-and-liked"
