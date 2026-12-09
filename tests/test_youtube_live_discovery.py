"""YouTube LIVE research should not invent live channels or change personal data."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from scripts import youtube_live_discovery as yt

NOW=dt.datetime(2026,11,25,5,0,tzinfo=dt.timezone.utc)
VID="abcdefghi01"
ID="UCknLrEdhRCp1aegoMqRaCZg"

class YouTubeLiveResearchTests(unittest.TestCase):
    def setUp(self):
        settings=patch.dict("os.environ",{"STREAMNOW_YOUTUBE_SPORTS_SHARE":"0"})
        settings.start()
        self.addCleanup(settings.stop)
        # Unit tests must not accidentally seed from the checked-in daily report.
        isolated = tempfile.TemporaryDirectory()
        self.addCleanup(isolated.cleanup)
        daily = patch.object(yt, "STATE", Path(isolated.name)/"daily-state.json")
        daily.start()
        self.addCleanup(daily.stop)
    def test_every_domain_rotation_and_essential_brands(self):
        strings=" ".join(q[2] for q in yt.QUERIES).lower()
        for term in ("cnn","bloomberg","cazétv","ge tv","times brasil",
                     "volleyball","tennis","basketball","nfl","football",
                     "formula 1","nascar","athletics","gymnastics","flamengo","palmeiras",
                     "rally","snooker","bowling","equestrian polo","horse racing","turf",
                     "extreme sports","football clubs live","cnn official regional",
                     "bloomberg official regional"):
            self.assertIn(term,strings)
        self.assertEqual(len(yt.selected_queries(NOW)),yt.MAX_SEARCHES)
        self.assertLessEqual(len(yt.selected_queries(NOW)),18)

    def test_no_api_key_returns_research_only_without_ever_touching_live_catalog(self):
        with tempfile.TemporaryDirectory() as d, patch.dict("os.environ",{},clear=True), \
             patch.object(yt,"STATE",Path(d)/"state.json"), \
             patch.object(yt,"REPORT",Path(d)/"report.json"):
            output=yt.run(NOW)
            self.assertEqual(output["auto_published"],0)
            self.assertIn("YOUTUBE_API_KEY_NOT_CONFIGURED",output["errors"])
            self.assertEqual(json.loads(yt.STATE.read_text())["candidates"],{})

    def test_famous_brand_search_result_without_official_channel_id_never_eligible(self):
        other="UCaaaaaaaaaaaaaaaaaaaaaa"
        def fetch(endpoint,params):
            if endpoint=="search":
                return {"items":[{"id":{"videoId":VID},"snippet":{
                    "channelId":other,"title":"CNN Bloomberg unofficial",
                    "channelTitle":"CNN Live"}}]}
            self.fail("Unapproved candidate must not request video eligibility API")
        with tempfile.TemporaryDirectory() as d,patch.dict("os.environ",{"STREAMNOW_YOUTUBE_DATA_API_KEY":"dummy"}), \
             patch.object(yt,"STATE",Path(d)/"state.json"), \
             patch.object(yt,"REPORT",Path(d)/"report.json"), \
             patch.object(yt,"official_ids",lambda:{ID:{"name":"DW News","genre":"news","code":"DE","url":"https://youtube.com/@dwnews","id":"dw"}}):
            result=yt.run(NOW,fetch)
            self.assertEqual(result["auto_published"],0)
            self.assertEqual(result["api_eligible_curated_lives"],[])
            first=next(iter(json.loads(yt.STATE.read_text())["candidates"].values()))
            self.assertEqual(first["identity"],"REVIEW_PENDING")

    def test_only_curated_and_embeddable_current_live_eligible(self):
        def fetch(endpoint,params):
            if endpoint=="search":
                return {"items":[{"id":{"videoId":VID},"snippet":{"channelId":ID,"title":"Live","channelTitle":"DW"}}]}
            return {"items":[{"id":VID,"snippet":{"liveBroadcastContent":"live","channelId":ID},"status":{"embeddable":True}}]}
        with tempfile.TemporaryDirectory() as d,patch.dict("os.environ",{"STREAMNOW_YOUTUBE_DATA_API_KEY":"dummy"}), \
             patch.object(yt,"STATE",Path(d)/"state.json"), \
             patch.object(yt,"REPORT",Path(d)/"report.json"), \
             patch.object(yt,"official_ids",lambda:{ID:{"name":"DW News","genre":"news","code":"DE","url":"https://youtube.com/@dwnews","id":"dw"}}):
            result=yt.run(NOW,fetch)
            self.assertEqual(result["auto_published"],0)
            self.assertEqual(len(result["api_eligible_curated_lives"]),1)
            self.assertEqual(result["api_eligible_curated_lives"][0]["rights_status"],"UNVERIFIED_TERRITORY_AND_EVENT")

    def test_combined_schedule_stays_within_default_search_quota(self):
        self.assertLessEqual(24 * (3 + 1) + yt.MAX_SEARCHES, 100)

    def test_search_resumes_cursor_and_stops_at_last_page(self):
        calls = []
        def fetch(endpoint, params):
            self.assertEqual("search", endpoint)
            page = int(params.get("pageToken", "1"))
            calls.append(page)
            return {"items":[], **({"nextPageToken":str(page+1)} if page<4 else {})}
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)/"state.json"
            with patch.multiple(yt, HOURLY_STATE=state, HOURLY_REPORT=Path(directory)/"report.json"), \
                 patch.dict("os.environ", {"STREAMNOW_YOUTUBE_DATA_API_KEY":"dummy",
                                           "STREAMNOW_YOUTUBE_SEARCH_DAILY_QUOTA":"124"}), \
                 patch.object(yt,"official_ids",return_value={}):
                start = NOW.replace(hour=8)
                first = yt.run(start, fetch, hourly=True, search_mode="global")
                self.assertEqual(json.loads(state.read_text())["search_cursors"]["world"], "3")
                second = yt.run(start+dt.timedelta(hours=2), fetch, hourly=True, search_mode="global")
                snapshot = json.loads(state.read_text())
        self.assertEqual(calls,[1,2,3,4])
        self.assertEqual(first["search_quota"]["used"],2)
        self.assertEqual(second["search_quota"]["used"],4)
        self.assertNotIn("world",snapshot["search_cursors"])

    def test_hourly_meter_resets_at_pacific_day_boundary(self):
        calls = []
        def fetch(endpoint, params):
            calls.append(endpoint)
            return {"items":[]}
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory)/"state.json"
            state.write_text(json.dumps({"candidates":{},"search_meter":{"day":"2026-11-24","used":96}}))
            with patch.multiple(yt, HOURLY_STATE=state, HOURLY_REPORT=Path(directory)/"report.json"), \
                 patch.dict("os.environ", {"STREAMNOW_YOUTUBE_DATA_API_KEY":"dummy",
                                           "STREAMNOW_YOUTUBE_SEARCH_DAILY_QUOTA":"100"}), \
                 patch.object(yt,"official_ids",return_value={}):
                blocked=yt.run(NOW,fetch,hourly=True,search_mode="global")
                self.assertEqual(calls,[])
                reset=yt.run(NOW.replace(hour=8),fetch,hourly=True,search_mode="global")
        self.assertEqual(blocked["searches_attempted"],0)
        self.assertEqual(reset["searches_attempted"],1)
        self.assertEqual(reset["search_quota"]["used"],1)

    def test_country_evidence_and_usage_are_reported_only_for_public_live_videos(self):
        channel="UCaaaaaaaaaaaaaaaaaaaaaa"
        def fetch(endpoint, params):
            if endpoint=="search":
                return {"items":[{"id":{"videoId":key},"snippet":{"channelId":channel}}
                                 for key in (VID,"abcdefghi02","abcdefghi03")]}
            if endpoint=="channels":
                return {"items":[{"id":channel,"snippet":{"country":"ES"}}]}
            return {"items":[{"id":key,"snippet":{"channelId":channel,
                      "liveBroadcastContent":"live","categoryId":"25"},
                      "status":{"privacyStatus":privacy,"uploadStatus":"uploaded"},
                      "liveStreamingDetails":{"actualEndTime":end}}
                    for key,privacy,end in ((VID,"public",None),
                      ("abcdefghi02","private",None),("abcdefghi03","public",NOW.isoformat()))]}
        with tempfile.TemporaryDirectory() as directory:
            with patch.multiple(yt, HOURLY_STATE=Path(directory)/"state.json",
                                HOURLY_REPORT=Path(directory)/"report.json"), \
                 patch.dict("os.environ", {"STREAMNOW_YOUTUBE_DATA_API_KEY":"dummy"}), \
                 patch.object(yt,"official_ids",return_value={}):
                report=yt.run(NOW,fetch,hourly=True,search_mode="release")
        self.assertEqual(report["coverage"]["confirmed_lives"],1)
        self.assertEqual(report["discovery_decisions"],{"confirmed":1,"not_public":1,"ended":1})
        self.assertEqual(report["coverage"]["returned_candidates"],3)
        self.assertEqual(report["api_calls"],{"search":1,"videos":1,"channels":1})
        self.assertEqual(report["read_quota"]["used"],2)
        self.assertEqual(report["discovered_live_links"][0]["code"],"ES")
        self.assertEqual(report["discovered_live_links"][0]["genre"],"news")

    def test_publisher_qualification_embeds_only_current_unrestricted_lives(self):
        channel="UCaaaaaaaaaaaaaaaaaaaaaa"
        vids=(VID,"abcdefghi02","abcdefghi03")
        site="https://www.broadcaster.example/"
        ended=False

        def fetch(endpoint, params):
            if endpoint=="search":
                return {"items":[{"id":{"videoId":vid},"snippet":{"channelId":channel}} for vid in vids]}
            if endpoint=="channels":
                return {"items":[{"id":channel,"snippet":{"description":site,"country":"ES"}}]}
            return {"items":[{"id":vid,"snippet":{"channelId":channel,"liveBroadcastContent":"live","categoryId":"25"},
                              "status":{"embeddable":True,"privacyStatus":"public"},
                              "contentDetails":{"regionRestriction":{"blocked":["BR"]}} if index==1 else {},
                              "liveStreamingDetails":{"actualEndTime":NOW.isoformat()} if index==2 or ended else {}}
                             for index,vid in enumerate(vids)]}

        with tempfile.TemporaryDirectory() as directory:
            state=Path(directory)/"state.json"
            state.write_text(json.dumps({"publisher_pages":{site:{
                "day":NOW.date().toordinal(),"checked_at":NOW.isoformat(),
                "links":{channel:"https://www.youtube.com/channel/"+channel}}}}))
            with patch.multiple(yt, HOURLY_STATE=state, HOURLY_REPORT=Path(directory)/"report.json"), \
                 patch.dict("os.environ", {"STREAMNOW_YOUTUBE_DATA_API_KEY":"dummy"}), \
                 patch.object(yt,"official_ids",return_value={}), \
                 patch.object(yt,"official_publisher_sites",return_value={site:{"code":"ES"}}):
                report=yt.run(NOW,fetch,hourly=True,search_mode="release")
                ended=True
                recheck=yt.run(NOW+dt.timedelta(minutes=5),fetch,hourly=True,search_mode="recheck")
        self.assertEqual(report["coverage"],{"returned_candidates":3,"confirmed_lives":2,
                                           "eligible_embeds":1,"available_links":1})
        self.assertEqual(report["api_eligible_curated_lives"][0]["identity"],"PUBLISHER_EVIDENCE_VERIFIED")
        self.assertEqual(report["confirmed_external_lives"][0]["videoId"],vids[1])
        self.assertEqual(report["publisher_qualification"]["sources_qualified"],1)
        self.assertEqual(report["confirmed_channels_for_review"],0)
        self.assertEqual(recheck["searches_attempted"],0)
        self.assertEqual(recheck["coverage"]["confirmed_lives"],0)
        self.assertEqual(set(recheck["ended_video_ids"]),set(vids[:2]))

    def test_temporary_embed_checks_permission_and_audience_independently(self):
        public={"embeddable":True,"privacyStatus":"public"}
        self.assertEqual(yt.temporary_embed_policy({"status":public}), "public_youtube_embed")
        self.assertEqual(yt.temporary_embed_policy({"status":{**public,"privacyStatus":"unlisted"}}),
                         "permission_not_confirmed")
        self.assertEqual(yt.temporary_embed_policy({"status":{**public,"madeForKids":True}}),
                         "audience_restriction")
        for details, expected in [
            ({"regionRestriction":{"blocked":["BR"]}}, "platform_or_territorial_restriction"),
            ({"regionRestriction":{"allowed":["BR"]}}, "public_youtube_embed"),
            ({"regionRestriction":{"allowed":["US"]}}, "platform_or_territorial_restriction"),
            ({"regionRestriction":{"blocked":["US"]}}, "public_youtube_embed"),
            ({"contentRating":{"ytRating":"ytAgeRestricted"}}, "audience_restriction"),
        ]:
            self.assertEqual(yt.temporary_embed_policy({"status":public,"contentDetails":details}),expected)

    def test_fresh_proactively_qualified_source_enters_watchlist_without_editorial_promotion(self):
        site="https://station.example/"
        channel="UCaaaaaaaaaaaaaaaaaaaaaa"
        profile={channel:{"checked_at":NOW.isoformat(),"name":"Station"}}
        proof={channel:[{"checked_at":NOW.isoformat(),"publisher_site":site}]}
        self.assertEqual(yt.research_watchlist(NOW,profile,proof,{site:{}},{}),
                         {channel:{"name":"Station"}})
        self.assertFalse(yt.research_watchlist(NOW,profile,proof,{},{}))
        self.assertFalse(yt.research_watchlist(NOW+dt.timedelta(days=7),profile,proof,{site:{}},{}))

    def test_research_uploads_discover_live_without_promoting_source_and_preserve_audit_cohort(self):
        site="https://station.example/"
        channel="UCaaaaaaaaaaaaaaaaaaaaaa"
        prior="UCbbbbbbbbbbbbbbbbbbbbbb"
        day=NOW.date().toordinal()
        proof={"checked_at":NOW.isoformat(),"publisher_site":site}
        profile={"checked_at":NOW.isoformat(),"name":"Station","title":"station",
                 "publisher_domains":["station.example"],"candidate_domains":["station.example"],"day":day}
        reference={"run_utc":"reference","discovered_live_links":[{"channelId":prior}]}

        def fetch(endpoint, params):
            if endpoint=="channels" and params["part"]=="contentDetails":
                self.assertEqual(params["id"],channel)
                return {"items":[{"id":channel,"contentDetails":{"relatedPlaylists":{"uploads":"uploads"}}}]}
            if endpoint=="playlistItems":
                return {"items":[{"contentDetails":{"videoId":VID},"snippet":{"title":"Test"}}]}
            if endpoint=="videos":
                return {"items":[{"id":VID,"snippet":{"liveBroadcastContent":"live","channelId":channel},
                                  "status":{"embeddable":True,"privacyStatus":"public"}}]}
            if endpoint=="channels":
                self.assertIn(prior,params["id"])
                return {"items":[{"id":prior,"snippet":{"title":"Prior"}}]}
            return {"items":[]}

        with tempfile.TemporaryDirectory() as directory:
            state=Path(directory)/"state.json"
            state.write_text(json.dumps({"qualification_baseline":[], "region_metadata":{channel:profile},
                "publisher_pages":{site:{"day":day,"checked_at":NOW.isoformat(),
                "links":{channel:"https://www.youtube.com/channel/"+channel}}},
                "publisher_qualifications":{channel:[proof]}}))
            with patch.multiple(yt, HOURLY_STATE=state, HOURLY_REPORT=Path(directory)/"report.json"), \
                 patch.dict("os.environ", {"STREAMNOW_YOUTUBE_DATA_API_KEY":"dummy"}), \
                 patch.object(yt,"official_ids",return_value={}), \
                 patch.object(yt,"official_publisher_sites",return_value={site:{}}):
                report=yt.run(NOW,fetch,hourly=True,search_mode="release",reference_report=reference)
            self.assertEqual(json.loads(state.read_text())["qualification_baseline"],[prior])
        self.assertFalse(report["errors"])
        self.assertEqual(report["coverage"]["eligible_embeds"],1)
        self.assertEqual(report["api_eligible_curated_lives"][0]["identity"],"PUBLISHER_EVIDENCE_VERIFIED")
        self.assertEqual(report["publisher_qualification"]["qualified_sources_monitored"],1)
        self.assertEqual(report["publisher_qualification"]["baseline_profiles_examined"],1)

    def test_recheck_reclassifies_preexisting_catalog_and_caches_exclusion(self):
        channel="UCaaaaaaaaaaaaaaaaaaaaaa"
        key=channel+":"+VID
        attempts=[]
        def fetch(endpoint,params):
            self.assertEqual(endpoint,"videos")
            attempts.append(endpoint)
            return {"items":[{"id":VID,"snippet":{"channelId":channel,"title":"JR CANDY TOWER",
                          "liveBroadcastContent":"live","categoryId":"20"},
                          "status":{"embeddable":True,"privacyStatus":"public"}}]}
        with tempfile.TemporaryDirectory() as directory:
            state=Path(directory)/"state.json"
            state.write_text(json.dumps({"candidates":{key:{"channelId":channel,"videoId":VID,
                "source":"youtube-data-api","access_state":"LIVE_CONFIRMED_REVIEW_PENDING",
                "last_seen_utc":NOW.isoformat()}}}))
            with patch.multiple(yt, HOURLY_STATE=state, HOURLY_REPORT=Path(directory)/"report.json"), \
                 patch.dict("os.environ", {"STREAMNOW_YOUTUBE_DATA_API_KEY":"dummy"}), \
                 patch.object(yt,"official_ids",return_value={}):
                report=yt.run(NOW+dt.timedelta(minutes=1),fetch,hourly=True,search_mode="recheck")
                self.assertEqual(report["editorial"]["confirmed_before_filter"],1)
                self.assertEqual(report["editorial"]["reasons"]["games"],1)
                self.assertEqual(report["editorial"]["held_video_ids"],{VID:"games"})
                self.assertEqual(report["coverage"]["confirmed_lives"],0)
                self.assertEqual(report["discovered_live_links"],[])
        self.assertEqual(attempts,["videos"])

    def test_v2_reprocesses_existing_lives_with_channel_country_and_audio(self):
        channel="UCaaaaaaaaaaaaaaaaaaaaaa"
        videos=(VID,"abcdefghi02","abcdefghi03","abcdefghi04")
        snippets=({"title":"Question time — parliamentary session","channelTitle":"Parliament TV",
                   "defaultAudioLanguage":"en","categoryId":"25"},
                  {"title":"Broadcast news","defaultAudioLanguage":"bn-BD","categoryId":"25"},
                  {"title":"Broadcast news","defaultAudioLanguage":"ceb-PH","categoryId":"25"},
                  {"title":"Parliament session news coverage","defaultAudioLanguage":"en-IN","categoryId":"25"})

        def fetch(endpoint,params):
            if endpoint=="channels":
                return {"items":[{"id":channel,"snippet":{"country":"AU","title":"Parliament TV"}}]}
            return {"items":[{"id":vid,"snippet":dict(snippet,channelId=channel,liveBroadcastContent="live"),
                              "status":{"privacyStatus":"public","embeddable":True}}
                             for vid,snippet in zip(videos,snippets)]}

        with tempfile.TemporaryDirectory() as directory:
            state=Path(directory)/"state.json"
            state.write_text(json.dumps({"candidates":{channel+":"+vid:{"channelId":channel,"videoId":vid,
                "source":"youtube-data-api","topic":"news","channelTitle":"Parliament TV","title":"Previous live",
                "access_state":"EDITORIAL_HELD","editorial_status":yt.editorial.PARLIAMENTARY,
                "editorial_checked_at":NOW.isoformat(),"last_seen_utc":NOW.isoformat()}
                for vid in videos}}))
            with patch.multiple(yt, HOURLY_STATE=state, HOURLY_REPORT=Path(directory)/"report.json"), \
                 patch.dict("os.environ", {"STREAMNOW_YOUTUBE_DATA_API_KEY":"dummy"}), \
                 patch.object(yt,"official_ids",return_value={}):
                report=yt.run(NOW+dt.timedelta(minutes=5),fetch,hourly=True,search_mode="recheck")
        self.assertEqual(report["editorial"]["policy_version"],3)
        self.assertEqual(report["editorial"]["confirmed_before_filter"],4)
        self.assertEqual(report["editorial"]["held_video_ids"],dict(zip(videos,(
            yt.editorial.PARLIAMENTARY_KEYWORD,yt.editorial.INDIAN_LANGUAGE,yt.editorial.PHILIPPINE_LANGUAGE,
            yt.editorial.PARLIAMENTARY_KEYWORD))))
        self.assertEqual(report["api_eligible_curated_lives"],[])

    def test_degraded_catalog_retains_live_and_archived_evidence_without_extending_expiry(self):
        channel="UC"+"a"*22
        expiry=(NOW+dt.timedelta(minutes=20)).isoformat()
        row={"videoId":VID,"channelId":channel,"editorial_status":"approved",
             "live_api_checked_at":NOW.isoformat(),"expires_at":expiry}
        prior={"run_utc":NOW.isoformat(),"api_eligible_curated_lives":[row]}
        for reason in ("quotaExceeded","keyInvalid"):
            from urllib.error import HTTPError
            import io
            calls=[]
            def fetch(endpoint,params):
                calls.append(endpoint)
                raise HTTPError("https://www.googleapis.com/youtube/v3/videos",403,"Forbidden",{},
                    io.BytesIO(json.dumps({"error":{"errors":[{"reason":reason}]}}).encode()))
            with tempfile.TemporaryDirectory() as directory:
                state=Path(directory)/"state.json"
                output=Path(directory)/"report.json"
                output.write_text(json.dumps(prior))
                with patch.multiple(yt,HOURLY_STATE=state,HOURLY_REPORT=output), \
                     patch.dict("os.environ",{"STREAMNOW_YOUTUBE_DATA_API_KEY":"dummy"}), \
                     patch.object(yt,"official_ids",return_value={channel:{"name":"TV"}}):
                    first=yt.run(NOW+dt.timedelta(minutes=1),fetch,hourly=True,search_mode="recheck")
                    second=yt.run(NOW+dt.timedelta(minutes=25),fetch,hourly=True,search_mode="recheck")
                self.assertEqual(first["health"]["state"],"degraded")
                self.assertEqual(first["health"]["api_breaker"]["reason"],reason)
                self.assertEqual(first["api_eligible_curated_lives"],[row])
                self.assertEqual(first["health"]["last_verified_at"],NOW.isoformat())
                self.assertFalse(second["api_calls"])
                self.assertEqual(second["coverage"]["confirmed_lives"],0)
                self.assertEqual(second["last_known_good"]["api_eligible_curated_lives"],[row])
                self.assertEqual(calls,["channels"])

    def test_retry_backoff_counts_all_transient_api_calls(self):
        calls=[]
        def fetch(endpoint,params):
            calls.append(endpoint)
            if len(calls)<3:
                raise TimeoutError()
            return {"items":[]}
        with tempfile.TemporaryDirectory() as directory:
            with patch.multiple(yt,HOURLY_STATE=Path(directory)/"state.json",HOURLY_REPORT=Path(directory)/"report.json"), \
                 patch.dict("os.environ",{"STREAMNOW_YOUTUBE_DATA_API_KEY":"dummy"}), \
                 patch.object(yt,"official_ids",return_value={"UC"+"a"*22:{"name":"TV"}}), \
                 patch.object(yt.time,"sleep") as sleeps:
                report=yt.run(NOW,fetch,hourly=True,search_mode="recheck")
        self.assertEqual(report["api_calls"],{"channels":3})
        self.assertEqual([args.args[0] for args in sleeps.call_args_list],[1,2])

    def test_external_audit_separates_platform_restriction_and_review(self):
        ids=(VID,"abcdefghi02","abcdefghi03","abcdefghi04")
        report={"run_utc":NOW.isoformat(),"discovered_live_links":[{"videoId":vid,"channelId":ID} for vid in ids]}
        def fetch(endpoint, params):
            self.assertEqual(endpoint,"videos")
            self.assertEqual(params["id"],",".join(ids))
            base={"snippet":{"channelId":ID,"liveBroadcastContent":"live"}}
            return {"items":[
                {**base,"id":ids[0],"status":{"embeddable":True}},
                {**base,"id":ids[1],"status":{"embeddable":True},
                 "contentDetails":{"regionRestriction":{"allowed":["BR"]}}},
                {**base,"id":ids[2],"status":{"embeddable":False}},
            ]}
        with patch.dict("os.environ", {"STREAMNOW_YOUTUBE_DATA_API_KEY":"dummy"}):
            result=yt.audit_external_sample(report,fetch)
        self.assertEqual(result["sample_size"],4)
        self.assertEqual(result["publisher_review_only"],2)
        self.assertEqual(result["youtube_restriction"],1)
        self.assertEqual(result["unknown"],1)
        self.assertEqual(result["still_live"],3)

    def test_regional_rotation_uses_complete_guide(self):
        self.assertEqual(len(set(yt.hourly_market_codes())), 249)

    def test_hourly_confirms_a_new_channel_temporarily_without_qualifying_it_or_touching_daily_reports(self):
        unknown = "UCaaaaaaaaaaaaaaaaaaaaaa"
        searches = []
        def fetch(endpoint, params):
            if endpoint == "search":
                searches.append(params)
                return {"items":[{"id":{"videoId":VID},"snippet":{"channelId":unknown,"title":"Live"}}]}
            self.assertEqual(params["id"], VID)
            return {"items":[{"id":VID,"snippet":{"liveBroadcastContent":"live","channelId":unknown,"title":"Public news report"},
                              "status":{"embeddable":True}}]}

        with tempfile.TemporaryDirectory() as directory:
            paths = {name: Path(directory) / name for name in ("STATE","REPORT","HOURLY_STATE","HOURLY_REPORT")}
            with patch.multiple(yt, **paths), patch.dict("os.environ", {"STREAMNOW_YOUTUBE_DATA_API_KEY":"dummy"}), \
                 patch.object(yt, "official_ids", return_value={}):
                report = yt.run(NOW.replace(hour=6), fetch, hourly=True, search_mode="global")
            self.assertFalse(paths["REPORT"].exists())
            self.assertFalse(paths["STATE"].exists())
            self.assertEqual(len(searches), 1)
            self.assertTrue(all(q["eventType"] == "live" and "q" not in q and "videoCategoryId" not in q for q in searches))
            self.assertNotIn("regionCode", searches[0])
            self.assertEqual(report["discovered_live_links"][0]["channelId"], unknown)
            self.assertEqual(report["discovered_live_links"][0]["embed_status"], "EXTERNAL_ONLY")
            self.assertEqual(report["confirmed_channels_for_review"], 1)
            self.assertEqual(report["auto_published"], 0)
            self.assertEqual(report["api_eligible_curated_lives"], [])
            candidate, = json.loads(paths["HOURLY_STATE"].read_text())["candidates"].values()
            self.assertEqual(candidate["access_state"], "LIVE_CONFIRMED_REVIEW_PENDING")

    def test_confirmed_official_event_drops_off_when_it_ends(self):
        calls = []
        ge = yt.GE_TV_CHANNEL_ID
        publisher = yt.official_ids()[ge]
        def fetch(endpoint, params):
            calls.append(endpoint)
            if endpoint == "channels":
                return {"items":[{"id":ge,"contentDetails":{"relatedPlaylists":{"uploads":"uploads-ge"}}}]}
            if endpoint == "playlistItems":
                return {"items":[{"contentDetails":{"videoId":VID}}]}
            self.assertEqual(endpoint, "videos")
            live = calls.count("videos") == 1
            return {"items":[{"id":VID,"snippet":{"liveBroadcastContent":"live" if live else "none",
                        "channelId":ge},"status":{"embeddable":False}}]}
        with tempfile.TemporaryDirectory() as directory:
            with patch.multiple(yt, HOURLY_STATE=Path(directory)/"state.json",
                                HOURLY_REPORT=Path(directory)/"report.json"), \
                 patch.dict("os.environ", {"STREAMNOW_YOUTUBE_DATA_API_KEY":"dummy"}), \
                 patch.object(yt, "official_ids", return_value={ge: publisher}):
                first = yt.run(NOW, fetch, hourly=True, search_mode="recheck")
                second = yt.run(NOW + dt.timedelta(minutes=10), fetch, hourly=True, search_mode="recheck")
        self.assertEqual(calls, ["channels","playlistItems","videos"] * 2)
        self.assertEqual(first["confirmed_external_lives"][0]["channelId"], ge)
        self.assertEqual(first["api_eligible_curated_lives"], [])
        self.assertEqual(second["confirmed_external_lives"], [])

    def test_hourly_rotation_checks_approved_channels_and_caps_searches(self):
        expected = set(yt.official_ids())
        self.assertTrue({"UC7QZIf0dta-XPXsp9Hv4dTw", "UC-9V-k1ugOGSePgIw3UevTQ",
                         "UC2T6NU6-JLWzAzaGdqvNyzA"} <= expected)
        targeted = set()
        with tempfile.TemporaryDirectory() as directory:
            with patch.multiple(yt, HOURLY_STATE=Path(directory)/"state.json",
                                HOURLY_REPORT=Path(directory)/"report.json"), \
                 patch.dict("os.environ", {"STREAMNOW_YOUTUBE_DATA_API_KEY":"dummy"}):
                for hour in range(len(expected)):
                    calls = []
                    def fetch(endpoint, params):
                        if endpoint == "search":
                            calls.append(params.get("channelId"))
                        return {"items":[]}
                    yt.run(NOW + dt.timedelta(minutes=20*hour), fetch, hourly=True, search_mode="channel")
                    self.assertEqual(len(calls), 1)
                    targeted.add(calls[0])
        self.assertEqual(targeted, expected)

if __name__=="__main__":unittest.main()
