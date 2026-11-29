"""Ano e data_reuniao do meio de semana vêm da semana raspada, não de now() (SDD 19, 1.3/1.4)."""
import datetime

import pytest

from process import semana_meio
from process.s140 import s140
from util.datas import parse_data_historico

D = datetime.date


def test_referencia_da_url():
    assert semana_meio.referencia_da_url("https://wol.jw.org/pt/wol/meetings/r5/lp-t/2027/1") == (2027, 1)
    assert semana_meio.referencia_da_url("https://wol.jw.org/pt/wol/meetings/r5/lp-t/2026/10/") == (2026, 10)
    assert semana_meio.referencia_da_url("https://wol.jw.org/pt/wol/meetings") is None
    assert semana_meio.referencia_da_url("") is None


def test_segunda_da_semana_iso_e_estouro_de_ano():
    assert semana_meio.segunda_da_semana_iso(2026, 10) == D(2026, 3, 2)
    assert semana_meio.segunda_da_semana_iso(2026, 1) == D(2025, 12, 29)  # semana ISO 1/2026
    assert semana_meio.segunda_da_semana_iso(2027, 1) == D(2027, 1, 4)
    # 2026 tem 53 semanas ISO: 2026/53 + 1 = 1ª semana de 2027
    assert semana_meio.segunda_da_semana_iso(2026, 53, 1) == D(2027, 1, 4)


@pytest.mark.parametrize("rotulo, referencia, esperado", [
    ("2-8 DE MARÇO", D(2026, 3, 2), D(2026, 3, 2)),
    # programa de janeiro/2027 gerado em dezembro/2026
    ("29 DE DEZEMBRO–4 DE JANEIRO", D(2026, 12, 28), D(2026, 12, 29)),
    ("5-11 DE JANEIRO", D(2027, 1, 4), D(2027, 1, 5)),
    # caso real: URL .../lp-t/2026/1 (segunda 2025-12-29) -> semana começa no ano anterior
    ("29 DE DEZEMBRO–4 DE JANEIRO", semana_meio.segunda_da_semana_iso(2026, 1), D(2025, 12, 29)),
    # sem a URL, referência = hoje (dezembro): janeiro vai para o ano seguinte
    ("5-11 DE JANEIRO", D(2026, 12, 10), D(2027, 1, 5)),
    # e semanas de dezembro geradas em janeiro ficam no ano anterior
    ("15-21 DE DEZEMBRO", D(2027, 1, 3), D(2026, 12, 15)),
])
def test_data_inicio_semana(rotulo, referencia, esperado):
    assert semana_meio.data_inicio_semana(rotulo, referencia) == esperado


def test_rotulo_ilegivel_cai_na_referencia():
    assert semana_meio.data_inicio_semana("???", D(2026, 3, 2)) == D(2026, 3, 2)


def test_campos_data_reuniao_usa_data_inicio_e_nao_now():
    agora = datetime.datetime(2026, 12, 15, 10, 30)
    campos = semana_meio.campos_data_reuniao(
        {'semana': '29 DE DEZEMBRO–4 DE JANEIRO', 'data_inicio': '2026-12-29'}, agora)
    assert campos == {'ano': 2026, 'data_reuniao': '2026-12-29', 'gerado_em': agora.isoformat()}

    campos = semana_meio.campos_data_reuniao(
        {'semana': '5-11 DE JANEIRO', 'data_inicio': '2027-01-05'}, agora)
    assert campos['ano'] == 2027  # antes: now().year == 2026
    assert campos['data_reuniao'] == '2027-01-05'


def test_campos_data_reuniao_sem_data_inicio_deduz_do_rotulo():
    agora = datetime.datetime(2026, 12, 15)
    campos = semana_meio.campos_data_reuniao({'semana': '5-11 DE JANEIRO'}, agora)
    assert (campos['ano'], campos['data_reuniao']) == (2027, '2027-01-05')


def test_chave_do_historico_volta_para_a_mesma_data():
    """`_atualizar_historico_publicadores` grava "Semana {semana} de {ano}"; com o ano
    do 1º dia, parse_data_historico recupera exatamente o início da semana."""
    for rotulo, inicio in [("29 DE DEZEMBRO–4 DE JANEIRO", "2026-12-29"), ("5-11 DE JANEIRO", "2027-01-05")]:
        campos = semana_meio.campos_data_reuniao({'semana': rotulo, 'data_inicio': inicio})
        chave = f"Semana {rotulo} de {campos['ano']}"
        assert parse_data_historico(chave).isoformat() == inicio


class _SoupSemSemana:
    def find(self, *a, **k):
        return None


def test_extrair_partes_ignora_soup_sem_semana_com_datas_referencia():
    assert s140.extrair_partes([_SoupSemSemana()], None, [D(2026, 3, 2)]) == []


def test_salvar_imediatamente_grava_ano_e_data_da_semana(monkeypatch, fake_db):
    fake_db.pool = [f"Irmao {i:02d}" for i in range(25)]
    fake_db.ajudantes = [f"Ajudante {i:02d}" for i in range(6)]
    fake_db.reunioes_salvas = []
    monkeypatch.setattr("process.s140.db_ops", fake_db)
    semanas = [
        {'semana': '29 DE DEZEMBRO–4 DE JANEIRO', 'data_inicio': '2026-12-29',
         'estudoDiscurso': 'Explique', 'escola4': 'Faça', 'nvcP2': 'Estudo'},
        {'semana': '5-11 DE JANEIRO', 'data_inicio': '2027-01-05',
         'estudoDiscurso': 'Explique', 'escola4': 'Faça', 'nvcP2': 'Estudo'},
    ]
    s140.selecionar_publicadores_automaticamente(semanas, salvar_imediatamente=True)

    salvos = fake_db.reunioes_salvas
    assert [(r['ano'], r['data_reuniao']) for r in salvos] == [(2026, '2026-12-29'), (2027, '2027-01-05')]
    assert all('gerado_em' in r for r in salvos)


BASE = "https://wol.jw.org/pt/wol/meetings/r5/lp-t"


def test_semanas_da_url_ano_com_53_semanas_iso():
    # 2026 tem 53 semanas ISO: 2026/52 -> 2026/53 -> 2027/1
    semanas = semana_meio.semanas_da_url(f"{BASE}/2026/52", 3)
    assert [u for u, _ in semanas] == [f"{BASE}/2026/52", f"{BASE}/2026/53", f"{BASE}/2027/1"]
    assert [s for _, s in semanas] == [D(2026, 12, 21), D(2026, 12, 28), D(2027, 1, 4)]


def test_semanas_da_url_ano_com_52_semanas_iso():
    # 2025 tem 52 semanas ISO: 2025/51 -> 2025/52 -> 2026/1
    semanas = semana_meio.semanas_da_url(f"{BASE}/2025/51", 3)
    assert [u for u, _ in semanas] == [f"{BASE}/2025/51", f"{BASE}/2025/52", f"{BASE}/2026/1"]
    assert [s for _, s in semanas] == [D(2025, 12, 15), D(2025, 12, 22), D(2025, 12, 29)]


def test_semanas_da_url_invalida():
    assert semana_meio.semanas_da_url(f"{BASE}/abc", 2) is None


def test_buscar_soup_vira_o_ano_iso(monkeypatch):
    pedidas = []

    def busca_url(url):
        pedidas.append(url)
        return "/link"

    monkeypatch.setattr("process.s140.webscrapper.webscrapper.executarBuscaURL", busca_url)
    monkeypatch.setattr("process.s140.webscrapper.webscrapper.executar", lambda url: object())
    soups = s140.buscarSoupDasSemnas(f"{BASE}/2026/53", 2)
    assert len(soups) == 2
    assert pedidas == [f"{BASE}/2026/53", f"{BASE}/2027/1"]
