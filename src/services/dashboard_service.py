"""Serviço de estatísticas dos dashboards.

Duas fontes, as duas da camada de dados (SDD 19, contrato 6.3):
- `db_ops.listar_participacoes_brutas()` — uma linha por entrada de histórico;
- `db_ops.listar_publicadores_resumo()` — quem existe e o privilégio atual.

Toda agregação é feita aqui, em Python puro (a congregação tem ~100
publicadores). Uma fonte só = números que batem entre as abas.

O `db_ops` é resolvido de forma preguiçosa (singleton de `database`) para que
testes possam injetar um `DatabaseOperations` próprio: `DashboardService(db_ops)`.
"""
import datetime
import unicodedata
from dataclasses import dataclass
from typing import Optional

from util.datas import ano_servico, intervalo_ano


def _partes():
    """`database.partes` importado sob demanda: os testes unitários trocam o
    pacote `database` por um módulo falso sem submódulos."""
    from database import partes
    return partes

EXCLUIR_ORACOES = "__EXCLUIR_ORACOES__"

GRUPOS = [
    ("todos", "Todos"),
    ("anciaos", "Anciãos"),
    ("servos", "Servos Ministeriais"),
    ("anciaos_servos", "Anciãos + Servos"),
    ("publicadores", "Publicadores (irmãos)"),
    ("irmas", "Irmãs"),
    ("nao_batizados", "Não batizados"),
]

CATEGORIAS = ("meio_semana", "final_semana", "salao")

# Colunas das tabelas de fim de semana e salão: coluna -> parte do histórico.
_COLUNAS_FINAL_SEMANA = {
    "leitura_sentinela": "Leitura Sentinela",
    "presidente": "Presidente Final Semana",
}
_COLUNAS_SALAO = {
    "audio": "Salão - Áudio",
    "video": "Salão - Vídeo",
    "microfone": "Salão - Microfone",
    "indicadores": "Salão - Indicador",
}


@dataclass
class FiltroDashboard:
    ano: Optional[int] = None            # None = todo o período
    tipo_ano: str = "civil"              # "civil" (jan–dez) | "servico" (set–ago)
    ultimos_meses: Optional[int] = None  # 3/6/12; ignora `ano` quando setado
    grupo: str = "todos"                 # ver GRUPOS
    parte: Optional[str] = None          # só meio de semana; EXCLUIR_ORACOES aceito
    incluir_zeros: bool = True
    busca: str = ""                      # substring no nome, sem acento/caixa
    hoje: Optional[datetime.date] = None  # injetável para testes


# ----------------------------------------------------------------------
# Helpers puros
# ----------------------------------------------------------------------
def _normalizar(texto):
    texto = unicodedata.normalize("NFKD", str(texto or ""))
    return "".join(c for c in texto if not unicodedata.combining(c)).lower().strip()


def _hoje(f):
    return f.hoje or datetime.date.today()


def _subtrair_meses(data, meses):
    total = data.year * 12 + (data.month - 1) - meses
    ano, mes = divmod(total, 12)
    mes += 1
    for dia in (data.day, 30, 29, 28):
        try:
            return datetime.date(ano, mes, dia)
        except ValueError:
            continue
    return datetime.date(ano, mes, 28)


def intervalo_do_filtro(f):
    """(inicio, fim) inclusivos do período do filtro, ou None (todo o período)."""
    if f.ultimos_meses:
        hoje = _hoje(f)
        return _subtrair_meses(hoje, int(f.ultimos_meses)), hoje
    if f.ano:
        return intervalo_ano(int(f.ano), f.tipo_ano or "civil")
    return None


def no_grupo(pub, grupo):
    """True se o publicador (`listar_publicadores_resumo`) pertence ao grupo."""
    anciao = bool(pub.get("Anciao"))
    servo = bool(pub.get("Servo_Ministerial"))
    sexo = pub.get("sexo")
    if not grupo or grupo == "todos":
        return True
    if grupo == "anciaos":
        return anciao
    if grupo == "servos":
        return servo
    if grupo == "anciaos_servos":
        return anciao or servo
    if grupo == "publicadores":
        return sexo == "Masculino" and not anciao and not servo
    if grupo == "irmas":
        return sexo == "Feminino"
    if grupo == "nao_batizados":
        return pub.get("batizado") is False
    return True


def privilegio(pub):
    """Rótulo exibido: Ancião > Servo Ministerial > Publicador / Irmã."""
    if pub.get("Anciao"):
        return "Ancião"
    if pub.get("Servo_Ministerial"):
        return "Servo Ministerial"
    return "Irmã" if pub.get("sexo") == "Feminino" else "Publicador"


def _passa_parte(linha, parte):
    """Filtro de parte: só restringe linhas de meio de semana."""
    if not parte or linha["categoria"] != "meio_semana":
        return True
    if parte == EXCLUIR_ORACOES:
        return linha["parte"] not in _partes().PARTES_ORACAO
    return linha["parte"] == parte


class DashboardService:
    def __init__(self, db_ops=None):
        self._db_ops = db_ops

    @property
    def db_ops(self):
        if self._db_ops is None:
            from database import db_ops
            self._db_ops = db_ops
        return self._db_ops

    # ------------------------------------------------------------------
    # Métodos antigos (dashboards atuais)
    # ------------------------------------------------------------------
    def contar_participacoes_por_parte(self, parte=None):
        return self.db_ops.contar_participacoes_por_parte(parte=parte)

    def contar_participacoes_unicas_por_reuniao(self):
        return self.db_ops.contar_participacoes_unicas_por_reuniao()

    def contar_designacoes_por_publicador(self):
        """Trabalho de salão (áudio, vídeo, microfone, indicador)."""
        return self.db_ops.contar_designacoes_salao_por_publicador()

    def contar_participacoes_final_semana(self):
        """Programa da reunião de fim de semana (Leitura Sentinela, Presidente)."""
        return self.db_ops.contar_participacoes_final_semana_por_publicador()

    # ------------------------------------------------------------------
    # Base: publicadores e linhas filtradas
    # ------------------------------------------------------------------
    def _publicadores(self, f, usar_busca=True):
        """{nome: resumo} dos publicadores do grupo (e da busca)."""
        busca = _normalizar(f.busca) if usar_busca else ""
        pubs = {}
        for pub in self.db_ops.listar_publicadores_resumo() or []:
            nome = pub.get("nome")
            if not nome or not no_grupo(pub, f.grupo):
                continue
            if busca and busca not in _normalizar(nome):
                continue
            pubs[nome] = pub
        return pubs

    def _brutas(self, nomes=None):
        linhas = self.db_ops.listar_participacoes_brutas() or []
        if nomes is not None:
            linhas = [l for l in linhas if l.get("nome") in nomes]
        return linhas

    @staticmethod
    def _no_periodo(linhas, intervalo):
        """Com período ativo, só linhas com data dentro dele (sem data saem)."""
        if intervalo is None:
            return list(linhas)
        inicio, fim = intervalo
        return [l for l in linhas if l.get("data") is not None and inicio <= l["data"] <= fim]

    def _contexto(self, f, aplicar_parte=False):
        """(pubs, linhas no período, todas as linhas dos pubs).

        O filtro de `parte` só vale para a matriz de meio de semana
        (`aplicar_parte=True`); as demais visões o ignoram.
        """
        pubs = self._publicadores(f)
        todas = self._brutas(set(pubs))
        linhas = self._no_periodo(todas, intervalo_do_filtro(f))
        if aplicar_parte:
            linhas = [l for l in linhas if _passa_parte(l, f.parte)]
        return pubs, linhas, todas

    @staticmethod
    def _ultimas_datas(linhas):
        """{nome: última data de participação no programa} (salão não conta)."""
        ultimas = {}
        for l in linhas:
            if l.get("data") is None or l.get("categoria") == "salao":
                continue
            atual = ultimas.get(l["nome"])
            if atual is None or l["data"] > atual:
                ultimas[l["nome"]] = l["data"]
        return ultimas

    @staticmethod
    def _semanas_desde(ultima, hoje):
        if ultima is None:
            return None
        return max(0, (hoje - ultima).days // 7)

    # ------------------------------------------------------------------
    # API da UI (contrato 6.4)
    # ------------------------------------------------------------------
    def anos_disponiveis(self, tipo_ano="civil"):
        """Anos (civis ou de serviço) que têm participações com data, decrescente."""
        nomes = {p.get("nome") for p in self.db_ops.listar_publicadores_resumo() or []}
        anos = set()
        for l in self._brutas(nomes):
            d = l.get("data")
            if d is None:
                continue
            anos.add(ano_servico(d) if tipo_ano == "servico" else d.year)
        return sorted(anos, reverse=True)

    def resumo_por_publicador(self, f=None):
        f = f or FiltroDashboard()
        pubs, linhas, todas = self._contexto(f)
        contagem = {nome: dict.fromkeys(CATEGORIAS, 0) for nome in pubs}
        for l in linhas:
            if l["categoria"] in CATEGORIAS:
                contagem[l["nome"]][l["categoria"]] += 1
        ultimas = self._ultimas_datas(todas)
        hoje = _hoje(f)
        resultado = []
        for nome, pub in pubs.items():
            c = contagem[nome]
            total = sum(c.values())
            if not total and not f.incluir_zeros:
                continue
            ultima = ultimas.get(nome)
            resultado.append({
                "nome": nome,
                "privilegio": privilegio(pub),
                "sexo": pub.get("sexo"),
                "batizado": pub.get("batizado"),
                "meio_semana": c["meio_semana"],
                "final_semana": c["final_semana"],
                "salao": c["salao"],
                "total": total,
                "ultima_data": ultima,
                "semanas_desde_ultima": self._semanas_desde(ultima, hoje),
            })
        resultado.sort(key=lambda r: (-r["total"], _normalizar(r["nome"])))
        return resultado

    def matriz_meio_semana(self, f=None):
        f = f or FiltroDashboard()
        pubs, linhas, _ = self._contexto(f, aplicar_parte=True)
        linhas = [l for l in linhas if l["categoria"] == "meio_semana"]

        taxonomia = _partes()
        if f.parte == EXCLUIR_ORACOES:
            partes = [p for p in taxonomia.PARTES_MEIO_SEMANA if p not in taxonomia.PARTES_ORACAO]
        elif f.parte:
            partes = [f.parte]
        else:
            partes = list(taxonomia.PARTES_MEIO_SEMANA)
        # Partes antigas do banco que não estão na taxonomia não somem.
        for l in linhas:
            if l["parte"] not in partes:
                partes.append(l["parte"])

        por_nome = {nome: {p: {"titular": 0, "ajudante": 0} for p in partes} for nome in pubs}
        for l in linhas:
            papel = "ajudante" if l.get("papel") == "ajudante" else "titular"
            por_nome[l["nome"]][l["parte"]][papel] += 1

        resultado = []
        for nome, pub in pubs.items():
            por_parte = por_nome[nome]
            total = sum(v["titular"] + v["ajudante"] for v in por_parte.values())
            if not total and not f.incluir_zeros:
                continue
            resultado.append({"nome": nome, "privilegio": privilegio(pub),
                              "por_parte": por_parte, "total": total})
        resultado.sort(key=lambda r: (-r["total"], _normalizar(r["nome"])))
        return {"partes": partes, "linhas": resultado}

    def _tabela_por_colunas(self, f, categoria, colunas):
        f = f or FiltroDashboard()
        pubs, linhas, _ = self._contexto(f)
        parte_para_coluna = {parte: col for col, parte in colunas.items()}
        contagem = {nome: dict.fromkeys(colunas, 0) for nome in pubs}
        for l in linhas:
            if l["categoria"] != categoria:
                continue
            col = parte_para_coluna.get(l["parte"])
            if col:
                contagem[l["nome"]][col] += 1
        resultado = []
        for nome, pub in pubs.items():
            c = contagem[nome]
            total = sum(c.values())
            if not total and not f.incluir_zeros:
                continue
            resultado.append({"nome": nome, "privilegio": privilegio(pub), **c, "total": total})
        resultado.sort(key=lambda r: (-r["total"], _normalizar(r["nome"])))
        return resultado

    def tabela_final_semana(self, f=None):
        return self._tabela_por_colunas(f, "final_semana", _COLUNAS_FINAL_SEMANA)

    def tabela_salao(self, f=None):
        return self._tabela_por_colunas(f, "salao", _COLUNAS_SALAO)

    def visao_geral(self, f=None, semanas_parado=8):
        f = f or FiltroDashboard()
        pubs, linhas, _ = self._contexto(f)
        intervalo = intervalo_do_filtro(f)

        # Reuniões no período: contam todas (independem de grupo/busca).
        todos_nomes = {p.get("nome") for p in self.db_ops.listar_publicadores_resumo() or []}
        geral = self._no_periodo(self._brutas(todos_nomes), intervalo)
        reunioes = {"meio_semana": set(), "final_semana": set()}
        for l in geral:
            if l["categoria"] in reunioes:
                reunioes[l["categoria"]].add(l["data"] or l["data_texto"])

        programa = [l for l in linhas if l["categoria"] != "salao"]
        participaram = {l["nome"] for l in programa}

        resumo = self.resumo_por_publicador(
            FiltroDashboard(**{**f.__dict__, "incluir_zeros": True}))
        parados = [
            {"nome": r["nome"], "semanas_desde_ultima": r["semanas_desde_ultima"]}
            for r in resumo
            if r["semanas_desde_ultima"] is None or r["semanas_desde_ultima"] > semanas_parado
        ]
        parados.sort(key=lambda r: (-(r["semanas_desde_ultima"]
                                      if r["semanas_desde_ultima"] is not None else 10 ** 6),
                                    _normalizar(r["nome"])))

        por_mes = {}
        for l in linhas:
            d = l.get("data")
            if d is None:
                continue
            chave = (d.year, d.month)
            if chave not in por_mes:
                por_mes[chave] = {"ano": d.year, "mes": d.month,
                                  **dict.fromkeys(CATEGORIAS, 0)}
            por_mes[chave][l["categoria"]] += 1

        return {
            "reunioes_meio_semana": len(reunioes["meio_semana"]),
            "reunioes_final_semana": len(reunioes["final_semana"]),
            "partes_designadas": len(programa),
            "publicadores_participaram": len(participaram),
            "total_publicadores": len(pubs),
            "parados": parados,
            "por_mes": [por_mes[k] for k in sorted(por_mes)],
        }

    def sem_data(self, f=None):
        """Linhas brutas sem data reconhecível (respeita grupo/busca)."""
        f = f or FiltroDashboard()
        pubs = self._publicadores(f)
        return [l for l in self._brutas(set(pubs)) if l.get("data") is None]

    def historico_publicador(self, nome, f=None):
        """Linhas brutas da pessoa no período, data desc (sem data no fim)."""
        f = f or FiltroDashboard()
        linhas = [l for l in self.db_ops.listar_participacoes_brutas() or []
                  if l.get("nome") == nome]
        linhas = self._no_periodo(linhas, intervalo_do_filtro(f))
        com_data = sorted((l for l in linhas if l.get("data")),
                          key=lambda l: l["data"], reverse=True)
        sem = [l for l in linhas if not l.get("data")]
        return com_data + sem


dashboard_service = DashboardService()
