from .db_operations import DatabaseOperations

# Criar uma instância global das operações
db_ops = DatabaseOperations()

# Exportar os métodos como funções
post = db_ops.post
getAllPub = db_ops.getAllPub
delete = db_ops.delete
update_parte = db_ops.update_parte
limpar_historico_todos = db_ops.limpar_historico_todos
salvar_reuniao = db_ops.salvar_reuniao
buscar_reuniao = db_ops.buscar_reuniao
buscar_historico_publicador = db_ops.buscar_historico_publicador
transferir_historico = db_ops.transferir_historico
remover_participacao = db_ops.remover_participacao
reatribuir_participacao = db_ops.reatribuir_participacao
listar_reunioes = db_ops.listar_reunioes
salvar_reuniao_final_semana = db_ops.salvar_reuniao_final_semana
listar_reunioes_final_semana = db_ops.listar_reunioes_final_semana
buscar_reuniao_final_semana = db_ops.buscar_reuniao_final_semana
excluir_reuniao_final_semana = db_ops.excluir_reuniao_final_semana
listar_candidatos_salao_ordenados       = db_ops.listar_candidatos_salao_ordenados
salvar_designacoes_salao                = db_ops.salvar_designacoes_salao
listar_designacoes_salao                = db_ops.listar_designacoes_salao
buscar_designacoes_salao                = db_ops.buscar_designacoes_salao
excluir_designacoes_salao               = db_ops.excluir_designacoes_salao
contar_designacoes_salao_por_publicador = db_ops.contar_designacoes_salao_por_publicador
contar_participacoes_final_semana_por_publicador = db_ops.contar_participacoes_final_semana_por_publicador
listar_ancios = db_ops.listar_ancios

__all__ = [
    'post',
    'getAllPub',
    'delete',
    'update_parte',
    'limpar_historico_todos',
    'salvar_reuniao',
    'buscar_reuniao',
    'buscar_historico_publicador',
    'transferir_historico',
    'remover_participacao',
    'reatribuir_participacao',
    'listar_reunioes',
    'salvar_reuniao_final_semana',
    'listar_reunioes_final_semana',
    'buscar_reuniao_final_semana',
    'excluir_reuniao_final_semana',
    'listar_candidatos_salao_ordenados',
    'salvar_designacoes_salao',
    'listar_designacoes_salao',
    'buscar_designacoes_salao',
    'excluir_designacoes_salao',
    'contar_designacoes_salao_por_publicador',
    'contar_participacoes_final_semana_por_publicador',
    'listar_ancios',
    'db_ops'
]