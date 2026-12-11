"""Busca do modelo original no catálogo da Öus (API pública da loja VTEX em ous.com.br)."""
from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass, field

from .util import get_json, sem_acento

API = "https://www.ous.com.br/api/catalog_system/pub/products/search"

MODELOS = ["imigrante", "fluente", "2k", "sousa", "gomes", "bets", "nomade", "pista", "suite", "sunset"]

# palavras do título que não ajudam a achar o modelo
VAZIAS = set("""
tenis tênis ous o u s original originais legitimo legitima masculino feminino unissex skate skatista
casual estiloso confortavel conforto lancamento novo nova envio imediato gratuito gratis promocao
oferta de do da dos das e com para ao a o em no na sapatenis calcado sapato adulto adultos sem genero
camurca mesh refletivo board super top linha modelo cor tamanho numeracao essencial
""".split())

SINONIMOS = {
    "preto": "prt", "pto": "prt", "prt": "prt", "black": "prt",
    "branco": "bco", "bco": "bco", "white": "bco", "brc": "bco",
    "cinza": "cinza", "gray": "cinza", "grey": "cinza",
    "furta": "furta", "cor": "",
    "notorio": "notorio",
}


@dataclass
class ModeloOficial:
    nome: str
    preco: float | None
    url: str
    imagens: list[str] = field(default_factory=list)
    pontos: float = 0


def _tokens(s: str) -> list[str]:
    s = sem_acento(s.lower())
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    out = []
    for w in s.split():
        if w in VAZIAS or re.fullmatch(r"\d{2}", w):
            continue
        w = SINONIMOS.get(w, w)
        if w:
            out.append(w)
    return out


def modelo_no_titulo(titulo: str) -> str | None:
    t = sem_acento(titulo.lower())
    t = t.replace("söusa", "sousa")
    for m in MODELOS:
        if re.search(rf"\b{m}\b", t):
            return m
    return None


def _buscar(termo: str, ate: int = 49) -> list[dict]:
    url = f"{API}?ft={urllib.parse.quote(termo)}&_from=0&_to={ate}"
    try:
        r = get_json(url)
        return r if isinstance(r, list) else []
    except Exception:  # noqa: BLE001
        return []


def _imagem_grande(u: str) -> str:
    return re.sub(r"/ids/(\d+)(-[^/]*)?/", r"/ids/\1-1200-auto/", u)


EXPANDIR = {"prt": ["prt", "preto", "pto"], "bco": ["bco", "branco"]}


def consultas(titulo: str, descricao: str = "") -> list[str]:
    """Buscas feitas no catálogo: o título inteiro e o modelo combinado com cada palavra."""
    modelo = modelo_no_titulo(titulo) or modelo_no_titulo(descricao[:400])
    alvo = _tokens(titulo)
    if not modelo:
        return [" ".join(alvo[:4]) or titulo]
    resto = [w for w in alvo if w != modelo][:5]
    termos = [" ".join([modelo] + resto)] if resto else []
    for w in resto:
        for v in EXPANDIR.get(w, [w]):
            termos.append(f"{modelo} {v}")
    termos.append(modelo)
    return list(dict.fromkeys(termos))


def buscar_original(titulo: str, descricao: str = "", limite: int = 6) -> list[ModeloOficial]:
    """Devolve os modelos do catálogo oficial mais parecidos com o título do anúncio."""
    modelo = modelo_no_titulo(titulo) or modelo_no_titulo(descricao[:400])
    alvo = _tokens(titulo)
    termos = consultas(titulo, descricao)

    vistos, produtos = set(), []
    for termo in termos:
        for p in _buscar(termo):
            if p.get("productId") in vistos or not re.search(r"t[eê]nis", p.get("productName", ""), re.I):
                continue
            vistos.add(p.get("productId"))
            produtos.append(p)

    alvo_set = set(alvo)
    res = []
    for p in produtos:
        nome = p.get("productName", "")
        tk = set(_tokens(nome))
        comum = alvo_set & tk
        pontos = len(comum) - 0.25 * len(tk - alvo_set)
        if "gtx" in alvo_set and "gtx" not in tk:
            pontos -= 1
        if "gtx" in tk and "gtx" not in alvo_set:
            pontos -= 0.5
        if "serie" in tk and not ({"serie", "x"} & alvo_set):
            pontos -= 0.5
        item = (p.get("items") or [{}])[0]
        oferta = ((item.get("sellers") or [{}])[0]).get("commertialOffer", {})
        preco = oferta.get("ListPrice") or oferta.get("Price")
        res.append(ModeloOficial(
            nome=re.sub(r"^T[eê]nis\s+", "", nome).strip(),
            preco=float(preco) if preco else None,
            url=f"https://www.ous.com.br/{p.get('linkText')}/p",
            imagens=[_imagem_grande(i.get("imageUrl", "")) for i in item.get("images", []) if i.get("imageUrl")],
            pontos=pontos,
        ))
    res.sort(key=lambda m: -m.pontos)
    return res[:limite]


def pasta_modelo(nome_oficial: str) -> tuple[str, str]:
    """('Fluente', 'Fluente GTX Cinza Neblina Essencial') a partir do nome oficial."""
    nome = sem_acento(re.sub(r"^T[eê]nis\s+", "", nome_oficial)).strip()
    nome = re.sub(r'[\\/:*?"<>|]+', " ", nome)
    m = modelo_no_titulo(nome) or nome.split()[0].lower()
    familia = {"imigrante": "Imigrante", "fluente": "Fluente", "2k": "2K", "sousa": "Sousa",
               "gomes": "Gomes", "bets": "Bets"}.get(m, nome.split()[0].title())
    return familia, nome
