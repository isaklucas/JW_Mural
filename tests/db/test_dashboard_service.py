"""SDD 19 — DashboardService sobre a "tabela de fatos" de participações.

Exercita `listar_participacoes_brutas`/`listar_publicadores_resumo` reais
(mongomock) e as agregações do serviço: filtro por ano civil/de serviço,
últimos meses, grupos, zeros, titular/ajudante, entradas sem data.
"""
import datetime

import pytest

D = datetime.date


def _h(parte, data, data_iso=None, papel=None):
    e = {"parte": parte, "data": data}
    if data_iso is not None:
        e["data_iso"] = data_iso
    if papel is not None:
        e["papel"] = papel
    return e


@pytest.fixture
def servico(db_ops):
    from services.dashboard_service import DashboardService

    db_ops.post("Alfa", batizado=True)
    db_ops.post("Bravo", batizado=True)
    db_ops.post("Carla", batizado=True, sexo="Feminino")
    db_ops.post("Davi", batizado=False)
    db_ops.update_publicador("Alfa", anciao=True)
    db_ops.update_publicador("Bravo", servo_ministerial=True)

    historicos = {
        "Alfa": [
            _h("Tesouro", "Semana 3-9 DE MARÇO de 2025"),                 # legado, 2025-03-03
            _h("Presidente", "Semana 2-8 DE MARÇO de 2026", "2026-03-02", "titular"),
            _h("Leitura Sentinela", "4 de abril de 2026"),
            _h("Salão - Áudio", "Semana 1 de Outubro de 2025"),           # 2025-10-01
            _h("Joias Espirituais", "Semana 1 de 2026"),                  # sem data
        ],
        "Bravo": [
            _h("Escola - Primeira Parte", "Semana 2-8 DE FEVEREIRO de 2026",
               "2026-02-02", "ajudante"),
            _h("Tesouro", "Semana 8-14 DE SETEMBRO de 2025"),
        ],
        "Carla": [
            _h("Escola - Primeira Parte", "Semana 2-8 DE FEVEREIRO de 2026",
               "2026-02-02", "titular"),
        ],
    }
    for nome, hist in historicos.items():
        db_ops.db.update_one({"nome": nome}, {"$set": {"historico": hist}})
    return DashboardService(db_ops)


def _f(**kw):
    from services.dashboard_service import FiltroDashboard
    kw.setdefault("hoje", D(2026, 6, 1))
    return FiltroDashboard(**kw)


def _total(linhas):
    return sum(r["total"] for r in linhas)


def test_brutas_e_resumo_do_contrato(db_ops, servico):
    linhas = db_ops.listar_participacoes_brutas()
    assert len(linhas) == 8
    tesouro = next(l for l in linhas if l["nome"] == "Alfa" and l["parte"] == "Tesouro")
    assert tesouro["data"] == D(2025, 3, 3) and tesouro["ano"] == 2025 and tesouro["mes"] == 3
    assert tesouro["papel"] == "titular" and tesouro["categoria"] == "meio_semana"
    sem = next(l for l in linhas if l["data"] is None)
    assert sem["ano"] == 2026 and sem["mes"] is None
    cats = {l["parte"]: l["categoria"] for l in linhas}
    assert cats["Leitura Sentinela"] == "final_semana"
    assert cats["Salão - Áudio"] == "salao"
    resumo = {p["nome"]: p for p in db_ops.listar_publicadores_resumo()}
    assert resumo["Alfa"]["Anciao"] is True and resumo["Davi"]["batizado"] is False


def test_ano_civil_2025_mais_2026_igual_todos_menos_sem_data(servico):
    todos = _total(servico.resumo_por_publicador(_f()))
    a2025 = _total(servico.resumo_por_publicador(_f(ano=2025)))
    a2026 = _total(servico.resumo_por_publicador(_f(ano=2026)))
    sem = len(servico.sem_data(_f()))
    assert (todos, a2025, a2026, sem) == (8, 3, 4, 1)
    assert a2025 + a2026 == todos - sem


def test_ano_de_servico_vira_em_setembro(servico):
    # set/2025–ago/2026 -> 2026: Tesouro 08/09/2025 e Áudio 01/10/2025 entram.
    assert _total(servico.resumo_por_publicador(_f(ano=2026, tipo_ano="servico"))) == 6
    assert _total(servico.resumo_por_publicador(_f(ano=2025, tipo_ano="servico"))) == 1
    assert servico.anos_disponiveis("servico") == [2026, 2025]
    assert servico.anos_disponiveis() == [2026, 2025]


def test_ultimos_meses_ignora_ano(servico):
    # hoje = 2026-06-01; 6 meses -> desde 2025-12-01
    linhas = servico.resumo_por_publicador(_f(ultimos_meses=6, ano=2025))
    assert _total(linhas) == 4


@pytest.mark.parametrize("grupo, esperados", [
    ("todos", {"Alfa", "Bravo", "Carla", "Davi"}),
    ("anciaos", {"Alfa"}),
    ("servos", {"Bravo"}),
    ("anciaos_servos", {"Alfa", "Bravo"}),
    ("publicadores", {"Davi"}),
    ("irmas", {"Carla"}),
    ("nao_batizados", {"Davi"}),
])
def test_grupos(servico, grupo, esperados):
    nomes = {r["nome"] for r in servico.resumo_por_publicador(_f(grupo=grupo))}
    assert nomes == esperados


def test_zeros_incluidos_e_excluidos(servico):
    com = {r["nome"]: r for r in servico.resumo_por_publicador(_f())}
    assert com["Davi"]["total"] == 0 and com["Davi"]["ultima_data"] is None
    assert com["Davi"]["semanas_desde_ultima"] is None
    sem = {r["nome"] for r in servico.resumo_por_publicador(_f(incluir_zeros=False))}
    assert "Davi" not in sem
    assert {r["nome"] for r in servico.tabela_salao(_f())} == {"Alfa", "Bravo", "Carla", "Davi"}
    assert {r["nome"] for r in servico.tabela_salao(_f(incluir_zeros=False))} == {"Alfa"}


def test_resumo_privilegio_e_ultima(servico):
    r = {x["nome"]: x for x in servico.resumo_por_publicador(_f())}
    assert r["Alfa"]["privilegio"] == "Ancião"
    assert r["Bravo"]["privilegio"] == "Servo Ministerial"
    assert r["Carla"]["privilegio"] == "Irmã"
    assert r["Davi"]["privilegio"] == "Publicador"
    # Sem período ativo, a entrada sem data também conta (Joias).
    assert (r["Alfa"]["meio_semana"], r["Alfa"]["final_semana"], r["Alfa"]["salao"]) == (3, 1, 1)
    # Última participação no programa (salão não conta): 04/04/2026.
    assert r["Alfa"]["ultima_data"] == D(2026, 4, 4)
    assert r["Alfa"]["semanas_desde_ultima"] == (D(2026, 6, 1) - D(2026, 4, 4)).days // 7
    assert servico.resumo_por_publicador(_f())[0]["nome"] == "Alfa"  # total desc


def test_matriz_titular_e_ajudante(servico):
    m = servico.matriz_meio_semana(_f(ano=2026))
    assert m["partes"][:2] == ["Presidente", "Oração Inicial"]
    linhas = {l["nome"]: l for l in m["linhas"]}
    escola = "Escola - Primeira Parte"
    assert linhas["Bravo"]["por_parte"][escola] == {"titular": 0, "ajudante": 1}
    assert linhas["Carla"]["por_parte"][escola] == {"titular": 1, "ajudante": 0}
    assert linhas["Alfa"]["total"] == 1  # só Presidente em 2026 (Joias sem data fica fora)


def test_filtro_de_parte_so_na_matriz(servico):
    r = {x["nome"]: x for x in servico.resumo_por_publicador(_f(parte="Tesouro"))}
    assert r["Alfa"]["meio_semana"] == 3  # resumo ignora o filtro de parte
    m = servico.matriz_meio_semana(_f(parte="Tesouro"))
    assert m["partes"] == ["Tesouro"]
    assert {l["nome"]: l["total"] for l in m["linhas"]}["Alfa"] == 1
    sem_oracoes = servico.matriz_meio_semana(_f(parte="__EXCLUIR_ORACOES__"))
    assert "Oração Inicial" not in sem_oracoes["partes"]


def test_tabelas_final_semana_e_salao(servico):
    fds = {r["nome"]: r for r in servico.tabela_final_semana(_f())}
    assert fds["Alfa"] == {"nome": "Alfa", "privilegio": "Ancião",
                           "leitura_sentinela": 1, "presidente": 0, "total": 1}
    salao = {r["nome"]: r for r in servico.tabela_salao(_f(ano=2026))}
    assert salao["Alfa"]["total"] == 0  # o Áudio foi em 2025


def test_visao_geral(servico):
    v = servico.visao_geral(_f(ano=2026), semanas_parado=8)
    assert v["reunioes_meio_semana"] == 2       # 02/02 e 02/03
    assert v["reunioes_final_semana"] == 1
    assert v["partes_designadas"] == 4
    assert v["publicadores_participaram"] == 3
    assert v["total_publicadores"] == 4
    parados = {p["nome"] for p in v["parados"]}  # "há MAIS de 8 semanas"; Alfa está em 8
    assert "Davi" in parados and "Bravo" in parados and "Alfa" not in parados
    assert [(m["ano"], m["mes"]) for m in v["por_mes"]] == [(2026, 2), (2026, 3), (2026, 4)]


def test_busca_sem_acento_e_historico_publicador(servico):
    assert [r["nome"] for r in servico.resumo_por_publicador(_f(busca="CÁR"))] == ["Carla"]
    hist = servico.historico_publicador("Alfa", _f())
    assert hist[0]["data"] == D(2026, 4, 4) and hist[-1]["data"] is None
    assert len(servico.historico_publicador("Alfa", _f(ano=2025))) == 2


def test_sem_data_respeita_grupo(servico):
    assert len(servico.sem_data(_f(grupo="anciaos"))) == 1
    assert servico.sem_data(_f(grupo="irmas")) == []


def test_nomes_fora_do_cadastro_nao_aparecem():
    from services.dashboard_service import DashboardService

    class Falso:
        def listar_publicadores_resumo(self):
            return [{"nome": "Alfa", "Anciao": False, "Servo_Ministerial": False,
                     "sexo": "Masculino", "batizado": True}]

        def listar_participacoes_brutas(self):
            linha = {"parte": "Tesouro", "categoria": "meio_semana", "data_texto": "",
                     "data": D(2026, 1, 5), "ano": 2026, "mes": 1, "papel": "titular"}
            return [{**linha, "nome": "Alfa"}, {**linha, "nome": "Fantasma"}]

    s = DashboardService(Falso())
    assert [r["nome"] for r in s.resumo_por_publicador(_f())] == ["Alfa"]
    assert s.visao_geral(_f())["partes_designadas"] == 1


def test_escritas_novas_gravam_data_iso_e_papel(db_ops, seed):
    seed(["Alfa", "Bravo"])
    db_ops.update_parte("Alfa / Bravo", "Escola - Primeira Parte", "Semana 5-11 DE JANEIRO de 2027")
    hist_a = db_ops.buscar_historico_publicador("Alfa")
    hist_b = db_ops.buscar_historico_publicador("Bravo")
    # Ano já presente na semana: não cola o ano atual de novo.
    assert hist_a[0]["data"] == "Semana 5-11 DE JANEIRO de 2027"
    assert hist_a[0]["data_iso"] == "2027-01-05" and hist_a[0]["papel"] == "titular"
    assert hist_b[0]["papel"] == "ajudante"


def test_salvar_reuniao_grava_papel_e_gerado_em(db_ops, seed):
    seed(["Alfa", "Bravo"])
    nada = "não possui"
    db_ops.salvar_reuniao({
        "ano": 2026, "semana": "2-8 DE MARÇO", "data_reuniao": "2026-03-02",
        "gerado_em": "2026-02-20T10:00:00",
        "presidente": "Alfa", "oracao_inicial": nada, "tesouro": nada,
        "joias_espirituais": nada, "leitura_biblia": nada,
        "escola": {"primeira_parte": "Alfa / Bravo", "segunda_parte": nada,
                   "terceira_parte": nada, "quarta_parte": nada},
        "nossa_vida_crista": {"primeira_parte": nada, "segunda_parte": nada},
        "estudo_congregacao": nada, "oracao_final": nada,
    })
    b = db_ops.buscar_historico_publicador("Bravo")
    assert b == [{"parte": "Escola - Primeira Parte", "data": "Semana 2-8 DE MARÇO de 2026",
                  "data_iso": "2026-03-02", "papel": "ajudante"}]
    assert db_ops.buscar_reuniao(2026, "2-8 DE MARÇO")["gerado_em"] == "2026-02-20T10:00:00"

    # Reatribuir preserva data_iso/papel no destino.
    db_ops.post("Charlie", batizado=True)
    db_ops.reatribuir_participacao("Bravo", "Charlie", "Escola - Primeira Parte",
                                   "Semana 2-8 DE MARÇO de 2026")
    c = db_ops.buscar_historico_publicador("Charlie")
    assert c[0]["papel"] == "ajudante" and c[0]["data_iso"] == "2026-03-02"
