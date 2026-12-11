"""Reconhecimento de lojas legítimas.

É uma informação de apoio à classificação manual: não altera o IS v1, o IS v2
nem o critério só de preço, cujos critérios estão congelados desde 29/10/2026.

Fontes, da mais forte para a mais fraca:
  1. Site oficial da marca (ous.com.br).
  2. Revendedor que consta na lista oficial publicada pela marca
     (ous.com.br/nossas-lojas), salva em dados/revendedores_ous.json com a
     data da consulta. Para atualizar a lista, salve de novo esse arquivo.
  3. Loja oficial verificada pela plataforma (selo "Loja oficial" ou
     "Shopee Mall" na Shopee e "Loja oficial" no Mercado Livre). O selo
     "Indicado" da Shopee não conta: ele não verifica a loja.
  4. Anúncio vendido e entregue pela própria Netshoes.

Na lista de revendedores, a comparação é feita pelo nome: o nome do vendedor
(ou o domínio, nos sites próprios) é comparado ao nome do revendedor.
  - "exato": os nomes coincidem (ignorando acentos, espaços e pontuação),
    ou o domínio é o nome do revendedor (visualshop.com.br = VISUAL SHOP).
  - "aproximado": coincidem só depois de retirar palavras genéricas como
    loja, shop, skate, store e surf (lokalskate.com.br ~ LOKAL SKATE SHOP).
    Precisa de conferência: uma loja falsa pode usar um nome parecido.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

ARQUIVO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados", "revendedores_ous.json")

# tipos usados também na aba Evidências da planilha
REVENDEDOR = "Revendedor na lista oficial da Öus"
LOJA_OFICIAL = "Loja oficial verificada pela plataforma"
NETSHOES = "Vendido e entregue pela própria Netshoes"
SITE_MARCA = "Site oficial da marca"

_JURIDICO = {"ltda", "me", "eireli", "epp", "sa", "comercio", "com", "de", "do", "da", "e"}
_GENERICOS = ("oficial", "official", "skateshop", "surfshop", "shop", "store", "skate", "surf",
              "loja", "lojas", "calcados", "sports", "sport", "wear", "co", "br", "online")


@dataclass
class LojaLegitima:
    tipo: str            # um dos tipos acima
    grau: str            # "exato" ou "aproximado"
    detalhe: str         # texto para o usuário e para a coluna de evidência
    fonte: str

    @property
    def confirmada(self) -> bool:
        """Serve como evidência independente sem conferência adicional."""
        return self.grau == "exato"

    def linha(self) -> str:
        if self.confirmada:
            return f"Loja legítima reconhecida: {self.detalhe}."
        return f"Possível loja legítima (conferir): {self.detalhe}."


def _sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def _palavras(nome: str) -> list[str]:
    s = _sem_acento(nome or "").lower()
    return [p for p in re.split(r"[^a-z0-9]+", s) if p and p not in _JURIDICO]


def _compacto(nome: str) -> str:
    return "".join(_palavras(nome))


def _nucleo(compacto: str) -> str:
    """Retira prefixos e sufixos genéricos: 'lojaexemplo' -> 'exemplo', 'lokalskate' -> 'lokal'."""
    s = compacto
    mudou = True
    while mudou:
        mudou = False
        if s.startswith("loja") and len(s) > 7:
            s, mudou = s[4:], True
        for g in _GENERICOS:
            if s.endswith(g) and len(s) - len(g) >= 3:
                s, mudou = s[: -len(g)], True
                break
    return s


def _dominio(url_ou_nome: str) -> str:
    s = (url_ou_nome or "").lower().strip()
    s = re.sub(r"^[a-z]+://", "", s).split("/")[0]
    s = re.sub(r"^www\.", "", s)
    return s if "." in s and " " not in s else ""


@lru_cache(maxsize=1)
def revendedores() -> tuple[dict, str]:
    """{nome compacto: (nome, cidade/UF)} e a descrição da fonte."""
    if not os.path.exists(ARQUIVO):
        return {}, ""
    with open(ARQUIVO, encoding="utf-8") as f:
        d = json.load(f)
    lista = {}
    for item in d.get("lojas", []):
        nome, cidade, uf = (item.split("|") + ["", ""])[:3]
        k = _compacto(nome)
        if k:
            lista.setdefault(k, (nome.strip(), f"{cidade.strip().title()}/{uf.strip()}"))
    data = (d.get("data") or "")[:10]
    return lista, f"lista de revendedores de {d.get('fonte', 'ous.com.br/nossas-lojas')}, consultada em {data}"


def _na_lista(chave: str, dominio: bool) -> LojaLegitima | None:
    lista, fonte = revendedores()
    if len(chave) < 3:
        return None
    if chave in lista:
        nome, local = lista[chave]
        return LojaLegitima(REVENDEDOR, "exato", f"{nome} ({local}) consta na lista oficial de revendedores da Öus", fonte)
    nucleo = _nucleo(chave)
    if len(nucleo) < 4:
        return None
    for k, (nome, local) in lista.items():
        if _nucleo(k) == nucleo:
            return LojaLegitima(REVENDEDOR, "aproximado",
                                f"nome parecido com {nome} ({local}), da lista oficial de revendedores da Öus", fonte)
    return None


def reconhecer_loja(vendedor: str = "", plataforma: str = "", url: str = "", selo: str = "") -> LojaLegitima | None:
    """Indica se o vendedor do anúncio é uma loja legítima conhecida."""
    plat = _sem_acento(plataforma or "").lower()
    vend = (vendedor or "").strip()
    dom = _dominio(url) if "site" in plat else ""
    dom = dom or _dominio(vend)

    if dom.endswith("ous.com.br"):
        return LojaLegitima(SITE_MARCA, "exato", "anúncio no site oficial da marca", dom)
    if "netshoes" in plat and vend.casefold() == "netshoes":
        return LojaLegitima(NETSHOES, "exato", "vendido e entregue pela própria Netshoes", "página do anúncio")

    achado = None
    if dom:
        achado = _na_lista(_compacto(dom.split(".")[0]), True)
    if (achado is None or not achado.confirmada) and vend and not _dominio(vend):
        por_nome = _na_lista(_compacto(vend), False)
        if por_nome and (achado is None or por_nome.confirmada):
            achado = por_nome
    if achado and achado.confirmada:
        return achado

    s = (selo or "").casefold()
    if s.startswith("sim") and ("oficial" in s or "mall" in s):
        return LojaLegitima(LOJA_OFICIAL, "exato", f"selo de loja oficial da plataforma ({selo.strip()})", "página do anúncio")
    return achado
