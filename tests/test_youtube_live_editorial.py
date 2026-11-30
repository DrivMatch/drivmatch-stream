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
