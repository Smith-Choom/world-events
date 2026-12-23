"""Country and region names.

data/countries.json: ISO code -> name, other spellings, GDELT (FIPS) codes.
data/regions.json: IODA region number -> [ISO code, name].
Both were built from IODA's place list and GDELT's country lookup.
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
            ("Sevastopol", "UA", "Sevastopol"), ("Azad Jammu and Kashmir", "PK", "Azad Kashmir")]


def country_name(iso):
    return COUNTRIES[iso]["name"] if iso in COUNTRIES else iso


def fold(text):
    """For comparing names: no accents, no case."""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().casefold().strip()


def _names():
    table = {}
    for iso, c in COUNTRIES.items():
        for n in [c["name"]] + c.get("aka", []):
            table[n] = (iso, None)
    for n, iso, region in _ALIASES:
        table[n] = (iso, region)
    for n in US_STATES:
        if n != "Georgia":  # the country, unless something else says otherwise
            table[n] = ("US", n)
    # Longest first, so "New Mexico" is not read as Mexico.
    return sorted(table.items(), key=lambda kv: -len(kv[0]))


_NAMES = _names()
_REGIONS_BY_COUNTRY = {}
for _code, (_iso, _name) in REGIONS.items():
    _REGIONS_BY_COUNTRY.setdefault(_iso, set()).add(_name)

# "Russia's drone attacks" names who did it, not where it happened.
_ACTOR = r"(?!['’]s (?:\w+ )?(?:spate|strategy|attacks?|drones?|missiles?|military|war|threats?|campaign|forces|invasion|strikes?)\b)"

# Plain "Washington" usually means the government, so the state needs a clue.
_WASHINGTON = re.compile(r"(?:[Ww]estern|[Ee]astern|[Cc]entral|[Nn]orthern|[Ss]outhern) Washington(?!,? D\.?C\b)"
                         r"|Washington [Ss]tate|[Ss]tate of Washington")


def _take(text, name):
    """Find name as a whole word; return text with it blanked."""
    pattern = r"(?<![\w-])%s(?![\w-])%s" % (re.escape(name), _ACTOR)
    if not re.search(pattern, text):
        return text, False
    return re.sub(pattern, " ", text), True


def find_places(text, hashtags=()):
    """[{country, region, name}] for places the text names. Never a guess."""
    found = []
    rest = text.replace("#", "")
    for name, (iso, region) in _NAMES:
        if name == "Washington" and not _WASHINGTON.search(text):
            continue
        rest, hit = _take(rest, name)
        if hit:
            found.append((iso, region))
    if any(i == "US" and r for i, r in found) and ("GE", None) in found:
        found[found.index(("GE", None))] = ("US", "Georgia")
    for iso in {i for i, r in found if r is None and i != "US"}:
        for region in sorted(_REGIONS_BY_COUNTRY.get(iso, ()), key=len, reverse=True):
            if len(region) < 4 or region == country_name(iso):
                continue
            rest, hit = _take(rest, region)
            if hit:
                found.append((iso, region))
    if not found:
        for tag in hashtags:
            for name, (iso, region) in _NAMES:
                if name == "Washington" and not _WASHINGTON.search(text):
                    continue  # "#Washington" alone does not say which one
                if fold(name).replace(" ", "") == fold(tag):
                    found.append((iso, region))
    # A country with named regions is described by the regions.
    with_region = {i for i, r in found if r}
    out = []
    for iso, region in found:
        if region is None and iso in with_region:
            continue
        place = {"country": iso, "region": region,
                 "name": "%s, %s" % (region, country_name(iso)) if region else country_name(iso)}
        if place not in out:
            out.append(place)
    return out
