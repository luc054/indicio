"""Cálculo do IS v1, do IS v2 e do critério só de preço, com justificativas.

As regras reproduzem as fórmulas da aba Anúncios da planilha:
  IS v1 = preço (N) + termos fortes (O) + vendedor recorrente (P)
  IS v2 = soma dos sinais com pesos da calibração, com os sinais de
          anúncio legítimo limitados ao valor de atenuação (-20).
"""
from __future__ import annotations

import re

from dataclasses import dataclass, field

from .config import Config
from .lojas import LojaLegitima, reconhecer_loja
from .texto import normalizar, termos_encontrados


def _txt(v) -> str:
    return "" if v is None else str(v).strip()


def _num(v):
    if v is None or (isinstance(v, str) and v.strip() == ""):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("R$", "").replace(" ", "").strip()
    if "," in s:                      # formato brasileiro: 1.234,56
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def num_br(v) -> str:
    return f"{v:g}".replace(".", ",")


def pct(v) -> str:
    return f"{v:.1%}".replace(".", ",")


def brl(v) -> str:
    if v is None:
        return "-"
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


@dataclass
class Anuncio:
    id: str
    titulo: str = ""
    descricao: str = ""
    preco: float | None = None
    preco_ref: float | None = None
    vendedor: str = ""
    plataforma: str = ""
    url: str = ""
    classificacao_manual: str = ""     # "Falsificado" / "Original" / ""
    conjunto: str = ""                 # "Calibração" / "Validação"
    nivel_evidencia: str = ""          # "Confirmado" / "Por indícios"
    evidencia: str = ""                # descrição da evidência da classificação manual
    idade_loja_meses: float | None = None
    tamanhos: str = ""
    estoque: str = ""
    variacoes: str = ""                # cores separadas por " | "
    selo: str = ""                     # selo de loja oficial lido no anúncio
    loja_legitima: str = ""            # "Sim" / "Conferir" / "" (coluna da planilha; vazio = decide o lojas.py)

    @classmethod
    def de_dict(cls, d: dict) -> "Anuncio":
        return cls(
            id=_txt(d.get("id")),
            titulo=_txt(d.get("titulo")),
            descricao=_txt(d.get("descricao")),
            preco=_num(d.get("preco")),
            preco_ref=_num(d.get("preco_ref")),
            vendedor=_txt(d.get("vendedor")),
            plataforma=_txt(d.get("plataforma")),
            url=_txt(d.get("url")),
            classificacao_manual=_txt(d.get("classificacao_manual")),
            conjunto=_txt(d.get("conjunto")),
            nivel_evidencia=_txt(d.get("nivel_evidencia")),
            evidencia=_txt(d.get("evidencia")),
            idade_loja_meses=_num(d.get("idade_loja_meses")),
            tamanhos=_txt(d.get("tamanhos")),
            estoque=_txt(d.get("estoque")),
            variacoes=_txt(d.get("variacoes")),
            selo=_txt(d.get("selo")),
            loja_legitima=_txt(d.get("loja_legitima")),
        )


@dataclass
class Sinal:
    nome: str
    pontos: float
    detalhe: str

    def linha(self) -> str:
        p = f"{self.pontos:+g}" if self.pontos else "0"
        return f"[{p}] {self.nome}: {self.detalhe}"


@dataclass
class Resultado:
    anuncio: Anuncio
    razao_preco: float | None
    faixa_preco: int                        # 1, 2 ou 0
    termos_encontrados: list[str]
    termos_fortes: list[str]
    termos_tecnicos: list[str]
    is_v1: float | None
    classe_v1: str
    sinais_v1: list[Sinal] = field(default_factory=list)
    is_v2: float | None = None
    classe_v2: str = ""
    sinais_v2: list[Sinal] = field(default_factory=list)
    suspeito_so_preco: bool | None = None
    loja: LojaLegitima | None = None        # loja legítima reconhecida pelo lojas.py
    loja_legitima: bool = False             # loja legítima considerada no IS v2


def _classe(valor, alta, moderada) -> str:
    if valor is None:
        return ""
    if valor >= alta:
        return "Alta"
    if valor >= moderada:
        return "Moderada"
    return "Baixa"


def faixa_preco(a: Anuncio, cfg: Config) -> tuple[float | None, int]:
    if a.preco is None or not a.preco_ref:
        return None, 0
    r = a.preco / a.preco_ref
    if r <= cfg.v1.faixa1_preco:
        return r, 1
    if r <= cfg.v1.faixa2_preco:
        return r, 2
    return r, 0


def faixa_preco_v2(a: Anuncio, cfg: Config) -> int:
    """Faixa de preço do IS v2: 1 até preco_faixa1_limite (40%), 2 até a faixa 2 (50%), 0 acima."""
    if a.preco is None or not a.preco_ref:
        return 0
    r = a.preco / a.preco_ref
    if r <= cfg.v2.preco_faixa1_limite:
        return 1
    if r <= cfg.v1.faixa2_preco:
        return 2
    return 0


def nomes_preco_v2(cfg: Config) -> tuple[str, str]:
    lim = f"{cfg.v2.preco_faixa1_limite:.0%}"
    return (f"Preço até {lim} da referência", f"Preço entre {lim} e {cfg.v1.faixa2_preco:.0%} da referência")


def ordem_coleta(a: "Anuncio") -> float:
    """Posição do anúncio na ordem de coleta (número do ID, SP0081 -> 81).
    Anúncio sem número (ainda não gravado) vem depois de todos os da base."""
    m = re.search(r"(\d+)", a.id or "")
    return int(m.group(1)) if m else float("inf")


class Avaliador:
    """Avalia anúncios no contexto de uma base (para os sinais que comparam
    um anúncio com os demais: vendedor recorrente e cores idênticas).

    Esses dois sinais usam só os anúncios coletados até o anúncio avaliado
    (ID menor ou igual), isto é, a informação disponível no momento da coleta.
    Um anúncio coletado depois não muda a pontuação de um anúncio anterior."""

    def __init__(self, cfg: Config, base: list[Anuncio]):
        self.cfg = cfg
        self.base = list(base)

    # ---- sinais que dependem da base -------------------------------------
    def _vendedor_recorrente(self, a: Anuncio, contexto: list[Anuncio]) -> int:
        """Quantos anúncios do mesmo vendedor pontuam no preço (incluindo este)."""
        if not a.vendedor:
            return 0
        v = a.vendedor.casefold()
        return sum(1 for x in contexto
                   if x.vendedor.casefold() == v and faixa_preco(x, self.cfg)[1] > 0)

    def _lojas_com_mesmas_cores(self, a: Anuncio, contexto: list[Anuncio]) -> list[str]:
        if not a.variacoes or a.variacoes.count("|") < 2:
            return []
        alvo = a.variacoes.casefold()
        lojas = {x.vendedor for x in contexto
                 if x.variacoes.casefold() == alvo
                 and x.vendedor.casefold() != a.vendedor.casefold()}
        return sorted(lojas)

    # ---- avaliação ---------------------------------------------------------
    def avaliar(self, a: Anuncio, contexto: list[Anuncio] | None = None) -> Resultado:
        cfg = self.cfg
        if contexto is None:
            contexto = self.base if any(x is a for x in self.base) else self.base + [a]
        limite = ordem_coleta(a)
        contexto = [x for x in contexto if x is a or ordem_coleta(x) <= limite]

        tit = normalizar(a.titulo)
        comp = normalizar(f"{a.titulo} {a.descricao}")
        registrados = [t.termo for t in termos_encontrados(tit, comp, cfg.termos_registrados)]
        fortes = [t.termo for t in termos_encontrados(tit, comp, cfg.termos_fortes)]
        tecnicos = [t.termo for t in termos_encontrados(tit, comp, cfg.termos_tecnicos)]

        razao, faixa = faixa_preco(a, cfg)
        n_vend = self._vendedor_recorrente(a, contexto)
        recorrente = n_vend > 1

        # ---------------- IS v1 ----------------
        s1: list[Sinal] = []
        if razao is None:
            is_v1 = None
            s1.append(Sinal("Preço", 0, "sem preço anunciado ou de referência"))
        else:
            pts = {1: cfg.v1.peso_preco, 2: cfg.v1.peso_preco / 2, 0: 0}[faixa]
            s1.append(Sinal("Preço", pts,
                            f"{brl(a.preco)} = {pct(razao)} da referência {brl(a.preco_ref)} "
                            f"({'até ' + pct(cfg.v1.faixa1_preco).replace(',0', '') if faixa == 1 else 'até ' + pct(cfg.v1.faixa2_preco).replace(',0', '') if faixa == 2 else 'acima de ' + pct(cfg.v1.faixa2_preco).replace(',0', '')})"))
            pt = cfg.v1.peso_termos if fortes else 0
            s1.append(Sinal("Termos fortes", pt,
                            ", ".join(f'"{t}"' for t in fortes) if fortes else "nenhum termo forte"))
            pv = cfg.v1.peso_vendedor if recorrente else 0
            s1.append(Sinal("Vendedor recorrente", pv,
                            f"{a.vendedor or '-'} tem {n_vend} anúncio(s) na base pontuando no preço"))
            is_v1 = sum(s.pontos for s in s1)
        classe_v1 = _classe(is_v1, cfg.v1.limite_alta, cfg.v1.limite_moderada)

        # ---------------- IS v2 ----------------
        p2 = cfg.v2
        s2: list[Sinal] = []
        if razao is not None:
            faixa2v = faixa_preco_v2(a, cfg)
            nome1, nome2 = nomes_preco_v2(cfg)
            if faixa2v == 1:
                s2.append(Sinal(nome1, p2.preco_faixa1, f"{pct(razao)} da referência"))
            elif faixa2v == 2:
                s2.append(Sinal(nome2, p2.preco_faixa2, f"{pct(razao)} da referência"))
            else:
                s2.append(Sinal("Preço", 0, f"{pct(razao)} da referência (compatível)"))
        if fortes:
            s2.append(Sinal("Termo forte", p2.termo_forte, ", ".join(f'"{t}"' for t in fortes)))
        loja = reconhecer_loja(a.vendedor, a.plataforma, a.url, a.selo)
        marcada = a.loja_legitima.strip().casefold()
        if marcada:                       # valor registrado na planilha (pode ter sido conferido à mão)
            loja_ok = marcada == "sim"
        else:
            loja_ok = bool(loja and loja.confirmada)
        if recorrente:
            s2.append(Sinal("Vendedor recorrente", 0 if loja_ok else p2.vendedor_recorrente,
                            f"{n_vend} anúncios de {a.vendedor} pontuando no preço"
                            + (" (não conta: loja legítima reconhecida)" if loja_ok else "")))
        if a.idade_loja_meses is not None:
            if a.idade_loja_meses < p2.loja_nova_meses:
                s2.append(Sinal("Loja/domínio novo", p2.loja_nova,
                                f"{num_br(a.idade_loja_meses)} meses (< {num_br(p2.loja_nova_meses)})"))
            else:
                s2.append(Sinal("Idade da loja", 0, f"{num_br(a.idade_loja_meses)} meses"))
        else:
            s2.append(Sinal("Idade da loja", 0, "não disponível"))
        if p2.estoque_sem_numero and a.estoque.casefold().startswith("não"):
            s2.append(Sinal("Estoque sem número", p2.estoque_sem_numero, a.estoque))
        if p2.grade_completa and a.tamanhos:
            t = f" {a.tamanhos} "
            if " 34 " in t and " 43 " in t:
                s2.append(Sinal("Grade completa 34-43", p2.grade_completa, a.tamanhos))
        lojas_cores = self._lojas_com_mesmas_cores(a, contexto)
        if lojas_cores:
            s2.append(Sinal("Cores idênticas às de outra loja", p2.cores_identicas,
                            f"mesma lista ({a.variacoes}) em: {', '.join(lojas_cores)}"))
        trechos = [x for x in cfg.trechos_nome_loja if x in a.vendedor.casefold()]
        if trechos:
            s2.append(Sinal("Nome da loja com grife/outlet/imports/atacado", p2.nome_loja,
                            f"{a.vendedor} (contém {', '.join(trechos)})"))
        # sinais de anúncio legítimo (só atenuam)
        legit = p2.termos_tecnicos if tecnicos else 0
        if tecnicos:
            aplicado = max(p2.limite_atenuacao, legit)
            s2.append(Sinal("Termos técnicos do fabricante (indica legítimo)", aplicado,
                            ", ".join(f'"{t}"' for t in tecnicos)
                            + (f" (peso {legit:g}, limitado a {p2.limite_atenuacao:g})" if aplicado != legit else "")))
        if loja_ok:
            s2.append(Sinal("Loja legítima reconhecida (indica legítimo)", p2.loja_legitima,
                            loja.detalhe if loja else "conferida pelo pesquisador (coluna Loja legítima reconhecida)"))
        if a.titulo:
            positivos = sum(s.pontos for s in s2 if "indica legítimo" not in s.nome)
            is_v2 = positivos + max(p2.limite_atenuacao, legit) + (p2.loja_legitima if loja_ok else 0)
        else:
            is_v2 = None
        classe_v2 = _classe(is_v2, p2.limite_alta, p2.limite_moderada)


        return Resultado(
            anuncio=a, razao_preco=razao, faixa_preco=faixa,
            termos_encontrados=registrados, termos_fortes=fortes, termos_tecnicos=tecnicos,
            is_v1=is_v1, classe_v1=classe_v1, sinais_v1=s1,
            is_v2=is_v2, classe_v2=classe_v2, sinais_v2=s2,
            suspeito_so_preco=None if razao is None else faixa > 0,
            loja=loja, loja_legitima=loja_ok,
        )

    def avaliar_base(self) -> list[Resultado]:
        return [self.avaliar(a, self.base) for a in self.base]
