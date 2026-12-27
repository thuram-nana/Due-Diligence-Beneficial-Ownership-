# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Country names in English and French, and codes, brought to one code.

A register writes "Cameroun", another "Cameroon", a third "CM". Compared as text they
disagree, which would count as evidence against a match. The names come from the Unicode
CLDR data; see THIRD_PARTY_NOTICES.md."""
from __future__ import annotations

import json
import os
import re

from namevariants import normalize

with open(os.path.join(os.path.dirname(__file__), "data", "countries.json"), encoding="utf-8") as fh:
    NAMES = json.load(fh)

_ALPHA3 = """AD AND AE ARE AF AFG AG ATG AI AIA AL ALB AM ARM AO AGO AQ ATA AR ARG AS ASM AT AUT AU AUS AW ABW AX ALA
AZ AZE BA BIH BB BRB BD BGD BE BEL BF BFA BG BGR BH BHR BI BDI BJ BEN BL BLM BM BMU BN BRN BO BOL BQ BES BR BRA BS BHS
BT BTN BV BVT BW BWA BY BLR BZ BLZ CA CAN CC CCK CD COD CF CAF CG COG CH CHE CI CIV CK COK CL CHL CM CMR CN CHN CO COL
CR CRI CU CUB CV CPV CW CUW CX CXR CY CYP CZ CZE DE DEU DJ DJI DK DNK DM DMA DO DOM DZ DZA EC ECU EE EST EG EGY EH ESH
ER ERI ES ESP ET ETH FI FIN FJ FJI FK FLK FM FSM FO FRO FR FRA GA GAB GB GBR GD GRD GE GEO GF GUF GG GGY GH GHA GI GIB
GL GRL GM GMB GN GIN GP GLP GQ GNQ GR GRC GS SGS GT GTM GU GUM GW GNB GY GUY HK HKG HM HMD HN HND HR HRV HT HTI HU HUN
ID IDN IE IRL IL ISR IM IMN IN IND IO IOT IQ IRQ IR IRN IS ISL IT ITA JE JEY JM JAM JO JOR JP JPN KE KEN KG KGZ KH KHM
KI KIR KM COM KN KNA KP PRK KR KOR KW KWT KY CYM KZ KAZ LA LAO LB LBN LC LCA LI LIE LK LKA LR LBR LS LSO LT LTU LU LUX
LV LVA LY LBY MA MAR MC MCO MD MDA ME MNE MF MAF MG MDG MH MHL MK MKD ML MLI MM MMR MN MNG MO MAC MP MNP MQ MTQ MR MRT
MS MSR MT MLT MU MUS MV MDV MW MWI MX MEX MY MYS MZ MOZ NA NAM NC NCL NE NER NF NFK NG NGA NI NIC NL NLD NO NOR NP NPL
NR NRU NU NIU NZ NZL OM OMN PA PAN PE PER PF PYF PG PNG PH PHL PK PAK PL POL PM SPM PN PCN PR PRI PS PSE PT PRT PW PLW
PY PRY QA QAT RE REU RO ROU RS SRB RU RUS RW RWA SA SAU SB SLB SC SYC SD SDN SE SWE SG SGP SH SHN SI SVN SJ SJM SK SVK
SL SLE SM SMR SN SEN SO SOM SR SUR SS SSD ST STP SV SLV SX SXM SY SYR SZ SWZ TC TCA TD TCD TF ATF TG TGO TH THA TJ TJK
TK TKL TL TLS TM TKM TN TUN TO TON TR TUR TT TTO TV TUV TW TWN TZ TZA UA UKR UG UGA UM UMI US USA UY URY UZ UZB VA VAT
VC VCT VE VEN VG VGB VI VIR VN VNM VU VUT WF WLF WS WSM XK XKX YE YEM YT MYT ZA ZAF ZM ZMB ZW ZWE""".split()
ALPHA3 = dict(zip(_ALPHA3[1::2], _ALPHA3[0::2]))

# Invented countries for demonstrations and tests. The codes XA to XH belong to no country.
INVENTED = {"XA": ["Novaria", "Novarie"], "XB": ["Estmark", "Estmarche"], "XC": ["Kelluna", "Kellune"],
            "XD": ["Port Serrat", "Port-Serrat"]}

_EXTRA = {"uk": "GB", "united kingdom": "GB", "great britain": "GB", "england": "GB", "scotland": "GB", "wales": "GB",
          "northern ireland": "GB", "angleterre": "GB", "usa": "US", "united states of america": "US",
          "etats unis d amerique": "US", "drc": "CD", "rdc": "CD", "democratic republic of the congo": "CD",
          "republique democratique du congo": "CD", "dr congo": "CD", "congo": "CG", "republic of the congo": "CG",
          "republique du congo": "CG", "ivory coast": "CI", "cote d ivoire": "CI", "car": "CF", "rca": "CF",
          "russian federation": "RU", "federation de russie": "RU", "south korea": "KR", "republic of korea": "KR",
          "north korea": "KP", "czech republic": "CZ", "uae": "AE", "emirats": "AE", "holland": "NL", "hollande": "NL",
          "the netherlands": "NL", "viet nam": "VN", "cape verde": "CV", "swaziland": "SZ", "macedonia": "MK",
          "burma": "MM", "birmanie": "MM", "republic of cameroon": "CM", "republique du cameroun": "CM",
          "federal republic of nigeria": "NG", "hong kong": "HK", "macau": "MO", "macao": "MO", "syria": "SY",
          "iran": "IR", "laos": "LA", "moldova": "MD", "tanzania": "TZ", "bolivia": "BO", "venezuela": "VE",
          "palestine": "PS", "turkiye": "TR", "turkey": "TR", "cabo verde": "CV", "brunei darussalam": "BN",
          "myanmar": "MM", "syrian arab republic": "SY", "lao people s democratic republic": "LA", "lao pdr": "LA",
          "korea republic of": "KR", "korea democratic people s republic of": "KP", "bvi": "VG", "vatican": "VA",
          "virgin islands british": "VG", "virgin islands u s": "VI", "congo the democratic republic of the": "CD",
          "saint vincent and the grenadines": "VC", "taiwan province of china": "TW", "belarus": "BY", "bielorussie": "BY"}


def _key(s: str) -> str:
    s = normalize(s.replace("&", " and ").replace("’", " ").replace("'", " "))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


_BY_NAME = {}
for _code, _pair in {**NAMES, **INVENTED}.items():
    for _i, _n in enumerate(_pair):
        _BY_NAME[_key(_n)] = _code
        _BY_NAME[_key(_n.replace("&", "et"))] = _code
        _BY_NAME[_key(_n.replace("St.", "Saint"))] = _code
_BY_NAME.update(_EXTRA)


def code_of(value) -> str | None:
    """'Cameroun', 'CMR', 'cm' and 'CM' all give 'CM'. None when it is not recognised."""
    s = str(value or "").strip()
    if not s:
        return None
    up = s.upper()
    if len(up) == 2 and (up in NAMES or re.fullmatch(r"X[A-Z]", up)):
        return up
    if re.fullmatch(r"[A-Z]{2}-[A-Z0-9]{1,3}", up) and up[:2] in NAMES:
        return up[:2]                                      # a subdivision, such as GB-SCT
    if len(up) == 3 and up in ALPHA3:
        return ALPHA3[up]
    hit = _BY_NAME.get(_key(s))
    if hit is None and "," in s and "korea" not in s.lower() and "virgin" not in s.lower():
        hit = _BY_NAME.get(_key(s.split(",")[0]))           # "Iran, Islamic Republic of"
    return hit


def name_of(code: str, lang: str = "en") -> str:
    pair = NAMES.get(code) or INVENTED.get(code)
    return pair[1 if lang == "fr" else 0] if pair else code
