import pytest

from consorcio_agent.grounding import made_up

FULL = {"customerName": "Ana Teste", "credit": 80000, "months": 60, "adminFeePercent": 15}


@pytest.mark.parametrize(
    "text",
    [
        "Registre para Ana Teste: 80 mil reais em 60 meses, taxa de 15%",
        "ANA TESTE quer R$ 80.000,00 em 5 anos com 15% de taxa",
        "cliente ana teste, R$ 80000, 60x, 15,0 %",
    ],
)
def test_values_the_person_wrote_pass(text):
    assert made_up(FULL, text) == []


def test_finds_each_invented_value():
    assert made_up(FULL, "Quero 80 mil em 60 meses") == ["o nome do cliente", "a taxa de administração"]
    assert made_up(FULL, "Ana Teste quer 80 mil com 15%") == ["o prazo em meses"]
    assert made_up({**FULL, "reserveFundPercent": 2}, "Ana Teste, 80 mil, 60 meses, 15%") == ["o fundo de reserva"]


def test_zero_reserve_fund_is_the_default_and_passes():
    assert made_up({**FULL, "reserveFundPercent": 0}, "Ana Teste, 80 mil, 60 meses, 15%") == []


def test_part_of_a_name_or_number_is_not_enough():
    assert made_up({"customerName": "Ana"}, "Quero falar com a Mariana") == ["o nome do cliente"]
    assert made_up({"adminFeePercent": 15}, "crédito de 150 mil") == ["a taxa de administração"]


def test_decimals_and_amounts_in_words():
    assert made_up({"credit": 35500, "adminFeePercent": 13.5}, "R$ 35.500 com 13,5%") == []
    assert made_up({"credit": 1500000}, "1,5 milhão") == []
    assert made_up({"credit": 500000}, "meio milhão de reais") == []


def test_ignores_other_tools_arguments():
    assert made_up({"question": "Posso usar FGTS?", "id": 7}, "oi") == []
