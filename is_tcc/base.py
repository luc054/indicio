"""Leitura da aba Anúncios da planilha.

As colunas são localizadas pelo nome do cabeçalho, não pela letra, para que
a ferramenta continue funcionando se colunas forem inseridas ou removidas.
"""
from __future__ import annotations

from .indice import Anuncio
from .xlsx import ler_aba

# campo do Anuncio -> trecho do cabeçalho na planilha
COLUNAS = {
    "id": "ID do Anúncio",
    "plataforma": "Plataforma de Origem",
    "url": "URL do Anúncio",
    "titulo": "Título do Anúncio",
    "descricao": "Descrição do produto",
    "preco": "Preço Anunciado",
    "preco_ref": "Preço de Referência",
    "vendedor": "Vendedor",
    "classificacao_manual": "Classificação Manual",
    "conjunto": "Conjunto",
    "nivel_evidencia": "Nível de evidência",
    "evidencia": "Evidência da classificação",
    "idade_loja_meses": "Idade da loja",
    "tamanhos": "Tamanhos oferecidos",
    "estoque": "Estoque informado",
    "variacoes": "Variações (cores) anunciadas",
    "selo": "Selo oficial",
    "loja_legitima": "Loja legítima reconhecida",
}

# Colunas calculadas pela planilha, usadas só para conferência.
COLUNAS_PLANILHA = {
    "is_v1": "Índice de Suspeição (IS)",
    "classe_v1": "Classificação de Risco",
    "is_v2": "IS v2 (pontos)",
    "classe_v2": "Classificação de Risco v2",
}


def _mapa(cabecalho: list[str], nomes: dict) -> dict:
    mapa = {}
    for campo, trecho in nomes.items():
        candidatos = [i for i, h in enumerate(cabecalho) if h and h.strip().lower().startswith(trecho.lower())]
        if not candidatos:
            candidatos = [i for i, h in enumerate(cabecalho) if h and trecho.lower() in h.lower()]
        if candidatos:
            mapa[campo] = candidatos[0]
    return mapa


def ler_anuncios(caminho: str, aba: str = "Anúncios") -> tuple[list[Anuncio], list[dict]]:
    """Devolve os anúncios e, em paralelo, os valores calculados pela planilha."""
    linhas = iter(ler_aba(caminho, aba))
    cab = [str(c) if c is not None else "" for c in next(linhas)]
    mapa = _mapa(cab, COLUNAS)
    # "Classificação de Risco" também casa com "Classificação de Risco v2": usar igualdade
    mapa_pl = {}
    for campo, nome in COLUNAS_PLANILHA.items():
        for i, h in enumerate(cab):
            if h.strip() == nome:
                mapa_pl[campo] = i
    faltando = [c for c in ("id", "titulo", "preco", "preco_ref") if c not in mapa]
    if faltando:
        raise ValueError(f"Colunas não encontradas na aba {aba}: {faltando}")

    anuncios, planilha = [], []
    for linha in linhas:
        valor = lambda campo: linha[mapa[campo]] if campo in mapa and mapa[campo] < len(linha) else None
        if not valor("id") or not valor("titulo"):
            continue
        anuncios.append(Anuncio.de_dict({c: valor(c) for c in COLUNAS}))
        planilha.append({c: (linha[i] if i < len(linha) else None) for c, i in mapa_pl.items()})
    return anuncios, planilha
