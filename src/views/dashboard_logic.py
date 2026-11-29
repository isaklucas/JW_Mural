"""Lógica pura da tela de Dashboards (SDD 19).

Sem Tk e sem `database`/`services`: tudo aqui é testável headless
(`tests/test_dashboard_view_logic.py`). A tela (`views/dashboards_view.py`)
só liga widgets a estas funções.

Responsabilidades:
- traduzir os valores dos widgets da barra de filtros em kwargs de
  `FiltroDashboard` (contrato SDD 19 §6.4);
- formatar células (datas, semanas, titular+ajudante);
- chave de ordenação "numérica quando dá" dos cabeçalhos clicáveis;
- montar/gravar o CSV exportado (Excel pt-BR: `;` e utf-8-sig).
"""
import csv
import datetime
import re
import unicodedata

# --- Filtros ---------------------------------------------------------------

PERIODO_TODOS = "Todo o período"

# Rótulo -> meses (filtro relativo; ignora `ano` no service).
PERIODOS_RELATIVOS = (
    ("Últimos 3 meses", 3),
    ("Últimos 6 meses", 6),
    ("Últimos 12 meses", 12),
)

TIPOS_ANO = (
    ("civil", "Ano civil"),
    ("servico", "Ano de serviço"),
)

PARTE_TODAS = "Todas as Partes"
PARTE_SEM_ORACOES = "Todas as Partes Menos Oração"
EXCLUIR_ORACOES = "__EXCLUIR_ORACOES__"

PARTES_COMBO = (
    PARTE_TODAS,
    PARTE_SEM_ORACOES,
    "Presidente",
    "Oração Inicial",
    "Tesouro",
    "Joias Espirituais",
    "Leitura da Bíblia",
    "Escola - Primeira Parte",
    "Escola - Segunda Parte",
    "Escola - Terceira Parte",
    "Escola - Quarta Parte",
    "Nossa Vida Cristã - Primeira Parte",
    "Nossa Vida Cristã - Segunda Parte",
    "Estudo de Congregação",
    "Oração Final",
)

SEMANAS_PARADO = 8

CATEGORIAS = {
    "meio_semana": "Meio de Semana",
    "final_semana": "Final de Semana",
    "salao": "Salão",
}


def rotulo_ano(ano, tipo_ano):
    """Ano civil -> "2026"; ano de serviço 2026 (set/25–ago/26) -> "2025/26"."""
    if tipo_ano == "servico":
        return f"{ano - 1}/{str(ano)[-2:]}"
    return str(ano)


def opcoes_periodo(anos, tipo_ano="civil"):
    """Opções do combo Período: lista de (rótulo, {"ano", "ultimos_meses"})."""
    opcoes = [(PERIODO_TODOS, {"ano": None, "ultimos_meses": None})]
    for ano in sorted({int(a) for a in (anos or [])}, reverse=True):
        opcoes.append((rotulo_ano(ano, tipo_ano), {"ano": ano, "ultimos_meses": None}))
    for rotulo, meses in PERIODOS_RELATIVOS:
        opcoes.append((rotulo, {"ano": None, "ultimos_meses": meses}))
    return opcoes


def rotulo_equivalente(rotulo_atual, opcoes_antigas, opcoes_novas):
    """Ao trocar o tipo de ano, mantém a mesma seleção (mesmo ano/meses) se existir."""
    valor = dict(opcoes_antigas).get(rotulo_atual)
    for rotulo, v in opcoes_novas:
        if v == valor:
            return rotulo
    return PERIODO_TODOS


def tipo_ano_por_rotulo(rotulo):
    for chave, r in TIPOS_ANO:
        if r == rotulo:
            return chave
    return "civil"


def grupo_por_rotulo(rotulo, grupos):
    """`grupos` = GRUPOS do service: [(chave, rótulo), ...]."""
    for chave, r in grupos:
        if r == rotulo:
            return chave
    return "todos"


def parte_para_filtro(rotulo):
    """Combo de parte -> `FiltroDashboard.parte`."""
    if not rotulo or rotulo == PARTE_TODAS:
        return None
    if rotulo == PARTE_SEM_ORACOES:
        return EXCLUIR_ORACOES
    return rotulo


def montar_kwargs_filtro(periodo, tipo_ano, grupo, *, opcoes, incluir_zeros=True,
                         busca="", parte=None):
    """Kwargs de `FiltroDashboard` a partir dos widgets.

    periodo: rótulo do combo Período (procurado em `opcoes`, de `opcoes_periodo`);
    tipo_ano: chave ("civil"/"servico"); grupo: chave; parte: rótulo do combo
    de parte (None = não se aplica).
    """
    valor = dict(opcoes).get(periodo) or {"ano": None, "ultimos_meses": None}
    return {
        "ano": valor["ano"],
        "tipo_ano": tipo_ano if tipo_ano in ("civil", "servico") else "civil",
        "ultimos_meses": valor["ultimos_meses"],
        "grupo": grupo or "todos",
        "parte": parte_para_filtro(parte),
        "incluir_zeros": bool(incluir_zeros),
        "busca": (busca or "").strip(),
    }


def periodo_ativo(kwargs):
    return kwargs.get("ano") is not None or kwargs.get("ultimos_meses") is not None


def texto_sem_data(n, ativo):
    """Texto do link "N participações sem data" ("" = esconder)."""
    if not ativo or not n:
        return ""
    if n == 1:
        return "1 participação sem data (fora do filtro) — ver"
    return f"{n} participações sem data (fora do filtro) — ver"


# --- Formatação ------------------------------------------------------------

VAZIO = "—"


def formatar_data(d):
    if isinstance(d, (datetime.date, datetime.datetime)):
        return d.strftime("%d/%m/%Y")
    return VAZIO


def formatar_semanas(n):
    return VAZIO if n is None else str(n)


def esta_parado(semanas, limite=SEMANAS_PARADO):
    """Nunca participou (None) ou parado há mais de `limite` semanas."""
    return semanas is None or semanas > limite


def formatar_parte(cel):
    """{"titular": t, "ajudante": a} -> "t" ou "t+a" (ajudante só se > 0)."""
    cel = cel or {}
    t = int(cel.get("titular") or 0)
    a = int(cel.get("ajudante") or 0)
    return f"{t}+{a}" if a else str(t)


MESES_ABREV = ("jan", "fev", "mar", "abr", "mai", "jun",
               "jul", "ago", "set", "out", "nov", "dez")


def rotulo_mes(ano, mes):
    return f"{MESES_ABREV[int(mes) - 1]}/{str(ano)[-2:]}"


# --- Linhas das tabelas ----------------------------------------------------

COLUNAS_RESUMO = (
    ("nome", "Nome", 220, "w"),
    ("privilegio", "Privilégio", 130, "w"),
    ("meio_semana", "Meio de Semana", 110, "center"),
    ("final_semana", "Final de Semana", 110, "center"),
    ("salao", "Salão", 80, "center"),
    ("total", "Total", 70, "center"),
    ("ultima", "Última participação", 140, "center"),
    ("semanas", "Semanas desde a última", 150, "center"),
)

COLUNAS_FDS = (
    ("nome", "Nome", 240, "w"),
    ("privilegio", "Privilégio", 140, "w"),
    ("leitura_sentinela", "Leitura Sentinela", 140, "center"),
    ("presidente", "Presidente", 120, "center"),
    ("total", "Total", 80, "center"),
)

COLUNAS_SALAO = (
    ("nome", "Nome", 240, "w"),
    ("privilegio", "Privilégio", 140, "w"),
    ("audio", "Áudio", 90, "center"),
    ("video", "Vídeo", 90, "center"),
    ("microfone", "Microfone", 100, "center"),
    ("indicadores", "Indicadores", 100, "center"),
    ("total", "Total", 80, "center"),
)

COLUNAS_PARADOS = (
    ("nome", "Nome", 220, "w"),
    ("semanas", "Semanas desde a última", 160, "center"),
)

COLUNAS_HISTORICO = (
    ("data", "Data", 100, "center"),
    ("parte", "Parte", 220, "w"),
    ("categoria", "Categoria", 120, "w"),
    ("papel", "Papel", 90, "center"),
    ("texto", "Data registrada", 240, "w"),
)

COLUNAS_SEM_DATA = (
    ("nome", "Nome", 200, "w"),
    ("parte", "Parte", 200, "w"),
    ("categoria", "Categoria", 120, "w"),
    ("papel", "Papel", 90, "center"),
    ("texto", "Data registrada", 260, "w"),
)


def colunas_matriz(partes):
    """Colunas da matriz: Nome, Privilégio, uma por parte, Total."""
    cols = [("nome", "Nome", 200, "w"), ("privilegio", "Privilégio", 120, "w")]
    for i, parte in enumerate(partes):
        cols.append((f"p{i}", parte, max(70, min(160, 7 * len(parte))), "center"))
    cols.append(("total", "Total", 70, "center"))
    return tuple(cols)


def linha_resumo(item):
    return (
        item.get("nome", ""),
        item.get("privilegio", ""),
        item.get("meio_semana", 0),
        item.get("final_semana", 0),
        item.get("salao", 0),
        item.get("total", 0),
        formatar_data(item.get("ultima_data")),
        formatar_semanas(item.get("semanas_desde_ultima")),
    )


def linha_matriz(item, partes):
    por_parte = item.get("por_parte") or {}
    return (
        (item.get("nome", ""), item.get("privilegio", ""))
        + tuple(formatar_parte(por_parte.get(p)) for p in partes)
        + (item.get("total", 0),)
    )


def linha_por_colunas(item, colunas):
    """Linha genérica (FDS/Salão): valores na ordem das chaves das colunas."""
    return tuple(item.get(chave, 0 if chave not in ("nome", "privilegio") else "")
                 for chave, *_ in colunas)


def linha_parado(item):
    semanas = item.get("semanas_desde_ultima")
    return (item.get("nome", ""), "nunca" if semanas is None else str(semanas))


def linha_bruta(row, com_nome=False):
    """Linha de `historico_publicador`/`sem_data` (linhas brutas do service)."""
    data = row.get("data")
    base = (
        row.get("parte", ""),
        CATEGORIAS.get(row.get("categoria"), row.get("categoria") or ""),
        row.get("papel") or "titular",
        row.get("data_texto") or "",
    )
    if com_nome:
        return (row.get("nome", ""),) + base
    return (formatar_data(data),) + base


# --- Ordenação -------------------------------------------------------------

_RE_INT = re.compile(r"^-?\d+$")
_RE_NUM = re.compile(r"^-?\d+(?:[.,]\d+)?$")
_RE_SOMA = re.compile(r"^(\d+)\+(\d+)$")
_RE_DATA = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")


def _sem_acento(texto):
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c)).casefold()


def chave_ordenacao(valor):
    """Chave numérica quando dá: int/float, "2+1" (total, titular), dd/mm/aaaa,
    texto sem acento/caixa. Vazios/"—" retornam None (vão para o fim)."""
    if valor is None:
        return None
    if isinstance(valor, bool):
        return (0, int(valor), "", 0)
    if isinstance(valor, (int, float)):
        return (0, valor, "", valor)
    s = str(valor).strip()
    if s in ("", VAZIO, "nunca"):
        return None
    if _RE_INT.match(s):
        n = int(s)
        return (0, n, "", n)
    if _RE_NUM.match(s):
        return (0, float(s.replace(",", ".")), "", 0)
    m = _RE_SOMA.match(s)
    if m:
        t, a = int(m.group(1)), int(m.group(2))
        return (0, t + a, "", t)
    m = _RE_DATA.match(s)
    if m:
        d, mth, y = (int(x) for x in m.groups())
        return (1, y * 10000 + mth * 100 + d, "", 0)
    return (2, 0, _sem_acento(s), 0)


def ordenar_indices(valores, decrescente=False):
    """Índices de `valores` ordenados; vazios sempre no fim (nos dois sentidos)."""
    chaves = [(i, chave_ordenacao(v)) for i, v in enumerate(valores)]
    cheios = [(i, k) for i, k in chaves if k is not None]
    vazios = [i for i, k in chaves if k is None]
    # Tupla (classe, número, texto, desempate): número x texto nunca se comparam.
    cheios.sort(key=lambda x: x[1], reverse=decrescente)
    return [i for i, _ in cheios] + vazios


# --- CSV -------------------------------------------------------------------

def linhas_csv(cabecalhos, linhas):
    """Matriz pronta para `csv.writer`: cabeçalho + linhas como texto."""
    saida = [[str(c) for c in cabecalhos]]
    for linha in linhas:
        saida.append(["" if v is None else str(v) for v in linha])
    return saida


def gravar_csv(caminho, cabecalhos, linhas):
    """Grava para o Excel pt-BR: delimitador `;`, BOM utf-8."""
    with open(caminho, "w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh, delimiter=";")
        writer.writerows(linhas_csv(cabecalhos, linhas))
    return caminho


def nome_arquivo_csv(aba, rotulo_periodo):
    base = _sem_acento(f"dashboard_{aba}_{rotulo_periodo}")
    base = re.sub(r"[^a-z0-9]+", "_", base).strip("_")
    return f"{base}.csv"
