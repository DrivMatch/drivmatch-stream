"""Stream Now Live Content Filter & Language Priority."""
import re
import unicodedata

LANGUAGE_PRIORITY = {"pt-BR": 0, "pt-PT": 1, "es": 2, "en": 3}
PERMITTED_CATEGORIES = {"1", "2", "10", "15", "17", "19", "23", "24", "25", "26", "27", "28", "29"}
GAMES = re.compile(
    r"\b(?:gameplay|gaming|let'?s play|e[ -]?sports?|roblox|minecraft|fortnite|"
    r"gta(?:\s*[456vi]+)?|subway surfers|candy tower|valorant|free fire|pubg|warzone|"
    r"mobile legends|among us|league of legends|clash royale|brawl stars|counter[ -]strike|"
    r"partida clasificatoria|sim racing|simulador de corridas|"
    r"en train de jouer|jeu video|videojuegos|videogames?|videospiel|spielstream|spielend|"
    r"giocando|videogioco|jogos eletronicos)\b|実況プレイ|ゲーム配信|游戏直播|遊戲直播|"
    r"电子竞技|電子競技|게임방송|게임 방송|게임 플레이|لعب مباشر|العاب الفيديو|стрим по игре|летсплей")
PLAYING = re.compile(
    r"\b(?:gameplay|gaming|let'?s play|e[ -]?sports?|sim racing|"
    r"simulador de corridas|ranked match|speedrun)\b|実況プレイ|ゲーム配信|游戏直播|遊戲直播|"
    r"电子竞技|電子競技|게임방송|게임 방송|게임 플레이|لعب مباشر|стрим по игре")
COVERAGE = re.compile(
    r"\b(?:reportagem|reportaje|reportage|news|noticias|jornal|documentario|documental|"
    r"documentary|investigacao|analysis|analise|entrevista|interview|报道|報道)\b|خبر|ニュース|뉴스")
CHECKOUT = re.compile(
    r"\b(?:compre agora|comprar agora|garanta ja|link de compra|cupom de desconto|"
    r"buy now|order now|shop now|compre ya|compra ahora|haz tu pedido|comprar ahora|"
    r"acheter maintenant|commandez maintenant|jetzt kaufen|acquista ora|beli sekarang)\b|"
    r"立即购买|立即購買|今すぐ購入|지금 구매|اشتر الآن|купить сейчас|अभी खरीदें")
PRODUCTS = re.compile(
    r"\b(?:live shopping|shopping live|live commerce|venta en vivo|vente en direct|"
    r"teleshopping|televendas|canal de compras|vendas ao vivo|leilao ao vivo|"
    r"live de vendas|exclusive deals|oferta relampago|flash sale|ofertas imperdiveis|black friday deals|ofertas en directo)\b|"
    r"直播带货|直播帶貨|直播購物|ライブコマース|라이브 커머스|홈쇼핑|تسوق مباشر|прямые продажи")
COURSES = re.compile(
    r"\b(?:curso[s]?|mentoria[s]?|coaching|consultoria[s]?|formation|cours|mentorat|"
    r"webinar|bootcamp|masterclass|course[s]?|mentoring|consulting|asesoria|"
    r"programa de mentoria|schulung|kurs)\b|培训|課程|课程|강의|멘토링|دورة|курс")
ENROLL = re.compile(
    r"\b(?:inscricoes abertas|matriculas abertas|vagas limitadas|pago|paid|"
    r"enroll now|sign up now|inscribete ahora|plazas limitadas|reserva tu plaza|"
    r"inscrivez vous|formation payante|jetzt anmelden|agende sua consultoria)\b|"
    r"立即报名|现在报名|지금 등록|سجل الآن|запишись сейчас")
COMMERCIAL = re.compile(
    r"\b(?:webinar comercial|affiliate sales|affiliate marketing|lancamento comercial|"
    r"marketing de afiliados|captacao de clientes|lead generation|sales webinar|"
    r"demostracion comercial|product launch|lancamento de produto|lancement de produit)\b|"
    r"招商直播|تسويق بالعمولة")
FORMAT = re.compile(
    r"\b(?:jornal|noticias|reportagem|news|weather|documental|reportaje|television|"
    r"noticiero|concert|concerto|class|aula|lecture|palestra|futebol|futbol|football|"
    r"basketball|basquete|nascar|f1|formula 1|tennis|tenis|volleyball|volei|webcam|"
    r"nature|cultura|travel|viaje|turismo|debate|interview|entrevista|podcast)\b|"
    r"新闻|新聞|ニュース|뉴스|اخبار|أخبار|новости|समाचार|ฟุตซอล")


def normalized(value):
    text = unicodedata.normalize("NFKC", str(value or "").casefold())
    return "".join(
        "".join(mark for mark in unicodedata.normalize("NFD", char) if not unicodedata.combining(mark))
        if unicodedata.name(char, "").startswith("LATIN") else char
        for char in text
    )


def classify(snippet, trusted=False):
    title = normalized(snippet.get("title"))
    description = normalized(snippet.get("description"))
    tags = normalized(" ".join(snippet.get("tags") or []))
    category = str(snippet.get("categoryId", ""))
    # News about games differs from gameplay. Game names still hold a
    # transmission for review unless the title establishes editorial context.
    coverage = bool(COVERAGE.search(title))
    if (PLAYING.search(title) and not coverage) or (category == "20" and not coverage):
        return "games"
    if GAMES.search(title) and not coverage:
        return "games"
    if PRODUCTS.search(title) or (CHECKOUT.search(title) and not COURSES.search(title)):
        return "product_sales"
    if COURSES.search(title) and ((not coverage and (ENROLL.search(title) or CHECKOUT.search(title))) or
                                  (not coverage and ENROLL.search(description))):
        return "course_and_mentoring_sales"
    if COMMERCIAL.search(title) and (CHECKOUT.search(description) or ENROLL.search(description) or
                                    not coverage):
        return "other_commercial"
    if not coverage and (PLAYING.search(tags) or (GAMES.search(tags) and PLAYING.search(description))):
        return "games"
    if not (coverage or trusted or category in PERMITTED_CATEGORIES or FORMAT.search(title)):
        return "pending"
    if not (coverage or trusted or FORMAT.search(title)) and (
            PRODUCTS.search(description) or COMMERCIAL.search(description) or
            (COURSES.search(title) and CHECKOUT.search(description))):
        return "pending"
    return "approved"


STOPWORDS = {
    "pt": {"uma","voce","noticias","jornal","hoje","amanha","brasil","agora","aovivo","aqui","para","transmissao","nesta","portugues","desta","estao","pela"},
    "es": {"una","noticias","hoy","manana","ahora","vivo","ver","directo","espanol","con","desde","partido","esta","del","las","sus","entrevista"},
    "en": {"the","with","from","today","watch","news","live","for","this","stream","english","your","latest","breaking","highlights"},
}
BR = {"voce","voces","onibus","trem","brasileirao","brasileiro","noticiario","aovivo"}
PT = {"telemovel","autocarro","comboio","concelho","noticiario","direto","directo","lisboa"}


def language(snippet, declared_country=None, publisher_language=None):
    audio = snippet.get("defaultAudioLanguage")
    explicit = audio or snippet.get("defaultLanguage")
    title = snippet.get("title") or ""
    words = set(re.findall(r"[a-z]+", normalized(title).replace("ao vivo", "aovivo")))
    if explicit:
        language_tag = explicit.replace("_","-").lower()
        primary = language_tag.split("-")[0]
        if re.fullmatch(r"[a-z]{2,3}",primary) and primary not in {"und","zxx","mul","mis"}:
            if primary != "pt":
                return primary, "audio" if audio else "declared"
            if language_tag in {"pt-pt","pt-br"}:
                return ("pt-PT" if language_tag=="pt-pt" else "pt-BR"), "audio" if audio else "declared"
    else:
        scores = sorted(((len(words & terms),code) for code,terms in STOPWORDS.items()), reverse=True)
        if scores[0][0] < 2 or scores[0][0] == scores[1][0]:
            description=snippet.get("description","")[:240]
            text_words=set(re.findall(r"[a-z]+", normalized(description)))
            hinted=sorted(((len(text_words & terms),code) for code,terms in STOPWORDS.items()), reverse=True)
            if hinted[0][0]>=3 and hinted[0][0]>hinted[1][0]:
                primary=hinted[0][1]
                if primary!="pt":
                    return primary,"description"
            else:
                primary=None
            for code,script in (("ja",r"[ぁ-ヿ]"),("ko",r"[가-힣]"),("zh",r"[一-龯]"),
                                ("hi",r"[ऀ-ॿ]"),("th",r"[฀-๿]")):
                if len(re.findall(script,title))>=3:
                    return code, "title_script"
            if not primary:
                return "und", "insufficient_evidence"
        else:
            primary=scores[0][1]
            if primary!="pt":
                return primary,"title"
    if explicit and explicit.replace("_","-").lower().split("-")[0]!="pt":
        return "und","insufficient_evidence"
    if len(words & BR)>len(words & PT):
        return "pt-BR","portuguese_and_title"
    if len(words & PT)>len(words & BR):
        return "pt-PT","portuguese_and_title"
    if publisher_language in {"pt-BR","pt-PT"}:
        return publisher_language,"portuguese_and_publisher"
    if declared_country in {"BR","PT"}:
        return ("pt-BR" if declared_country=="BR" else "pt-PT"), "portuguese_and_country"
    return "pt","portuguese_variant_unknown"
