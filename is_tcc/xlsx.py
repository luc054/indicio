"""Leitura da planilha .xlsx com o openpyxl."""
from __future__ import annotations

import glob
import json
import os
import sys

try:
    import openpyxl
except ImportError:  # pragma: no cover
    sys.exit("O openpyxl não está instalado. No terminal do VS Code, rode:\n"
             "    python -m pip install openpyxl")


def abas(caminho: str) -> list[str]:
    wb = openpyxl.load_workbook(caminho, read_only=True)
    nomes = list(wb.sheetnames)
    wb.close()
    return nomes


def ler_aba(caminho: str, aba: str) -> list[list]:
    """Devolve as linhas da aba como listas de valores (fórmulas já calculadas)."""
    wb = openpyxl.load_workbook(caminho, data_only=True, read_only=True)
    if aba not in wb.sheetnames:
        wb.close()
        raise KeyError(f"Aba '{aba}' não encontrada na planilha")
    linhas = [list(l) for l in wb[aba].iter_rows(values_only=True)]
    wb.close()
    return linhas


NOME_ONLINE = "Base_Dados_Anuncios_TCC.xlsx"
ARQ_CONFIG = "config_local.json"


def planilha_onedrive(pasta_ferramenta: str | None = None) -> str | None:
    """Caminho da planilha sincronizada pelo OneDrive da UFPR (a mesma do Excel Online).

    Usa o caminho salvo em config_local.json, se houver; senão procura o arquivo
    Base_Dados_Anuncios_TCC.xlsx nas pastas "OneDrive - ..." da pasta do usuário.
    """
    if pasta_ferramenta:
        cfg = os.path.join(pasta_ferramenta, ARQ_CONFIG)
        if os.path.exists(cfg):
            try:
                with open(cfg, encoding="utf-8") as f:
                    p = json.load(f).get("planilha_onedrive")
                if p and os.path.exists(p):
                    return p
            except (OSError, ValueError):
                pass
    casa = os.path.expanduser("~")
    raizes = glob.glob(os.path.join(casa, "OneDrive - *")) + glob.glob(os.path.join(casa, "OneDrive*UFPR*"))
    achados = []
    for raiz in dict.fromkeys(raizes):
        for pasta, subpastas, arquivos in os.walk(raiz):
            if pasta[len(raiz):].count(os.sep) >= 4:     # não desce demais
                subpastas[:] = []
            if NOME_ONLINE in arquivos:
                achados.append(os.path.join(pasta, NOME_ONLINE))
    if not achados:
        return None
    escolhido = max(achados, key=os.path.getmtime)
    if pasta_ferramenta:
        try:
            with open(os.path.join(pasta_ferramenta, ARQ_CONFIG), "w", encoding="utf-8") as f:
                json.dump({"planilha_onedrive": escolhido}, f, ensure_ascii=False, indent=2)
        except OSError:
            pass
    return escolhido


def achar_planilha(pasta_ferramenta: str) -> str | None:
    """Usa a planilha sincronizada do OneDrive, se existir; senão a cópia local mais recente
    (pasta atual, pasta da ferramenta ou pasta acima)."""
    online = planilha_onedrive(pasta_ferramenta)
    if online:
        return online
    candidatos = []
    for pasta in (os.getcwd(), pasta_ferramenta, os.path.dirname(pasta_ferramenta)):
        candidatos += glob.glob(os.path.join(pasta, "Base_Dados_Anuncios_TCC*.xlsx"))
    candidatos = [c for c in set(candidatos) if not os.path.basename(c).startswith("~$")]
    if not candidatos:
        return None
    return max(candidatos, key=os.path.getmtime)
