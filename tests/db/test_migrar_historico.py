"""SDD 19 — migração do histórico legado (data_iso + papel), idempotente."""


def _legado(db_ops):
    nada = "não possui"
    for nome in ("Alfa", "Bravo"):
        db_ops.post(nome, batizado=True)
    # Reunião salva com "Alfa / Bravo" na escola (Bravo = ajudante).
    db_ops.db["reunioes"].insert_one({
        "ano": 2026, "semana": "2-8 DE MARÇO",
        "escola": {"primeira_parte": "Alfa / Bravo", "segunda_parte": nada},
    })
    db_ops.db.update_one({"nome": "Alfa"}, {"$set": {"historico": [
        {"parte": "Escola - Primeira Parte", "data": "Semana 2-8 DE MARÇO de 2026"},
        {"parte": "Tesouro", "data": "Semana 1 de 2026"},  # sem mês: não parseável
    ]}})
    db_ops.db.update_one({"nome": "Bravo"}, {"$set": {"historico": [
        {"parte": "Escola - Primeira Parte", "data": "Semana 2-8 DE MARÇO de 2026"},
        {"parte": "Salão - Áudio", "data": "Semana 1 de Março de 2026"},
    ]}})


def test_simulacao_nao_grava(db_ops):
    from util.migrar_historico import migrar

    _legado(db_ops)
    rel = migrar(db_ops)
    assert rel["aplicado"] is False and rel["atualizadas"] == 4
    assert "data_iso" not in db_ops.buscar_historico_publicador("Alfa")[0]


def test_aplicar_preenche_e_e_idempotente(db_ops):
    from util.migrar_historico import migrar

    _legado(db_ops)
    rel = migrar(db_ops, aplicar=True)
    assert rel["atualizadas"] == 4 and rel["ajudantes"] == 1
    assert rel["nao_parseadas"] == [
        {"nome": "Alfa", "parte": "Tesouro", "data": "Semana 1 de 2026"}]

    alfa = db_ops.buscar_historico_publicador("Alfa")
    bravo = db_ops.buscar_historico_publicador("Bravo")
    assert alfa[0] == {"parte": "Escola - Primeira Parte", "data": "Semana 2-8 DE MARÇO de 2026",
                       "data_iso": "2026-03-02", "papel": "titular"}
    assert alfa[1]["data_iso"] is None and alfa[1]["papel"] == "titular"
    assert bravo[0]["papel"] == "ajudante"
    assert bravo[1]["data_iso"] == "2026-03-01" and bravo[1]["papel"] == "titular"

    again = migrar(db_ops, aplicar=True)
    assert again["atualizadas"] == 0 and again["publicadores_alterados"] == 0
    assert len(again["nao_parseadas"]) == 1  # continua listada no relatório
    assert db_ops.buscar_historico_publicador("Bravo") == bravo
