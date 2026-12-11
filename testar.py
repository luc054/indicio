"""Testes da ferramenta: busca por palavra inteira, reconhecimento de lojas
legítimas e conferência com a planilha.

Uso: python testar.py Base_Dados_Anuncios_TCC.xlsx
"""
import os
import sys

from is_tcc.base import ler_anuncios
from is_tcc.config import comparar, config_padrao, ler_config_planilha
from is_tcc.indice import Avaliador
from is_tcc.lojas import reconhecer_loja
from is_tcc.texto import contem_termo, normalizar
from is_tcc.xlsx import achar_planilha

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def testar_texto():
    casos = [
        ("Tênis réplica 1:1 premium", "réplica", True),
        ("Tênis réplica 1:1 premium", "1:1", True),
        ("Produtos similares ao original", "similar", False),     # palavra inteira
        ("Tênis Imigrant-Skate", "imigrant", True),               # hífen vira espaço
        ("Tênis Imigrante", "imigrant", False),
        ("PROMOÇÃO de OUTLET!", "outlet", True),                  # maiúsculas e pontuação
        ("contra-forte termoconformado", "contraforte termoconformado", False),  # limitação conhecida
    ]
    falhas = 0
    for texto, termo, esperado in casos:
        obtido = contem_termo(normalizar(texto), termo)
        ok = obtido == esperado
        falhas += not ok
        print(f"  {'ok ' if ok else 'ERRO'} '{termo}' em '{texto}': {obtido}")
    return falhas


def testar_lojas():
    casos = [  # (vendedor, plataforma, url, selo) -> grau esperado
        (("visualshop.com.br", "Site proprio", "https://www.visualshop.com.br/x/p", "Não"), "exato"),
        (("SPINY", "Mercado Livre", "", "Não (MercadoLíder)"), "exato"),
        (("lokalskate.com.br", "Site proprio", "https://www.lokalskate.com.br/x", "Não"), "aproximado"),
        (("Loja Exemplo Sports", "Shopee", "", "Sim (Loja oficial Shopee)"), "exato"),
        (("Netshoes", "Netshoes", "", "Não"), "exato"),
        (("Point Break Plus", "Shopee", "", "Sim (Indicado)"), None),     # "Indicado" não verifica a loja
        (("ONEOUTLET", "Shopee", "", "Não"), None),
    ]
    falhas = 0
    for args, esperado in casos:
        l = reconhecer_loja(*args)
        obtido = l.grau if l else None
        ok = obtido == esperado
        falhas += not ok
        print(f"  {'ok ' if ok else 'ERRO'} {args[0]}: {l.linha() if l else 'não reconhecida'}")
    return falhas


def testar_lojas_base(caminho):
    """Nenhum anúncio rotulado como falsificado pode ser reconhecido como loja legítima."""
    anuncios, _ = ler_anuncios(caminho)
    falhas = 0
    n = 0
    for a in anuncios:
        l = reconhecer_loja(a.vendedor, a.plataforma, a.url, a.selo)
        if not l:
            continue
        n += 1
        if a.classificacao_manual.lower().startswith("falsific"):
            falhas += 1
            print(f"  ERRO {a.id} ({a.vendedor}) é falsificado e foi reconhecido: {l.linha()}")
    print(f"  {n} anúncio(s) da base com loja reconhecida; {falhas} deles rotulado(s) como falsificado")
    return falhas


def testar_criterios(caminho):
    dif = comparar(config_padrao(), ler_config_planilha(caminho))
    for d in dif:
        print("  DIFERENÇA " + d)
    if not dif:
        print("  criterios.py e as abas Termos/Critérios IS estão iguais")
    return len(dif)


def testar_planilha(caminho):
    cfg = config_padrao()
    anuncios, planilha = ler_anuncios(caminho)
    resultados = Avaliador(cfg, anuncios).avaliar_base()
    falhas = sem_valor = 0
    for r, p in zip(resultados, planilha):
        if not p or all(v in (None, "") for v in p.values()):
            sem_valor += 1   # planilha salva pelo Python e ainda não recalculada no Excel
            continue
        esperado = (p.get("is_v1"), p.get("classe_v1"), p.get("is_v2"), p.get("classe_v2"))
        esperado = tuple(None if x == "" else x for x in esperado)
        obtido = (r.is_v1, r.classe_v1 or None, r.is_v2, r.classe_v2 or None)
        if esperado != obtido:
            falhas += 1
            print(f"  ERRO {r.anuncio.id}: ferramenta {obtido} x planilha {esperado}")
    conferidos = len(resultados) - sem_valor
    print(f"  {conferidos - falhas} de {conferidos} anúncios conferidos iguais à planilha")
    if sem_valor:
        print(f"  {sem_valor} anúncio(s) sem valores calculados na planilha não foram conferidos.\n"
              "  Abra a planilha no Excel (ou no Excel Online), espere recalcular, salve e rode de novo.")
    return falhas


if __name__ == "__main__":
    print("Busca de termos:")
    f = testar_texto()
    print("\nLojas legítimas:")
    f += testar_lojas()
    caminho = sys.argv[1] if len(sys.argv) > 1 else achar_planilha(os.path.dirname(os.path.abspath(__file__)))
    if caminho:
        print(f"\nPlanilha: {caminho}")
        print("Critérios do código x planilha:")
        f += testar_criterios(caminho)
        print("Cálculo do código x colunas calculadas da planilha:")
        f += testar_planilha(caminho)
        print("Lojas reconhecidas x classificação manual:")
        f += testar_lojas_base(caminho)
    else:
        print("\nNenhuma planilha encontrada; testes com a planilha não foram feitos.")
    print("\nTudo certo." if f == 0 else f"\n{f} falha(s).")
    sys.exit(1 if f else 0)
