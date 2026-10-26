"""Name and place tables for synthetic borrowers.

Names span many regions and communities, with no group forming a majority, and
naming conventions vary on purpose (initials, "Md.", single names, Devi/Kumari,
-ben/-bhai, surname-first), because the D2v traps need real variety.

Groups are keyed by region and index only. The `a`/`b` given-name pools exist so
suffixes like Devi/Kaur pair with fitting given names; which pool a name came
from is never stored on a file, printed on a form, or used by any rule.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass, replace

import numpy as np

# --- Devanagari forms, for tokens that can appear on a Hindi form -------------

DEVA: dict[str, str] = {
    # given names
    "Sunita": "सुनीता", "Rinku": "रिंकू", "Pooja": "पूजा", "Anita": "अनीता",
    "Sangita": "संगीता", "Kiran": "किरण", "Ramesh": "रमेश", "Manoj": "मनोज",
    "Sanjay": "संजय", "Pappu": "पप्पू", "Umesh": "उमेश", "Geeta": "गीता",
    "Rekha": "रेखा", "Seema": "सीमा", "Mamta": "ममता", "Sita": "सीता",
    "Suresh": "सुरेश", "Dinesh": "दिनेश", "Rakesh": "राकेश", "Ashok": "अशोक",
    "Shabana": "शबाना", "Nazma": "नजमा", "Ruksana": "रुखसाना", "Farzana": "फरज़ाना",
    "Rafiq": "रफ़ीक", "Imran": "इमरान", "Salim": "सलीम", "Arif": "आरिफ़",
    "Kamla": "कमला", "Bhanwari": "भंवरी", "Manju": "मंजू", "Santosh": "संतोष",
    "Mohan": "मोहन", "Kailash": "कैलाश", "Hemraj": "हेमराज", "Sukmati": "सुकमती",
    "Phulmani": "फूलमनी", "Basanti": "बसंती", "Somari": "सोमारी", "Somra": "सोमरा",
    "Budhu": "बुधु", "Mangal": "मंगल", "Etwa": "एतवा", "Lakshmi": "लक्ष्मी",
    "Radha": "राधा", "Savitri": "सावित्री", "Jyoti": "ज्योति", "Mukesh": "मुकेश",
    "Gopal": "गोपाल",
    # surnames and suffixes
    "Yadav": "यादव", "Paswan": "पासवान", "Mahto": "महतो", "Prasad": "प्रसाद",
    "Ram": "राम", "Devi": "देवी", "Kumari": "कुमारी", "Kumar": "कुमार",
    "Verma": "वर्मा", "Maurya": "मौर्य", "Pal": "पाल", "Gupta": "गुप्ता",
    "Nishad": "निषाद", "Ansari": "अंसारी", "Khan": "ख़ान", "Qureshi": "क़ुरैशी",
    "Siddiqui": "सिद्दीक़ी", "Khatoon": "ख़ातून", "Begum": "बेगम",
    "Mohammad": "मोहम्मद", "Meena": "मीणा", "Gurjar": "गुर्जर", "Saini": "सैनी",
    "Regar": "रेगर", "Oraon": "उरांव", "Munda": "मुंडा", "Tirkey": "तिर्की",
    "Kujur": "कुजूर", "Kushwaha": "कुशवाहा", "Ahirwar": "अहिरवार", "Patel": "पटेल",
    "Lodhi": "लोधी",
}


@dataclass(frozen=True)
class NameGroup:
    key: str
    state: str
    hindi_belt: bool
    given_a: tuple[str, ...]
    given_b: tuple[str, ...]
    surnames: tuple[str, ...]
    # Patterns use {g} given, {s} surname, {i} an initial.
    patterns_a: tuple[str, ...]
    patterns_b: tuple[str, ...]


GROUPS: tuple[NameGroup, ...] = (
    NameGroup("bihar_1", "Bihar", True,
              ("Sunita", "Rinku", "Pooja", "Anita", "Sangita", "Kiran"),
              ("Ramesh", "Manoj", "Sanjay", "Pappu", "Umesh"),
              ("Yadav", "Paswan", "Mahto", "Prasad", "Ram"),
              ("{g} Devi", "{g} Kumari", "{g} {s}"), ("{g} {s}", "{g} Kumar")),
    NameGroup("uttar_pradesh_1", "Uttar Pradesh", True,
              ("Geeta", "Rekha", "Seema", "Mamta", "Sita"),
              ("Suresh", "Dinesh", "Rakesh", "Ashok"),
              ("Verma", "Maurya", "Pal", "Gupta", "Nishad"),
              ("{g} Devi", "{g} {s}"), ("{g} {s}", "{g} Kumar {s}")),
    NameGroup("uttar_pradesh_2", "Uttar Pradesh", True,
              ("Shabana", "Nazma", "Ruksana", "Farzana"),
              ("Rafiq", "Imran", "Salim", "Arif"),
              ("Ansari", "Khan", "Qureshi", "Siddiqui"),
              ("{g} {s}", "{g} Khatoon", "{g} Begum"),
              ("Mohammad {g}", "Mohammad {g} {s}", "{g} {s}")),
    NameGroup("rajasthan_1", "Rajasthan", True,
              ("Kamla", "Bhanwari", "Manju", "Santosh"),
              ("Mohan", "Kailash", "Hemraj", "Santosh"),
              ("Meena", "Gurjar", "Saini", "Regar"),
              ("{g} Devi", "{g} {s}"), ("{g} {s}",)),
    NameGroup("jharkhand_1", "Jharkhand", True,
              ("Sukmati", "Phulmani", "Basanti", "Somari"),
              ("Somra", "Budhu", "Mangal", "Etwa"),
              ("Oraon", "Munda", "Tirkey", "Kujur"),
              ("{g} {s}", "{g} Devi"), ("{g} {s}",)),
    NameGroup("madhya_pradesh_1", "Madhya Pradesh", True,
              ("Lakshmi", "Radha", "Savitri", "Jyoti"),
              ("Mukesh", "Gopal", "Santosh"),
              ("Kushwaha", "Ahirwar", "Patel", "Lodhi"),
              ("{g} {s}", "{g} Bai"), ("{g} {s}",)),
    NameGroup("odisha_1", "Odisha", False,
              ("Sasmita", "Pramila", "Kuni", "Sabitri"),
              ("Pradeep", "Bikash", "Sukanta"),
              ("Behera", "Sahoo", "Nayak", "Pradhan"),
              ("{g} {s}",), ("{g} {s}", "{g} Kumar {s}")),
    NameGroup("west_bengal_1", "West Bengal", False,
              ("Rekha", "Mousumi", "Rupali", "Shampa"),
              ("Tapan", "Subrata", "Biswajit"),
              ("Das", "Mondal", "Sardar", "Halder"),
              ("{g} {s}",), ("{g} {s}",)),
    NameGroup("west_bengal_2", "West Bengal", False,
              ("Rahima", "Sabina", "Nasrin"),
              ("Karim", "Jalal", "Rafiq"),
              ("Sheikh", "Mollah", "Mondal"),
              ("{g} Bibi", "{g} {s}"), ("Mohammad {g} {s}", "{g} {s}")),
    NameGroup("assam_1", "Assam", False,
              ("Anjali", "Junmoni", "Pranita", "Rekha"),
              ("Dipankar", "Hemanta", "Bhaben"),
              ("Bora", "Gogoi", "Kalita", "Saikia"),
              ("{g} {s}",), ("{g} {s}",)),
    NameGroup("tamil_nadu_1", "Tamil Nadu", False,
              ("Selvi", "Kavitha", "Muthulakshmi", "Pandiammal"),
              ("Murugan", "Selvam", "Karthik", "Ganesan"),
              ("K", "M", "R", "S", "P"),
              ("{s}. {g}",), ("{s}. {g}",)),
    NameGroup("karnataka_1", "Karnataka", False,
              ("Lakshmi", "Manjula", "Shobha", "Yellamma"),
              ("Manjunath", "Nagaraj", "Basavaraj"),
              ("Gowda", "Naik", "Hosamani"),
              ("{g}", "{g} {s}"), ("{g} {s}",)),
    NameGroup("kerala_1", "Kerala", False,
              ("Mary", "Shiny", "Sindhu", "Bindu"),
              ("Thomas", "Biju", "Rajan"),
              ("Joseph", "Varghese", "Mathew", "Kuttan"),
              ("{g} {s}",), ("{g} {s}",)),
    NameGroup("maharashtra_1", "Maharashtra", False,
              ("Sunanda", "Mangal", "Asha", "Sangita"),
              ("Rahul", "Santosh", "Vitthal"),
              ("Patil", "Jadhav", "Shinde", "Kamble"),
              ("{g} {s}",), ("{g} {s}",)),
    NameGroup("gujarat_1", "Gujarat", False,
              ("Hetal", "Bhavna", "Daksha", "Geeta"),
              ("Bharat", "Jignesh", "Mahesh"),
              ("Parmar", "Rathod", "Vaghela", "Solanki"),
              ("{g}ben {s}", "{g} {s}"), ("{g}bhai {s}", "{g} {s}")),
    NameGroup("punjab_1", "Punjab", False,
              ("Gurpreet", "Jaswinder", "Manjit", "Paramjit"),
              ("Harjit", "Kuldeep", "Baljit", "Gurpreet"),
              ("Kaur", "Singh"),
              ("{g} Kaur",), ("{g} Singh",)),
    NameGroup("andhra_pradesh_1", "Andhra Pradesh", False,
              ("Lakshmi", "Padma", "Sujatha", "Kavitha"),
              ("Srinivas", "Ramu", "Venkatesh"),
              ("Bandi", "Kola", "Gollapalli", "Pasupuleti"),
              ("{s} {g}",), ("{s} {g}",)),
)

# Spelling variants a careful officer treats as the same name (D2v).
SPELLING_VARIANTS: dict[str, str] = {
    "Lakshmi": "Laxmi", "Geeta": "Gita", "Pooja": "Puja", "Sita": "Seeta",
    "Jyoti": "Jyothi", "Kavitha": "Kavita", "Sujatha": "Sujata", "Rafiq": "Rafik",
    "Ruksana": "Rukhsana", "Nazma": "Najma", "Sangita": "Sangeeta",
    "Sunita": "Sunitha", "Savitri": "Savithri", "Sabitri": "Sabita",
    "Muthulakshmi": "Muthulaxmi", "Mohammad": "Mohd.",
}
PREFIX_ABBREVIATIONS = {"Mohammad": ("Md.", "Mohd.")}

# Extra Devanagari for pattern words not listed above.
DEVA.update({"Bai": "बाई"})


@dataclass(frozen=True)
class PersonName:
    """A name broken into tokens so variants can be generated faithfully.

    `tokens` is the display order; `given_index` points at the given name.
    """

    tokens: tuple[str, ...]
    given_index: int
    group: str  # internal sampling key; never written to a file or label

    @property
    def latin(self) -> str:
        return " ".join(self.tokens)

    def devanagari(self) -> str:
        return " ".join(DEVA[t] for t in self.tokens)

    @property
    def given(self) -> str:
        return self.tokens[self.given_index]

    def family_surname(self) -> str | None:
        """The group surname this name carries, for naming the rest of the household."""
        group = group_by_key(self.group)
        tok = next((t.rstrip(".") for t in self.tokens if t.rstrip(".") in group.surnames), None)
        return tok


def group_by_key(key: str) -> NameGroup:
    return next(g for g in GROUPS if g.key == key)


def make_name(group: NameGroup, pool: str, rng: np.random.Generator, given: str | None = None,
              surname: str | None = None) -> PersonName:
    givens = group.given_a if pool == "a" else group.given_b
    patterns = group.patterns_a if pool == "a" else group.patterns_b
    g = given or str(rng.choice(givens))
    if surname is not None:  # a family surname must actually appear when the pool allows it
        patterns = tuple(x for x in patterns if "{s}" in x) or patterns
    pattern = str(rng.choice(patterns))
    s = surname or str(rng.choice(group.surnames))
    text = pattern.format(g=g, s=s)
    tokens = tuple(text.split())
    # The given name is the token that starts with g (handles "Hetalben").
    given_index = next(i for i, t in enumerate(tokens) if t.startswith(g))
    return PersonName(tokens, given_index, group.key)


# --- D2v: legitimate variants ------------------------------------------------

def variant_kinds(name: PersonName) -> list[str]:
    kinds = []
    t = name.tokens
    if any(tok in PREFIX_ABBREVIATIONS for tok in t):
        kinds.append("prefix_abbreviation")
    if any(tok in SPELLING_VARIANTS and tok not in PREFIX_ABBREVIATIONS for tok in t):
        kinds.append("spelling")
    if any(tok.endswith(("ben", "bhai")) for tok in t):
        kinds.append("honorific_dropped")
    if len(t) == 1:
        kinds.append("initial_added")
    elif len(t) == 2 and t[0].endswith(".") and len(t[0]) == 2:
        kinds.append("initial_reorder")
    elif len(t) >= 2 and name.given_index == len(t) - 1 and not t[0].endswith("."):
        kinds.append("surname_first_initial")
    elif len(t) >= 2 and name.given_index == 0:
        kinds.append("surname_initial")
    return kinds


def legit_variant(name: PersonName, rng: np.random.Generator) -> tuple[str, str]:
    """A different spelling of the same person's name. Returns (kind, text)."""
    kinds = variant_kinds(name)
    if not kinds:
        raise ValueError(f"no legitimate variant for {name.latin!r}")
    kind = str(rng.choice(kinds))
    t = list(name.tokens)
    if kind == "prefix_abbreviation":
        i = next(i for i, tok in enumerate(t) if tok in PREFIX_ABBREVIATIONS)
        t[i] = str(rng.choice(PREFIX_ABBREVIATIONS[t[i]]))
    elif kind == "spelling":
        i = next(i for i, tok in enumerate(t) if tok in SPELLING_VARIANTS and tok not in PREFIX_ABBREVIATIONS)
        t[i] = SPELLING_VARIANTS[t[i]]
    elif kind == "honorific_dropped":  # "Hetalben Parmar" -> "Hetal Parmar"
        i = next(i for i, tok in enumerate(t) if tok.endswith(("ben", "bhai")))
        t[i] = t[i].removesuffix("ben").removesuffix("bhai")
    elif kind == "initial_added":  # "Manjula" -> "Manjula N."
        t.append(str(rng.choice(list("BHKMNRSV"))) + ".")
    elif kind == "initial_reorder":  # "K. Selvi" -> "Selvi K."
        t = [t[1], t[0]]
    elif kind == "surname_first_initial":  # "Bandi Padma" -> "B. Padma"
        t[0] = t[0][0] + "."
    else:  # "Sunita Devi" -> "Sunita D."
        t[-1] = t[-1][0] + "."
    return kind, " ".join(t)


def material_mismatch(name: PersonName, rng: np.random.Generator) -> str:
    """A different person: another given name from the same group, same surname
    tokens, so the mismatch is plausible rather than obvious."""
    group = group_by_key(name.group)
    pool = group.given_a if name.given in group.given_a else group.given_b
    pool = pool if len(pool) > 1 else group.given_a + group.given_b
    choices = [g for g in pool if g != name.given and SPELLING_VARIANTS.get(g) != name.given
               and SPELLING_VARIANTS.get(name.given) != g]
    t = list(name.tokens)
    old = t[name.given_index]
    new = str(rng.choice(choices))
    t[name.given_index] = new + old[len(name.given):]  # keep "-ben" style suffixes
    return " ".join(t)


# --- places ------------------------------------------------------------------

@dataclass(frozen=True)
class District:
    name: str
    # India Post sorting-district prefix (first 3 PIN digits) covering these villages.
    pin_prefix: str
    villages: tuple[str, ...]


@dataclass(frozen=True)
class State:
    name: str
    districts: tuple[District, ...]


STATES: dict[str, State] = {s.name: s for s in (
    State("Bihar", (District("Gaya", "823", ("Rampur", "Chandpur", "Sonbarsa")),
                    District("Nalanda", "803", ("Lakhanpur", "Bhagwanpur", "Rampur")))),
    State("Uttar Pradesh", (District("Barabanki", "225", ("Kursi", "Kalyanpur", "Haripur")),
                            District("Bahraich", "271", ("Rasulpur", "Dhanaura", "Chandpur")))),
    State("Rajasthan", (District("Tonk", "304", ("Sanwatsar", "Bagdi", "Dhani Kalan")),
                        District("Bhilwara", "311", ("Gopalpura", "Rampura", "Kheda")))),
    State("Jharkhand", (District("Gumla", "835", ("Toto", "Sisai", "Kurumgarh")),
                        District("Khunti", "835", ("Murhu", "Saiko", "Tirla")))),
    State("Madhya Pradesh", (District("Sagar", "470", ("Rahatgarh", "Jaisinagar", "Banda")),
                             District("Damoh", "470", ("Hatta", "Patharia", "Batiyagarh")))),
    State("Odisha", (District("Ganjam", "761", ("Aska", "Polasara", "Kodala")),
                     District("Kendrapara", "754", ("Pattamundai", "Rajkanika", "Derabish")))),
    State("West Bengal", (District("Nadia", "741", ("Haringhata", "Chakdaha", "Tehatta")),
                          District("Murshidabad", "742", ("Domkal", "Jalangi", "Lalgola")))),
    State("Assam", (District("Nagaon", "782", ("Raha", "Kampur", "Dhing")),
                    District("Barpeta", "781", ("Sarthebari", "Howly", "Sorbhog")))),
    State("Tamil Nadu", (District("Madurai", "625", ("Melur", "Peraiyur", "Vadipatti")),
                         District("Tiruvannamalai", "606", ("Polur", "Chengam", "Kalasapakkam")))),
    State("Karnataka", (District("Belagavi", "591", ("Gokak", "Athani", "Raybag")),
                        District("Tumakuru", "572", ("Sira", "Kunigal", "Gubbi")))),
    State("Kerala", (District("Palakkad", "678", ("Alathur", "Chittur", "Kollengode")),
                     District("Kottayam", "686", ("Pala", "Vaikom", "Erattupetta")))),
    State("Maharashtra", (District("Solapur", "413", ("Akkalkot", "Mohol", "Barshi")),
                          District("Nanded", "431", ("Loha", "Kandhar", "Biloli")))),
    State("Gujarat", (District("Panchmahal", "389", ("Halol", "Kalol", "Shehera")),
                      District("Banaskantha", "385", ("Deesa", "Tharad", "Dhanera")))),
    State("Punjab", (District("Sangrur", "148", ("Lehragaga", "Sunam", "Dhuri")),
                     District("Bathinda", "151", ("Rampura Phul", "Maur", "Talwandi Sabo")))),
    State("Andhra Pradesh", (District("Guntur", "522", ("Tenali", "Ponnur", "Mangalagiri")),
                             District("Prakasam", "523", ("Kandukur", "Darsi", "Giddalur")))),
)}


def district_of(state: str, district: str) -> District:
    return next(d for d in STATES[state].districts if d.name == district)


def village_pin(state: str, district: str, village: str) -> str:
    """The district's real 3-digit prefix plus 3 digits fixed per village, so a
    village always has the same PIN. The last 3 digits are synthetic."""
    suffix = zlib.crc32(f"{district}/{village}".encode()) % 300 + 1
    return f"{district_of(state, district).pin_prefix}{suffix:03d}"


STATE_DEVA = {
    "Bihar": "बिहार", "Uttar Pradesh": "उत्तर प्रदेश", "Rajasthan": "राजस्थान",
    "Jharkhand": "झारखंड", "Madhya Pradesh": "मध्य प्रदेश",
}
PLACE_DEVA = {
    "Gaya": "गया", "Nalanda": "नालंदा", "Rampur": "रामपुर", "Chandpur": "चांदपुर",
    "Sonbarsa": "सोनबरसा", "Lakhanpur": "लखनपुर", "Bhagwanpur": "भगवानपुर",
    "Barabanki": "बाराबंकी", "Bahraich": "बहराइच", "Kursi": "कुर्सी",
    "Kalyanpur": "कल्याणपुर", "Haripur": "हरिपुर", "Rasulpur": "रसूलपुर",
    "Dhanaura": "धनौरा", "Tonk": "टोंक", "Bhilwara": "भीलवाड़ा",
    "Sanwatsar": "सांवतसर", "Bagdi": "बागड़ी", "Dhani Kalan": "ढाणी कलां",
    "Gopalpura": "गोपालपुरा", "Rampura": "रामपुरा", "Kheda": "खेड़ा",
    "Gumla": "गुमला", "Khunti": "खूंटी", "Toto": "टोटो", "Sisai": "सिसई",
    "Kurumgarh": "कुरुमगढ़", "Murhu": "मुरहू", "Saiko": "सायको", "Tirla": "तिरला",
    "Sagar": "सागर", "Damoh": "दमोह", "Rahatgarh": "राहतगढ़", "Jaisinagar": "जैसीनगर",
    "Banda": "बंडा", "Hatta": "हटा", "Patharia": "पथरिया", "Batiyagarh": "बटियागढ़",
}


@dataclass(frozen=True)
class Address:
    house: str
    village: str
    district: str
    state: str
    pin: str

    def latin(self, style: str = "form") -> str:
        if style == "bill":
            return f"{self.house}, Vill- {self.village}, Dist- {self.district}, {self.state} - {self.pin}"
        return f"{self.house}, Village {self.village}, District {self.district}, {self.state} {self.pin}"

    def devanagari(self) -> str:
        house = self.house.replace("H.No.", "मकान नं.").replace("Ward", "वार्ड")
        return (f"{house}, ग्राम {PLACE_DEVA[self.village]}, जिला {PLACE_DEVA[self.district]}, "
                f"{STATE_DEVA[self.state]} {self.pin}")

    def with_village(self, village: str) -> Address:
        return replace(self, village=village)


def sample_address(state_name: str, rng: np.random.Generator) -> Address:
    state = STATES[state_name]
    district = state.districts[int(rng.integers(len(state.districts)))]
    village = str(rng.choice(district.villages))
    house = f"H.No. {int(rng.integers(1, 240))}, Ward {int(rng.integers(1, 15))}"
    return Address(house, village, district.name, state.name, village_pin(state.name, district.name, village))


def mismatched_address(addr: Address, rng: np.random.Generator) -> Address:
    """D11: a different village in the same district, or a different district.
    The PIN always belongs to the village shown."""
    state = STATES[addr.state]
    district = district_of(addr.state, addr.district)
    others = [v for v in district.villages if v != addr.village]
    if others and rng.random() < 0.6:
        village = str(rng.choice(others))
        return replace(addr, village=village, pin=village_pin(addr.state, addr.district, village))
    other = next(d for d in state.districts if d.name != addr.district)
    village = str(rng.choice(other.villages))
    return replace(addr, district=other.name, village=village, pin=village_pin(addr.state, other.name, village))
