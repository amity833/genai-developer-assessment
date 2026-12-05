"""Knowledge base: HTML files -> records -> prompt context for one health fund."""
from dataclasses import dataclass
from pathlib import Path

from bs4 import BeautifulSoup

FUNDS = ("מכבי", "מאוחדת", "כללית")
TIERS = ("זהב", "כסף", "ארד")
TRAILING_NOISE = "Citations:"


@dataclass(frozen=True)
class Record:
    topic: str
    service: str
    fund: str
    tier: str
    benefit: str


@dataclass(frozen=True)
class Topic:
    title: str
    intro: str
    bullets: tuple[str, ...]
    records: tuple[Record, ...]
    phones_title: str
    phones: dict[str, str]
    details: dict[str, str]


def _clean(text: str) -> str:
    return " ".join(text.split())


def _parse_cell(cell) -> dict[str, str]:
    """Split a table cell of the form '<strong>tier:</strong> benefit<br>...' by tier."""
    benefits = {}
    for label in cell.find_all("strong"):
        tier = _clean(label.get_text()).rstrip(":")
        parts = []
        for sibling in label.next_siblings:
            if getattr(sibling, "name", None) in ("br", "strong"):
                break
            parts.append(sibling.get_text() if hasattr(sibling, "get_text") else str(sibling))
        benefits[tier] = _clean("".join(parts))
    return benefits


def _by_fund(items, source: str) -> dict[str, str]:
    """Map list items that start with 'fund:' to the rest of their text."""
    result = {}
    for item in items:
        lines = [_clean(line) for line in item.get_text("\n").split("\n")]
        text = _clean(" ".join(lines))
        fund, _, rest = text.partition(":")
        if fund not in FUNDS:
            raise ValueError(f"{source}: unexpected list item without a fund name")
        links = [a["href"] for a in item.find_all("a", href=True)]
        rest = rest.strip()
        # Keep the real link target even if the visible text differs.
        for link in links:
            if link not in rest:
                rest = f"{rest} {link}"
        result[fund] = rest
    if set(result) != set(FUNDS):
        raise ValueError(f"{source}: expected one list item per fund")
    return result


def parse_topic(html: str, source: str = "document") -> Topic:
    soup = BeautifulSoup(html.split(TRAILING_NOISE)[0], "html.parser")
    title, table = soup.find("h2"), soup.find("table")
    if not title or not table:
        raise ValueError(f"{source}: missing title or table")

    # Only the first paragraph is kept: the second one names all three funds.
    intro = soup.find("p")
    lists = soup.find_all("ul")
    if not intro or len(lists) != 3:
        raise ValueError(f"{source}: unexpected document structure")
    bullet_list, phone_list, detail_list = lists
    headings = soup.find_all("h3")

    rows = table.find_all("tr")
    header = [_clean(th.get_text()) for th in rows[0].find_all("th")][1:]
    if sorted(header) != sorted(FUNDS):
        raise ValueError(f"{source}: unexpected table header")

    topic_name = _clean(title.get_text())
    records = []
    for row in rows[1:]:
        cells = row.find_all("td")
        if len(cells) != len(header) + 1:
            raise ValueError(f"{source}: unexpected number of cells in a row")
        service = _clean(cells[0].get_text())
        for fund, cell in zip(header, cells[1:]):
            benefits = _parse_cell(cell)
            if set(benefits) != set(TIERS) or not all(benefits.values()):
                raise ValueError(f"{source}: service '{service}' is missing a tier for {fund}")
            records.extend(Record(topic_name, service, fund, tier, benefits[tier]) for tier in TIERS)

    return Topic(
        title=topic_name,
        intro=_clean(intro.get_text()),
        bullets=tuple(_clean(li.get_text()) for li in bullet_list.find_all("li")),
        records=tuple(records),
        phones_title=_clean(headings[0].get_text()).rstrip(":") if headings else "טלפון",
        phones=_by_fund(phone_list.find_all("li"), source),
        details=_by_fund(detail_list.find_all("li"), source),
    )


class KnowledgeBase:
    """Read-only after loading, so it is safe to share between requests."""

    def __init__(self, topics: list[Topic]):
        if not topics:
            raise ValueError("The knowledge base is empty")
        self.topics = tuple(topics)
        self._contexts = {fund: self._build_context(fund) for fund in FUNDS}

    @classmethod
    def load(cls, directory: Path) -> "KnowledgeBase":
        files = sorted(Path(directory).glob("*.html"))
        if not files:
            raise ValueError(f"No HTML files found in {directory}")
        return cls([parse_topic(path.read_text(encoding="utf-8"), path.name) for path in files])

    @property
    def records(self) -> list[Record]:
        return [record for topic in self.topics for record in topic.records]

    def context(self, fund: str) -> str:
        """All topics and all tiers of one fund. The user's question is never used to filter."""
        return self._contexts[fund]

    def _build_context(self, fund: str) -> str:
        sections = [f"# קופת חולים: {fund}"]
        for topic in self.topics:
            lines = [f"## {topic.title}", topic.intro, ""]
            lines.extend(f"- {bullet}" for bullet in topic.bullets)
            service = None
            for record in topic.records:
                if record.fund != fund:
                    continue
                if record.service != service:
                    service = record.service
                    lines.extend(["", f"### {service}"])
                lines.append(f"- {record.tier}: {record.benefit}")
            lines.extend(["", f"{topic.phones_title}: {topic.phones[fund]}",
                          f"לפרטים נוספים: {topic.details[fund]}"])
            sections.append("\n".join(lines))
        return "\n\n".join(sections)
