"""Country and region names.

data/countries.json: ISO code -> name, other spellings, GDELT (FIPS) codes.
data/regions.json: IODA region number -> [ISO code, name].
Both were built from IODA's place list and GDELT's country lookup.

A wrong place is worse than none: a name that may mean something else needs a clue, and without one it is left alone.
"""
import json
import os
import re
import unicodedata

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def _load(name):
    with open(os.path.join(_DATA, name), encoding="utf-8") as f:
        return json.load(f)


COUNTRIES = _load("countries.json")
REGIONS = _load("regions.json")
FIPS = {f: iso for iso, c in COUNTRIES.items() for f in c["fips"]}

US_STATES = dict(zip("""Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|
Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|
Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|
Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming""".replace("\n", "").split("|"),
                     """AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK
OR PA RI SC SD TN TX UT VT VA WA WV WI WY""".split()))

# Spellings a news post uses that are not the list's name. (name, country, region)
_ALIASES = [("Ivory Coast", "CI", None), ("Cote d'Ivoire", "CI", None), ("United States", "US", None),
            ("USA", "US", None), ("UK", "GB", None), ("UAE", "AE", None), ("Türkiye", "TR", None),
            ("Burma", "MM", None), ("Congo-Brazzaville", "CG", None), ("Democratic Republic of Congo", "CD", None),
            ("Czech Republic", "CZ", None), ("Gaza", "PS", "Gaza"), ("West Bank", "PS", "West Bank"),
            ("Crimea", "UA", "Crimea"), ("Kyiv", "UA", "Kyiv"), ("La Palma", "ES", "La Palma"),
            ("Canary Islands", "ES", "Canary Islands"),
            # Spellings NetBlocks uses for regions that IODA spells another way.
            ("Odesa", "UA", "Odessa"), ("Mykolaiv", "UA", "Mykolayiv"), ("Donetsk", "UA", "Donets'k"),
            ("Dnipropetrovsk", "UA", "Dnipropetrovs'k"), ("Zaporizhzhia", "UA", "Zaporizhzhya"),
            ("Luhansk", "UA", "Luhans'k"), ("Vinnytsia", "UA", "Vinnytsya"), ("Lviv", "UA", "L'viv"),
            ("Sevastopol", "UA", "Sevastopol"), ("Azad Jammu and Kashmir", "PK", "Azad Kashmir"),
            # Other spellings, and parts of a country that the news names on their own.
            ("Kiev", "UA", "Kyiv"), ("Turkiye", "TR", None), ("Britain", "GB", None), ("England", "GB", None),
            ("Scotland", "GB", None), ("Wales", "GB", None), ("Northern Ireland", "GB", None),
            ("New South Wales", "AU", None), ("Palestine", "PS", None), ("NZ", "NZ", None), ("KSA", "SA", None),
            ("Cabo Verde", "CV", None), ("East Timor", "TL", None), ("Bosnia", "BA", None), ("St Lucia", "LC", None),
            ("St. Lucia", "LC", None), ("DRC", "CD", None), ("Darfur", "SD", None), ("Donbas", "UA", None),
            ("Tibet", "CN", None), ("Xinjiang", "CN", None), ("Transnistria", "MD", "Transnistria"),
            ("Jammu and Kashmir", "IN", "Jammu and Kashmir"), ("Indian Kashmir", "IN", "Jammu and Kashmir"),
            ("Indian-administered Kashmir", "IN", "Jammu and Kashmir"), ("Pakistani Kashmir", "PK", "Azad Kashmir"),
            ("Pakistan-administered Kashmir", "PK", "Azad Kashmir"), ("New York City", "US", "New York"),
            ("NYC", "US", "New York"), ("Washington, D.C.", "US", "District of Columbia"),
            ("Washington, DC", "US", "District of Columbia"), ("Washington D.C.", "US", "District of Columbia"),
            ("Washington DC", "US", "District of Columbia"), ("District of Columbia", "US", "District of Columbia"),
            # Canada's provinces: a headline names them without naming Canada.
            ("Alberta", "CA", "Alberta"), ("British Columbia", "CA", "British Columbia"), ("B.C.", "CA", "British Columbia"),
            ("Manitoba", "CA", "Manitoba"), ("New Brunswick", "CA", "New Brunswick"), ("Nova Scotia", "CA", "Nova Scotia"),
            ("N.W.T.", "CA", "Northwest Territories"), ("Northwest Territories", "CA", "Northwest Territories"),
            ("Ontario", "CA", "Ontario"), ("Quebec", "CA", "Quebec"), ("Saskatchewan", "CA", "Saskatchewan"), ("Port of Spain", "TT", None), ("Democratic Republic of the Congo", "CD", None),
            ("Democratic Republic of Congo", "CD", None), ("Falklands", "FK", None)]

# A capital counts only after words that put something there: "in Paris", but not "Paris says". Left out as too
# doubtful: Athens, Dublin, Lima and Kingston (also US or Canadian towns), Georgetown, Victoria, San Jose, Santiago,
# Tripoli and Male (more than one place or an ordinary word), Jerusalem (disputed) and Washington (the government).
_CAPITALS = """Kabul AF|Tirana AL|Algiers DZ|Luanda AO|Buenos Aires AR|Yerevan AM|Canberra AU|Vienna AT|Baku AZ|
Manama BH|Dhaka BD|Bridgetown BB|Minsk BY|Brussels BE|Belmopan BZ|Porto-Novo BJ|Thimphu BT|La Paz BO|Sucre BO|
Sarajevo BA|Gaborone BW|Brasilia BR|Brasília BR|Sofia BG|Ouagadougou BF|Gitega BI|Phnom Penh KH|Yaounde CM|Ottawa CA|
Bangui CF|N'Djamena TD|Beijing CN|Bogota CO|Bogotá CO|Moroni KM|Kinshasa CD|Brazzaville CG|Yamoussoukro CI|Abidjan CI|
Zagreb HR|Havana CU|Nicosia CY|Prague CZ|Copenhagen DK|Santo Domingo DO|Quito EC|Cairo EG|San Salvador SV|Asmara ER|
Tallinn EE|Addis Ababa ET|Suva FJ|Helsinki FI|Paris FR|Libreville GA|Banjul GM|Tbilisi GE|Berlin DE|Accra GH|
Guatemala City GT|Conakry GN|Bissau GW|Port-au-Prince HT|Tegucigalpa HN|Budapest HU|Reykjavik IS|New Delhi IN|
Delhi IN|Jakarta ID|Tehran IR|Baghdad IQ|Rome IT|Tokyo JP|Amman JO|Astana KZ|Nairobi KE|Pristina XK|Kuwait City KW|
Bishkek KG|Vientiane LA|Riga LV|Beirut LB|Maseru LS|Monrovia LR|Vaduz LI|Vilnius LT|Antananarivo MG|Lilongwe MW|
Kuala Lumpur MY|Bamako ML|Valletta MT|Nouakchott MR|Port Louis MU|Chisinau MD|Chișinău MD|Ulaanbaatar MN|Podgorica ME|
Rabat MA|Maputo MZ|Naypyidaw MM|Windhoek NA|Kathmandu NP|Amsterdam NL|Wellington NZ|Managua NI|Niamey NE|Abuja NG|
Pyongyang KP|Skopje MK|Oslo NO|Muscat OM|Islamabad PK|Ramallah PS|Panama City PA|Port Moresby PG|Asuncion PY|
Asunción PY|Manila PH|Warsaw PL|Lisbon PT|Doha QA|Bucharest RO|Moscow RU|Kigali RW|Apia WS|Riyadh SA|Dakar SN|
Belgrade RS|Freetown SL|Bratislava SK|Ljubljana SI|Honiara SB|Mogadishu SO|Pretoria ZA|Seoul KR|Juba SS|Madrid ES|
Colombo LK|Khartoum SD|Paramaribo SR|Stockholm SE|Bern CH|Damascus SY|Taipei TW|Dushanbe TJ|Dodoma TZ|Bangkok TH|
Lome TG|Tunis TN|Ankara TR|Ashgabat TM|Kampala UG|Abu Dhabi AE|London GB|Montevideo UY|Tashkent UZ|
Port Vila VU|Caracas VE|Hanoi VN|Sanaa YE|Sana'a YE|Lusaka ZM|Harare ZW|
Bandar Seri Begawan BN|Praia CV|Roseau DM|Tarawa KI|Basseterre KN|Castries LC|Majuro MH|Palikir FM|Nuku'alofa TO|
Funafuti TV|Kingstown VC|Mbabane SZ|Dili TL|Malabo GQ"""
CAPITALS = dict(c.rsplit(" ", 1) for c in _CAPITALS.replace("\n", "").split("|"))


def country_name(iso):
    return COUNTRIES[iso]["name"] if iso in COUNTRIES else iso


def fold(text):
    """For comparing names: no accents, no case."""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().casefold().strip()


def _names():
    table = {}
    for iso, c in COUNTRIES.items():
        for n in [c["name"]] + c.get("aka", []):
            if n != "Congo":  # two countries
                table[n] = (iso, None)
                table[n.replace(" And ", " and ").replace(" Of ", " of ")] = (iso, None)
    for n, iso, region in _ALIASES:
        table[n] = (iso, region)
    for n in US_STATES:
        if n != "Georgia":  # a state and a country: see _georgia
            table[n] = ("US", n)
    table.pop("Georgia", None)
    # Longest first, so "New Mexico" is not read as Mexico.
    return sorted(table.items(), key=lambda kv: -len(kv[0]))


_NAMES = _names()
_REGIONS_BY_COUNTRY = {}
for _code, (_iso, _name) in REGIONS.items():
    _REGIONS_BY_COUNTRY.setdefault(_iso, set()).add(_name)

# "Russia's drone attacks" names who did it, not where it happened.
_ACTOR = r"(?!['’]s (?:\w+ )?(?:spate|strategy|attacks?|drones?|missiles?|military|war|threats?|campaign|forces|invasion|strikes?)\b)"
# A capital that does or says something is the government.
_GOVERNMENT = r"(?!,? (?:says?|said|claims?|accuses?|attacks?|strikes|warns?|denies|vows?|rejects?)\b)"

# Plain "Washington" usually means the government, so the state needs a clue.
_WASHINGTON = re.compile(r"(?:[Ww]estern|[Ee]astern|[Cc]entral|[Nn]orthern|[Ss]outhern) Washington(?!,? D\.?C\b)"
                         r"|Washington [Ss]tate|[Ss]tate of Washington|Washington (?:Gov\.|[Gg]overnor)"
                         r"|(?:Seattle|Spokane|Tacoma|Olympia|Bellevue|Everett|Yakima), Wash(?:ington\b|\.)")

# "Georgia" alone does not say which. These words do.
_US_GEORGIA = re.compile(r"\b(?:Atlanta|Savannah|Augusta|Macon|Ga\.)|Georgia (?:Power|Tech|Ports|[Cc]ounty|[Gg]overnor|Gov\.|"
                         r"lawmakers|unemployment|Department of|State (?:Patrol|University|Capitol)|Bureau of Investigation|"
                         r"Highway)|(?:North|South|West|East|[Mm]iddle|[Cc]oastal|[Ss]outhwest|[Nn]ortheast) Georgia|"
                         r"Georgia, (?:US\b|U\.S\.|USA\b)")
_GE_GEORGIA = re.compile(r"Tbilisi|Abkhaz|Ossetia|Caucasus|Georgian Dream|Georgia['’]s (?:parliament|prime minister|ruling party|"
                         r"president)", re.I)

# Words that hold a place's name and mean something else. They are taken out before anything is looked for.
_NOT_PLACES = re.compile(
    r"\b(?:Gulf of (?:Oman|Mexico|Guinea|America)|New England|New Britain|Pr?ince(?:ss)? of Wales|[Gg]uinea [Pp]igs?|"
    r"(?:Christmas|Thanksgiving|[Rr]oast|[Ff]rozen|[Ww]ild) Turkeys?|Jersey (?:City|Shore|Mike)|Kansas City|"
    r"Panama City Beach|Michael Jordan|Chad(?= [A-Z][a-z])|(?:USS|HMS|INS|Attack Boat) [A-Z][a-z]+|"
    r"New York (?:Times|Post|Magazine)|(?:NBC|CBS|ABC|Spectrum News) New York|Times of India|"
    r"(?:South )?China Morning Post|[A-Z][a-z]+ Democrat-Gazette|Indiana Jones|[Ss]ydney Sweeney)")
# "Alberta boy" and "B.C. man" say where someone is from, not where it happened.
_FROM_THERE = re.compile(r"(?:Alberta|British Columbia|B\.C\.|Manitoba|New Brunswick|Nova Scotia|Ontario|Quebec|Saskatchewan)"
                         r"(?= (?:boy|girl|man|woman|teen|resident|couple|family)s?\b)")
_NIGER_IN_NIGERIA = re.compile(r"\bNiger (?:Delta|State)\b")
_STATE_NAMES = "|".join(US_STATES)
_COUNTRY_NAMES = "|".join(re.escape(n) for n in sorted(
    {c["name"] for i, c in COUNTRIES.items() if i not in ("US", "GE")}, key=len, reverse=True))
# "Peru, Maine" and "Lebanon, Tennessee" are towns: the state is the place. A list ("Mexico, Texas and Ohio") is not.
_TOWN_IN_STATE = re.compile(r"(?<![\w-])(?:%s|Alberta|Britain|England|Manitoba|Ontario|Palestine|Quebec|Scotland|Wales)(?=, (?:%s)\b(?! and\b| &|,))"
                            % (_COUNTRY_NAMES, _STATE_NAMES))
# "US-China" and "Russia-Ukraine" are two countries; "Colombia-Xinhua" is a country and a news agency.
_HYPHENED = "US|U\\.S\\.|UK|China|Russia|Ukraine|Iran|Iraq|Israel|India|Pakistan|Japan|Saudi|Taiwan|Turkey|Syria|Lebanon"
_PAIR = re.compile(r"\b(%s)[-–](?=(?:%s)\b)" % (_HYPHENED, _HYPHENED))
_AGENCY = re.compile(r"-(?=(?:Xinhua|UPDATED)\b)")

# "US" is mostly who did something ("US strikes Iran", "a US base"). It is the place only said like this.
_IN_US = re.compile(r"\b(?:[Ii]n|[Aa]cross|[Ii]nside|[Tt]hroughout) (?:the )?U\.?S\.?(?![\w-])"
                    r"(?=$|\s*[,.;:!?|)]| (?:and|as|after|amid|following|since|over|for)\b)")
# Before a capital: something is there.
_AT = r"(?:\b(?:[Ii]n|[Nn]ear|[Oo]utside|[Aa]cross|[Ii]nside|[Cc]entral|[Dd]owntown|[Nn]orth(?:ern)?|[Ss]outh(?:ern)?|" \
      r"[Ee]ast(?:ern)?|[Ww]est(?:ern)?|[Cc]apital,?|(?:[Ss]trikes?|[Aa]ttacks?) (?:on|against)) )"
# After it: not another town of that name ("London, Ont.", "Paris, Texas").
_ELSEWHERE = (r"(?!, (?:Ont|Ky\b|Tenn|Ark|Ill\b|Mo\b|Ind\b|Mich|Minn|Wis\b|Conn|Calif|Fla|Pa\b|Ga\b|Va\b|Ohio|"
              r"N\.[YHJCM]|S\.[CD]|W\.Va|Tex\b|Ore\b|Ariz|Colo|Okla|Neb|Kan\b|Ala\b|Miss\b|La\b|Md\b|Mass|Vt\b|%s))"
              % _STATE_NAMES)

# A region named like an ordinary word ("City", "Down", "Reading"). The first sort needs "region", "county" and the
# like after it, the second a "in" or "near" before it.
_PLAIN = set("Central Eastern Western Northern Southern North Northeastern Southeastern City Coast Down Delta Gulf Unity "
             "Maritime Oriental Littoral Plateau Plateaux Highland Pool".split())
_WORDS = set("Acre Antique Apace Ascension Aube Aurora Bari Batman Bender Bled Bloke Bong Bury Cascade Chin Cork Debar Derby "
             "Flores Grad Jinja Kent Lira Luce Manus Mary Mascara Meta Mono Ogre Para Pest Reading Rota Saga Slough Surrey "
             "Tabor Tarn Tete Unity York".split())
_KIND = r"(?= (?:[Rr]egion|[Pp]rovince|[Cc]ounty|[Dd]istrict|[Ss]tate|[Gg]overnorate|[Oo]blast)\b)"


def _take(text, pattern):
    """Find the pattern as a whole word; return text with it blanked and the words found."""
    pattern = r"(?<![\w-])(?:%s)(?![\w-])%s" % (pattern, _ACTOR)
    hit = re.search(pattern, text)
    if not hit:
        return text, None
    return re.sub(pattern, " ", text), hit.group(0)


def _spelled(name, iso):
    pattern = re.escape(name)
    # Headlines in capitals. Not for names that are also words or people.
    if len(name) > 3 and name not in ("Chad", "Mali", "Togo", "Jersey", "Turkey"):
        pattern += "|" + re.escape(name.upper())
    return pattern


def _georgia(text, found):
    """(country, region) for a "Georgia" in the text, or None when nothing says which."""
    if _US_GEORGIA.search(text) or any(i == "US" and r for i, r in found):
        return ("US", "Georgia")
    return ("GE", None) if _GE_GEORGIA.search(text) else None


def _search(text, hashtags, netblocks):
    """[(country, region, the words that named it)]."""
    text = text.replace("#", "").replace("’", "'")
    found, seen = [], []
    rest = _NIGER_IN_NIGERIA.sub("Nigeria", _NOT_PLACES.sub(" ", _AGENCY.sub(" ", _PAIR.sub(r"\1 ", text))))

    def take(name, pattern, iso, region):
        nonlocal rest
        # Looking for the letters first is far quicker than a pattern for each of hundreds of names.
        if name not in rest and name.upper() not in rest:
            return
        rest, words = _take(rest, pattern)
        if words:
            found.append((iso, region))
            seen.append((iso, region, words))

    rest = _FROM_THERE.sub(" ", _TOWN_IN_STATE.sub(" ", rest))
    for name, (iso, region) in _NAMES:
        if name == "Washington" and not _WASHINGTON.search(text):
            continue
        take(name, _spelled(name, iso), iso, region)
    if _IN_US.search(rest):
        found.append(("US", None))
        seen.append(("US", None, "US" if "US" in _IN_US.search(rest).group(0) else "U.S."))
    for capital, iso in CAPITALS.items():
        if capital == "London" and re.search(r"\b(?:Ont\b|Ontario|Canad)", text):
            continue
        if capital not in rest:
            continue
        hit = re.search(r"%s(%s)(?![\w-])%s%s%s" % (_AT, re.escape(capital), _ACTOR, _GOVERNMENT, _ELSEWHERE), rest)
        if hit:
            found.append((iso, None))
            seen.append((iso, None, hit.group(1)))
    # "Kyiv attacks" and "Europe defends Kiev" are Ukraine's government. The city needs the same words as other capitals.
    if not netblocks and ("UA", "Kyiv") in found and not re.search(r"%s(?:Kyiv|Kiev|KYIV)%s" % (_AT, _GOVERNMENT), text):
        found[found.index(("UA", "Kyiv"))] = ("UA", None)
        seen = [(i, None if r == "Kyiv" else r, w) for i, r, w in seen]
    rest, georgia = _take(rest, "Georgia|GEORGIA")
    if georgia:
        place = _georgia(text, found) or (("GE", None) if netblocks else None)
        if place:
            found.append(place)
            seen.append(place + (georgia,))
    for iso in sorted({i for i, r in found if r is None and i != "US"}):
        for region in sorted(_REGIONS_BY_COUNTRY.get(iso, ()), key=len, reverse=True):
            if len(region) < 4 or region == country_name(iso):
                continue
            pattern = re.escape(region)
            if region in _PLAIN:
                pattern += _KIND
            elif region in _WORDS:
                pattern = r"(?:(?<=\bin )|(?<=\bIn )|(?<=\bnear ))" + pattern
            take(region, pattern, iso, region)
    if not found:
        for tag in hashtags:
            for name, (iso, region) in _NAMES + ([("Georgia", ("GE", None))] if netblocks else []):
                if name == "Washington" and not _WASHINGTON.search(text):
                    continue  # "#Washington" alone does not say which one
                if fold(name).replace(" ", "") == fold(tag):
                    found.append((iso, region))
    # A country with named regions is described by the regions.
    with_region = {i for i, r in found if r}
    return [(i, r) for i, r in found if r or i not in with_region], seen


def find_places(text, hashtags=(), netblocks=False):
    """[{country, region, name}] for places the text names. Never a guess.

    netblocks: its posts report facts in one style. A bare "Georgia" is the country (it writes "Georgia, US" for the
    state), and "footage from Kyiv" is the city.
    """
    out = []
    for iso, region in _search(text, hashtags, netblocks)[0]:
        place = {"country": iso, "region": region,
                 "name": "%s, %s" % (region, country_name(iso)) if region else country_name(iso)}
        if place not in out:
            out.append(place)
    return out


def spellings(text, place):
    """The words in the text that named this place, so that "in Kiev" or "in Tehran" can be looked at where it stands."""
    return [words for iso, region, words in _search(text, (), False)[1]
            if iso == place["country"] and region in (place["region"], None)]
