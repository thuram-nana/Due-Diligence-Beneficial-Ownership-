# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.
"""Make the example investigation's files in sigil_dd/demo. Every person, company, number,
address and country in them is invented; the four countries do not exist. The same files
come out every time.

    python tools/make_example.py"""
import csv
import hashlib
import io
import json
import os
import random

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sigil_dd", "demo")
R = random.Random(20261225)

GIVEN = ("Amara Ingrid Salome Noemie Yasmine Freya Odile Mirela Astrid Zenab Clarisse Halina Perrine Thandi Livia Oriane Sabela Delphine Rosa "
         "Stefan Bertrand Idriss Lennart Cyprien Tobias Anton Emeka Gaspard Henrik Youssef Pascal Viktor Matteo Olivier Kwesi Rafael").split()
SURNAMES = ("Omberlin Tchandora Halcastre Dunmarrow Osselin Quenteroy Lindquarre Fossemarin Tarkwell Vossberry Mbarenko Eskilmont Duravelle "
            "Ngassori Pellandre Rouxfort Stavinger Ilmarenko Cordevant Wexholme Zambrelle Okwunari Thornevik Galdamont Yverstad Brisemoor "
            "Santorrel Maskelade Hollenquist Adjovanni Peregault Kestenbrook").split()
FIRST = ("Alder Anchor Basalt Beacon Cedar Cinder Copper Coral Delta Ember Estuary Falcon Fern Garnet Glacier Granite Harbour Heron Indigo Ivory Juniper "
         "Kestrel Lagoon Lantern Maple Marble Mistral Nimbus Oakfield Opal Pinnacle Quarry Raven Ridge Saffron Sable Sterling Summit Tidal Umber Vale "
         "Willow Zephyr").split()
SECOND = ("Trading", "Construction", "Foods", "Transport", "Energy", "Textiles", "Mining", "Properties", "Consulting", "Fisheries", "Timber", "Telecom",
          "Pharma", "Farms", "Shipping", "Insurance Brokers")
FORMS = {"XA": ("Ltd", "S.A.", "SARL"), "XB": ("Limited", "Holdings Limited", "LLP"), "XC": ("Inc.", "Capital")}
STREETS = ("Lighthouse Road", "Market Street", "Rue des Tisserands", "Quay Street", "Avenue du Phare", "Foundry Lane", "Station Road", "Rue de l'Écluse")
TOWNS = {"XA": ("Port Averine", "Saint-Orlan", "Kellerby"), "XB": ("Estholm", "Varnby"), "XC": ("Lunel Bay", "Ostrava Key"), "XD": ("Port Serrat",)}
COUNTRY = {"XA": "Novaria", "XB": "Estmark", "XC": "Kelluna", "XD": "Port Serrat"}


def address(c):
    return f"{R.randint(1, 180)} {R.choice(STREETS)}, {R.choice(TOWNS[c])}"


def birth():
    return f"{R.randint(1944, 1996)}-{R.randint(1, 12):02d}-{R.randint(1, 28):02d}"


def person(name=None, dob=None, country=None, home=None):
    c = country or R.choices(("XA", "XB", "XC"), (7, 2, 1))[0]
    return {"name": name or f"{R.choice(GIVEN)} {R.choice(SURNAMES)}", "dob": dob or birth(), "country": c, "address": home or address(c)}


def otherwise(name):
    """The same name as another clerk might write it."""
    parts = name.split()
    k = R.randrange(5)
    if k == 0:
        return " ".join(parts[1:]).upper() + ", " + parts[0]
    if k == 1:
        return parts[0][0] + ". " + " ".join(parts[1:])
    if k == 2:
        s = parts[-1]
        i = R.randrange(1, len(s) - 2)
        return " ".join(parts[:-1] + [s[:i] + s[i + 1] + s[i] + s[i + 2:]])
    if k == 3:
        return name.replace("ph", "f").replace("ck", "k").replace("ll", "l")
    return name


people = []
seen = set()
while len(people) < 74:
    p = person()
    if p["name"] not in seen:
        seen.add(p["name"])
        people.append(p)

# --------------------------------------------------------------- the companies' register of Novaria
cos = {}


def company(name, number=None, c="XA", founded=None, where=None):
    number = number or f"NV-{101000 + len(cos) * 7 + R.randint(0, 5)}"
    cos[name] = {"name": name, "number": number, "country": c, "founded": founded or f"{R.randint(1978, 2023)}-{R.randint(1, 12):02d}-{R.randint(1, 28):02d}",
                 "address": where or address(c), "status": "Active" if R.random() < .9 else "Dissolved"}
    cos[name]["status"] = "Active" if name in KEY else cos[name]["status"]
    return cos[name]


KEY = {"Meridian Harbour Works S.A.", "Dockline Services Ltd", "Blue Quay Engineering S.A.", "Quayside Invest Ltd", "Tidewater Partners S.A.",
       "Norvane Marine SARL", "Tarn Logistics Ltd", "Tarn Logistics (North) Ltd"}
company("Meridian Harbour Works S.A.", "NV-100214", founded="2009-05-18", where="12 Quay Street, Port Averine")
company("Dockline Services Ltd", "NV-100387", founded="2021-02-09", where="7 Lighthouse Road, Port Averine")
company("Blue Quay Engineering S.A.", "NV-100590", founded="2014-09-30", where="41 Foundry Lane, Kellerby")
company("Quayside Invest Ltd", "NV-100591", founded="2015-01-12", where="41 Foundry Lane, Kellerby")
company("Tidewater Partners S.A.", "NV-100592", founded="2015-01-12", where="43 Foundry Lane, Kellerby")
company("Norvane Marine SARL", "NV-100733", founded="2003-11-03", where="3 Rue de l'Écluse, Saint-Orlan")
company("Tarn Logistics Ltd", "NV-100801", founded="1999-04-21", where="88 Station Road, Kellerby")
company("Tarn Logistics (North) Ltd", "NV-100802", founded="2006-08-15", where="88 Station Road, Kellerby")
while len(cos) < 40:
    n = f"{R.choice(FIRST)} {R.choice(SECOND)} {R.choice(FORMS['XA'])}"
    if n not in cos:
        company(n)

# ---------------------------------------------------------------- its officers and shareholders
elodie = person("Élodie Varesko-Tamm", "1971-03-14", "XA", "5 Avenue du Phare, Port Averine")
jonas_young = person("Jonas Merriveld", "1980-06-02", "XA", "19 Foundry Lane, Kellerby")
moha = person("Mohamed Abandjo", "1965-12-08", "XA", "77 Rue des Tisserands, Saint-Orlan")
alex = person("Alexandre Kravendal", "1978-07-25", "XB", "14 Market Street, Estholm")
HALCYRA, ORSANE = "Halcyra Holding Ltd", "Orsane Capital"
rows = []


def day(iso):
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


def officer(co, who, position, share="", since="", until="", name=None, dob=None, home=True):
    c = cos[co]
    if isinstance(who, dict):
        rows.append([c["number"], c["name"], name or who["name"], "Person", day(who["dob"]) if dob is None else dob, COUNTRY[who["country"]],
                     who["address"] if home else "", position, share, since, until])
    else:
        rows.append([c["number"], c["name"], who[0], "Company", "", COUNTRY[who[1]], who[2], position, share, since, until])


officer("Meridian Harbour Works S.A.", (HALCYRA, "XB", "2 Station Road, Estholm"), "Shareholder", "60", "2016-04-01")
officer("Meridian Harbour Works S.A.", moha, "Shareholder", "40", "2009-05-18")
officer("Meridian Harbour Works S.A.", moha, "Managing director", "", "2009-05-18", name="ABANDJO, Muhammad")
officer("Dockline Services Ltd", (ORSANE, "XC", "31 Quay Street, Lunel Bay"), "Shareholder", "70", "2021-02-09")
officer("Dockline Services Ltd", elodie, "Director", "", "2021-02-09", "2024-06-30", name="E. Varesko Tamm")
officer("Dockline Services Ltd", people[0], "Shareholder", "30", "2021-02-09")
officer("Dockline Services Ltd", alex, "Director", "", "2024-07-01", name="Aleksandr Kravendahl")
officer("Blue Quay Engineering S.A.", ("Quayside Invest Ltd", "XA", "41 Foundry Lane, Kellerby"), "Shareholder", "100", "2015-02-01")
officer("Quayside Invest Ltd", ("Tidewater Partners S.A.", "XA", "43 Foundry Lane, Kellerby"), "Shareholder", "100", "2015-02-01")
officer("Tidewater Partners S.A.", ("Blue Quay Engineering SA", "XA", "41 Foundry Lane, Kellerby"), "Shareholder", "100", "2015-02-01")
officer("Blue Quay Engineering S.A.", jonas_young, "Managing director", "", "2015-02-01")
officer("Quayside Invest Ltd", jonas_young, "Director", "", "2015-02-01", name="J. Merriveld")
officer("Norvane Marine SARL", people[1], "Shareholder", "60", "2003-11-03")
officer("Norvane Marine SARL", people[2], "Shareholder", "45", "2011-06-20")
officer("Norvane Marine SARL", people[3], "Shareholder", "15", "2019-01-07")
officer("Tarn Logistics Ltd", people[4], "Managing director", "", "1999-04-21")
officer("Tarn Logistics Ltd", people[4], "Shareholder", "100", "1999-04-21")
officer("Tarn Logistics (North) Ltd", people[4], "Shareholder", "100", "2006-08-15", name=otherwise(people[4]["name"]))
for n in list(cos)[8:]:
    team = R.sample(people[5:60], R.choices((1, 2, 3), (3, 4, 2))[0])
    left = 100
    for i, p in enumerate(team):
        nm = otherwise(p["name"]) if R.random() < .2 else p["name"]
        db = "" if R.random() < .06 else p["dob"][:4] if R.random() < .08 else None
        if i == 0:
            officer(n, p, R.choice(("Managing director", "Director")), "", cos[n]["founded"], name=nm, dob=db, home=R.random() < .8)
        if R.random() < .75 and left > 0:
            s = left if i == len(team) - 1 and R.random() < .8 else R.choice([x for x in (10, 20, 25, 30, 40, 50) if x <= left] or [left])
            left -= s
            officer(n, p, "Shareholder", str(s), cos[n]["founded"], name=nm, dob=db, home=R.random() < .8)
rows[40][9], rows[40][10] = "2018-03-01", "2016-03-01"          # an interest that ends before it starts

# -------------------------------------------------------------------------- the register of Estmark
statements = []
WHEN = "2026-05-04"
PUB = {"publicationDate": "2026-05-11", "bodsVersion": "0.4", "publisher": {"name": "Estmark Register of Beneficial Owners (invented)"}}


def sid(*parts):
    return "xb-reg-" + hashlib.sha256("/".join(parts).encode()).hexdigest()[:40]


def add(subject, kind, rid, details, date=WHEN, status="new"):
    statements.append({"statementId": sid(rid, date, status), "declarationSubject": f"XB-ENT-{subject}", "statementDate": date, "recordId": rid,
                       "recordType": kind, "recordStatus": status, "recordDetails": details, "publicationDetails": PUB,
                       "source": {"type": ["officialRegister"], "description": "Invented register extract"}})


ents, pers = {}, {}


def ent(key, name, number, founded, where, c="XB", form="registeredEntity", subject=None):
    ents[key] = f"XB-ENT-{number}"
    add(subject or number, "entity", ents[key], {
        "isComponent": False, "entityType": {"type": form}, "name": name, "jurisdiction": {"name": COUNTRY[c], "code": c},
        "identifiers": [{"id": number, "scheme": "XB-REG", "schemeName": "Estmark company register"}] if c == "XB" else [],
        "foundingDate": founded, "addresses": [{"type": "registered", "address": where, "country": {"name": COUNTRY[c], "code": c}}]})


def per(key, p, name, subject, dob=None):
    if key in pers:
        return
    pers[key] = f"XB-PER-{len(pers) + 5001}"
    d = {"isComponent": False, "personType": "knownPerson", "names": [{"type": "legal", "fullName": name}],
         "nationalities": [{"name": COUNTRY[p["country"]], "code": p["country"]}], "birthDate": dob or p["dob"],
         "addresses": [{"type": "service", "address": p["address"], "country": {"name": COUNTRY[p["country"]], "code": p["country"]}}]}
    add(subject, "person", pers[key], d)


n_link = 0


def owns(subject, party, share, since, bo=True, kind="shareholding", date=WHEN, status="new", rid=None, until=None):
    global n_link
    if rid is None:
        n_link += 1
        rid = f"XB-REL-{n_link + 8000}"
    i = {"type": kind, "directOrIndirect": "direct", "beneficialOwnershipOrControl": bo, "startDate": since}
    if until:
        i["endDate"] = until
    if share is not None:
        i["share"] = {"exact": share, "minimum": share, "maximum": share}
    add(ents[subject].removeprefix("XB-ENT-"), "relationship", rid,
        {"isComponent": False, "subject": ents[subject], "interestedParty": party if isinstance(party, dict) else ents.get(party) or pers[party], "interests": [i]}, date, status)
    return rid


ent("halcyra", "Halcyra Holdings Limited", "40117", "2012-10-02", "2 Station Road, Estholm")
per("elodie", elodie, "Varesko-Tamm, Elodie", "40117")
first = owns("halcyra", "elodie", 60, "2016-03-01", date="2025-02-10")
owns("halcyra", "elodie", 75, "2016-03-01", status="updated", rid=first)
per("alex", alex, "Alexandre Kravendal", "40117")
owns("halcyra", "alex", 25, "2016-03-01", bo=False)
ent("orsane", "Orsane Capital Inc.", "40117-F1", "2018-01-22", "31 Quay Street, Lunel Bay", c="XC", subject="40117")
owns("orsane", "halcyra", 80, "2020-11-15", bo=False)
ent("nominees", "Grand Estuary Nominees LLP", "40388", "2001-07-19", "9 Market Street, Varnby")
ent("estuary", "Estuary Marine Holdings Limited", "40402", "2001-07-19", "9 Market Street, Varnby")
owns("estuary", "nominees", 100, "2001-07-19")                       # a company declared a beneficial owner: the app points it out
owns("nominees", {"reason": "subjectUnableToConfirmOrIdentifyBeneficialOwner", "description": "Owner not established by the register."}, None, "2001-07-19", kind="unknownInterest")
shared = R.sample([c for c in cos.values() if c["name"] not in KEY], 6)
for i, c in enumerate(shared):                                       # Novarian companies with a branch entry in Estmark
    nm = c["name"].replace("Ltd", "Limited").replace("S.A.", "SA").replace("Harbour", "Harbor")
    ent(f"s{i}", nm if i % 2 else nm.upper(), str(41000 + i * 13), c["founded"], c["address"] if i % 3 else address("XB"), c="XB" if i == 5 else "XA")
    who = R.choice(people[5:60])
    per(who["name"], who, otherwise(who["name"]), str(41000 + i * 13), dob=who["dob"] if i % 4 else who["dob"][:7])
    owns(f"s{i}", who["name"], R.choice((25, 50, 100)), c["founded"])
names = set()
for i in range(14):
    n = f"{R.choice(FIRST)} {R.choice(SECOND)} {R.choice(FORMS['XB'])}"
    if n in names or n in cos:
        continue
    names.add(n)
    num = str(42000 + i * 17)
    f = f"{R.randint(1985, 2022)}-{R.randint(1, 12):02d}-{R.randint(1, 28):02d}"
    ent(f"b{i}", n, num, f, address("XB"))
    for p in R.sample(people[50:74], R.choice((1, 1, 2))):
        per(p["name"], p, otherwise(p["name"]) if R.random() < .5 else p["name"], num)
        owns(f"b{i}", p["name"], R.choice((25, 30, 50, 60, 100)) if R.random() < .85 else None, f)

# ---------------------------------------------------------------------------- the tender: example.py turns it into a workbook
bidders = [["Bidder", "Registered in", "Registration number", "Registered address", "Contact person", "Offer (million)"],
           ["Meridian Harbour Works SA", "Novaria", "NV-100214", "12 Quay St, Port Averine", "M. Abandjo", "41.8"],
           ["Dockline Services Limited", "Novaria", "NV100387", "7 Lighthouse Road, Port Averine", "A. Kravendal", "42.6"],
           ["BLUE QUAY ENGINEERING", "Novaria", "", "41 Foundry Lane, Kellerby", "Jonas Merriveld", "44.1"],
           ["Norvane Marine", "Novaria", "NV-100733", "3 rue de l'Ecluse, Saint-Orlan", people[1]["name"], "43.0"],
           ["Tarn Logistics Ltd", "Novaria", "NV-100802", "88 Station Rd, Kellerby", people[4]["name"], "47.5"]]


# ------------------------------------------------------------------- a list of public offices, in French
officials = [["Nom", "Prénoms", "Fonction", "Année de naissance", "Nationalité", "Institution"],
             ["VARESKO", "Élodie", "Vice-ministre des Ports", "1971", "Novaria", "Ministère des Ports"],
             ["MERRIVELD", "Jonas", "Capitaine du port", "1958", "Novaria", "Autorité portuaire de Port Serrat"],
             ["TARKWELL", "Ingrid", "Présidente de la commission des marchés", "1969", "Novaria", "Commission des marchés"]]
for p in people[8:17]:
    g, _, s = p["name"].partition(" ")
    officials.append([s.upper(), g, R.choice(("Conseillère" if g[-1] in "ae" else "Conseiller", "Député", "Magistrat", "Préfet")),
                      p["dob"][:4] if R.random() < .7 else str(R.randint(1945, 1990)), COUNTRY[p["country"]], R.choice(("Assemblée", "Trésor", "Douanes"))])


def table(rows_, sep=",", bom=False):
    s = io.StringIO()
    csv.writer(s, delimiter=sep, lineterminator="\n").writerows(rows_)
    return (("\ufeff" if bom else "") + s.getvalue()).encode("utf-8")


FILES = {
    "novaria-companies.csv": table([["Company number", "Company name", "Country", "Incorporated on", "Registered address", "Status"]] +
                                   [[c["number"], c["name"], "Novaria", c["founded"], c["address"], c["status"]] for c in cos.values()]),
    "novaria-officers-and-shareholders.csv": table([["Company number", "Company name", "Name", "Type", "Date of birth", "Nationality", "Address",
                                                     "Position", "Shares %", "From", "To"]] + rows),
    "estmark-beneficial-owners.json": (json.dumps(statements, ensure_ascii=False, indent=1) + "\n").encode("utf-8"),
    "harbour-tender-bidders.csv": table(bidders),
    "novaria-fonctions-publiques.csv": table(officials, ";", True),
}

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for name, body in FILES.items():
        with open(os.path.join(OUT, name), "wb") as fh:
            fh.write(body)
        print(f"{name}: {len(body):,} bytes")
