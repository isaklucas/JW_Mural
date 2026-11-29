"""Widgets reutilizáveis da tela de Dashboards (SDD 19).

- `TabelaOrdenavel`: Treeview + scrollbars, cabeçalho clicável (asc/desc,
  numérico quando dá — ver `dashboard_logic.ordenar_indices`).
- `centralizar(win, w, h)` e `abrir_lista(...)`: Toplevel com uma tabela
  (lista de "sem data", histórico do publicador).
"""
import ttkbootstrap as ttk
from ttkbootstrap.constants import BOTH, YES, X, Y, LEFT, RIGHT, BOTTOM, HORIZONTAL, VERTICAL

from views import dashboard_logic as dl

SETA_ASC = " ▲"
SETA_DESC = " ▼"


def centralizar(win, largura, altura):
    win.update_idletasks()
    x = max((win.winfo_screenwidth() // 2) - (largura // 2), 0)
    y = max((win.winfo_screenheight() // 2) - (altura // 2), 0)
    win.geometry(f"{largura}x{altura}+{x}+{y}")


class TabelaOrdenavel(ttk.Frame):
    """Treeview com scrollbar vertical (e horizontal) e ordenação por coluna.

    colunas: sequência de (id, título, largura, anchor) — ver `dashboard_logic`.
    """

    def __init__(self, master, colunas=(), altura=15, **kw):
        super().__init__(master, **kw)
        self._colunas = ()
        self._ordem = None  # (id_coluna, decrescente)
        self.tree = ttk.Treeview(self, show="headings", height=altura, bootstyle="primary")
        sb_y = ttk.Scrollbar(self, orient=VERTICAL, command=self.tree.yview,
                             bootstyle="primary-round")
        sb_x = ttk.Scrollbar(self, orient=HORIZONTAL, command=self.tree.xview,
                             bootstyle="primary-round")
        self.tree.configure(yscrollcommand=sb_y.set, xscrollcommand=sb_x.set)
        sb_x.pack(side=BOTTOM, fill=X)
        sb_y.pack(side=RIGHT, fill=Y)
        self.tree.pack(side=LEFT, fill=BOTH, expand=YES)
        if colunas:
            self.configurar_colunas(colunas)

    # --- colunas ---------------------------------------------------------
    def configurar_colunas(self, colunas):
        colunas = tuple(colunas)
        if colunas == self._colunas:
            return
        self._colunas = colunas
        self._ordem = None
        ids = [c[0] for c in colunas]
        self.tree.configure(columns=ids)
        for cid, titulo, largura, anchor in colunas:
            self.tree.heading(cid, text=titulo, anchor=anchor,
                              command=lambda c=cid: self.ordenar_por(c))
            self.tree.column(cid, width=largura, minwidth=50, anchor=anchor,
                             stretch=(anchor == "w"))

    # --- dados -----------------------------------------------------------
    def carregar(self, linhas, tags=None):
        """linhas: sequência de tuplas; tags: sequência paralela de tuplas de tags."""
        self.tree.delete(*self.tree.get_children())
        for i, valores in enumerate(linhas):
            t = tags[i] if tags else ()
            self.tree.insert("", "end", values=tuple(valores), tags=t or ())
        if self._ordem:  # mantém a ordenação escolhida pelo usuário
            cid, desc = self._ordem
            self._aplicar_ordem(cid, desc)

    def ordenar_por(self, cid):
        desc = not self._ordem[1] if self._ordem and self._ordem[0] == cid else False
        # Colunas numéricas começam decrescentes (o "mais" primeiro é o útil).
        if not self._ordem or self._ordem[0] != cid:
            primeira = next(iter(self._valores_coluna(cid)), None)
            chave = dl.chave_ordenacao(primeira)
            desc = bool(chave and chave[0] == 0)
        self._ordem = (cid, desc)
        self._aplicar_ordem(cid, desc)

    def _valores_coluna(self, cid):
        return [self.tree.set(item, cid) for item in self.tree.get_children()]

    def _aplicar_ordem(self, cid, desc):
        itens = list(self.tree.get_children())
        valores = [self.tree.set(item, cid) for item in itens]
        for pos, idx in enumerate(dl.ordenar_indices(valores, decrescente=desc)):
            self.tree.move(itens[idx], "", pos)
        for c, titulo, *_ in self._colunas:
            seta = (SETA_DESC if desc else SETA_ASC) if c == cid else ""
            self.tree.heading(c, text=titulo + seta)

    # --- exportação ------------------------------------------------------
    def cabecalhos(self):
        return [titulo for _, titulo, *_ in self._colunas]

    def linhas_visiveis(self):
        return [tuple(self.tree.item(item, "values")) for item in self.tree.get_children()]


def abrir_lista(parent, titulo, colunas, linhas, subtitulo=None, largura=820, altura=480):
    """Toplevel simples com uma `TabelaOrdenavel` e botão Fechar."""
    win = ttk.Toplevel(parent)
    win.title(titulo)
    win.transient(parent)
    frame = ttk.Frame(win, padding=15)
    frame.pack(fill=BOTH, expand=YES)
    ttk.Label(frame, text=titulo, font=("Helvetica", 14, "bold"),
              bootstyle="primary").pack(anchor="w")
    if subtitulo:
        ttk.Label(frame, text=subtitulo, bootstyle="secondary").pack(anchor="w", pady=(2, 8))
    tabela = TabelaOrdenavel(frame, colunas=colunas, altura=15)
    tabela.pack(fill=BOTH, expand=YES)
    tabela.carregar(linhas)
    if not linhas:
        ttk.Label(frame, text="Nenhum registro.", bootstyle="secondary").pack(pady=6)
    ttk.Button(frame, text="Fechar", command=win.destroy, bootstyle="secondary",
               width=12).pack(pady=(10, 0))
    centralizar(win, largura, altura)
    return win
