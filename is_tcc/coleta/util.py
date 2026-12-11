"""Funções auxiliares da coleta: números no formato brasileiro, datas e domínio."""
from __future__ import annotations

import json
import re
import ssl
import unicodedata
import urllib.request
from datetime import date, datetime
from urllib.parse import urlparse

AGENTE = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")


def preco_br(s) -> float | None:
    """'1.234,56' / 'R$ 98,73' / '149' -> float."""
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    s = str(s).replace("R$", "").replace("\xa0", " ").strip()
    m = re.search(r"\d[\d.]*(,\d{1,2})?", s)
    if not m:
        return None
    t = m.group(0)
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", t):
        t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def quantidade_br(s) -> float | None:
    """'1,4mil' -> 1400; '+70 mil' -> 70000; '13,3mil' -> 13300; '488' -> 488."""
    if s is None:
        return None
    t = str(s).lower().replace("+", "").replace("\xa0", " ").strip()
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(mil|k)?", t)
    if not m:
        return None
    n = m.group(1)
    if m.group(2):
        v = float(n.replace(",", "."))
        return round(v * 1000)
    return float(n.replace(".", "").replace(",", "."))


def meses_desde(texto: str | None) -> float | None:
    """'3 meses atrás' -> 3; '6 anos atrás' -> 72; '1 ano' -> 12; 'dias' -> 0,5."""
    if not texto:
        return None
    t = texto.lower()
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(ano|mes|mês|semana|dia)", t)
    if not m:
        return None
    n = float(m.group(1).replace(",", "."))
    un = m.group(2)
    if un.startswith("ano"):
        return n * 12
    if un.startswith("m"):
        return n
    if un.startswith("semana"):
        return round(n / 4.35, 1)
    return round(n / 30.4, 1)


def meses_entre(d0: date, d1: date | None = None) -> float:
    d1 = d1 or date.today()
    return round((d1 - d0).days / 30.4, 1)


def dominio(url: str) -> str:
    h = urlparse(url).netloc.lower()
    return h[4:] if h.startswith("www.") else h


def sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def get_json(url: str, timeout: int = 20):
    req = urllib.request.Request(url, headers={"User-Agent": AGENTE, "Accept": "application/json"})
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def idade_dominio(url: str) -> tuple[float | None, str]:
    """Idade do domínio em meses pelo RDAP (registro.br para .br; rdap.org para os demais)."""
    d = dominio(url)
    partes = d.split(".")
    # domínio registrável: últimos 3 rótulos para .com.br etc., 2 para .com
    base = ".".join(partes[-3:]) if d.endswith(".br") and len(partes) >= 3 else ".".join(partes[-2:])
    fonte = "https://rdap.registro.br/domain/" if base.endswith(".br") else "https://rdap.org/domain/"
    try:
        j = get_json(fonte + base)
        for ev in j.get("events", []):
            if ev.get("eventAction") == "registration":
                dt = datetime.fromisoformat(ev["eventDate"].replace("Z", "+00:00")).date()
                return meses_entre(dt), f"Registro do domínio (RDAP) {dt.isoformat()}"
    except Exception as e:  # noqa: BLE001
        return None, f"RDAP indisponível ({type(e).__name__})"
    return None, "RDAP sem data de registro"


def nome_arquivo(s: str, limite: int = 60) -> str:
    s = re.sub(r'[\\/:*?"<>|]+', " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:limite].strip() or "sem_nome"
