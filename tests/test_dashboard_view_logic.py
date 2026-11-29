"""Lógica pura da tela de Dashboards (SDD 19) — sem Tk, sem banco."""
import csv
import datetime

from views import dashboard_logic as dl

GRUPOS = [("todos", "Todos"), ("anciaos", "Anciãos"), ("servos", "Servos Ministeriais")]


# --- Filtros ---------------------------------------------------------------

def test_opcoes_periodo_civil():
    opcoes = dl.opcoes_periodo([2025, 2026, 2025], "civil")
    rotulos = [r for r, _ in opcoes]
    assert rotulos == ["Todo o período", "2026", "2025",
                       "Últimos 3 meses", "Últimos 6 meses", "Últimos 12 meses"]
    assert dict(opcoes)["2026"] == {"ano": 2026, "ultimos_meses": None}
    assert dict(opcoes)["Últimos 6 meses"] == {"ano": None, "ultimos_meses": 6}


def test_opcoes_periodo_servico_rotula_2025_26():
    opcoes = dl.opcoes_periodo([2026], "servico")
    assert ("2025/26", {"ano": 2026, "ultimos_meses": None}) in opcoes


def test_rotulo_equivalente_mantem_ano_ao_trocar_tipo():
    civil = dl.opcoes_periodo([2026, 2025], "civil")
    servico = dl.opcoes_periodo([2026], "servico")
    assert dl.rotulo_equivalente("2026", civil, servico) == "2025/26"
    assert dl.rotulo_equivalente("2025", civil, servico) == dl.PERIODO_TODOS
    assert dl.rotulo_equivalente("Últimos 3 meses", civil, servico) == "Últimos 3 meses"


def test_parte_para_filtro():
    assert dl.parte_para_filtro("Todas as Partes") is None
    assert dl.parte_para_filtro(None) is None
    assert dl.parte_para_filtro("Todas as Partes Menos Oração") == "__EXCLUIR_ORACOES__"
    assert dl.parte_para_filtro("Tesouro") == "Tesouro"


def test_montar_kwargs_filtro_completo():
    opcoes = dl.opcoes_periodo([2026], "civil")
    kw = dl.montar_kwargs_filtro(
        "2026", dl.tipo_ano_por_rotulo("Ano civil"),
        dl.grupo_por_rotulo("Anciãos", GRUPOS),
        opcoes=opcoes, incluir_zeros=False, busca="  joão ", parte="Tesouro")
    assert kw == {"ano": 2026, "tipo_ano": "civil", "ultimos_meses": None,
                  "grupo": "anciaos", "parte": "Tesouro", "incluir_zeros": False,
                  "busca": "joão"}
    assert dl.periodo_ativo(kw)


def test_montar_kwargs_filtro_padroes():
    opcoes = dl.opcoes_periodo([], "servico")
    kw = dl.montar_kwargs_filtro(dl.PERIODO_TODOS, dl.tipo_ano_por_rotulo("Ano de serviço"),
                                 dl.grupo_por_rotulo("xx", GRUPOS), opcoes=opcoes)
    assert kw["ano"] is None and kw["ultimos_meses"] is None
    assert kw["tipo_ano"] == "servico" and kw["grupo"] == "todos"
    assert kw["parte"] is None and kw["incluir_zeros"] is True
    assert not dl.periodo_ativo(kw)


def test_montar_kwargs_ultimos_meses():
    opcoes = dl.opcoes_periodo([2026], "civil")
    kw = dl.montar_kwargs_filtro("Últimos 12 meses", "civil", "todos", opcoes=opcoes)
    assert kw["ultimos_meses"] == 12 and kw["ano"] is None
    assert dl.periodo_ativo(kw)


def test_texto_sem_data():
    assert dl.texto_sem_data(0, True) == ""
    assert dl.texto_sem_data(5, False) == ""
    assert dl.texto_sem_data(1, True).startswith("1 participação sem data")
    assert dl.texto_sem_data(3, True).startswith("3 participações sem data")


# --- Formatação ------------------------------------------------------------

def test_formatar_data_e_semanas():
    assert dl.formatar_data(datetime.date(2026, 3, 2)) == "02/03/2026"
    assert dl.formatar_data(None) == "—"
    assert dl.formatar_semanas(None) == "—"
    assert dl.formatar_semanas(0) == "0"


def test_formatar_parte_titular_ajudante():
    assert dl.formatar_parte({"titular": 3, "ajudante": 0}) == "3"
    assert dl.formatar_parte({"titular": 2, "ajudante": 1}) == "2+1"
    assert dl.formatar_parte({"titular": 0, "ajudante": 2}) == "0+2"
    assert dl.formatar_parte(None) == "0"


def test_esta_parado():
    assert dl.esta_parado(None)
    assert dl.esta_parado(9)
    assert not dl.esta_parado(8)
    assert not dl.esta_parado(0)


def test_linha_resumo():
    item = {"nome": "João", "privilegio": "Ancião", "meio_semana": 3, "final_semana": 1,
            "salao": 2, "total": 6, "ultima_data": datetime.date(2026, 1, 5),
            "semanas_desde_ultima": 4}
    assert dl.linha_resumo(item) == ("João", "Ancião", 3, 1, 2, 6, "05/01/2026", "4")
    vazio = dl.linha_resumo({"nome": "Ana", "privilegio": "Irmã"})
    assert vazio == ("Ana", "Irmã", 0, 0, 0, 0, "—", "—")


def test_linha_matriz_e_colunas():
    partes = ["Presidente", "Escola - Primeira Parte"]
    item = {"nome": "Ana", "privilegio": "Irmã", "total": 3,
            "por_parte": {"Escola - Primeira Parte": {"titular": 2, "ajudante": 1}}}
    assert dl.linha_matriz(item, partes) == ("Ana", "Irmã", "0", "2+1", 3)
    cols = dl.colunas_matriz(partes)
    assert [c[1] for c in cols] == ["Nome", "Privilégio", "Presidente",
                                    "Escola - Primeira Parte", "Total"]
    assert len({c[0] for c in cols}) == len(cols)  # ids únicos


def test_linha_por_colunas_fds_salao():
    fds = {"nome": "Pedro", "privilegio": "Publicador", "leitura_sentinela": 2,
           "presidente": 1, "total": 3}
    assert dl.linha_por_colunas(fds, dl.COLUNAS_FDS) == ("Pedro", "Publicador", 2, 1, 3)
    assert dl.linha_por_colunas({"nome": "X"}, dl.COLUNAS_SALAO) == ("X", "", 0, 0, 0, 0, 0)


def test_linha_bruta_e_parado():
    row = {"nome": "Ana", "parte": "Tesouro", "categoria": "meio_semana",
           "data_texto": "Semana 2-8 de março de 2026", "data": datetime.date(2026, 3, 2),
           "papel": "ajudante"}
    assert dl.linha_bruta(row) == ("02/03/2026", "Tesouro", "Meio de Semana", "ajudante",
                                   "Semana 2-8 de março de 2026")
    sem = dict(row, data=None, papel=None)
    assert dl.linha_bruta(sem, com_nome=True)[:2] == ("Ana", "Tesouro")
    assert dl.linha_bruta(sem, com_nome=True)[3] == "titular"
    assert dl.linha_parado({"nome": "B", "semanas_desde_ultima": None}) == ("B", "nunca")
    assert dl.linha_parado({"nome": "B", "semanas_desde_ultima": 12}) == ("B", "12")


def test_rotulo_mes():
    assert dl.rotulo_mes(2026, 3) == "mar/26"
    assert dl.rotulo_mes(2025, 12) == "dez/25"


# --- Ordenação -------------------------------------------------------------

def _ordenar(valores, desc=False):
    return [valores[i] for i in dl.ordenar_indices(valores, decrescente=desc)]


def test_ordenacao_numerica_nao_lexica():
    # Treeview devolve tudo como texto: "10" deve vir depois de "9".
    assert _ordenar(["10", "9", "2"]) == ["2", "9", "10"]
    assert _ordenar(["10", "9", "2"], desc=True) == ["10", "9", "2"]


def test_ordenacao_titular_mais_ajudante():
    assert _ordenar(["2+1", "3", "1+0", "0"]) == ["0", "1+0", "2+1", "3"]


def test_ordenacao_datas_br():
    assert _ordenar(["05/01/2026", "20/12/2025", "01/02/2026"]) == \
        ["20/12/2025", "05/01/2026", "01/02/2026"]


def test_ordenacao_texto_sem_acento():
    assert _ordenar(["Ândrea", "bruno", "Ana"]) == ["Ana", "Ândrea", "bruno"]


def test_vazios_sempre_no_fim():
    assert _ordenar(["—", "3", "", "1"]) == ["1", "3", "—", ""]
    assert _ordenar(["—", "3", "nunca", "1"], desc=True) == ["3", "1", "—", "nunca"]


def test_chave_ordenacao_tipos_mistos_nao_quebra():
    assert _ordenar(["abc", "2", "01/01/2026"]) == ["2", "01/01/2026", "abc"]


# --- CSV -------------------------------------------------------------------

def test_linhas_csv():
    assert dl.linhas_csv(["Nome", "Total"], [("Ana", 3), ("Bia", None)]) == \
        [["Nome", "Total"], ["Ana", "3"], ["Bia", ""]]


def test_gravar_csv_excel_ptbr(tmp_path):
    caminho = tmp_path / "out.csv"
    dl.gravar_csv(str(caminho), ["Nome", "Privilégio"], [("João", "Ancião")])
    bruto = caminho.read_bytes()
    assert bruto.startswith(b"\xef\xbb\xbf")  # BOM: Excel reconhece UTF-8
    with open(caminho, encoding="utf-8-sig", newline="") as fh:
        linhas = list(csv.reader(fh, delimiter=";"))
    assert linhas == [["Nome", "Privilégio"], ["João", "Ancião"]]


def test_nome_arquivo_csv():
    assert dl.nome_arquivo_csv("Por publicador", "2025/26") == "dashboard_por_publicador_2025_26.csv"
    assert dl.nome_arquivo_csv("Visão geral", "Todo o período") == "dashboard_visao_geral_todo_o_periodo.csv"
