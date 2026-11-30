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
    if str(audio or "").lower() in {"und","zxx","mul","mis"}:
        audio = None
    explicit = audio or snippet.get("defaultLanguage")
    title = snippet.get("title") or ""
    words = set(re.findall(r"[a-z]+", normalized(title).replace("ao vivo", "aovivo")))
    if not audio:
        letters = sum(char.isalpha() for char in title)
        for code,script in LANGUAGE_SCRIPTS:
            count = sum(char.isalpha() for char in re.findall(script,title))
            if count >= 4 and count * 2 > letters:
                return code, "title_script"
        lexical = set(re.findall(r"[^\W\d_]+",normalized(title)))
        scores_local = sorted(((len(lexical & terms),code) for code,terms in LOCAL_TERMS.items()), reverse=True)
        if scores_local[0][0]>=3 and scores_local[0][0]>scores_local[1][0]:
            return scores_local[0][1],"title"
    if explicit:
        language_tag = explicit.replace("_","-").lower()
        primary = language_tag.split("-")[0]
        primary = LANGUAGE_ALIASES.get(primary, primary)
        if re.fullmatch(r"[a-z]{2,3}",primary) and primary not in {"und","zxx","mul","mis"}:
            if primary != "pt":
                return primary, "audio" if audio else "declared"
            if language_tag in {"pt-pt","pt-br"}:
                return ("pt-PT" if language_tag=="pt-pt" else "pt-BR"), "audio" if audio else "declared"
    else:
        scores = sorted(((len(words & terms),code) for code,terms in STOPWORDS.items()), reverse=True)
        if scores[0][0] < 2 or scores[0][0] == scores[1][0]:
            description=snippet.get("description","")[:240]
            letters = sum(char.isalpha() for char in description)
            for code,script in LANGUAGE_SCRIPTS:
                count = sum(char.isalpha() for char in re.findall(script,description))
                if count>=12 and count*3>=letters*2:
                    return code,"description_script"
            text_words=set(re.findall(r"[a-z]+", normalized(description)))
            hinted=sorted(((len(text_words & terms),code) for code,terms in STOPWORDS.items()), reverse=True)
            if hinted[0][0]>=3 and hinted[0][0]>hinted[1][0]:
                primary=hinted[0][1]
                if primary!="pt":
                    return primary,"description"
            else:
                primary=None
            for code,script in (("ja",r"[ぁ-ヿ]"),("ko",r"[가-힣]"),("zh",r"[一-龯]"),
                                ("th",r"[฀-๿]")):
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

POLICY_VERSION = 3
PARLIAMENTARY_RULE_REVISION = 3
PARLIAMENTARY = "PARLIAMENTARY_LIVE_RESTRICTED_REGION"
PHILIPPINE_LANGUAGE = "PHILIPPINE_LANGUAGE_EXCLUDED"
INDIAN_LANGUAGE = "INDIAN_LANGUAGE_EXCLUDED"
EXCLUSION_REASONS = ("games", "product_sales", "course_and_mentoring_sales", "other_commercial",
                     PARLIAMENTARY, PHILIPPINE_LANGUAGE, INDIAN_LANGUAGE)
# Geographic scope is applied to the legislature, never to the viewer or the
# market used for search. Egypt is included in the Middle East scope.
LEGISLATURE_COUNTRIES = frozenset("""
    AF AM AS AU AZ BD BH BN BT CC CK CN CX CY EG FJ FM GE GU HK ID IL IN IO IQ IR
    JO JP KG KH KI KP KR KW KZ LA LB LK MH MM MN MO MP MV MY NC NF NP NR NU NZ OM
    PF PG PH PK PN PS PW QA SA SB SG SY TH TJ TK TL TM TO TR TV TW UZ VN VU WF WS YE AE
""".split())

PHILIPPINE_CODES = frozenset("""
    fil tl tgl ceb ilo hil war bik bcl bhk bln bto cts fbl pam pag akl abl
    krj cgc cbk mdh mrw tsg yka sgd sgb psb ibg ivv itv isd agn
    bnc ifk ifu ify ifb kkg ksc knb kml kmd bno bku tbw plw pmf agt agy atd
    msb mbb mbt msk mbd mtw obk sse tdt xnn ygi
""".split())
INDIAN_CODES = frozenset("""
    hi hin bn ben ta tam te tel mr mar gu guj kn kan ml mal pa pan pnb ur urd
    or ori od asm as bho mai kok gom knn sd snd ks kas doi dgo sat mni
    brx sa san ne nep npi awa mag bgc raj rwr mtr mup wbr hoj hne gbm kfy
    gbg bfy kha lus grt trp ria mjw kha lep lbm lif sck unr kru khr khw kfc
    gon gno ggo kff saz tcy kex kfr bfy bfz bh bhb bns cdh dhd dgo mjl mwr
    srx xnr thr brh
""".split())
LANGUAGE_ALIASES = {
    "eng": "en", "por": "pt", "spa": "es", "tgl": "tl", "hin": "hi",
    "ben": "bn", "tam": "ta", "tel": "te", "mar": "mr", "guj": "gu",
    "kan": "kn", "mal": "ml", "pan": "pa", "urd": "ur", "ori": "or",
    "asm": "as", "snd": "sd", "kas": "ks", "san": "sa", "nep": "ne",
}
LANGUAGE_SCRIPTS = (
    ("bn", r"[\u0980-\u09ff]"), ("pa", r"[\u0a00-\u0a7f]"),
    ("gu", r"[\u0a80-\u0aff]"), ("or", r"[\u0b00-\u0b7f]"),
    ("ta", r"[\u0b80-\u0bff]"), ("te", r"[\u0c00-\u0c7f]"),
    ("kn", r"[\u0c80-\u0cff]"), ("ml", r"[\u0d00-\u0d7f]"),
    ("mni", r"[\uabc0-\uabff]"), ("sat", r"[\u1c50-\u1c7f]"),
    ("tl", r"[\u1700-\u177f]"), ("hi", r"[\u0900-\u097f]"),
)
LOCAL_TERMS = {
    "tl": {"ang","mga","ngayon","balita","para","tungkol","natin","mula","ito"},
    "ceb": {"karon","mga","ug","gikan","alang","balita","dinhi"},
    "ilo": {"ita","nga","dagiti","kag","ken","news","manipud"},
    "hil": {"sang","subong","kag","halin","mga","balita"},
    "war": {"yana","ngan","tikang","mga","kita"},
    "ur": {"خبریں","اور","آج","کے","میں","ہے"},
    "hi": {"aaj","khabar","samachar","mein","ki","hai"},
}
INSTITUTION = re.compile(
    r"\b(?:parliaments?|parlamentos?|parlement|legislative assembly|legislative council|house of representatives|"
    r"legislative yuan|national diet|national assembly|majlis|knesset|lok sabha|rajya sabha|dewan rakyat|"
    r"dewan negara|sansad|shura council|duma|senate|senado|majelis permusyawaratan rakyat)\b|"
    r"国会|國會|議會|议会|立法院|众议院|參議院|衆議院|국회|의회|مجلس النواب|مجلس الشورى|البرلمان|کنست|"
    r"כנסת|संसद|लोकसभा|राज्यसभा|জাতীয় সংসদ|รัฐสภา|สภาผู้แทนราษฎร|quoc hoi")
PROCEEDING = re.compile(
    r"\b(?:sessions?|sessao|sesion|sittings?|plenary|plenario|committee|comissao|comite|hearing|audiencia|"
    r"proceedings|debates?|question time|roll call|voting|votacao|debate legislativo|assembly debate|order paper|"
    r"live from the chamber)\b|本会議|本会议|會議|开会|質疑|委員会|委员会|본회의|"
    r"상임위원회|청문회|جلسة|الجلسة|تصويت|جلسه|सत्र|बैठक|अधिवेशन|ประชุม|ky hop|phien hop")
LEGISLATURE_NAMES = (
    ("GB", r"\b(?:uk parliament|british parliament|house of commons|house of lords)\b"),
    ("CA", r"\b(?:canadian parliament|parliament of canada)\b"),
    ("US", r"\b(?:u\.?s\.? congress|united states congress|u\.?s\.? senate)\b"),
    ("EU", r"\b(?:european parliament|parlamento europeu|parlement europeen)\b"),
    ("BR", r"\b(?:senado federal|congresso nacional|camara dos deputados do brasil)\b"),
    ("RU", r"\b(?:state duma|russian parliament)\b|государственная дума"),
    ("IN", r"\b(?:lok sabha|rajya sabha|sansad tv|parliament of india)\b|लोकसभा|राज्यसभा"),
    ("AU", r"\b(?:australian parliament|parliament of australia|australia parliament)\b"),
    ("NZ", r"\b(?:new zealand parliament|parliament of new zealand|nz parliament)\b"),
    ("IL", r"\bknesset\b|כנסת"),
    ("JP", r"\bnational diet\b|衆議院|参議院"),
    ("MY", r"\b(?:dewan rakyat|dewan negara|parlimen malaysia)\b"),
    ("TW", r"\blegislative yuan\b|立法院"),
    ("SG", r"\b(?:singapore parliament|parliament of singapore)\b"),
    ("PH", r"\b(?:congress of the philippines|senate of the philippines|philippine senate)\b"),
    ("TR", r"\b(?:turkiye buyuk millet meclisi|grand national assembly of turkey)\b"),
    ("VN", r"\bquoc hoi viet nam\b"),
)
LEGISLATURE_NAMES = tuple((code, re.compile(pattern)) for code,pattern in LEGISLATURE_NAMES)


def parliamentary_context(snippet):
    title = normalized(snippet.get("title"))
    channel = normalized(snippet.get("channelTitle"))
    description = normalized(snippet.get("description"))[:600]
    if COVERAGE.search(title) or re.search(r"\b(?:coverage|jornalismo|cobertura|explained|headlines|resumo)\b", title):
        return False, None
    title_scope = next((code for code, pattern in LEGISLATURE_NAMES if pattern.search(title)), None)
    channel_scope = next((code for code, pattern in LEGISLATURE_NAMES if pattern.search(channel)), None)
    scope = title_scope or channel_scope
    institutional = bool(INSTITUTION.search(channel) or channel_scope)
    direct = (institutional and (PROCEEDING.search(title) or INSTITUTION.search(title) or
                                 re.search(r"\b(?:live|ao vivo|direct|direto)\b", title)))
    explicit_feed = re.search(
        r"\b(?:official parliamentary feed|full unedited session|sinal oficial da sessao|"
        r"transmissao integral da sessao|senal oficial del parlamento)\b", title+" "+description)
    if (not channel or explicit_feed) and INSTITUTION.search(title) and PROCEEDING.search(title):
        direct = True
    return bool(direct), scope


def exclusion_for_language(code):
    if code in PHILIPPINE_CODES:
        return PHILIPPINE_LANGUAGE
    if code in INDIAN_CODES:
        return INDIAN_LANGUAGE
    return None

PARLIAMENTARY_KEYWORD = "PARLIAMENTARY_KEYWORD_EXCLUDED"
COMMISSION_KEYWORD = "COMMISSION_KEYWORD_EXCLUDED"
INSTITUTIONAL_METADATA_REVISION = 2
INSTITUTIONAL_KEYWORD_REASONS = (PARLIAMENTARY_KEYWORD, COMMISSION_KEYWORD)
EXCLUSION_REASONS += (PARLIAMENTARY_KEYWORD, COMMISSION_KEYWORD)
PARLIAMENT_TERMS = re.compile(
    r"\b(?:parlamentos?|parlaments?|parlamentari[oa]s?|parlamentares?|parlamentar(?:isch\w*)?|"
    r"parliaments?|parliamentary|parlements?|parlementair\w*|parlamenti|parlamentsledamot|"
    r"parlamentet|riksdag|storting|folketing|eduskunta|sejm|seimas|saeima|riigikogu|"
    r"bundestag|landtag|bundesrat|duma|knesset|majlis|lok sabha|rajya sabha|sansad|"
    r"national diet|legislative assembly|legislative council|majelis|parlimen|quoc hoi|"
    r"senates?|senado|senat|senaten|congresso nacional|congreso nacional|house of commons|"
    r"korte?sy|parlt)\b|\bparl\.(?=\W|$)|парламент\w*|парламентар\w*|βουλη|κοινοβουλ\w*|"
    r"議会|议会|國會|国会|议院|議院|立法院|의회|국회|البرلمان|برلمان|مجلس النواب|"
    r"כנסת|پارلمان|संसद|लोकसभा|राज्यसभा|সংসদ|ਰਾਜ ਸਭਾ|વિધાનસભા|பாராளுமன்றம்|"
    r"శాసన సభ|รัฐสภา|ລັດຖະສະພາ|လွှတ်တော်"
)
COMMISSION_TERMS = re.compile(
    r"\b(?:comissao|comissoes|comision(?:es)?|commission(?:s|ers?|e|i)?|committee(?:s)?|"
    r"comite(?:s)?|kommission(?:en)?|komitet(?:y|u|ow)?|komisja|komisje|komisji|"
    r"ausschuss(?:e|es)?|ausschusse|comitato|comitati|commissie(?:s)?|utskott|utvalg|"
    r"valiokunta|komisi|jawatankuasa|uy ban|komite|kommitt[eé]er?|komisyon|cmte)\b|"
    r"\b(?:comm|cmte)\.(?=\W|$)|"
    r"комисси\w*|комиси\w*|комитет\w*|επιτροπ\w*|委員会|委员会|委員會|小委員会|"
    r"위원회|لجنة|اللجنة|لجان|هيئة|کمیسیون|ועדה|ועדת|समिति|आयोग|কমিটি|কমিশন|"
    r"ਕਮੇਟੀ|કમિશન|குழு|కమిటీ|ಕಮಿಟಿ|คณะกรรมการ|ကော်မတီ"
)


def global_institutional_filter(snippet):
    title=normalized(snippet.get("title"))
    channel=normalized(snippet.get("channelTitle"))
    context=normalized(str(snippet.get("description") or "")[:1200]+" "+
                       " ".join(snippet.get("tags") or []))
    for pattern,reason in ((PARLIAMENT_TERMS,PARLIAMENTARY_KEYWORD),(COMMISSION_TERMS,COMMISSION_KEYWORD)):
        if pattern.search(title):
            return reason
    # A passing mention in news metadata is not an institutional feed.
    if COVERAGE.search(title):
        return None
    direct, _=parliamentary_context(snippet)
    # Committee/commission in a federation, sponsor or description is not
    # evidence of a legislature. Only an institutional feed can promote a
    # secondary mention to an exclusion; titles remain unconditional above.
    legislative_context = bool(re.search(
        r"\b(?:house committee|senate committee|legislative hearing|legislative session|comissao legislativa|"
        r"audiencia legislativa|official parliamentary feed|sinal oficial da sessao)\b",
        channel+" "+context))
    if not direct and not (legislative_context and PROCEEDING.search(title)):
        return None
    for pattern,reason in ((PARLIAMENT_TERMS,PARLIAMENTARY_KEYWORD),(COMMISSION_TERMS,COMMISSION_KEYWORD)):
        if pattern.search(channel) or (legislative_context and pattern.search(context)):
            return reason
    return None
