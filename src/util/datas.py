"""Datas do histórico de participações.

`publicadores.historico[].data` é texto livre gravado por fluxos diferentes
(ver SDD 19, tabela 1.2). Este módulo é a ÚNICA forma de transformá-lo em data:

    "Semana 2-8 DE MARÇO de 2026"            -> 2026-03-02  (meio de semana)
    "29 DE DEZEMBRO–4 DE JANEIRO de 2026"    -> 2026-12-29  (período que vira o ano)
    "7 de novembro de 2026"                  -> 2026-11-07  (Minutas)
    "Semana 3 de Março de 2026"              -> 2026-03-15  (fallback: semana N do mês)
    "2026-03-02"                             -> 2026-03-02  (ISO / campo data_iso)
    "08/08/2026"                             -> 2026-08-08  (salão: dd/mm/aaaa)
    "Semana 1 de 2026"                       -> None        (sem mês; ano = 2026)

Módulo puro (sem banco): pode ser importado por process/, services/ e testes.
"""
import datetime
import re
import unicodedata

MESES = {
    'janeiro': 1, 'fevereiro': 2, 'marco': 3, 'abril': 4, 'maio': 5, 'junho': 6,
    'julho': 7, 'agosto': 8, 'setembro': 9, 'outubro': 10, 'novembro': 11, 'dezembro': 12,
}

_RE_ISO = re.compile(r'^\s*(\d{4})-(\d{2})-(\d{2})')
_RE_BR = re.compile(r'^\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*$')
_RE_ANO = re.compile(r'\b(\d{4})\b')
_RE_MES = re.compile(r'\b(' + '|'.join(MESES) + r')\b')
# "Semana 3 de Março de 2026": N é o índice da semana no mês, não o dia.
_RE_SEMANA_N_MES = re.compile(r'^semana\s+(\d)\s+de\s+(' + '|'.join(MESES) + r')\b')


def _normalizar(texto):
    sem_acento = unicodedata.normalize('NFKD', texto)
    sem_acento = ''.join(c for c in sem_acento if not unicodedata.combining(c))
    return sem_acento.lower().strip()


def ano_do_texto(texto):
    """Último ano (4 dígitos) citado no texto, ou None."""
    if not texto:
        return None
    anos = _RE_ANO.findall(str(texto))
    return int(anos[-1]) if anos else None


def parse_data_historico(texto, ano_padrao=None):
    """Converte o texto de `historico[].data` na data de início da semana.

    Para períodos ("2-8 de março", "29 de dezembro–4 de janeiro") usa o
    primeiro dia e o primeiro mês. O ano é o último ano citado no texto; se não
    houver, usa `ano_padrao`. Retorna None quando não há mês reconhecível.
    """
    if not texto:
        return None
    texto = str(texto)

    m = _RE_ISO.match(texto)
    if m:
        return _data_segura(int(m.group(1)), int(m.group(2)), int(m.group(3)))

    m = _RE_BR.match(texto)
    if m:
        return _data_segura(int(m.group(3)), int(m.group(2)), int(m.group(1)))

    norm = _normalizar(texto)
    ano = ano_do_texto(norm) or ano_padrao
    if not ano:
        return None

    m = _RE_SEMANA_N_MES.match(norm)
    if m:
        indice, mes = int(m.group(1)), MESES[m.group(2)]
        return _data_segura(ano, mes, 1 + (max(indice, 1) - 1) * 7)

    mes_m = _RE_MES.search(norm)
    if not mes_m:
        return None
    mes = MESES[mes_m.group(1)]
    # Primeiro número de 1-2 dígitos ANTES do mês é o dia de início.
    dia_m = re.search(r'\b(\d{1,2})\b', norm[:mes_m.start()])
    dia = int(dia_m.group(1)) if dia_m else 1
    return _data_segura(ano, mes, dia)


def _data_segura(ano, mes, dia):
    try:
        return datetime.date(ano, mes, dia)
    except ValueError:
        return None


def data_iso(texto, ano_padrao=None):
    """`parse_data_historico` em ISO ("2026-03-02") ou None."""
    d = parse_data_historico(texto, ano_padrao)
    return d.isoformat() if d else None


def ano_servico(data):
    """Ano de serviço (setembro a agosto), identificado pelo ano em que termina.

    set/2025–ago/2026 -> 2026.
    """
    return data.year + 1 if data.month >= 9 else data.year


def intervalo_ano(ano, tipo_ano="civil"):
    """(inicio, fim) inclusivos do ano civil ou do ano de serviço."""
    if tipo_ano == "servico":
        return datetime.date(ano - 1, 9, 1), datetime.date(ano, 8, 31)
    return datetime.date(ano, 1, 1), datetime.date(ano, 12, 31)
