import pytest

from consorcio_agent.citations import articles, unsupported

FOUND = '[{"source":"Resolução","article":"13","content":"Art. 13. É admitida... observado o art. 47."}]'


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("conforme o artigo 13 da Resolução", {"13"}),
        ("(art. 25-B, § 3º)", {"25-B"}),
        ("arts. 13 e 14", {"13", "14"}),
        ("**Artigo 9º**", {"9"}),
        ("artigos 13, 14 e 16", {"13", "14", "16"}),
        ("prazo de 60 meses e parte de 13%", set()),
    ],
)
def test_reads_cited_articles(text, expected):
    assert articles(text) == expected


def test_cited_article_must_come_from_a_search():
    assert unsupported("Segundo o art. 13, sim.", [FOUND]) == []
    assert unsupported("Segundo o art. 47, sim.", [FOUND]) == []
    assert unsupported("Segundo o art. 16, não.", [FOUND]) == ["artigo 16"]


def test_law_cited_without_any_search():
    # What the agent answered in the second measurement.
    text = "De acordo com o artigo 16 da Lei 11.795/2008, o prazo máximo é de 96 meses."
    assert unsupported(text, []) == ["artigo 16", "lei ou resolução"]
    assert unsupported("O prazo é maior do que o permitido pela legislação vigente.", []) == ["lei ou resolução"]
    # What it answered in the third measurement, with no law named.
    text = "De acordo com as regras do consórcio, a taxa de administração não pode exceder 20%."
    assert unsupported(text, []) == ["lei ou resolução"]
    # The simulator's own limit is not a legal one.
    assert unsupported("O prazo (400 meses) está fora do intervalo permitido (1 a 300 meses).", []) == []
    assert unsupported("Você gostaria de esclarecer alguma regra?", []) == []
    assert unsupported("A parcela é R$ 1.533,33.", []) == []
