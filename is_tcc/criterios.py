"""Critérios do Índice de Suspeição: termos, pesos e limites.

Este arquivo é a definição oficial dos critérios usados pela ferramenta.
Os valores foram definidos com o conjunto de calibração (38 anúncios) e
estão CONGELADOS para a validação: não altere nada enquanto a validação
estiver em andamento. Qualquer mudança posterior deve virar uma nova versão
do índice, registrada no texto do TCC (ver as alterações abaixo).

A planilha (abas "Termos" e "Critérios IS") guarda uma cópia destes valores.
O testar.py e o avaliar.py avisam se as duas estiverem diferentes.
"""

DATA_CONGELAMENTO = "29/10/2026"
# Alteração posterior ao congelamento (registrada no texto do TCC):
#   07/11/2026 - IS v2: a faixa 1 do preço passou de 30% para 40% da referência
#                (preço com 60% de desconto ou mais). O peso (23) não mudou.
#   08/11/2026 - IS v2: sinal "loja legítima reconhecida" (-40) e, para essas
#                lojas, o sinal de vendedor recorrente deixa de contar.

# ---------------------------------------------------------------------------
# Onde buscar cada termo
TITULO = "Título"
TITULO_E_DESCRICAO = "Título e descrição"

# ---------------------------------------------------------------------------
# TERMOS
# Cada grupo tem: nome, se pontua no critério de termos fortes e a lista de
# termos. Cada termo é (texto, onde buscar). A busca é por palavra inteira,
# sem diferenciar maiúsculas (ver texto.py).
#
# Grupos A, C e os termos de outlet/atacado: termos fortes (pontuam).
# Grupos B, D, E, F (exceto outlet/atacado): apenas registrados no relatório.
# Grupo H: termos técnicos do fabricante, sinal de anúncio LEGÍTIMO no IS v2.

GRUPOS_DE_TERMOS = [
    {
        "grupo": "A - Admite cópia",
        "pontua": True,
        "termos": [
            ("réplica", TITULO_E_DESCRICAO),
            ("replica", TITULO_E_DESCRICAO),
            ("1:1", TITULO_E_DESCRICAO),
            ("primeira linha", TITULO_E_DESCRICAO),
            ("inspired", TITULO_E_DESCRICAO),
            ("similar", TITULO_E_DESCRICAO),
        ],
    },
    {
        # Retirado da pontuação em 27/10/2026: aparece em anúncios legítimos
        # de revendedores autorizados.
        "grupo": "B - Autenticidade forçada",
        "pontua": False,
        "termos": [
            ("original", TITULO),
            ("100% original", TITULO_E_DESCRICAO),
        ],
    },
    {
        "grupo": "C - Grafia alterada da marca/modelo",
        "pontua": True,
        "termos": [
            ("imigrant", TITULO_E_DESCRICAO),
        ],
    },
    {
        "grupo": "D - Numeração/público genérico",
        "pontua": False,
        "termos": [
            ("34 ao 43", TITULO_E_DESCRICAO),
            ("masculino e feminino", TITULO_E_DESCRICAO),
            ("masculino feminino", TITULO_E_DESCRICAO),
            ("unissex", TITULO_E_DESCRICAO),
        ],
    },
    {
        "grupo": "E - Urgência/promoção",
        "pontua": False,
        "termos": [
            ("lançamento", TITULO_E_DESCRICAO),
            ("promo", TITULO_E_DESCRICAO),
            ("não perca", TITULO_E_DESCRICAO),
            ("confira", TITULO_E_DESCRICAO),
            ("black friday", TITULO_E_DESCRICAO),
            ("promoção", TITULO_E_DESCRICAO),
        ],
    },
    {
        # Passou a pontuar em 29/10/2026.
        "grupo": "E - Urgência/promoção",
        "pontua": True,
        "termos": [
            ("promocional", TITULO_E_DESCRICAO),
        ],
    },
    {
        "grupo": "F - Venda/logística",
        "pontua": False,
        "termos": [
            ("envio imediato", TITULO_E_DESCRICAO),
            ("pronta entrega", TITULO_E_DESCRICAO),
            ("pronto para envio", TITULO_E_DESCRICAO),
            ("fotos reais", TITULO_E_DESCRICAO),
            ("pagamento na entrega", TITULO_E_DESCRICAO),
        ],
    },
    {
        # Passaram a pontuar em 29/10/2026.
        "grupo": "F - Venda/logística",
        "pontua": True,
        "termos": [
            ("outlet", TITULO_E_DESCRICAO),
            ("atacado", TITULO_E_DESCRICAO),
            ("atacadão", TITULO_E_DESCRICAO),
        ],
    },
    {
        "grupo": "H - Termo técnico do fabricante (indica legítimo)",
        "pontua": False,
        "termos": [
            ("granular a", TITULO_E_DESCRICAO),
            ("borracha granular", TITULO_E_DESCRICAO),
            ("palmilha responsiva", TITULO_E_DESCRICAO),
            ("contraforte termoconformado", TITULO_E_DESCRICAO),
            ("camurça curtida", TITULO_E_DESCRICAO),
            ("camurca curtida", TITULO_E_DESCRICAO),
            ("sem metais pesados", TITULO_E_DESCRICAO),
            ("ultra soft", TITULO_E_DESCRICAO),
            ("palmilhas ative", TITULO_E_DESCRICAO),
            ("entressola em eva", TITULO_E_DESCRICAO),
        ],
    },
]

# Trechos procurados no NOME DA LOJA (busca por trecho, não por palavra
# inteira: "grif" encontra "grife", "griffes" e "grifes").
TRECHOS_NOME_LOJA = ("grif", "outlet", "import", "atacad")

# ---------------------------------------------------------------------------
# IS v1 (versão anterior, mantida para comparação)
PESOS_V1 = {
    "peso_preco": 50,          # preço até a faixa 1 -> peso cheio; até a faixa 2 -> metade
    "peso_termos": 40,         # pelo menos um termo forte
    "peso_vendedor": 10,       # vendedor com 2 ou mais anúncios na base pontuando no preço
    "faixa1_preco": 0.30,      # preço anunciado / referência
    "faixa2_preco": 0.50,
    "limite_alta": 60,
    "limite_moderada": 30,
}

# ---------------------------------------------------------------------------
# IS v2 (pesos = 10 x ln[(a+0,5)/(nF+1) / ((b+0,5)/(nL+1))], calibração)
PESOS_V2 = {
    "preco_faixa1": 23,            # preço até preco_faixa1_limite da referência (calibração com 30%: 23 de 32 falsos, 0 de 6 legítimos)
    "preco_faixa2": 13,            # preço acima da faixa 1 e até 50% (calibração com 30%: 8 de 32, 0 de 6)
    "preco_faixa1_limite": 0.40,   # 07/11/2026: era 0,30 (igual à faixa 1 do IS v1). Com 40%: 27 de 32 falsos, 0 de 6 legítimos
    "termo_forte": 13,             # pelo menos um termo forte (8 de 32, 0 de 6)
    "vendedor_recorrente": 17,     # (13 de 32, 0 de 6)
    "loja_nova": 24,               # loja/domínio com menos de loja_nova_meses (23 de 30, 0 de 6)
    "estoque_sem_numero": 0,       # REMOVIDO em 28/10/2026
    "grade_completa": 0,           # REMOVIDO em 28/10/2026
    "cores_identicas": 13,         # mesma lista de 3+ cores em outra loja (8 de 17, 0 de 3)
    "nome_loja": 13,               # nome com grife/outlet/imports/atacado (8 de 32, 0 de 6)
    "termos_tecnicos": -41,        # termos do grupo H (0 de 32, 6 de 6): indica legítimo
    "loja_nova_meses": 18,
    "limite_atenuacao": -20,       # soma dos termos técnicos não passa deste valor
    # 08/11/2026: vendedor é loja legítima reconhecida (revendedor da lista oficial
    # da Öus, selo de loja oficial da plataforma, a própria Netshoes ou o site da
    # marca; ver lojas.py e a coluna "Loja legítima reconhecida" da planilha).
    # -40 = limite_moderada - limite_alta: um anúncio de loja legítima só fica
    # suspeito se somar os pontos de risco alto (60). Nesses anúncios o sinal de
    # vendedor recorrente não conta (lojas em liquidação têm vários anúncios baratos).
    "loja_legitima": -40,
    "limite_alta": 60,
    "limite_moderada": 20,
}


