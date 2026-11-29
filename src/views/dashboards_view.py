"""dashboards

Tela de Dashboards (SDD 19 — dashboard confiável). Mixin de ModernApp.

Estrutura:
- barra de filtros fixa no topo (Período, Tipo de ano, Grupo, incluir zeros,
  busca) + link "N participações sem data";
- Notebook com 5 abas: Visão geral, Por publicador, Meio de semana por parte,
  Final de semana, Salão;
- "Exportar CSV" da tabela da aba visível; "Voltar".

Os dados vêm de `dashboard_service` (contrato SDD 19 §6.4). A lógica pura
(filtro, formatação, ordenação, CSV) vive em `views/dashboard_logic.py`; os
widgets reutilizáveis em `views/dashboard_widgets.py`.
"""
from views._shared import *  # noqa: F401,F403
from services.dashboard_service import FiltroDashboard, GRUPOS
from views import dashboard_logic as dl
from views.dashboard_widgets import TabelaOrdenavel, abrir_lista, centralizar

LARGURA, ALTURA = 1200, 750

LEGENDA = ("Meio de Semana = partes do programa do S140  |  "
           "Final de Semana = Leitura Sentinela e Presidente  |  "
           "Salão = trabalho na reunião (áudio, vídeo, microfone, indicador). "
           "As contagens não se misturam.")

ABAS = (
    ("geral", "Visão geral"),
    ("publicador", "Por publicador"),
    ("matriz", "Meio de semana por parte"),
    ("fds", "Final de semana"),
    ("salao", "Salão"),
)


class DashboardsMixin:
    def dashboards(self):
        win = ttk.Toplevel(self.root)
        win.title("Dashboards")
        win.resizable(True, True)
        win.minsize(900, 560)

        main = ttk.Frame(win, padding=15)
        main.pack(fill=BOTH, expand=YES)

        topo = ttk.Frame(main)
        topo.pack(fill=X, pady=(0, 8))
        ttk.Label(topo, text="Dashboards", font=("Helvetica", 20, "bold"),
                  bootstyle="primary").pack(side=LEFT)

        # Rodapé (antes do Notebook para não ser empurrado para fora)
        rodape = ttk.Frame(main)
        rodape.pack(side=BOTTOM, fill=X, pady=(10, 0))
        ttk.Label(main, text=LEGENDA, bootstyle="secondary",
                  font=("Helvetica", 9), wraplength=LARGURA - 60).pack(side=BOTTOM, fill=X, pady=(6, 0))

        # ------------------------------------------------------------------
        # Barra de filtros
        # ------------------------------------------------------------------
        barra = ttk.Labelframe(main, text="Filtros", padding=8, bootstyle="primary")
        barra.pack(fill=X, pady=(0, 8))
        linha1 = ttk.Frame(barra)
        linha1.pack(fill=X)
        linha2 = ttk.Frame(barra)
        linha2.pack(fill=X, pady=(6, 0))

        estado = {"opcoes_periodo": dl.opcoes_periodo([], "civil"),
                  "sujas": {chave for chave, _ in ABAS},
                  "debounce": None, "canvas": None, "fig": None,
                  "carregando": False}

        periodo_var = ttk.StringVar(value=dl.PERIODO_TODOS)
        tipo_ano_var = ttk.StringVar(value=dl.TIPOS_ANO[0][1])
        grupo_var = ttk.StringVar(value=GRUPOS[0][1])
        zeros_var = ttk.BooleanVar(value=True)
        busca_var = ttk.StringVar(value="")
        parte_var = ttk.StringVar(value=dl.PARTE_TODAS)

        ttk.Label(linha1, text="Período:").pack(side=LEFT, padx=(0, 4))
        periodo_combo = ttk.Combobox(linha1, textvariable=periodo_var, state="readonly",
                                     width=18, bootstyle="primary")
        periodo_combo.pack(side=LEFT, padx=(0, 12))

        ttk.Label(linha1, text="Tipo de ano:").pack(side=LEFT, padx=(0, 4))
        tipo_combo = ttk.Combobox(linha1, textvariable=tipo_ano_var, state="readonly", width=15,
                                  values=[r for _, r in dl.TIPOS_ANO], bootstyle="primary")
        tipo_combo.pack(side=LEFT, padx=(0, 12))

        ttk.Label(linha1, text="Grupo:").pack(side=LEFT, padx=(0, 4))
        grupo_combo = ttk.Combobox(linha1, textvariable=grupo_var, state="readonly", width=22,
                                   values=[r for _, r in GRUPOS], bootstyle="primary")
        grupo_combo.pack(side=LEFT, padx=(0, 12))

        ttk.Checkbutton(linha1, text="Incluir quem não participou", variable=zeros_var,
                        bootstyle="primary-round-toggle",
                        command=lambda: filtros_mudaram()).pack(side=LEFT, padx=(0, 12))

        ttk.Label(linha2, text="Buscar nome:").pack(side=LEFT, padx=(0, 4))
        ttk.Entry(linha2, textvariable=busca_var, width=30).pack(side=LEFT, padx=(0, 12))

        sem_data_label = ttk.Label(linha2, text="", bootstyle="danger", cursor="hand2",
                                   font=("Helvetica", 9, "underline"))
        sem_data_label.pack(side=LEFT, padx=(8, 0))

        # ------------------------------------------------------------------
        # Helpers
        # ------------------------------------------------------------------
        def kwargs_filtro(parte=None):
            return dl.montar_kwargs_filtro(
                periodo_var.get(),
                dl.tipo_ano_por_rotulo(tipo_ano_var.get()),
                dl.grupo_por_rotulo(grupo_var.get(), GRUPOS),
                opcoes=estado["opcoes_periodo"],
                incluir_zeros=zeros_var.get(),
                busca=busca_var.get(),
                parte=parte,
            )

        def filtro(parte=None):
            return FiltroDashboard(**kwargs_filtro(parte))

        def chamar(fn, *args, padrao=None):
            """Chamada ao service com messagebox em caso de erro."""
            try:
                return fn(*args)
            except Exception as exc:  # noqa: BLE001 — feedback ao usuário
                logger.exception("Erro no dashboard (%s)", getattr(fn, "__name__", fn))
                Messagebox.show_error(f"Erro ao carregar dados do dashboard:\n{exc}",
                                      "Dashboards", parent=win)
                return padrao

        def recarregar_anos():
            tipo = dl.tipo_ano_por_rotulo(tipo_ano_var.get())
            anos = chamar(dashboard_service.anos_disponiveis, tipo, padrao=[]) or []
            antigas = estado["opcoes_periodo"]
            novas = dl.opcoes_periodo(anos, tipo)
            estado["opcoes_periodo"] = novas
            periodo_combo.configure(values=[r for r, _ in novas])
            estado["carregando"] = True
            periodo_var.set(dl.rotulo_equivalente(periodo_var.get(), antigas, novas))
            estado["carregando"] = False

        # ------------------------------------------------------------------
        # Notebook
        # ------------------------------------------------------------------
        notebook = ttk.Notebook(main, bootstyle="primary")
        notebook.pack(fill=BOTH, expand=YES)
        frames = {}
        for chave, titulo in ABAS:
            frames[chave] = ttk.Frame(notebook, padding=8)
            notebook.add(frames[chave], text=titulo)

        # --- Visão geral ---
        geral = frames["geral"]
        cards_frame = ttk.Frame(geral)
        cards_frame.pack(fill=X, pady=(0, 8))
        cards = {}
        for i, (chave, titulo, estilo) in enumerate((
            ("reunioes", "Reuniões no período", "primary"),
            ("partes", "Partes designadas", "success"),
            ("participaram", "Publicadores que participaram", "info"),
            ("parados", f"Sem parte há +{dl.SEMANAS_PARADO} semanas", "danger"),
        )):
            card = ttk.Labelframe(cards_frame, text=titulo, padding=10, bootstyle=estilo)
            card.grid(row=0, column=i, sticky="nsew", padx=4)
            cards_frame.columnconfigure(i, weight=1)
            valor = ttk.Label(card, text="—", font=("Helvetica", 20, "bold"), bootstyle=estilo)
            valor.pack(anchor="w")
            detalhe = ttk.Label(card, text="", bootstyle="secondary", font=("Helvetica", 9))
            detalhe.pack(anchor="w")
            cards[chave] = (valor, detalhe)

        corpo_geral = ttk.Panedwindow(geral, orient=HORIZONTAL)
        corpo_geral.pack(fill=BOTH, expand=YES)
        grafico_frame = ttk.Frame(corpo_geral)
        parados_frame = ttk.Labelframe(corpo_geral,
                                       text=f"Parados há mais de {dl.SEMANAS_PARADO} semanas",
                                       padding=6, bootstyle="danger")
        corpo_geral.add(grafico_frame, weight=3)
        corpo_geral.add(parados_frame, weight=1)
        tabela_parados = TabelaOrdenavel(parados_frame, colunas=dl.COLUNAS_PARADOS, altura=12)
        tabela_parados.pack(fill=BOTH, expand=YES)

        # --- Por publicador ---
        tabela_resumo = TabelaOrdenavel(frames["publicador"], colunas=dl.COLUNAS_RESUMO, altura=18)
        tabela_resumo.pack(fill=BOTH, expand=YES)
        ttk.Label(frames["publicador"],
                  text=(f"Em vermelho: nunca participou ou parado há mais de {dl.SEMANAS_PARADO} "
                        "semanas. Duplo clique abre o histórico no período."),
                  bootstyle="secondary", font=("Helvetica", 9)).pack(anchor="w", pady=(4, 0))

        # --- Matriz meio de semana ---
        matriz_topo = ttk.Frame(frames["matriz"])
        matriz_topo.pack(fill=X, pady=(0, 6))
        ttk.Label(matriz_topo, text="Parte:").pack(side=LEFT, padx=(0, 4))
        ttk.Combobox(matriz_topo, textvariable=parte_var, values=list(dl.PARTES_COMBO),
                     state="readonly", width=34, bootstyle="primary").pack(side=LEFT)
        ttk.Label(matriz_topo, text="Células: titular ou titular+ajudante (ex.: 2+1)",
                  bootstyle="secondary", font=("Helvetica", 9)).pack(side=LEFT, padx=12)
        tabela_matriz = TabelaOrdenavel(frames["matriz"], altura=18)
        tabela_matriz.pack(fill=BOTH, expand=YES)

        # --- FDS / Salão ---
        tabela_fds = TabelaOrdenavel(frames["fds"], colunas=dl.COLUNAS_FDS, altura=18)
        tabela_fds.pack(fill=BOTH, expand=YES)
        tabela_salao = TabelaOrdenavel(frames["salao"], colunas=dl.COLUNAS_SALAO, altura=18)
        tabela_salao.pack(fill=BOTH, expand=YES)

        tabela_da_aba = {"geral": tabela_parados, "publicador": tabela_resumo,
                         "matriz": tabela_matriz, "fds": tabela_fds, "salao": tabela_salao}

        try:
            cor_parado = win.style.colors.danger
        except Exception:  # noqa: BLE001
            cor_parado = "#d9534f"
        for t in tabela_da_aba.values():
            t.tree.tag_configure("parado", foreground=cor_parado)

        # ------------------------------------------------------------------
        # Carregadores (um por aba)
        # ------------------------------------------------------------------
        def desenhar_grafico(por_mes):
            from matplotlib.figure import Figure
            from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

            if estado["canvas"] is not None:
                estado["canvas"].get_tk_widget().destroy()
                estado["fig"].clear()
                estado["canvas"] = estado["fig"] = None

            fig = Figure(figsize=(7, 4), dpi=100)
            ax = fig.add_subplot(111)
            if not por_mes:
                ax.text(0.5, 0.5, "Nenhuma participação no período", ha="center",
                        va="center", fontsize=12, color="gray", transform=ax.transAxes)
                ax.set_axis_off()
            else:
                try:
                    cores = win.style.colors
                    paleta = (cores.primary, cores.success, cores.info)
                except Exception:  # noqa: BLE001
                    paleta = ("#4582ec", "#02b875", "#17a2b8")
                rotulos = [dl.rotulo_mes(m["ano"], m["mes"]) for m in por_mes]
                xs = range(len(rotulos))
                larg = 0.27
                for k, (campo, nome, cor) in enumerate((
                    ("meio_semana", "Meio de semana", paleta[0]),
                    ("final_semana", "Final de semana", paleta[1]),
                    ("salao", "Salão", paleta[2]),
                )):
                    ax.bar([x + (k - 1) * larg for x in xs],
                           [m.get(campo, 0) for m in por_mes], larg, label=nome, color=cor)
                passo = max(1, len(rotulos) // 18)
                ax.set_xticks(list(xs)[::passo])
                ax.set_xticklabels(rotulos[::passo], rotation=45, ha="right", fontsize=8)
                ax.set_ylabel("Participações")
                ax.set_title("Participações por mês", fontsize=11, fontweight="bold")
                ax.legend(fontsize=8)
                ax.spines["top"].set_visible(False)
                ax.spines["right"].set_visible(False)
            fig.tight_layout()
            canvas = FigureCanvasTkAgg(fig, master=grafico_frame)
            canvas.draw()
            canvas.get_tk_widget().pack(fill=BOTH, expand=YES)
            estado["canvas"], estado["fig"] = canvas, fig

        def carregar_geral():
            dados = chamar(dashboard_service.visao_geral, filtro(), dl.SEMANAS_PARADO)
            if dados is None:
                return
            meio = dados.get("reunioes_meio_semana", 0)
            fds = dados.get("reunioes_final_semana", 0)
            cards["reunioes"][0].configure(text=str(meio + fds))
            cards["reunioes"][1].configure(text=f"{meio} meio de semana · {fds} final de semana")
            cards["partes"][0].configure(text=str(dados.get("partes_designadas", 0)))
            cards["partes"][1].configure(text="participações no programa e no salão")
            cards["participaram"][0].configure(
                text=f"{dados.get('publicadores_participaram', 0)} / {dados.get('total_publicadores', 0)}")
            cards["participaram"][1].configure(text="no grupo selecionado")
            parados = dados.get("parados") or []
            cards["parados"][0].configure(text=str(len(parados)))
            cards["parados"][1].configure(text="inclui quem nunca participou")
            tabela_parados.carregar([dl.linha_parado(p) for p in parados])
            desenhar_grafico(dados.get("por_mes") or [])

        def carregar_publicador():
            itens = chamar(dashboard_service.resumo_por_publicador, filtro(), padrao=None)
            if itens is None:
                return
            tabela_resumo.carregar(
                [dl.linha_resumo(i) for i in itens],
                tags=[("parado",) if dl.esta_parado(i.get("semanas_desde_ultima")) else ()
                      for i in itens])

        def carregar_matriz():
            dados = chamar(dashboard_service.matriz_meio_semana, filtro(parte_var.get()))
            if dados is None:
                return
            partes = list(dados.get("partes") or [])
            tabela_matriz.configurar_colunas(dl.colunas_matriz(partes))
            tabela_matriz.carregar([dl.linha_matriz(l, partes) for l in dados.get("linhas") or []])

        def carregar_fds():
            itens = chamar(dashboard_service.tabela_final_semana, filtro())
            if itens is not None:
                tabela_fds.carregar([dl.linha_por_colunas(i, dl.COLUNAS_FDS) for i in itens])

        def carregar_salao():
            itens = chamar(dashboard_service.tabela_salao, filtro())
            if itens is not None:
                tabela_salao.carregar([dl.linha_por_colunas(i, dl.COLUNAS_SALAO) for i in itens])

        carregadores = {"geral": carregar_geral, "publicador": carregar_publicador,
                        "matriz": carregar_matriz, "fds": carregar_fds, "salao": carregar_salao}

        def aba_atual():
            try:
                idx = notebook.index(notebook.select())
            except Exception:  # noqa: BLE001
                idx = 0
            return ABAS[idx][0]

        def atualizar_aba_visivel():
            chave = aba_atual()
            if chave in estado["sujas"]:
                estado["sujas"].discard(chave)
                win.configure(cursor="watch")
                win.update_idletasks()
                try:
                    carregadores[chave]()
                finally:
                    win.configure(cursor="")

        def atualizar_sem_data():
            kw = kwargs_filtro()
            ativo = dl.periodo_ativo(kw)
            n = 0
            if ativo:
                linhas = chamar(dashboard_service.sem_data, FiltroDashboard(**kw), padrao=[]) or []
                n = len(linhas)
            texto = dl.texto_sem_data(n, ativo)
            sem_data_label.configure(text=texto)

        def filtros_mudaram(*_):
            if estado["carregando"]:
                return
            estado["sujas"] = {chave for chave, _ in ABAS}
            atualizar_sem_data()
            atualizar_aba_visivel()

        def parte_mudou(*_):
            estado["sujas"].add("matriz")
            atualizar_aba_visivel()

        def tipo_ano_mudou(*_):
            recarregar_anos()
            filtros_mudaram()

        def busca_mudou(*_):
            if estado["debounce"] is not None:
                try:
                    win.after_cancel(estado["debounce"])
                except Exception:  # noqa: BLE001
                    pass
            estado["debounce"] = win.after(300, _busca_disparar)

        def _busca_disparar():
            estado["debounce"] = None
            filtros_mudaram()

        # ------------------------------------------------------------------
        # Diálogos
        # ------------------------------------------------------------------
        def abrir_sem_data(_event=None):
            if not sem_data_label.cget("text"):
                return
            linhas = chamar(dashboard_service.sem_data, filtro(), padrao=[]) or []
            abrir_lista(win, "Participações sem data reconhecível",
                        dl.COLUNAS_SEM_DATA, [dl.linha_bruta(r, com_nome=True) for r in linhas],
                        subtitulo=("Estas entradas não entram nas contagens quando há filtro de "
                                   "período, pois a data registrada não pôde ser interpretada."))

        def abrir_historico(_event=None):
            tree = tabela_resumo.tree
            item = tree.identify_row(_event.y) if _event is not None else tree.focus()
            if not item:
                return
            nome = tree.set(item, "nome")
            linhas = chamar(dashboard_service.historico_publicador, nome, filtro(), padrao=[]) or []
            abrir_lista(win, f"Histórico — {nome}", dl.COLUNAS_HISTORICO,
                        [dl.linha_bruta(r) for r in linhas],
                        subtitulo=f"Período: {periodo_var.get()} · {len(linhas)} participação(ões)")

        def exportar_csv():
            from tkinter import filedialog
            chave = aba_atual()
            tabela = tabela_da_aba[chave]
            titulo_aba = dict(ABAS)[chave]
            caminho = filedialog.asksaveasfilename(
                parent=win, title="Exportar CSV", defaultextension=".csv",
                initialfile=dl.nome_arquivo_csv(titulo_aba, periodo_var.get()),
                filetypes=[("CSV (Excel)", "*.csv"), ("Todos os arquivos", "*.*")])
            if not caminho:
                return
            try:
                dl.gravar_csv(caminho, tabela.cabecalhos(), tabela.linhas_visiveis())
            except Exception as exc:  # noqa: BLE001
                logger.exception("Erro ao exportar CSV")
                Messagebox.show_error(f"Não foi possível salvar o arquivo:\n{exc}",
                                      "Exportar CSV", parent=win)
                return
            Messagebox.show_info(f"Arquivo salvo em:\n{caminho}", "Exportar CSV", parent=win)

        # ------------------------------------------------------------------
        # Ligações
        # ------------------------------------------------------------------
        sem_data_label.bind("<Button-1>", abrir_sem_data)
        tabela_resumo.tree.bind("<Double-1>", abrir_historico)
        periodo_var.trace_add("write", filtros_mudaram)
        grupo_var.trace_add("write", filtros_mudaram)
        tipo_ano_var.trace_add("write", tipo_ano_mudou)
        parte_var.trace_add("write", parte_mudou)
        busca_var.trace_add("write", busca_mudou)
        notebook.bind("<<NotebookTabChanged>>", lambda _e: atualizar_aba_visivel())

        ttk.Button(rodape, text="Exportar CSV", command=exportar_csv,
                   bootstyle="success", width=15).pack(side=LEFT)
        ttk.Button(rodape, text="Voltar", command=lambda: ao_fechar(),
                   bootstyle="secondary", width=15).pack(side=RIGHT)

        def ao_fechar():
            if estado["debounce"] is not None:
                try:
                    win.after_cancel(estado["debounce"])
                except Exception:  # noqa: BLE001
                    pass
            if estado["fig"] is not None:
                estado["fig"].clear()
            win.destroy()

        win.protocol("WM_DELETE_WINDOW", ao_fechar)

        centralizar(win, LARGURA, ALTURA)
        recarregar_anos()
        filtros_mudaram()
