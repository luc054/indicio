"""Gera o painel interativo (.html) com a análise, os anúncios e as métricas.

O painel é um único arquivo .html, sem dependências externas: abre no
navegador mesmo sem internet. Os dados ficam embutidos no próprio arquivo.
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict
from datetime import datetime

from . import criterios
from .config import Config
from .indice import Resultado, nomes_preco_v2
from .metricas import positivo, rotulo

MODELO = os.path.join(os.path.dirname(__file__), "painel_modelo.html")


def _pesos_sinais(cfg: Config) -> dict:
    v = cfg.v2
    nome1, nome2 = nomes_preco_v2(cfg)
    return {
        nome1: v.preco_faixa1,
        nome2: v.preco_faixa2,
        "Termo forte": v.termo_forte,
        "Vendedor recorrente": v.vendedor_recorrente,
        "Loja/domínio novo": v.loja_nova,
        "Estoque sem número": v.estoque_sem_numero,
        "Grade completa 34-43": v.grade_completa,
        "Cores idênticas às de outra loja": v.cores_identicas,
        "Nome da loja com grife/outlet/imports/atacado": v.nome_loja,
        "Termos técnicos do fabricante (indica legítimo)": max(v.termos_tecnicos, v.limite_atenuacao),
        "Loja legítima reconhecida (indica legítimo)": v.loja_legitima,
    }


def _anuncio(r: Resultado) -> dict:
    a = r.anuncio
    return {
        "id": a.id, "titulo": a.titulo, "plataforma": a.plataforma, "vendedor": a.vendedor, "url": a.url,
        "conjunto": a.conjunto, "rotulo": rotulo(r), "positivo": positivo(r),
        "evidencia": a.evidencia,
        "preco": a.preco, "preco_ref": a.preco_ref, "razao": r.razao_preco,
        "is_v1": r.is_v1, "classe_v1": r.classe_v1, "is_v2": r.is_v2, "classe_v2": r.classe_v2,
        "so_preco": r.suspeito_so_preco,
        "termos_fortes": r.termos_fortes, "termos_tecnicos": r.termos_tecnicos,
        "termos_encontrados": r.termos_encontrados,
        "sinais_v1": [asdict(s) for s in r.sinais_v1],
        "sinais_v2": [asdict(s) for s in r.sinais_v2],
    }


def salvar_painel(resultados: list[Resultado], cfg: Config, caminho: str,
                  planilha: str = "") -> str:
    dados = {
        "planilha": os.path.basename(planilha),
        "gerado": datetime.now().strftime("%d/%m/%Y %H:%M"),
        "anuncios": [_anuncio(r) for r in resultados],
        "pesosSinais": _pesos_sinais(cfg),
        "criterios": {
            "congelamento": criterios.DATA_CONGELAMENTO,
            "v1": asdict(cfg.v1), "v2": asdict(cfg.v2),
            "termos": [asdict(t) for t in cfg.termos],
            "trechos_nome_loja": list(cfg.trechos_nome_loja),
        },
    }
    texto = json.dumps(dados, ensure_ascii=False).replace("</", "<\\/")
    with open(MODELO, encoding="utf-8") as f:
        html = f.read().replace("__DADOS__", texto)
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(html)
    return caminho
