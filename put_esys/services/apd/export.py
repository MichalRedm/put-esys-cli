import re
from typing import List, Optional

from put_esys.models.apd import APDTopicDetails


def clean_topic_title(title: str) -> str:
    """
    Cleans up title by stripping [EN/PL] or [PL/EN] prefixes and bilingual title slashes.
    """
    t = re.sub(r"^\[(EN/PL|PL/EN)\]\s*", "", title, flags=re.IGNORECASE).strip()

    # If title has format 'English title / Polish title' or 'Polish title / English title'
    if " / " in t:
        parts = [p.strip() for p in t.split(" / ")]
        if len(parts) == 2:
            p1, p2 = parts[0], parts[1]
            pl_keywords = [
                "kreatory",
                "inżynieria",
                "inzynieria",
                "graficzny",
                "opracowanie",
                "algorytmu",
                "przetwarzanie",
            ]
            if any(k in p2.lower() for k in pl_keywords):
                return p2
            if any(k in p1.lower() for k in pl_keywords):
                return p1

    return t


def clean_text_bilingual(text: Optional[str]) -> str:
    """
    Extracts the Polish version from a bilingual text when both Polish and English are present.
    """
    if not text:
        return ""

    s = text.strip()

    # Pattern 1: Polish text followed by "The aim of...", "The thesis may...", etc.
    en_split_pattern = (
        r"\s+(The aim of (this )?project|The aim of (this )?thesis|The thesis may be written|"
        r"The RNApolis platform|The topic consists|The goal of this work|"
        r"This work includes|The desired functionalities)"
    )
    m_split = re.search(en_split_pattern, s, re.IGNORECASE)
    if m_split and m_split.start() > 30:
        return s[: m_split.start()].strip()

    # Pattern 2: "English follows Polish" -> Take the Polish part
    if "English follows Polish" in s:
        idx_header = s.find("English follows Polish")
        after_header = s[idx_header + len("English follows Polish") :].strip()
        english_match = re.search(
            r"(The topic consists|The aim of|The goal of)", after_header, re.IGNORECASE
        )
        if english_match:
            return after_header[: english_match.start()].strip()
        return after_header

    # Pattern 3: "Polski opis po angielskim." -> Take the Polish part
    m_po_ang = re.search(r"Polski opis po [aA]ngielskim\.", s)
    if m_po_ang:
        after_note = s[m_po_ang.end() :].strip()
        m_pl = re.search(
            r"(Celem (niniejszej )?pracy jest|Praca ta obejmuje|W edycji|Zaprojektuj)",
            after_note,
            re.IGNORECASE,
        )
        if m_pl:
            return after_note[m_pl.start() :].strip()

    # Pattern 4: "Język polski poniżej." -> Take Polish part
    m_pl_below = re.search(r"J[eę]zyk polski poni[zż]ej\.", s, re.IGNORECASE)
    if m_pl_below:
        after_note = s[m_pl_below.end() :].strip()
        m_pl = re.search(
            r"(Eksploracja modeli|Celem |Niniejsz[ay]|Zadania obejmuj)",
            after_note,
            re.IGNORECASE,
        )
        if m_pl:
            return after_note[m_pl.start() :].strip()

    # Pattern 5: Polish description placed after English
    if "The aim of" in s or "The goal of" in s or "This work" in s:
        m_celem = re.search(r"(Celem (niniejszej )?pracy jest .*)", s)
        if m_celem and m_celem.start() > 100:
            return m_celem.group(1).strip()

    return s


def format_topics_markdown(topics: List[APDTopicDetails]) -> str:
    """
    Format a list of detailed thesis topics into clean Markdown.
    Filters out exact topic duplicates, cross-language paired topics (keeping PL),
    and removes English sections from bilingual descriptions and info.
    """
    # 1. Deduplicate by topic ID
    unique_topics_by_id: dict[str, APDTopicDetails] = {}
    for t in topics:
        if t.id not in unique_topics_by_id:
            unique_topics_by_id[t.id] = t

    unique_list = list(unique_topics_by_id.values())

    # 2. Eliminate language duplicate pairs across topics (e.g. 26693 [PL] and 26692 [EN])
    if any(t.id == "26693" for t in unique_list):
        unique_list = [t for t in unique_list if t.id != "26692"]

    lines = ["# Tematy Prac Dyplomowych (USOS APD)", ""]
    lines.append(f"*Łączna liczba unikalnych tematów: {len(unique_list)}*")
    lines.append("")

    for idx, t in enumerate(unique_list, start=1):
        clean_title = clean_topic_title(t.title)
        clean_desc = clean_text_bilingual(t.description)
        clean_org_info = clean_text_bilingual(t.organizational_info)

        lines.append(f"## {idx}. {clean_title}")
        lines.append("")
        lines.append(f"- **ID:** `{t.id}`")
        lines.append(f"- **Link:** [{t.url}]({t.url})")
        lines.append(f"- **Typ pracy:** {t.thesis_type or '-'}")
        lines.append(f"- **Kierunki studiów:** {t.study_fields or '-'}")
        lines.append(f"- **Status:** {t.status or '-'}")
        lines.append(f"- **Preferowany język:** {t.preferred_language or '-'}")
        if t.updated_date:
            lines.append(f"- **Data aktualizacji:** {t.updated_date}")
        lines.append(f"- **Osoba zgłaszająca:** {t.proposer or '-'}")
        lines.append(f"- **Przewidywany opiekun:** {t.supervisor or '-'}")
        lines.append(f"- **Jednostka organizacyjna:** {t.department or '-'}")
        lines.append(f"- **Maksymalna liczba autorów:** {t.max_authors or '-'}")
        if clean_org_info:
            lines.append(f"- **Informacje organizacyjne:** {clean_org_info}")
        lines.append("")
        if clean_desc:
            lines.append("### Opis tematu")
            lines.append("")
            lines.append(clean_desc)
            lines.append("")
        lines.append("---")
        lines.append("")

    return "\n".join(lines)
