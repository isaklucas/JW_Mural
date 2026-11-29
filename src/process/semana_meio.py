"""Data real de cada semana do programa do meio de semana (S-140).

O S-140 é raspado de `https://wol.jw.org/pt/wol/meetings/r5/lp-t/YYYY/W`, onde
`YYYY/W` é o ano/semana ISO (seg–dom; ver `process/minutas/periodo.url_semana_wol`).
A página de cada semana traz só o rótulo ("2-8 DE MARÇO",
"29 DE DEZEMBRO–4 DE JANEIRO"), sem ano. Antes o ano vinha de `now().year` — gerar
em dezembro o programa de janeiro gravava janeiro com o ano anterior (SDD 19, 1.3)
— e `data_reuniao` era a hora da geração (SDD 19, 1.4).

Regra: a data da semana é o PRIMEIRO DIA do rótulo, no ano que deixa essa data mais
próxima da segunda-feira esperada pela URL. O `ano` gravado na reunião é o ano desse
primeiro dia — então "29 DE DEZEMBRO–4 DE JANEIRO" do programa de janeiro/2027 é
gravado como ano 2026 (começa em 2026-12-29), e a chave do histórico
"Semana 29 DE DEZEMBRO–4 DE JANEIRO de 2026" volta a 2026-12-29 por
`util.datas.parse_data_historico`.

Módulo puro (sem banco/GUI): testável sem MongoDB.
"""
import datetime

from util.datas import parse_data_historico


def referencia_da_url(url):
    """(ano_iso, semana_iso) do fim da URL `.../lp-t/YYYY/W`, ou None."""
    if not url:
        return None
    partes = str(url).rstrip('/').split('/')
    if len(partes) < 2:
        return None
    try:
        ano, semana = int(partes[-2]), int(partes[-1])
    except ValueError:
        return None
    if not (1900 <= ano <= 9999) or semana < 1:
        return None
    return ano, semana


def segunda_da_semana_iso(ano_iso, semana_iso, deslocamento=0):
    """Segunda-feira da semana ISO `semana_iso + deslocamento` contada a partir de
    `ano_iso`. Aceita estouro (semana 54 de um ano de 52 semanas = semana 2 do
    seguinte), como faz o laço de `buscarSoupDasSemnas`."""
    inicio = datetime.date.fromisocalendar(ano_iso, 1, 1)
    return inicio + datetime.timedelta(weeks=semana_iso - 1 + deslocamento)


def semanas_da_url(url, qtd_semanas):
    """[(url_da_semana, segunda_feira), ...] para `qtd_semanas` a partir da URL
    `.../YYYY/W`, virando o ano ISO corretamente (2026/53 -> 2027/1; 2025 tem 52
    semanas, então 2025/52 -> 2026/1). None se a URL não termina em ano/semana."""
    ref = referencia_da_url(url)
    if not ref:
        return None
    base = str(url).rstrip('/').rsplit('/', 2)[0]
    resultado = []
    for i in range(qtd_semanas):
        segunda = segunda_da_semana_iso(ref[0], ref[1], i)
        ano_iso, semana_iso, _ = segunda.isocalendar()
        resultado.append((f"{base}/{ano_iso}/{semana_iso}", segunda))
    return resultado


def data_inicio_semana(rotulo, referencia=None):
    """Data do primeiro dia da semana do rótulo ("2-8 DE MARÇO").

    O rótulo não tem ano: testa ano-1, ano e ano+1 de `referencia` (segunda-feira
    esperada; padrão: hoje) e fica com a data mais próxima dela. Rótulo ilegível:
    devolve a própria `referencia`.
    """
    referencia = referencia or datetime.date.today()
    candidatas = [
        parse_data_historico(rotulo, ano)
        for ano in (referencia.year - 1, referencia.year, referencia.year + 1)
    ]
    candidatas = [d for d in candidatas if d]
    if not candidatas:
        return referencia
    return min(candidatas, key=lambda d: abs((d - referencia).days))


def campos_data_reuniao(semana, agora=None):
    """Campos de data para `salvar_reuniao` a partir do dict da semana do S-140.

    - `ano`: ano do PRIMEIRO dia da semana (não o ano corrente).
    - `data_reuniao`: data ISO do início da semana (não a hora da geração).
    - `gerado_em`: momento da geração (o que `data_reuniao` guardava antes).

    Usa `semana['data_inicio']` (ISO, preenchido por `extrair_partes` a partir da
    URL); sem ele, deduz do rótulo tomando hoje como referência.
    """
    agora = agora or datetime.datetime.now()
    data = None
    if semana.get('data_inicio'):
        try:
            data = datetime.date.fromisoformat(semana['data_inicio'])
        except (TypeError, ValueError):
            data = None
    if data is None:
        data = data_inicio_semana(semana.get('semana'), agora.date())
    return {
        'ano': data.year,
        'data_reuniao': data.isoformat(),
        'gerado_em': agora.isoformat(),
    }
