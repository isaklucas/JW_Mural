# SDD 19 — Dashboard confiável: filtro por ano, todos os publicadores, por privilégio

**Status:** 🟨 Implementado na branch `feature/dashboard-confiavel` — falta validar no banco real e rodar a migração
**Prioridade:** P1 (~10-14h, em 4 fases) — os números de hoje não são confiáveis para decidir designações
**Módulos alvo:** `src/views/dashboards_view.py`, `src/services/dashboard_service.py`,
`src/database/db_operations.py`, `src/database/partes.py`, novo `src/database/datas.py`,
`src/process/s140.py`, `tests/db/test_dashboards.py`
**Depende de:** nada (combina bem com 07 — quebrar `db_operations`)
**Bloqueia:** nada

---

## 1. Problema

O dashboard tem 4 visões (Meio de Semana-Publicador, Meio de Semana-Reunião, Final de
Semana, Designações Salão). A separação por categoria (`database/partes.py`) está boa e
testada. Mas faltam filtros básicos e — mais grave — a **data** gravada não sustenta
um filtro por ano confiável.

### 1.1 Não há dimensão de tempo

Todas as contagens somam o histórico inteiro, desde sempre. Não dá para ver "2026",
"ano de serviço 2025/26" nem "últimos 6 meses". Quem fez muito em 2024 parece
"sobrecarregado" hoje.

### 1.2 A data do histórico é texto livre, em vários formatos

`historico[].data` é uma string montada em lugares diferentes:

| Origem | Formato gravado | Onde |
|---|---|---|
| Meio de semana | `"Semana <SEMANA RASPADA> de <ano>"` | `db_operations.py:447` |
| `update_parte` avulso | `"<semana> de <ano atual>"` | `db_operations.py:221-222` |
| FDS legado | `"<período> de <ano>"` ou `"Semana N de <Mês> de <ano>"` | `db_operations.py:2343` |
| FDS Minutas | `"7 de novembro de 2026"` | `process/minutas/periodo.py:44` |
| Salão | `semana['data']` (texto do formulário) ou `"Semana N de <Mês> de <ano>"` | `db_operations.py:2566` |

Para filtrar por ano/mês é preciso parsear isso; o único parser existente está enterrado
em `calcular_semanas_desde_ultima_participacao` (`db_operations.py:1095`) e não é
reaproveitável.

### 1.3 Bug: ano errado na virada do ano (meio de semana)

`s140.py:524` (e 746, 904) faz `ano = datetime.datetime.now().year`. Gerar em
**dezembro** o programa de **janeiro** grava as semanas de janeiro com o ano anterior.
Mesmo problema em `_update_parte_individual` (`db_operations.py:221`). Num filtro por
ano essas participações caem no ano errado — e também afetam a chave `(ano, semana)`
da collection `reunioes`.

### 1.4 Bug: `data_reuniao` é a hora em que o programa foi gerado

`s140.py:528`: `'data_reuniao': datetime.datetime.now().isoformat()`. Não é a data da
reunião. Qualquer agrupamento por mês a partir de `reunioes` sai errado.

### 1.5 Quem tem zero participações some

Todas as contagens fazem `if quantidade > 0` antes de incluir o nome
(`db_operations.py:1731`, `2672`, `2705`). O publicador esquecido — o dado **mais útil**
para equilibrar designações — é justamente o que não aparece.

### 1.6 Corte arbitrário e sem filtro por privilégio

- Meio de semana mostra só o **top 20** (`dashboards_view.py:214`, `253`); o resto é invisível.
- Não há filtro por **Ancião / Servo Ministerial / Publicador / Irmã / Não batizado**,
  embora os campos existam no documento (`Anciao`, `Servo_Ministerial`, `sexo`, `batizado`).

### 1.7 Problemas menores

- **Duas fontes da verdade:** "Participações por Reunião" lê a collection `reunioes`
  (nome em `TitleCase`, sem `_resolver_nome`); as outras leem `publicadores.historico`.
  Um nome digitado diferente vira "pessoa" que não existe no cadastro.
- `total_reunioes` conta todas as reuniões, sem filtro de período.
- Titular e ajudante (`"A / B"`) contam igual — a escola infla quem é ajudante.
- `plt.subplots()` a cada troca de aba e a figura nunca é fechada (vaza memória;
  matplotlib avisa após 20 figuras).
- `contar_reunioes_por_publicador` (`db_operations.py:1342`) é código morto, cheio de
  `print`, e usa `fromisoformat` numa data que não é ISO.
- Extração dos participantes de `reunioes` está copiada 2x campo a campo; já existe
  `CAMPO_REUNIAO_POR_PARTE` em `partes.py` para isso.

---

## 2. Proposta

### 2.1 Uma única "tabela de fatos" de participações

Novo método `listar_participacoes()` que devolve linhas planas, **uma por participação**:

```python
{"nome": "João Silva", "parte": "Tesouro", "categoria": "meio_semana",  # meio_semana | final_semana | salao
 "data": date(2026, 3, 2) | None, "ano": 2026, "mes": 3,
 "ano_servico": 2026,            # set/2025–ago/2026 -> 2026
 "papel": "titular" | "ajudante"}
```

Todos os dashboards passam a **agregar essa lista** (no service, em Python puro — a
congregação tem ~100 publicadores, não precisa de aggregation pipeline). Uma fonte só =
números que batem entre as abas. As contagens atuais (`contar_*`) viram wrappers finos
e os testes existentes continuam valendo.

### 2.2 Data normalizada

1. `src/database/datas.py` → `parse_data_historico(texto) -> date | None` cobrindo
   todos os formatos da tabela 1.2 (períodos `"29 DE DEZEMBRO–4 DE JANEIRO"` usam o
   primeiro dia; ano do período tem prioridade sobre o sufixo). Testes com um caso por formato.
2. Gravar `data_iso` (`"2026-03-02"`) junto de `data` em **toda** escrita nova de
   histórico. `data` continua sendo a chave de purga — não muda nada no fluxo existente.
3. Script de migração idempotente (`src/util/migrar_datas_historico.py`) que preenche
   `data_iso` nas entradas antigas e **lista as que não conseguiu parsear**.
4. Corrigir 1.3 e 1.4: ano e `data_reuniao` vêm da data da semana raspada, não de `now()`.

### 2.3 Transparência: o dashboard mostra o que não sabe

Entradas sem data reconhecível aparecem num contador **"N participações sem data"**
(clicável → lista). Filtro por ano nunca descarta dado em silêncio.

### 2.4 Filtros (barra fixa no topo, valem para todas as abas)

| Filtro | Opções |
|---|---|
| **Período** | Todos · 2025 · 2026 · … (anos vindos dos dados) · Últimos 3/6/12 meses |
| **Tipo de ano** | Ano civil (jan–dez) · Ano de serviço (set–ago) |
| **Grupo** | Todos · Anciãos · Servos Ministeriais · Anciãos + Servos · Publicadores (irmãos) · Irmãs · Não batizados |
| **Parte** | (mantém o combo atual, só na aba Meio de Semana) |
| **Mostrar** | ☑ incluir quem tem 0 participações |
| **Busca** | campo de texto por nome |

### 2.5 Abas

1. **Visão geral** — cards: reuniões no período, partes designadas, publicadores que
   participaram / total, quem está sem parte há mais de N semanas. Gráfico de barras por mês
   (meio de semana × FDS × salão).
2. **Por publicador** (tabela principal, **todos** os publicadores) — colunas: Nome,
   Privilégio, Meio de Semana, FDS, Salão, Total, Última participação, Semanas desde a última.
   Ordenável clicando no cabeçalho. Linhas destacadas quando paradas há muito tempo.
   Duplo clique → histórico detalhado da pessoa no período.
3. **Meio de semana por parte** — matriz publicador × parte (Presidente, Tesouro, Joias…),
   separando titular/ajudante na escola.
4. **Final de semana** e **Salão** — tabelas atuais, agora com filtros e zeros.
5. **Exportar** — botão CSV/Excel da tabela visível (para a reunião de anciãos).

Gráficos (matplotlib) viram complemento das tabelas; `plt.close(fig)` ao trocar de aba.

---

## 3. Fases

| Fase | Entrega | Risco |
|---|---|---|
| **A** | `datas.py` + testes; `listar_participacoes()`; contagens reescritas em cima dela; zeros; testes de ano/grupo | baixo — só leitura |
| **B** | Corrigir ano/`data_reuniao` no `s140.py`; gravar `data_iso`; script de migração | médio — escreve no banco (rodar backup antes, ver SDD 12) |
| **C** | Nova UI: barra de filtros + aba "Por publicador" + Visão geral | baixo |
| **D** | Matriz por parte, titular/ajudante, exportação, remover código morto | baixo |

## 4. Critérios de aceite

- [ ] Filtrar 2025 e 2026 separadamente: a soma dos dois = "Todos" (menos os "sem data", exibidos).
- [ ] Programa de janeiro gerado em dezembro grava o ano de janeiro (teste).
- [ ] Todo publicador cadastrado aparece na aba "Por publicador", inclusive com 0.
- [ ] Filtro "Anciãos" mostra só `Anciao == True`; "Servos" só `Servo_Ministerial == True`.
- [ ] Meio de semana / FDS / Salão continuam disjuntos (testes de `test_dashboards.py` verdes).
- [ ] Nenhum nome no dashboard que não exista na collection `publicadores`.

## 5. Limitação conhecida

O privilégio usado no filtro é o **atual**. Quem virou servo em 2026 aparece como servo
também nas participações de 2025. Resolver exigiria histórico de privilégios
(`privilegios: [{tipo, desde}]`) — fora de escopo; registrar se virar necessidade.

---

## 6. Contrato entre camadas (implementação)

### 6.1 `src/util/datas.py` (pronto, `tests/test_datas.py`)

`parse_data_historico(texto, ano_padrao=None) -> date|None`, `data_iso(texto) -> str|None`,
`ano_do_texto(texto) -> int|None`, `ano_servico(date) -> int`, `intervalo_ano(ano, tipo_ano) -> (date, date)`.

### 6.2 Entrada do histórico (escritas novas)

```python
{"parte": "Tesouro", "data": "<texto, chave de purga — inalterado>",
 "data_iso": "2026-03-02" | None, "papel": "titular" | "ajudante"}
```
`papel`: em `"A / B"`, A é titular e B ajudante. Entradas antigas sem os campos são
tratadas como `data_iso = parse_data_historico(data)` e `papel = "titular"` até a migração.

### 6.3 Camada de dados (`DatabaseOperations`)

- `listar_participacoes_brutas() -> list[dict]` — uma linha por entrada de histórico:
  `{nome, parte, categoria, data_texto, data: date|None, ano: int|None, mes: int|None, papel}`
  (`categoria` ∈ `meio_semana | final_semana | salao`, via `database/partes.py`).
- `listar_publicadores_resumo() -> list[dict]` — `{nome, Anciao, Servo_Ministerial, sexo, batizado}`.

### 6.4 Serviço (`services/dashboard_service.py`) — o que a UI consome

```python
@dataclass
class FiltroDashboard:
    ano: int | None = None          # None = todo o período
    tipo_ano: str = "civil"         # "civil" (jan–dez) | "servico" (set–ago)
    ultimos_meses: int | None = None  # 3/6/12; ignora `ano` quando setado
    grupo: str = "todos"            # todos | anciaos | servos | anciaos_servos |
                                    # publicadores | irmas | nao_batizados
    parte: str | None = None        # só meio de semana; "__EXCLUIR_ORACOES__" aceito
    incluir_zeros: bool = True
    busca: str = ""                 # substring no nome, sem acento/caixa
    hoje: date | None = None        # injetável para testes

GRUPOS = [("todos","Todos"), ("anciaos","Anciãos"), ("servos","Servos Ministeriais"),
          ("anciaos_servos","Anciãos + Servos"), ("publicadores","Publicadores (irmãos)"),
          ("irmas","Irmãs"), ("nao_batizados","Não batizados")]
```

Grupos: anciaos=`Anciao`; servos=`Servo_Ministerial`; anciaos_servos=um dos dois;
publicadores=`sexo=="Masculino"` e nenhum dos dois; irmas=`sexo=="Feminino"`;
nao_batizados=`batizado is False`. Privilégio exibido: "Ancião" > "Servo Ministerial" >
"Publicador" / "Irmã".

Com filtro de período ativo, linhas com `data is None` NÃO entram nas contagens e são
devolvidas por `sem_data()`. Só aparecem nomes que existem em `publicadores`.

| Método | Retorno |
|---|---|
| `anos_disponiveis(tipo_ano="civil")` | `list[int]` decrescente |
| `resumo_por_publicador(f)` | `list[{nome, privilegio, sexo, batizado, meio_semana, final_semana, salao, total, ultima_data: date\|None, semanas_desde_ultima: int\|None}]` ordenado por total desc |
| `matriz_meio_semana(f)` | `{"partes": [...PARTES_MEIO_SEMANA], "linhas": [{nome, privilegio, por_parte: {parte: {"titular": n, "ajudante": n}}, total}]}` |
| `tabela_final_semana(f)` | `list[{nome, privilegio, leitura_sentinela, presidente, total}]` |
| `tabela_salao(f)` | `list[{nome, privilegio, audio, video, microfone, indicadores, total}]` |
| `visao_geral(f, semanas_parado=8)` | `{reunioes_meio_semana, reunioes_final_semana, partes_designadas, publicadores_participaram, total_publicadores, parados: [{nome, semanas_desde_ultima}], por_mes: [{ano, mes, meio_semana, final_semana, salao}]}` |
| `sem_data(f)` | linhas brutas com `data is None` (respeita grupo/busca) |
| `historico_publicador(nome, f)` | linhas brutas da pessoa no período, data desc |

Os métodos antigos (`contar_participacoes_por_parte` etc.) continuam existindo.
