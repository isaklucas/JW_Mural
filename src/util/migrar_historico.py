"""Migração do histórico para o formato do SDD 19 (contrato 6.2).

Preenche, nas entradas antigas de `publicadores.historico`, os campos:
- `data_iso`: `util.datas.data_iso(data)` (None quando o texto não tem mês);
- `papel`: "ajudante" quando a reunião salva (collection `reunioes`) mostra o
  publicador como 2º nome em "A / B"; senão "titular".

Idempotente: entradas que já têm as duas chaves não são tocadas. O relatório
lista as entradas cuja data não pôde ser interpretada (o dashboard as mostra
como "sem data").

Uso (rodar backup antes — ver SDD 12):
    python src/util/migrar_historico.py            # simulação (não grava)
    python src/util/migrar_historico.py --aplicar  # grava no banco
"""
import argparse
import os
import sys

if __name__ == "__main__":  # permite rodar como script a partir da raiz do repo
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from util.datas import data_iso as calcular_data_iso
import util.comandosUteis as comandos

TITULAR = "titular"
AJUDANTE = "ajudante"


def _papel_na_reuniao(db_ops, nome, parte, data, cache):
    """'ajudante' se `nome` não é o primeiro de "A / B" na reunião salva."""
    from database.partes import CAMPO_REUNIAO_POR_PARTE, eh_participacao_meio_semana

    caminho = CAMPO_REUNIAO_POR_PARTE.get(parte)
    if not caminho or not eh_participacao_meio_semana(parte):
        return TITULAR
    if data not in cache:
        try:
            cache[data] = db_ops._localizar_reuniao_por_data_historico(data)
        except Exception:
            cache[data] = None
    doc = cache[data]
    if not doc:
        return TITULAR
    valor = doc
    for chave in caminho:
        valor = valor.get(chave) if isinstance(valor, dict) else None
    nomes = [n.strip() for n in str(valor or "").split("/") if n.strip()]
    chave_nome = comandos.ComandosUteis.chave_nome(nome)
    for i, atual in enumerate(nomes):
        if comandos.ComandosUteis.chave_nome(atual) == chave_nome:
            return AJUDANTE if i > 0 else TITULAR
    return TITULAR


def migrar(db_ops, aplicar=False):
    """Preenche `data_iso`/`papel` no histórico. Com `aplicar=False` só simula.

    Returns:
        dict: {aplicado, publicadores, entradas, atualizadas, publicadores_alterados,
               ajudantes, nao_parseadas: [{nome, parte, data}]}
    """
    relatorio = {
        "aplicado": bool(aplicar),
        "publicadores": 0,
        "entradas": 0,
        "atualizadas": 0,
        "publicadores_alterados": 0,
        "ajudantes": 0,
        "nao_parseadas": [],
    }
    if getattr(db_ops, "db_type", None) != "mongodb":
        relatorio["erro"] = "Migração disponível apenas para MongoDB"
        return relatorio

    _, collection = db_ops._obter_db_e_collections_mongodb()
    cache_reunioes = {}
    for pub in list(collection.find({}, {"nome": 1, "historico": 1})):
        nome = pub.get("nome")
        if not nome:
            continue
        relatorio["publicadores"] += 1
        historico = pub.get("historico") or []
        novo, mudou = [], False
        for entrada in historico:
            if not isinstance(entrada, dict):
                novo.append(entrada)
                continue
            relatorio["entradas"] += 1
            entrada = dict(entrada)
            alterada = False
            if "data_iso" not in entrada:
                entrada["data_iso"] = calcular_data_iso(entrada.get("data"))
                alterada = True
            if entrada.get("papel") not in (TITULAR, AJUDANTE):
                entrada["papel"] = _papel_na_reuniao(
                    db_ops, nome, entrada.get("parte"), entrada.get("data"), cache_reunioes)
                if entrada["papel"] == AJUDANTE:
                    relatorio["ajudantes"] += 1
                alterada = True
            if not entrada.get("data_iso"):
                relatorio["nao_parseadas"].append(
                    {"nome": nome, "parte": entrada.get("parte"), "data": entrada.get("data")})
            if alterada:
                relatorio["atualizadas"] += 1
                mudou = True
            novo.append(entrada)
        if mudou:
            relatorio["publicadores_alterados"] += 1
            if aplicar:
                collection.update_one({"_id": pub["_id"]}, {"$set": {"historico": novo}})
    return relatorio


def _imprimir(relatorio):
    modo = "APLICADO" if relatorio["aplicado"] else "SIMULAÇÃO (use --aplicar para gravar)"
    print(f"Migração do histórico — {modo}")
    if relatorio.get("erro"):
        print(f"  ERRO: {relatorio['erro']}")
        return
    print(f"  Publicadores: {relatorio['publicadores']}")
    print(f"  Entradas lidas: {relatorio['entradas']}")
    print(f"  Entradas a atualizar: {relatorio['atualizadas']} "
          f"(em {relatorio['publicadores_alterados']} publicadores)")
    print(f"  Marcadas como ajudante: {relatorio['ajudantes']}")
    nao = relatorio["nao_parseadas"]
    print(f"  Entradas sem data reconhecível: {len(nao)}")
    for item in nao:
        print(f"    - {item['nome']}: {item['parte']} — {item['data']!r}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--aplicar", action="store_true",
                        help="grava as alterações (sem isso, apenas simula)")
    args = parser.parse_args(argv)
    from database import db_ops
    relatorio = migrar(db_ops, aplicar=args.aplicar)
    _imprimir(relatorio)
    return 0


if __name__ == "__main__":
    sys.exit(main())
