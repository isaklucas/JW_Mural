"""util.datas: todos os formatos de `historico[].data` (SDD 19, tabela 1.2)."""
import datetime

import pytest

from util.datas import ano_do_texto, ano_servico, data_iso, intervalo_ano, parse_data_historico

D = datetime.date


@pytest.mark.parametrize("texto, esperado", [
    ("Semana 2-8 DE MARÇO de 2026", D(2026, 3, 2)),            # meio de semana
    ("Semana 2–8 de março de 2026", D(2026, 3, 2)),            # en-dash, minúsculo
    ("29 DE DEZEMBRO–4 DE JANEIRO de 2026", D(2026, 12, 29)),  # período vira o ano
    ("Semana 24 DE FEVEREIRO–2 DE MARÇO de 2025", D(2025, 2, 24)),
    ("7 de novembro de 2026", D(2026, 11, 7)),                 # Minutas
    ("Semana 1 de Março de 2026", D(2026, 3, 1)),              # fallback semana N
    ("Semana 3 de Março de 2026", D(2026, 3, 15)),
    ("Semana 1 de Marco de 2026", D(2026, 3, 1)),              # sem cedilha
    ("2026-03-02", D(2026, 3, 2)),                             # ISO
    ("08/08/2026", D(2026, 8, 8)),                             # salão dd/mm/aaaa
    ("5/9/2026", D(2026, 9, 5)),
])
def test_formatos_conhecidos(texto, esperado):
    assert parse_data_historico(texto) == esperado


@pytest.mark.parametrize("texto", ["", None, "Semana 1 de 2026", "Semana 1", "lixo", "31 de fevereiro de 2026"])
def test_sem_data_reconhecivel(texto):
    assert parse_data_historico(texto) is None


def test_ano_padrao_quando_texto_nao_tem_ano():
    assert parse_data_historico("2-8 de março", ano_padrao=2025) == D(2025, 3, 2)


def test_ano_do_texto():
    assert ano_do_texto("Semana 1 de 2026") == 2026
    assert ano_do_texto("Semana 1") is None


def test_data_iso():
    assert data_iso("7 de novembro de 2026") == "2026-11-07"
    assert data_iso("lixo") is None


def test_ano_servico_vira_em_setembro():
    assert ano_servico(D(2025, 8, 31)) == 2025
    assert ano_servico(D(2025, 9, 1)) == 2026
    assert ano_servico(D(2026, 8, 31)) == 2026


def test_intervalo_ano():
    assert intervalo_ano(2026) == (D(2026, 1, 1), D(2026, 12, 31))
    assert intervalo_ano(2026, "servico") == (D(2025, 9, 1), D(2026, 8, 31))
