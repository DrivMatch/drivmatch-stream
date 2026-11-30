import unittest

from scripts import youtube_live_editorial as editor


class LiveEditorialTests(unittest.TestCase):
    def test_gameplay_and_simulators_in_multiple_languages(self):
        for title in ("JR Candy Tower", "GTA6", "Subway Surfers Live Stream",
                      "ゲーム配信", "游戏直播", "게임 방송", "стрим по игре", "Corrida no simulador de corridas",
                      "Valorant campeonato", "Jugando Minecraft"):
            with self.subTest(title=title):
                self.assertEqual(editor.classify({"title":title,"categoryId":"17"}),"games")

    def test_commercial_purpose(self):
        for title, expected in (
            ("Live shopping – TV", "product_sales"),
            ("直播带货", "product_sales"),
            ("Venda de cursos, vagas limitadas", "course_and_mentoring_sales"),
            ("Webinar comercial para captação de clientes", "other_commercial"),
            ("Paid course, enroll now", "course_and_mentoring_sales"),
        ):
            with self.subTest(title=title):
                self.assertEqual(editor.classify({"title":title}),expected)

    def test_public_interest_formats_survive_related_mentions(self):
        for title, category in (
            ("Flamengo jogando com Palmeiras", "17"),("NASCAR Cup Race", "17"),
            ("Reportagem sobre videogames", "20"),("Notícias de economia e varejo", "25"),
            ("Aula pública: introdução à física", "27"),("Programa de televisão", "24"),
        ):
            self.assertEqual(editor.classify({"title":title,"categoryId":category,
                                             "description":"Sponsor. Compre agora."}),"approved")
        self.assertEqual(editor.classify({"title":"Live"},False),"pending")

    def test_audio_precedes_metadata_title_or_country(self):
        self.assertEqual(editor.language({"defaultAudioLanguage":"es-MX","defaultLanguage":"pt-BR"},"BR"),("es","audio"))
        self.assertEqual(editor.language({"defaultAudioLanguage":"pt-PT"},"BR")[0],"pt-PT")
        self.assertEqual(editor.language({"title":"Breaking news from this city today"},"PT")[0],"en")
        self.assertEqual(editor.language({"title":"Ao vivo agora, você no noticiário"},"PT")[0],"pt-BR")
        self.assertEqual(editor.language({"title":"Live"},"BR")[0],"und")
        self.assertEqual(editor.language({"title":"東京都のニュースです"},"BR")[0],"ja")

    def test_parliamentary_sessions_use_institution_and_regional_scope(self):
        for text,code in (
            ({"title":"Question Time – Australian Parliament"},"AU"),
            ({"title":"衆議院 本会議","channelTitle":"衆議院"},"JP"),
            ({"title":"الجلسة العامة","channelTitle":"مجلس الشورى"},"QA"),
            ({"title":"Live: Knesset plenary sitting"},"IL"),
            ({"title":"National Assembly Committee hearing","channelTitle":"Parliament TV"},"NZ"),
            ({"title":"Séance: Parliament Committee","channelTitle":"Parliament of Canada"},"CA"),
        ):
            with self.subTest(code=code):
                institutional, inferred = editor.parliamentary_context(text)
                self.assertTrue(institutional)
                self.assertEqual((inferred or code) in editor.LEGISLATURE_COUNTRIES,code!="CA")
        self.assertEqual(editor.parliamentary_context({"title":"House of Commons plenary session",
                                                       "channelTitle":"Australia TV"}),(False,"GB"))
        self.assertEqual(editor.parliamentary_context({
            "title":"Delimitation Bill: Lok Sabha seat share",
            "channelTitle":"The Indian Express"}),(False,"IN"))
        for title in ("Knesset voting: news coverage", "Reportagem sobre o Parlamento da Austrália"):
            self.assertEqual(editor.parliamentary_context({"title":title}), (False,None))

    def test_local_languages_use_audio_variants_or_predominant_text(self):
        for tag, reason in [
            ("fil-PH",editor.PHILIPPINE_LANGUAGE),("ceb-PH",editor.PHILIPPINE_LANGUAGE),
            ("war",editor.PHILIPPINE_LANGUAGE),("tgl",editor.PHILIPPINE_LANGUAGE),
            ("pa-Guru-IN",editor.INDIAN_LANGUAGE),("bn-BD",editor.INDIAN_LANGUAGE),
            ("sat-Olck",editor.INDIAN_LANGUAGE),("mni-Mtei",editor.INDIAN_LANGUAGE),
            ("urd",editor.INDIAN_LANGUAGE),("mai-IN",editor.INDIAN_LANGUAGE),
            ("en-IN",None),("en-PH",None),("abk",None),("ja-JP",None),
        ]:
            with self.subTest(tag=tag):
                language,_=editor.language({"defaultAudioLanguage":tag},"US")
                self.assertEqual(editor.exclusion_for_language(language),reason)
        for title, reason in (
            ("தமிழ் செய்திகள் நேரலை",editor.INDIAN_LANGUAGE),
            ("আজকের বাংলা সংবাদ",editor.INDIAN_LANGUAGE),
            ("Mga balita ngayong gabi para sa mga Pilipino",editor.PHILIPPINE_LANGUAGE),
        ):
            language,_=editor.language({"title":title,"defaultLanguage":"en"},"DE")
            self.assertEqual(editor.exclusion_for_language(language),reason)
            actual_audio,_=editor.language({"title":title,"defaultAudioLanguage":"en-PH"},"PH")
            self.assertEqual(actual_audio,"en")
