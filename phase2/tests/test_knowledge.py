import itertools

import pytest

from backend.knowledge import FUNDS, TIERS, KnowledgeBase, parse_topic
from tests.fakes import KNOWLEDGE_DIR


@pytest.fixture(scope="module")
def knowledge():
    return KnowledgeBase.load(KNOWLEDGE_DIR)


def test_all_files_are_parsed(knowledge):
    assert len(knowledge.topics) == 6
    assert len(knowledge.records) == 6 * 6 * 9


def test_every_service_has_all_nine_combinations(knowledge):
    for topic in knowledge.topics:
        services = {r.service for r in topic.records}
        assert len(services) == 6
        for service in services:
            combos = {(r.fund, r.tier) for r in topic.records if r.service == service}
            assert combos == set(itertools.product(FUNDS, TIERS))


def test_a_known_value(knowledge):
    benefit = next(r.benefit for r in knowledge.records
                   if (r.service, r.fund, r.tier) == ("משקפי ראייה", "מאוחדת", "כסף"))
    assert benefit == "45% הנחה עד 800 ₪, החלפה כל 3 שנים"


@pytest.mark.parametrize("fund", FUNDS)
def test_context_holds_only_the_users_fund(knowledge, fund):
    context = knowledge.context(fund)
    for topic in knowledge.topics:
        assert topic.phones[fund] in context and topic.details[fund] in context
        for other in set(FUNDS) - {fund}:
            assert topic.phones[other] not in context
            assert topic.details[other] not in context
    for other in set(FUNDS) - {fund}:
        assert other not in context
    domains = {"מכבי": "maccabi4u", "מאוחדת": "meuhedet", "כללית": "clalit"}
    assert [name for name in domains.values() if name in context] == [domains[fund]]
    own = [r for r in knowledge.records if r.fund == fund]
    assert all(f"{r.tier}: {r.benefit}" in context for r in own)


def test_trailing_citations_are_dropped(knowledge):
    assert all("Citations" not in knowledge.context(fund) and "amazonaws" not in knowledge.context(fund)
               for fund in FUNDS)


def test_a_malformed_document_is_rejected():
    with pytest.raises(ValueError):
        parse_topic("<h2>x</h2><p>y</p>")
