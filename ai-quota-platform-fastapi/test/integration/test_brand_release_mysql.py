"""Read published branding independently of draft changes and stale editor sessions."""

from unittest.mock import AsyncMock

import pytest
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.domains.platform.services import branding as svc
from test.integration.test_provider_account_creation_mysql import _account_engine
from test.support.mysql_schema import temporary_acceptance_schema
from test.support.redis_server import owned_redis


@pytest.fixture
def settlement_schema():
    with temporary_acceptance_schema() as schema:
        yield schema


@pytest.fixture
def redis_server():
    with owned_redis() as instance:
        yield instance


async def _edit(db, name, slug):
    profile = await svc.enterprise_profile(db, 1, create=True)
    draft = await svc.save_draft(
        db,
        profile,
        body={"expected_profile_version": profile.revision, "display_name": name, "brand_slug": slug},
        user_id=100,
        idempotency_key="review-edit-" + slug + "-" + name,
    )
    return profile, draft


async def _publish(db, profile, draft_id, revision, key):
    version = await svc.publish_draft(
        db,
        profile,
        draft_version_id=draft_id,
        expected_revision=revision,
        idempotency_key=key,
        publish_note=None,
        user_id=100,
    )
    await db.commit()
    return version.id


@pytest.mark.asyncio
async def test_brand_release(settlement_schema, redis_server, monkeypatch):
    cache = Redis(
        host="127.0.0.1",
        port=redis_server.port,
        password=redis_server.password,
        db=0,
        decode_responses=True,
    )
    engine = _account_engine(settlement_schema)
    try:
        monkeypatch.setattr(svc, "get_redis", AsyncMock(return_value=cache))
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        before = "sample-before"
        after = "sample-after"

        async def public(slug, *, uncached=False):
            async with sessions() as db:
                with monkeypatch.context() as scope:
                    if uncached:
                        scope.setattr(svc, "get_redis", AsyncMock(return_value=None))
                    return (await svc.resolve_public_brand(db, slug=slug))["display_name"]

        async with sessions() as db:
            profile, draft = await _edit(db, "Alpha", before)
            original = await _publish(db, profile, draft.id, profile.revision, "release-original")
        assert await public(before) == "Alpha"
        cache_key = f"{svc._CACHE_PREFIX}slug:{before}"
        assert await cache.ttl(cache_key) > 0
        async with sessions() as db:
            profile, draft = await _edit(db, "Beta", after)
            await db.commit()
        warm, cold, new = await public(before), await public(before, uncached=True), await public(after)
        assert warm == cold == "Alpha" and new == svc.DEFAULT_BRAND["display_name"]

        async with sessions() as db:
            profile = await svc.enterprise_profile(db, 1)
            await _publish(db, profile, draft.id, profile.revision, "release-updated")
        warm2, new2 = await public(before), await public(after)
        assert (warm2, new2) == (new, "Beta")
        async with sessions() as db:
            profile = await svc.enterprise_profile(db, 1)
            await svc.rollback_brand(db, profile, version_id=original, expected_revision=profile.revision)
            await db.commit()
        original3, new3 = await public(before, uncached=True), await public(after, uncached=True)
        assert (original3, new3) == ("Alpha", new)
        assert await public(before) == "Alpha"
        assert await public(after) == new
        async with sessions() as db:
            other = svc.Enterprise(name="Brand B", code="BRAND-B")
            db.add(other)
            await db.flush()
            competitor = await svc.enterprise_profile(db, other.id, create=True)
            competing = await svc.save_draft(
                db,
                competitor,
                body={"expected_profile_version": 0, "display_name": "Claimed", "brand_slug": after},
                user_id=100,
                idempotency_key="other-brand",
            )
            await _publish(db, competitor, competing.id, competitor.revision, "other-release")
        async with sessions() as db:
            profile = await svc.enterprise_profile(db, 1)
            with pytest.raises(svc.BrandingError, match="BRAND_SLUG_IN_USE"):
                await svc.rollback_brand(db, profile, version_id=draft.id, expected_revision=profile.revision)
            await db.rollback()
        assert await public(before) == "Alpha"
        assert await public(after) == "Claimed"
    finally:
        await cache.aclose()
        await engine.dispose()


@pytest.mark.asyncio
async def test_concurrent_publish(settlement_schema, monkeypatch):
    engine = _account_engine(settlement_schema)
    try:
        monkeypatch.setattr(svc, "get_redis", AsyncMock(return_value=None))
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        slug = "review-version"
        async with sessions() as seed:
            await _edit(seed, "Reviewed", slug)
            await seed.commit()
        async with sessions() as publishing:
            seen = await svc.enterprise_profile(publishing, 1)
            expected, draft_id = seen.revision, seen.draft_version_id
            async with sessions() as editing:
                updated, changed = await _edit(editing, "Changed", slug)
                await editing.commit()
                assert changed.id != draft_id and updated.revision > expected
            with pytest.raises(svc.BrandingError, match="BRAND_VERSION_CONFLICT"):
                await _publish(publishing, seen, draft_id, expected, "release-concurrent")
            await publishing.rollback()
        async with sessions() as verify:
            current = await svc.enterprise_profile(verify, 1)
            public = (await svc.resolve_public_brand(verify, slug=slug))["display_name"]
            assert public == svc.DEFAULT_BRAND["display_name"] and current.revision == updated.revision
            assert current.draft_version_id == changed.id
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_concurrent_edit_after_release(settlement_schema, monkeypatch):
    engine = _account_engine(settlement_schema)
    try:
        monkeypatch.setattr(svc, "get_redis", AsyncMock(return_value=None))
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        slug = "review-late-edit"
        async with sessions() as seed:
            await _edit(seed, "Reviewed", slug)
            await seed.commit()
        async with sessions() as editing:
            seen = await svc.enterprise_profile(editing, 1)
            draft_id = seen.draft_version_id
            async with sessions() as publishing:
                ready = await svc.enterprise_profile(publishing, 1)
                release_id = await _publish(publishing, ready, draft_id, ready.revision, "release-late")
            async with sessions() as verify:
                assert (await svc.resolve_public_brand(verify, slug=slug))["display_name"] == "Reviewed"
            with pytest.raises(svc.BrandingError, match="BRAND_VERSION_CONFLICT"):
                await svc.save_draft(
                    editing,
                    seen,
                    body={"display_name": "Late edit", "brand_slug": slug, "expected_profile_version": seen.revision},
                    user_id=100,
                    idempotency_key="late-editor",
                )
            await editing.rollback()
        async with sessions() as verify:
            current = await svc.enterprise_profile(verify, 1)
            active = await verify.get(svc.BrandProfileVersion, current.active_version_id)
            public = (await svc.resolve_public_brand(verify, slug=slug))["display_name"]
            assert public == "Reviewed" and current.active_version_id == release_id
            assert active.status == "published" and current.draft_version_id is None
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_duplicate_edits_and_release_return_original_and_do_not_overwrite_more_recent_work(settlement_schema):
    engine = _account_engine(settlement_schema)
    try:
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with sessions() as db:
            profile = await svc.enterprise_profile(db, 1, create=True)
            body = {"expected_profile_version": 0, "display_name": "First", "brand_slug": "initial"}
            first = await svc.save_draft(db, profile, body=body, user_id=100, idempotency_key="first")
            duplicate = await svc.save_draft(db, profile, body=body, user_id=100, idempotency_key="first")
            assert duplicate.id == first.id and profile.revision == 1
            with pytest.raises(svc.BrandingError, match="BRAND_VERSION_CONFLICT"):
                await svc.save_draft(
                    db, profile, body={**body, "display_name": "Bad"}, user_id=100, idempotency_key="first"
                )
            first_id = await _publish(db, profile, first.id, 1, "publish-first")
            assert profile.revision == 2 and profile.brand_slug == "initial"
            assert await _publish(db, profile, first.id, 1, "publish-first") == first_id
            assert profile.revision == 2
            profile, latest = await _edit(db, "Latest", "next")
            assert (await svc.management_snapshot(db, profile))["draft"]["brand_slug"] == "next"
            assert (await svc.save_draft(db, profile, body=body, user_id=100, idempotency_key="first")).id == first_id
            assert profile.draft_version_id == latest.id and profile.revision == 3
            await svc.restore_default(db, profile, expected_revision=3)
            await svc.restore_default(db, profile, expected_revision=3)
            assert profile.brand_slug is None and profile.active_version_id is None and profile.revision == 4
    finally:
        await engine.dispose()
