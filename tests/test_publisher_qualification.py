import datetime as dt
import unittest
from unittest.mock import Mock

from scripts import publisher_qualification as publishers

NOW = dt.datetime(2026, 11, 30, tzinfo=dt.timezone.utc)
CHANNEL = "UC" + "1" * 22
SITE = "https://www.broadcaster.example/"
SITES = {SITE: {"code": "BR"}}


class PublisherQualificationTests(unittest.TestCase):
    def test_accepts_matching_identity_and_reuses_auditable_evidence(self):
        profile = publishers.profile_evidence(
            {"description": "Visit https://broadcaster.example/ for more.", "customUrl": "@ExampleTV"},
            {"broadcaster.example"})
        fetch = Mock(return_value=b'<footer><a href="https://www.youtube.com/@exampletv">YouTube</a></footer>')
        verified, cache, checked = publishers.qualify(NOW, {CHANNEL: profile}, {}, SITES, fetch=fetch)
        self.assertEqual(verified[CHANNEL][0]["channel_id"], CHANNEL)
        self.assertEqual(verified[CHANNEL][0]["distribution_rights"], "UNVERIFIED")
        self.assertEqual(verified[CHANNEL][0]["checked_at"], NOW.isoformat())
        self.assertEqual(len(checked), 1)
        reused, _, checked = publishers.qualify(NOW + dt.timedelta(days=1), {CHANNEL: profile},
                                                  cache, SITES, fetch=fetch)
        self.assertEqual(verified, reused)
        self.assertFalse(checked)
        self.assertEqual(fetch.call_count, 1)
        expired, _, _ = publishers.qualify(NOW + dt.timedelta(days=7), {CHANNEL: profile}, cache, SITES)
        self.assertFalse(expired)
        revoked, _, _ = publishers.qualify(NOW, {CHANNEL: profile}, cache, {})
        self.assertFalse(revoked)

    def test_channel_mentions_and_lookalike_links_do_not_qualify(self):
        profile = {"publisher_domains": ["broadcaster.example"], "handle": "@exampletv"}
        body = f'''<a href="https://youtube.com/channel/{CHANNEL}">quoted</a>
                <footer>
                <a href="https://youtube.com.evil.example/@exampletv">impostor</a>
                <a href="https://youtube.com/@exampletv2">other channel</a>
                <a href="https://youtube.com/watch?v=abcdefghi01">other video</a>
                <a href="https://[">broken URL</a></footer>'''
        verified, cache, _ = publishers.qualify(NOW, {CHANNEL: profile}, {}, SITES,
                                                fetch=lambda _: body.encode())
        self.assertFalse(verified)
        self.assertEqual(set(cache[SITE]["links"]), {"@exampletv2"})
        self.assertFalse(publishers.profile_evidence(
            {"description": "https://broadcaster.example.evil.example"}, {"broadcaster.example"})["publisher_domains"])

    def test_publisher_page_alone_is_insufficient(self):
        verified, cache, _ = publishers.qualify(
            NOW, {CHANNEL: {"publisher_domains": []}}, {}, SITES,
            fetch=lambda _: f'<a rel="me" href="https://www.youtube.com/channel/{CHANNEL}">'.encode())
        self.assertIn(CHANNEL, cache[SITE]["links"])
        self.assertFalse(verified)

    def test_exact_named_channel_link_is_independent_evidence(self):
        sites = {SITE: {"code": "BR", "publisherName": "Example TV"}}
        profile = publishers.profile_evidence({"title": "Example TV", "customUrl": "@exampletv"}, set())
        body = b'<a href="https://www.youtube.com/@exampletv"><span>Example</span> TV</a>'
        verified, cache, _ = publishers.qualify(NOW, {CHANNEL: profile}, {}, sites, fetch=lambda _: body)
        self.assertEqual(verified[CHANNEL][0]["criteria"], publishers.PUBLISHER_NAME_RULE)

        different_channel = {**profile, "handle": "@exampletv2"}
        unverified, _, _ = publishers.qualify(NOW, {CHANNEL: different_channel}, cache, sites)
        self.assertFalse(unverified)
        different_title = {**profile, "title": "example tv news"}
        unverified, _, _ = publishers.qualify(NOW, {CHANNEL: different_title}, cache, sites)
        self.assertFalse(unverified)
