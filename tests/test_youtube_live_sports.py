import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import youtube_live_discovery as discovery
from scripts import youtube_live_editorial as editorial
from scripts import youtube_live_sports as sports


class GlobalSportsTests(unittest.TestCase):
    def test_parliament_and_commission_titles_override_news_format_globally(self):
        for title in ("Parliamentary News", "Parlamento europeu", "議会", "البرلمان",
                      "संसद", "Assemblée parlementaire", "Парламентские новости"):
            with self.subTest(title=title):
                self.assertEqual(editorial.global_institutional_filter({"title":title}),
                                 editorial.PARLIAMENTARY_KEYWORD)
        for title in ("Comissões", "Commission news", "Ausschuss", "위원회", "委員会",
                      "لجنة", "समिति", "Cmte. voting"):
            with self.subTest(title=title):
                self.assertEqual(editorial.global_institutional_filter({"title":title}),
                                 editorial.COMMISSION_KEYWORD)
        self.assertIsNone(editorial.global_institutional_filter({
            "title":"Evening news", "description":"Coverage of parliament and a committee."}))
        self.assertEqual(editorial.global_institutional_filter({
            "title":"Full unedited session and voting", "channelTitle":"House Committee"}),
            editorial.COMMISSION_KEYWORD)

    def test_incidental_commission_metadata_does_not_block_sports_or_news(self):
        for snippet in (
            {"title":"Day 1 | Session 1 | Swimming Final", "channelTitle":"Olympic Committee",
             "description":"Coverage sponsored by the national sports commission."},
            {"title":"Análise do orçamento", "channelTitle":"TV Autoridade",
             "tags":["Parliament","committee"]},
            {"title":"Session 1 | World Table Tennis", "channelTitle":"Olympic Committee",
             "tags":["commission"]},
        ):
            with self.subTest(title=snippet["title"]):
                self.assertIsNone(editorial.global_institutional_filter(snippet))
        self.assertEqual(editorial.global_institutional_filter({
            "title":"House Committee hears budget testimony", "channelTitle":"Sports TV"}),
            editorial.COMMISSION_KEYWORD)

    def test_old_keyword_holds_are_rechecked_once(self):
        record={"editorial_status":editorial.COMMISSION_KEYWORD}
        self.assertTrue(discovery.outdated_institutional_hold(record))
        record["institutional_metadata_revision"]=editorial.INSTITUTIONAL_METADATA_REVISION
        self.assertFalse(discovery.outdated_institutional_hold(record))

    def test_sports_formats_and_simulators(self):
        for title,expected in (
            ("Futebol: Flamengo vs Palmeiras — Com imagens","event"),
            ("Rugby Championship Match — Official broadcast","event"),
            ("NASCAR race watch-along — no footage","commentary_only"),
            ("Fútbol en vivo sin imágenes","commentary_only"),
            ("Basketball pre-game press conference","program"),
            ("Basketball full match replay","program"),
            ("NASCAR surprise stream","unverified_format"),
        ):
            with self.subTest(title=title):
                self.assertEqual(sports.classify({"title":title,"categoryId":"17"})["kind"],expected)
        self.assertTrue(sports.classify({"title":"Trinity vs Forest Live Basketball","categoryId":"17"})["claims_event"])
        self.assertEqual(sports.classify({"title":"Criss Cross vs FEU — Full Match","categoryId":"17"},True,"volleyball")["kind"],"event")
        title="LIVE! | T1 | Day 1 | WTT Feeder Gdansk 2026 | Session 1"
        self.assertEqual(sports.classify({"title":title,"categoryId":"17"},True,"table_tennis")["kind"],"event")
        self.assertEqual(sports.classify({"title":title,"categoryId":"17"},False)["kind"],"unverified_format")
        self.assertTrue(sports.SIMULATION.search(editorial.normalized("iRacing official live race")))
        self.assertEqual(editorial.classify({"title":"FIFA gameplay","categoryId":"17"}),"games")

    def test_sports_budget_and_rotation(self):
        count=0
        for used in range(100):
            count+=sports.reserve(used,count,40)
        self.assertEqual(count,40)
        queries=[sports.query(index) for index in range(100)]
        self.assertEqual({query[0] for query in queries},set(sports.DISCIPLINES)|{"broad"})
        self.assertEqual(sum(query[0]=="broad" for query in queries),40)
        self.assertTrue(all(query[-1] is None for query in queries if query[0]=="broad"))
        self.assertTrue({None,"17"} <= {query[-1] for query in queries})
        self.assertGreater(len({query[1] for query in queries}),15)

    def test_calendar_is_only_a_discovery_signal_with_an_active_interval(self):
        now=dt.datetime(2026,11,30,10,tzinfo=dt.timezone.utc)
        url="https://federation.example/"
        html='<script type="application/ld+json">'+json.dumps({"@type":"SportsEvent","name":"Club Championship",
            "startDate":"2026-11-30T09:00:00Z","endDate":"2026-11-30T11:00:00Z"})+'</script>'
        state={url:{"sports_calendar":sports.calendar_signals(html)}}
        self.assertEqual(sports.ongoing_signals(now,state,{url:{"sport":True}})[0]["name"],"Club Championship")
        self.assertEqual(sports.ongoing_signals(now-dt.timedelta(hours=2),state,{url:{"sport":True}}),[])
        self.assertEqual(sports.ongoing_signals(now,state,{}),[])

    def test_dedicated_search_and_published_sports_are_measured_separately(self):
        channel="UC"+"a"*22
        vid="abcdefghi01"
        def fetch(endpoint,params):
            if endpoint=="search":
                self.assertEqual(params["eventType"],"live")
                self.assertIn("q",params)
                return {"items":[{"id":{"videoId":vid},"snippet":{"channelId":channel}}]}
            if endpoint=="channels":
                return {"items":[{"id":channel,"snippet":{"title":"Sports TV","country":"BR"}}]}
            return {"items":[{"id":vid,"snippet":{"channelId":channel,"liveBroadcastContent":"live",
                      "categoryId":"17","title":"NASCAR race with official broadcast"},
                      "status":{"privacyStatus":"public","embeddable":True}}]}
        with tempfile.TemporaryDirectory() as directory, patch.dict("os.environ",{
                "STREAMNOW_YOUTUBE_DATA_API_KEY":"test","STREAMNOW_YOUTUBE_SPORTS_SHARE":"40"}):
            with patch.multiple(discovery,HOURLY_STATE=Path(directory)/"state.json",
                    HOURLY_REPORT=Path(directory)/"report.json",STATE=Path(directory)/"daily.json"), \
                    patch.object(discovery,"official_ids",return_value={}):
                report=discovery.run(dt.datetime(2026,11,30,10,tzinfo=dt.timezone.utc),fetch,
                                     hourly=True,search_mode="release")
        self.assertEqual(report["sports_discovery"]["searches_attempted"],1)
        self.assertEqual(report["sports_discovery"]["formats"],{"event":1})
        self.assertEqual(report["sports_discovery"]["eligible_embeds"],1)
        self.assertEqual(report["sports_discovery"]["search_candidates"],1)
