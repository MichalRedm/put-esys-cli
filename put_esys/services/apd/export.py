from typing import List

from put_esys.models.apd import APDTopicDetails


def format_topics_markdown(topics: List[APDTopicDetails]) -> str:
    """
    Format a list of detailed thesis topics into clean Markdown.
    """
    lines = ["# Tematy Prac Dyplomowych (USOS APD)", ""]
    lines.append(f"*Łączna liczba tematów: {len(topics)}*")
    lines.append("")

    for idx, t in enumerate(topics, start=1):
        lines.append(f"## {idx}. {t.title}")
        lines.append("")
        lines.append(f"- **ID:** `{t.id}`")
        lines.append(f"- **Link:** [{t.url}]({t.url})")
        lines.append(f"- **Typ pracy:** {t.thesis_type or '-'}")
        lines.append(f"- **Kierunki studiów:** {t.study_fields or '-'}")
        lines.append(f"- **Status:** {t.status or '-'}")
        lines.append(f"- **Preferowany język:** {t.preferred_language or '-'}")
        lines.append(f"- **Osoba zgłaszająca:** {t.proposer or '-'}")
        lines.append(f"- **Przewidywany opiekun:** {t.supervisor or '-'}")
        lines.append(f"- **Jednostka organizacyjna:** {t.department or '-'}")
        lines.append(f"- **Maksymalna liczba autorów:** {t.max_authors or '-'}")
        if t.organizational_info:
            lines.append(f"- **Informacje organizacyjne:** {t.organizational_info}")
        lines.append("")
        if t.description:
            lines.append("### Opis tematu")
            lines.append("")
            lines.append(t.description)
            lines.append("")
        lines.append("---")
        lines.append("")

    return "\n".join(lines)
