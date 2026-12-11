"""Padronização do texto e busca de termos por palavra inteira.

Reproduz as colunas auxiliares Y e Z da planilha: quebras de linha e os
sinais abaixo viram espaço, os espaços repetidos são reduzidos a um e o
texto fica cercado por um espaço de cada lado. Um termo só é encontrado
quando aparece isolado (" termo "), sem diferenciar maiúsculas.
"""
from __future__ import annotations

import re

# Mesmos caracteres substituídos por espaço na fórmula da planilha.
# O ":" não está na lista, para que "1:1" continue sendo encontrado.
SEPARADORES = "\n\r\t,.!?()/-|\"*–—;[]<>+_"
_TABELA = str.maketrans({c: " " for c in SEPARADORES})


def normalizar(texto: str | None) -> str:
    if not texto:
        return ""
    t = str(texto).translate(_TABELA)
    t = re.sub(r" +", " ", t).strip()
    return f" {t} ".lower()


def contem_termo(texto_normalizado: str, termo: str) -> bool:
    termo = re.sub(r" +", " ", termo.strip()).lower()
    if not termo:
        return False
    return f" {termo} " in texto_normalizado


def termos_encontrados(titulo_norm: str, completo_norm: str, termos) -> list:
    """Devolve os objetos Termo encontrados, respeitando o campo 'buscar_em'."""
    achados = []
    for t in termos:
        alvo = titulo_norm if t.buscar_em.strip().lower() == "título" else completo_norm
        if contem_termo(alvo, t.termo):
            achados.append(t)
    return achados
