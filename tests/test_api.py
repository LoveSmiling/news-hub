"""Tests for API endpoints using FastAPI TestClient with mocked database."""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from app.config import settings
from app.db.database import get_db
from app.models.hot_item import HotItem
from app.services.content_service import summary_content_hash


@pytest.fixture(autouse=True)
def test_access(monkeypatch):
    monkeypatch.setattr(settings, "admin_token", "test-secret")
    yield
    app.dependency_overrides.clear()



# Patch scheduler before importing app
with patch("app.scheduler.jobs.setup_scheduler"), \
     patch("app.scheduler.jobs.scheduler") as mock_scheduler:
    mock_scheduler.start = MagicMock()
    mock_scheduler.shutdown = MagicMock()
    mock_scheduler.get_jobs = MagicMock(return_value=[])
    from app.main import app


def make_mock_source(name="weibo", display_name="微博", category="综合", status="active"):
    source = MagicMock(spec=["id","name","display_name","category","status","last_collected_at"])
    source.id = 1
    source.name = name
    source.display_name = display_name
    source.category = category
    source.status = status
    source.last_collected_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
    return source


def make_mock_item(id=1, source="weibo", title="测试标题", rank=1):
    item = MagicMock(spec=["id","source","title","url","rank","hot_value","category","created_at","collected_at"])
    item.id = id
    item.source = source
    item.title = title
    item.url = f"https://example.com/{id}"
    item.rank = rank
    item.hot_value = "100万"
    item.category = "综合"
    item.collected_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
    item.created_at = datetime(2024, 1, 1, tzinfo=timezone.utc)
    return item


class TestHealthEndpoint:
    def test_health(self):
        client = TestClient(app)
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"


class TestSourcesEndpoint:
    def test_get_sources(self):
        mock_source = make_mock_source()
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = [mock_source]

        mock_session = AsyncMock()
        mock_session.execute.return_value = mock_result

        async def override_get_db():
            yield mock_session

        from app.db.database import get_db
        app.dependency_overrides[get_db] = override_get_db

        client = TestClient(app)
        response = client.get("/api/sources", headers={"Authorization": "Bearer test-secret"})
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 1
        assert data[0]["name"] == "weibo"
        assert data[0]["display_name"] == "微博"

        app.dependency_overrides.clear()

    def test_get_sources_empty(self):
        mock_result = MagicMock()
        mock_result.scalars.return_value.all.return_value = []

        mock_session = AsyncMock()
        mock_session.execute.return_value = mock_result

        async def override_get_db():
            yield mock_session

        from app.db.database import get_db
        app.dependency_overrides[get_db] = override_get_db

        client = TestClient(app)
        response = client.get("/api/sources", headers={"Authorization": "Bearer test-secret"})
        assert response.status_code == 200
        assert response.json() == []

        app.dependency_overrides.clear()


class TestHotEndpoint:
    def test_get_all_hot(self):
        mock_source = make_mock_source()
        mock_item = make_mock_item()

        rows = MagicMock()
        rows.all.return_value = [(mock_source, mock_item)]
        mock_session = AsyncMock()
        mock_session.execute.return_value = rows

        async def override_get_db():
            yield mock_session

        from app.db.database import get_db
        app.dependency_overrides[get_db] = override_get_db

        client = TestClient(app)
        response = client.get("/api/hot")
        assert response.status_code == 200
        data = response.json()
        assert len(data) > 0
        assert data[0]["source"] == "weibo"
        assert len(data[0]["items"]) == 1

        app.dependency_overrides.clear()

def test_admin_requires_valid_token():
    client = TestClient(app)
    for path in ["/api/sources", "/api/admin/session", "/api/chat/sessions", "/api/ai-config"]:
        assert client.get(path).status_code == 401
    assert client.get("/api/admin/session", headers={"Authorization": "Bearer incorrect"}).status_code == 401


def test_unconfigured_admin_is_locked(monkeypatch):
    monkeypatch.setattr(settings, "admin_token", "")
    assert TestClient(app).get("/api/admin/session").status_code == 503


@pytest.fixture
def article_db():
    now = datetime.now(timezone.utc)
    item = HotItem(
        id=7, source="test", title="轨道交通扩容", url="https://example.com/news",
        created_at=now, collected_at=now, summary="轨道交通扩容",
        raw_data={
            "summary": "本周公布了扩容计划",
            "content": "<p>将新增<strong>三条</strong>线路。</p><p>首条将在明年开通。</p>",
        },
    )
    db = AsyncMock()
    db.execute.return_value = MagicMock()
    db.execute.return_value.scalar_one_or_none.return_value = item
    db.execute.return_value.one_or_none.return_value = (item, "示例来源")

    async def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    return item, db


def test_article_returns_feed_body_and_hides_legacy_summary(article_db):
    response = TestClient(app).get("/api/hot/items/7")
    assert response.status_code == 200
    details = response.json()
    assert details["content"] == "将新增三条线路。\n\n首条将在明年开通。"
    assert details["content_kind"] == "body"
    assert details["source_display_name"] == "示例来源"
    assert details["summary"] is None


def test_reader_returns_inline_media_and_deduplicates_attachments(article_db):
    item, _ = article_db
    item.raw_data = {
        "content": (
            '<p>开始段落</p><img src="/news/photo.jpg" alt="现场" onerror="ignored">'
            '<p>结束段落</p><video poster="/cover.jpg"><source src="//cdn.example.com/story.mp4"></video>'
            '<img src="javascript:void(0)"><iframe src="https://example.com/embed"></iframe>'
        ),
        "media": [
            {"kind": "image", "url": "https://example.com/news/photo.jpg"},
            {"kind": "video", "url": "https://cdn.example.com/extra.webm"},
        ],
    }
    response = TestClient(app).get("/api/hot/items/7")
    assert response.status_code == 200
    result = response.json()
    assert result["content"] == "开始段落\n\n现场\n\n结束段落"
    assert result["blocks"] == [
        {"kind": "text", "text": "开始段落"},
        {"kind": "image", "url": "https://example.com/news/photo.jpg", "alt": "现场", "poster": None},
        {"kind": "text", "text": "结束段落"},
        {"kind": "video", "url": "https://cdn.example.com/story.mp4", "alt": "", "poster": "https://example.com/cover.jpg"},
        {"kind": "video", "url": "https://cdn.example.com/extra.webm", "alt": "", "poster": None},
    ]


def test_reader_shows_video_attachment_without_article_text(article_db):
    item, _ = article_db
    item.raw_data = {"media": [{"kind": "video", "url": "https://example.com/story.mp4"}]}
    result = TestClient(app).get("/api/hot/items/7").json()
    assert not result["content"]
    assert result["blocks"][0]["url"] == "https://example.com/story.mp4"


@pytest.mark.parametrize("host, expected", [("www.bilibili.com", True), ("evil-bilibili.com", False)])
def test_reader_builds_bilibili_player_only_for_supported_hosts(article_db, host, expected):
    item, _ = article_db
    item.url = f"https://{host}/video/BV1B7411m7LV?p=2&redirect=https://example.com/"
    item.raw_data = None
    blocks = TestClient(app).get("/api/hot/items/7").json()["blocks"]
    if expected:
        assert blocks == [{
            "kind": "bilibili",
            "url": "https://player.bilibili.com/player.html?bvid=BV1B7411m7LV&p=2&autoplay=0",
            "alt": "",
            "poster": None,
        }]
    else:
        assert blocks == []


def test_summary_uses_body_and_replaces_legacy_summary(article_db):
    item, db = article_db
    body = "将新增三条线路。\n\n首条将在明年开通。"
    with patch("app.services.ai.summarizer.chat_completion", new_callable=AsyncMock) as model:
        model.return_value = "扩容计划新增三条线路，首条预计明年开通。"
        response = TestClient(app).post("/api/ai/summary/7", headers={"Authorization": "Bearer test-secret"})
    assert response.status_code == 200
    assert response.json()["summary"] == model.return_value
    assert body in model.await_args.kwargs["prompt"]
    update = db.execute.await_args.args[0].compile().params
    assert update["summary_content_hash"] == summary_content_hash(item.title, body)
    db.commit.assert_awaited_once()


def test_summary_is_unavailable_if_feed_only_repeats_title(article_db):
    item, db = article_db
    item.raw_data = {"summary": f"<p>{item.title}</p>"}
    with patch("app.api.ai.summarize_single", new_callable=AsyncMock) as summarize:
        response = TestClient(app).post("/api/ai/summary/7", headers={"Authorization": "Bearer test-secret"})
    assert response.status_code == 422
    summarize.assert_not_awaited()
    db.commit.assert_not_awaited()


@pytest.mark.parametrize("path, payload", [
    ("/api/briefings/1/share", {"expires_in": "invalid"}),
    ("/api/briefings/generate", {"type": "daily", "date": "2026-02-31"}),
    ("/api/sources", {"name": "bad", "display_name": "bad", "category": "test", "schedule": "bad"}),
])
def test_invalid_settings_rejected_before_write(path, payload):
    client = TestClient(app)
    response = client.post(path, headers={"Authorization": "Bearer test-secret"}, json=payload)
    assert response.status_code == 422
