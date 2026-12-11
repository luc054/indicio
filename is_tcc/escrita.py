"""Gravação de um anúncio novo na aba Anúncios da planilha (sincronizada pelo OneDrive ou cópia local).

A linha nova copia a formatação e as fórmulas da última linha preenchida (com as
referências ajustadas para a nova linha) e recebe os dados coletados nas colunas de
dados, localizadas pelo nome do cabeçalho.
"""
from __future__ import annotations

import os
import re
import shutil
from copy import copy
from datetime import datetime

import openpyxl
from openpyxl.formula.translate import Translator
from openpyxl.worksheet.formula import ArrayFormula

ABA = "Anúncios"

# chave -> início do cabeçalho na planilha
CABECALHOS = {
    "id": "ID do Anúncio", "plataforma": "Plataforma de Origem", "url": "URL do Anúncio",
    "data": "Data da Coleta", "titulo": "Título do Anúncio", "descricao": "Descrição do produto",
    "preco": "Preço Anunciado", "preco_ref": "Preço de Referência", "url_original": "URL do produto original",
    "img_anuncio": "Caminho da Imagem - Anúncio", "img_oficial": "Caminho da Imagem - Produto oficial",
    "vendedor": "Vendedor", "classificacao": "Classificação Manual", "obs": "Observações",
    "conjunto": "Conjunto", "nivel": "Nível de evidência", "evidencia": "Evidência da classificação",
    "data_sinais": "Data da coleta dos sinais", "idade": "Idade da loja", "fonte_idade": "Fonte da idade",
    "seguidores": "Seguidores da loja", "avaliacoes": "Avaliações da loja", "produtos": "Produtos na loja",
    "vendidos": "Vendidos", "selo": "Selo oficial", "tamanhos": "Tamanhos oferecidos",
    "estoque": "Estoque informado", "cores": "Variações (cores) anunciadas",
    "loja_legitima": "Loja legítima reconhecida",
}


def _e_formula(v) -> bool:
    return isinstance(v, ArrayFormula) or (isinstance(v, str) and v.startswith("="))


class PlanilhaLocal:
    def __init__(self, caminho: str):
        self.caminho = caminho
        self.wb = openpyxl.load_workbook(caminho)
        if ABA not in self.wb.sheetnames:
            raise KeyError(f"Aba '{ABA}' não encontrada")
        self.ws = self.wb[ABA]
        cab = [str(c.value or "").strip() for c in self.ws[1]]
        self.col = {}
        for chave, trecho in CABECALHOS.items():
            for i, h in enumerate(cab, start=1):
                if h.lower().startswith(trecho.lower()):
                    self.col[chave] = i
                    break
        faltando = [k for k in ("id", "url", "titulo", "preco", "preco_ref") if k not in self.col]
        if faltando:
            raise ValueError(f"Colunas não encontradas na aba {ABA}: {faltando}")

    # ------------------------------------------------------------------ leitura
    def ultima_linha(self) -> int:
        c = self.col["id"]
        for r in range(self.ws.max_row, 1, -1):
            if self.ws.cell(r, c).value not in (None, ""):
                return r
        return 1

    def proximo_id(self, deslocamento: int = 0) -> str:
        nums = []
        for r in range(2, self.ws.max_row + 1):
            v = str(self.ws.cell(r, self.col["id"]).value or "")
            m = re.fullmatch(r"SP(\d+)", v.strip())
            if m:
                nums.append(int(m.group(1)))
        return f"SP{(max(nums) + 1 if nums else 1) + deslocamento:04d}"

    def urls(self) -> list[tuple[str, str]]:
        """[(id, url)] de todos os anúncios da base."""
        out = []
        for r in range(2, self.ultima_linha() + 1):
            out.append((str(self.ws.cell(r, self.col["id"]).value or ""),
                        str(self.ws.cell(r, self.col["url"]).value or "")))
        return out

    # ------------------------------------------------------------------ escrita
    def adicionar(self, valores: dict) -> int:
        ws = self.ws
        orig = self.ultima_linha()
        nova = orig + 1
        if orig < 2:
            raise ValueError("A planilha não tem nenhuma linha de anúncio para servir de modelo.")
        for c in range(1, ws.max_column + 1):
            src, dst = ws.cell(orig, c), ws.cell(nova, c)
            if src.has_style:
                dst._style = copy(src._style)
            v = src.value
            if isinstance(v, ArrayFormula):
                texto = Translator(v.text, origin=src.coordinate).translate_formula(dst.coordinate)
                dst.value = ArrayFormula(ref=dst.coordinate, text=texto)
            elif _e_formula(v):
                dst.value = Translator(v, origin=src.coordinate).translate_formula(dst.coordinate)
            else:
                dst.value = None
        if ws.row_dimensions[orig].height:
            ws.row_dimensions[nova].height = ws.row_dimensions[orig].height
        for chave, valor in valores.items():
            if chave in self.col and valor not in (None, ""):
                ws.cell(nova, self.col[chave]).value = valor
        return nova

    def salvar(self, pasta_backup: str | None = None) -> str | None:
        backup = None
        if pasta_backup:
            os.makedirs(pasta_backup, exist_ok=True)
            backup = os.path.join(pasta_backup, datetime.now().strftime("%Y%m%d_%H%M%S_") +
                                  os.path.basename(self.caminho))
            shutil.copy2(self.caminho, backup)
        # o Excel recalcula todas as fórmulas ao abrir o arquivo
        self.wb.calculation.fullCalcOnLoad = True
        self.wb.save(self.caminho)       # PermissionError é tratado por quem chama
        return backup
