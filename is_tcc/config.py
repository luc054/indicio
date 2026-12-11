"""Monta a configuração do índice.

A configuração oficial vem de criterios.py (config_padrao). A leitura das
abas "Critérios IS" e "Termos" da planilha (ler_config_planilha) serve para
conferir se a cópia da planilha continua igual ao código.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields

from . import criterios
from .xlsx import abas, ler_aba


@dataclass
class Termo:
    termo: str          # texto buscado
    grupo: str          # ex.: "A - Admite cópia"
    buscar_em: str      # "Título" ou "Título e descrição"
    pontua: bool        # True se entra no critério de termos fortes

    @property
    def letra_grupo(self) -> str:
        return self.grupo.strip()[:1].upper()


@dataclass
class ParametrosV1:
    peso_preco: float
    peso_termos: float
    peso_vendedor: float
    faixa1_preco: float
    faixa2_preco: float
    limite_alta: float
    limite_moderada: float


@dataclass
class ParametrosV2:
    preco_faixa1: float
    preco_faixa2: float
    preco_faixa1_limite: float
    termo_forte: float
    vendedor_recorrente: float
    loja_nova: float
    estoque_sem_numero: float
    grade_completa: float
    cores_identicas: float
    nome_loja: float
    termos_tecnicos: float
    loja_nova_meses: float
    limite_atenuacao: float
    loja_legitima: float
    limite_alta: float
    limite_moderada: float


@dataclass
class Config:
    v1: ParametrosV1
    v2: ParametrosV2
    termos: list[Termo] = field(default_factory=list)
    trechos_nome_loja: tuple = criterios.TRECHOS_NOME_LOJA
    origem: str = "criterios.py"

    @property
    def termos_fortes(self) -> list[Termo]:
        return [t for t in self.termos if t.pontua]

    @property
    def termos_tecnicos(self) -> list[Termo]:
        return [t for t in self.termos if t.letra_grupo == "H"]

    @property
    def termos_registrados(self) -> list[Termo]:
        """Termos listados no relatório (todos menos os técnicos)."""
        return [t for t in self.termos if t.letra_grupo not in ("G", "H")]


def config_padrao() -> Config:
    """Configuração oficial, definida em criterios.py."""
    termos = [Termo(texto, g["grupo"], onde, g["pontua"])
              for g in criterios.GRUPOS_DE_TERMOS for texto, onde in g["termos"]]
    return Config(v1=ParametrosV1(**criterios.PESOS_V1),
                  v2=ParametrosV2(**criterios.PESOS_V2),
                  termos=termos)


# ---------------------------------------------------------------- planilha
# linha da coluna B da aba "Critérios IS" para cada parâmetro
_LINHAS_V1 = {"peso_preco": 3, "peso_termos": 4, "peso_vendedor": 5, "faixa1_preco": 11,
              "faixa2_preco": 12, "limite_alta": 13, "limite_moderada": 14}
_LINHAS_V2 = {"preco_faixa1": 25, "preco_faixa2": 26, "preco_faixa1_limite": 36, "termo_forte": 27, "vendedor_recorrente": 28,
              "loja_nova": 29, "estoque_sem_numero": 30, "grade_completa": 31, "cores_identicas": 32,
              "nome_loja": 33, "termos_tecnicos": 35, "loja_nova_meses": 37, "limite_atenuacao": 38,
              "limite_alta": 39, "limite_moderada": 40, "loja_legitima": 44}


def _num(valor, padrao):
    try:
        return float(valor)
    except (TypeError, ValueError):
        return padrao


def ler_config_planilha(caminho_planilha: str) -> Config:
    """Lê pesos, limites e termos das abas da planilha."""
    base = config_padrao()
    nomes = abas(caminho_planilha)
    if "Critérios IS" in nomes:
        b = {i: (linha[1] if len(linha) > 1 else None)
             for i, linha in enumerate(ler_aba(caminho_planilha, "Critérios IS"), start=1)}
        for nome, linha in _LINHAS_V1.items():
            setattr(base.v1, nome, _num(b.get(linha), getattr(base.v1, nome)))
        for nome, linha in _LINHAS_V2.items():
            setattr(base.v2, nome, _num(b.get(linha), getattr(base.v2, nome)))
    if "Termos" in nomes:
        base.termos = []
        for linha in ler_aba(caminho_planilha, "Termos")[1:]:
            termo, grupo, buscar_em, pontua = (list(linha) + [None] * 4)[:4]
            if termo is None or str(termo).strip() == "":
                continue
            base.termos.append(Termo(str(termo).strip(), str(grupo or ""),
                                     str(buscar_em or criterios.TITULO_E_DESCRICAO).strip(),
                                     str(pontua or "").strip().lower() == "sim"))
    base.origem = "planilha"
    return base


def comparar(codigo: Config, planilha: Config) -> list[str]:
    """Lista as diferenças entre a configuração do código e a da planilha."""
    dif = []
    for versao in ("v1", "v2"):
        a, b = getattr(codigo, versao), getattr(planilha, versao)
        for f in fields(a):
            va, vb = getattr(a, f.name), getattr(b, f.name)
            if abs(float(va) - float(vb)) > 1e-9:
                dif.append(f"IS {versao} - {f.name}: código {va:g} x planilha {vb:g}")
    chave = lambda t: t.termo.casefold()
    tc = {chave(t): t for t in codigo.termos}
    tp = {chave(t): t for t in planilha.termos}
    for k in sorted(tc.keys() - tp.keys()):
        dif.append(f'Termo "{tc[k].termo}" está no código e não na planilha')
    for k in sorted(tp.keys() - tc.keys()):
        dif.append(f'Termo "{tp[k].termo}" está na planilha e não no código')
    for k in sorted(tc.keys() & tp.keys()):
        a, b = tc[k], tp[k]
        if a.pontua != b.pontua:
            dif.append(f'Termo "{a.termo}": pontua no código={a.pontua}, na planilha={b.pontua}')
        if a.buscar_em.casefold() != b.buscar_em.casefold():
            dif.append(f'Termo "{a.termo}": busca em "{a.buscar_em}" no código, "{b.buscar_em}" na planilha')
        if a.letra_grupo != b.letra_grupo:
            dif.append(f'Termo "{a.termo}": grupo {a.letra_grupo} no código, {b.letra_grupo} na planilha')
    return dif
