"""Global Sports Live Discovery using the existing YouTube search budget."""
import datetime as dt
import json
import re

try:
    from .youtube_live_editorial import normalized
except ImportError:
    from youtube_live_editorial import normalized

POLICY_REVISION = 3

# Event terms are rotated alongside markets and local live-query vocabulary.
MARKETS = (
    ("BR","pt","ao vivo partida competição"),("PT","pt","em direto campeonato prova"),
    ("MX","es","en vivo partido campeonato"),("ES","es","en directo carrera campeonato"),
    ("US","en","live match race championship"),("GB","en","live competition race match"),
    ("FR","fr","en direct match compétition"),("DE","de","live Spiel Rennen Meisterschaft"),
    ("IT","it","in diretta gara partita"),("JP","ja","生中継 試合 大会"),
    ("KR","ko","생중계 경기 대회"),("ID","id","siaran langsung pertandingan"),
    ("AU","en","live race championship"),("ZA","en","live match tournament"),
    ("EG","ar","مباشر مباراة بطولة"),("KE","sw","mubashara mashindano mechi"),
    ("TR","tr","canlı maç şampiyona"),("TH","th","ถ่ายทอดสด การแข่งขัน"),
    ("NZ","en","live competition game"),("CL","es","partido en vivo"),
    ("MA","ar","مباراة بث مباشر"),("FI","fi","suora lähetys kilpailu"),
)
NO_IMAGES = re.compile(
    r"\b(?:sem imagens|sin imagenes|sans images|without footage|no footage|no match footage|"
    r"watch[ -]?along|radio commentary|narracao|narrazione|solo audio|audio only|live score|"
    r"placar ao vivo|relato radial|ticker|kommentar ohne bild)\b|映像なし|无画面|無畫面|화면 없음")
PROGRAM = re.compile(
    r"\b(?:pre[ -]?game|post[ -]?game|pre[ -]?jogo|pos[ -]?jogo|press conference|"
    r"coletiva|rueda de prensa|analysis|analise|sports news|sports? talk|sportstalk|talk show|closing ceremony|jadwal|klasemen|preview|"
    r"podcast|resenha|entrevista|interview|highlights|melhores momentos|resumen)\b|記者会見|기자회견")
REPLAY = re.compile(r"\b(?:full match replay|watch the replay|match replay|reprise integrale|"
                    r"retransmissao gravada|melhores momentos da partida)\b")
EVENT = re.compile(
    r"\b(?:vs\.?|versus|partida|match|race|corrida|grand prix|gran premio|cup|"
    r"semifinal|quarterfinal|final|championship|campeonato|tournament|torneio|qualifying|"
    r"heat|round|stage|prova|regatta|clasificacion|fixture|jornada|jogo|partido)\b|"
    r"試合|決勝|大会|경기|결승|大赛|比賽|مباراة|بطولة")
IMAGES = re.compile(r"\b(?:com imagens|con imagenes|official broadcast|official live stream|"
                    r"official live feed|live pictures|match footage|transmissao oficial|telecast)\b")
SIMULATION = re.compile(r"\b(?:efootball|ea sports fc(?:\s*\d+)?|iracing|assetto corsa|"
                        r"gran turismo 7|f1 (?:24|25|26) gameplay|nba 2k\d*|simulator|simulacao esportiva)\b")
DISCIPLINES = {
    "football":("football","women's football","youth football","futsal","beach soccer","futebol","fútbol"),
    "basketball":("basketball","baloncesto","basquete","pallacanestro"),
    "volleyball":("volleyball","beach volleyball","voleibol","vôlei","バレーボール"),
    "tennis":("tennis","table tennis","tenis","tênis de mesa","卓球"),
    "motorsport":("NASCAR","IndyCar","Formula 1","Formula 2","Formula 3","kart","rally","motorsport"),
    "motorcycling":("motorcycle racing","motocross","MotoGP","enduro","superbike"),
    "cycling":("cycling","ciclismo","track cycling","cyclocross","BMX"),
    "athletics":("athletics","track and field","atletismo","marathon","陸上"),
    "aquatics":("swimming","water polo","diving","surfing","sailing","rowing","canoe sprint","natação"),
    "combat":("boxing","MMA","judo","jiu-jitsu","wrestling","taekwondo","fencing"),
    "rugby":("rugby","rugby sevens","american football","futebol americano"),
    "diamond":("baseball","softball","cricket","beisebol","野球"),
    "hockey":("ice hockey","field hockey","hóquei","hockey sobre hielo"),
    "handball":("handball","handebol","balonmano","beach handball","netball"),
    "precision":("golf","equestrian","hipismo","archery","bowling","snooker"),
    "gymnastics":("gymnastics","rhythmic gymnastics","artistic gymnastics","trampoline","weightlifting"),
    "winter":("skiing","biathlon","curling","snowboarding","figure skating","bobsleigh"),
    "olympic":("Olympic Games","Paralympics","goalball","boccia","wheelchair basketball","triathlon"),
    "regional":("university sports","kabaddi","sepak takraw","squash","padel"),
}
ORGANIZATIONS = ("FIFA","FIBA","Volleyball World","International Tennis Federation","NASCAR","FIM",
                 "UCI","World Athletics","World Aquatics","International Judo Federation","World Rugby",
                 "WBSC","IIHF","International Handball Federation","World Archery","World Gymnastics",
                 "FIS","Paralympics","FISU")
SPORT_TERMS = tuple((kind,re.compile(
    r"(?<!\w)(?:"+"|".join(re.escape(normalized(term)) for term in terms)+r")(?!\w)"))
    for kind,terms in DISCIPLINES.items())


def reserve(used, sports_used, percent):
    return percent > 0 and sports_used < ((used+1)*percent+99)//100


def query(ordinal, worldwide=False, calendar=None):
    # Broad live searches reproduce the user's discovery pattern without
    # requiring a federation name, live keyword or YouTube category.
    broad = (("BR","pt","esporte"),("PT","pt","desporto"),
             ("ES","es","deportes"),("US","en","sports"),
             ("BR","pt","futebol"),("MX","es","fútbol"),
             ("GB","en","sport"),("FR","fr","sport"),
             ("IT","it","sport"),("DE","de","Sport"))
    if ordinal % 5 in (0, 1):
        code, language, term = broad[((ordinal//5)*2+ordinal%5)%len(broad)]
        return "broad", code, term, language, None
    index=ordinal%len(DISCIPLINES)
    kind=list(DISCIPLINES)[index]
    terms=DISCIPLINES[kind]
    code,language,phrases=MARKETS[ordinal%len(MARKETS)]
    if worldwide:
        code="OTHER"
        term=terms[0]
    else:
        term=terms[(ordinal//len(DISCIPLINES))%len(terms)]
    if ordinal%4==2 and not worldwide:
        term=ORGANIZATIONS[index]+" "+term
    if calendar and ordinal%3==1:
        term=calendar[ordinal%len(calendar)]["name"]
    live_phrase={"pt":"ao vivo","es":"en vivo","fr":"en direct","it":"in diretta",
                 "id":"siaran langsung","en":"live"}.get(language,phrases.split()[0])
    # The category is used on three out of four rotations. The remaining
    # search can discover official sports broadcasts filed in other categories.
    category = "17" if ordinal%4!=3 else None
    return kind, code, (live_phrase+" "+term)[:140], language, category


def classify(snippet, trusted=False, default_modality=None):
    title = normalized(snippet.get("title"))
    description = normalized(snippet.get("description"))[:4000]
    category = str(snippet.get("categoryId",""))
    modality=next((kind for kind,pattern in SPORT_TERMS if pattern.search(title)),None)
    modality=modality or default_modality
    if category!="17" and not (modality and (EVENT.search(title) or PROGRAM.search(title)
                                            or NO_IMAGES.search(title))):
        return {}
    if NO_IMAGES.search(title) or NO_IMAGES.search(description[:700]):
        return {"kind":"commentary_only","modality":modality or "other"}
    if PROGRAM.search(title) or REPLAY.search(title+" "+description[:300]):
        return {"kind":"program","modality":modality or "other"}
    table_session = (trusted and default_modality=="table_tennis" and
                     re.search(r"\bwtt\s+.+\bsession\s+\d+\b",title))
    if (EVENT.search(title) or table_session) and (trusted or IMAGES.search(title+" "+description[:700])):
        return {"kind":"event","modality":modality or "other",
                "images_evidence":"declared" if IMAGES.search(title+" "+description[:700]) else "official_source"}
    return {"kind":"unverified_format","modality":modality or "other",
            "claims_event":bool(EVENT.search(title))}


JSON_LD = re.compile(r'<script\b[^>]*\btype=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.I|re.S)


def calendar_signals(html):
    events=[]
    for payload in JSON_LD.findall(html)[:20]:
        try:
            queue=[json.loads(payload)]
        except (ValueError, RecursionError):
            continue
        for item in queue:
            if isinstance(item,list):
                queue.extend(item[:30])
            elif isinstance(item,dict):
                graph=item.get("@graph")
                if isinstance(graph,list):
                    queue.extend(graph[:30])
                if item.get("@type") not in ("SportsEvent","https://schema.org/SportsEvent"):
                    continue
                try:
                    start,end=(dt.datetime.fromisoformat(item[key]) for key in ("startDate","endDate"))
                    name=item["name"]
                except (KeyError,ValueError,TypeError):
                    continue
                if start.tzinfo and end.tzinfo and dt.timedelta(0)<end-start<=dt.timedelta(days=2) and isinstance(name,str):
                    events.append({"name":name[:130],"start":start.isoformat(),"end":end.isoformat()})
                    if len(events)>=10:
                        return events
    return events


def ongoing_signals(now, publisher_pages, sites):
    signals=[]
    for url,page in publisher_pages.items():
        if not sites.get(url,{}).get("sport"):
            continue
        for event in page.get("sports_calendar",[]):
            if dt.datetime.fromisoformat(event["start"])<=now<dt.datetime.fromisoformat(event["end"]):
                signals.append({**event,"publisher":url})
    return signals
