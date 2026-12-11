# Indício

**Indício** aponta anúncios de tênis com sinais de falsificação em marketplaces e explica
o porquê de cada alerta. Para cada anúncio, a ferramenta calcula o **Índice de Suspeição (IS)**,
combinando sinais do preço, do texto do anúncio e do vendedor, classifica o risco (baixo,
moderado ou alto) e mostra quantos pontos cada sinal somou. A decisão final continua sendo de
uma pessoa: o índice faz a triagem e aponta onde olhar.

Este repositório acompanha o Trabalho de Conclusão de Curso *Identificação de anúncios de tênis
potencialmente falsificados da marca Öus no comércio eletrônico por meio de um índice de
suspeição*, de Lucas Carneiro Barbosa (Gestão da Informação, Universidade Federal do Paraná,
2026), orientado pela Profa. Dra. Denise Tsunoda. A versão atual foi feita para a marca
brasileira Öus, mas os termos, pesos e limites ficam em um único arquivo e podem ser
adaptados a outras marcas.

O que a ferramenta faz:

- calcula o **IS v1** (regras com pesos definidos por julgamento), o **IS v2** (pesos estimados
  a partir dos dados) e o **critério só de preço**, com a justificativa de cada sinal;
- coleta os dados de um anúncio a partir do link (Shopee, Mercado Livre, Netshoes e sites
  próprios) e sugere o modelo original e o preço oficial pelo catálogo público da marca;
- reconhece lojas legítimas pela lista oficial de revendedores e pelos selos das plataformas;
- gera métricas (precisão, revocação, especificidade e F1) por conjunto de calibração e de
  validação, um relatório .xlsx e um painel interativo em HTML;
- oferece uma interface web local para colar um link e ver o resultado.

**Dados.** A base de anúncios, as capturas de tela e o banco de imagens usados no TCC **não**
estão neste repositório, porque contêm nomes de vendedores. A ferramenta lê uma planilha local
no formato descrito abaixo. Os nomes de lojas que aparecem nos testes são fictícios ou constam
da lista pública de revendedores da marca.

**Coleta.** A ferramenta abre um anúncio por vez, a partir de um link escolhido pelo usuário,
com o mesmo acesso de um visitante comum. Não faz varredura automática das plataformas. Antes de
usar em volume, confira os termos de uso de cada plataforma e prefira as APIs oficiais quando
existirem (o Mercado Livre, por exemplo, oferece uma).

## Instalação (uma vez)

Precisa do Python 3.9 ou mais recente e do openpyxl. Instale com o mesmo Python do VS Code:

```
cd indicio
python -m pip install -r requirements.txt
```

## Uso

Baixe a planilha atualizada do OneDrive (Arquivo > Salvar como > Baixar uma cópia) para a
pasta `TCC` ou para a pasta `ferramenta_is`. Se o nome da planilha não for informado, a
ferramenta usa a `Base_Dados_Anuncios_TCC*.xlsx` mais recente dessas pastas, então também dá
para rodar pelo botão Executar do VS Code.

**1. Avaliar toda a base**

```
python avaliar.py Base_Dados_Anuncios_TCC.xlsx
```

Mostra as métricas no terminal, confere se o cálculo bate com as fórmulas da planilha e gera,
na pasta `saida/`:

- `resultado_IS_<data>.xlsx`: uma linha por anúncio com IS v1, IS v2, só preço e as justificativas,
  além das abas *Métricas* e *Parâmetros*;
- `painel_IS_<data>.html`: painel interativo, aberto automaticamente no navegador ao final
  (use `--nao-abrir` para não abrir). Abas: resumo e métricas (com filtro de conjunto e de
  rótulos), distribuição do IS, anúncios (busca, filtros, ordenação e detalhes de cada um),
  frequência dos sinais e critérios. Funciona sem internet e pode ser enviado a outras pessoas.

**2. Avaliar um anúncio novo** (comparado com a base, para os sinais de vendedor recorrente e
cores idênticas):

```
python avaliar.py Base_Dados_Anuncios_TCC.xlsx --anuncio exemplo_anuncio.json
python avaliar.py Base_Dados_Anuncios_TCC.xlsx --interativo
```

Para usar os termos e pesos das abas da planilha em vez de `criterios.py`, acrescente
`--usar-planilha` (útil para testar uma alteração sem mexer no código).

**3. Coletar um anúncio pelo link e gravar na planilha**

```
python coletar.py https://shopee.com.br/...
python coletar.py link1 link2 link3
python coletar.py --arquivo links.txt
```

Precisa do Playwright, instalado uma vez:

```
python -m pip install playwright
python -m playwright install chromium
```

O programa abre uma janela do Chrome (ou Edge) controlada pelo Python e, para cada link:

1. confere se o anúncio já está na base (pelo número do anúncio na Shopee, no Mercado Livre e
   na Netshoes, ou pela URL nos demais sites);
2. lê título, preço (Pix quando houver), descrição, vendedor, tamanhos, cores, estoque e os
   sinais da loja (Shopee: idade, seguidores, avaliações, produtos e selo; Mercado Livre:
   vendas, produtos e atendimento do vendedor; Netshoes: vendedor e avaliações; site
   próprio: idade do domínio pelo RDAP) e mostra tudo para você corrigir o que estiver errado;
3. sugere o modelo original no catálogo da Öus (ous.com.br), com o preço oficial. Você escolhe
   o número da sugestão ou digita o modelo à mão (para modelos fora de linha);
4. pergunta a classificação manual (Falsificado, Original ou em branco) e o nível de evidência;
5. calcula IS v1, IS v2 e só preço, com a justificativa de cada sinal, e sugere o texto da
   evidência e das observações;
6. salva as fotos do anúncio e o print em `Banco de imagens\Replicas` (falsificado),
   `Banco de imagens\Anuncios legitimos` (original) ou `Banco de imagens\A classificar`, e as
   fotos oficiais em `Banco de imagens\Originais` (se a pasta do modelo ainda estiver vazia);
7. grava a linha nova no fim da aba Anúncios, com as fórmulas da linha anterior ajustadas.

O coletor abre o **Google Chrome normal** (não o navegador de teste do Playwright), numa janela com
um perfil próprio do coletor (pasta `.perfil_navegador`), e se conecta a ele. O Chrome não deixa
nenhum programa controlar o seu perfil principal, por isso o login é feito uma vez nessa janela:
rode `python coletar.py --login` (ou a opção 3 do menu), entre na Shopee e pronto. Como é um
Chrome comum, a Shopee aceita o login, e ele fica guardado. A janela continua aberta depois da
coleta e é reaproveitada na próxima vez; pode deixá-la aberta. Se aparecer login ou verificação
no meio da coleta, resolva na janela; o coletor continua sozinho.

**Modo favorito: coletar no SEU Chrome, já logado.** Se a Shopee bloquear o login no navegador
do coletor, use o seu próprio Chrome:

1. `python coletar.py --favorito` abre uma página com o botão **Coletor TCC**; arraste-o para a
   barra de favoritos (`Ctrl+Shift+B` mostra a barra). Já existe uma cópia em
   `favorito_coletor.html`.
2. `python coletar.py --colar`
3. No seu Chrome, abra o anúncio, clique no favorito **Coletor TCC** e em
   **Copiar dados para o coletor**. Volte ao terminal e aperte Enter. Repita para cada anúncio e
   digite `fim` para gravar na planilha.

Nesse modo as fotos são baixadas direto pelo Python, mas o print da tela não (tire com
`Win+Shift+S`, se quiser). Depois de atualizar o coletor, gere o favorito de novo.

**Gravação direto na planilha online (OneDrive sincronizado no PC).** Se a pasta do
OneDrive estiver sincronizada no computador, o coletor (e
também o `avaliar.py`) encontra sozinho o arquivo `Base_Dados_Anuncios_TCC.xlsx` dentro dela e
grava nele; o OneDrive envia a alteração para o Excel Online em alguns segundos. O caminho
encontrado fica guardado em `config_local.json` (apague esse arquivo para procurar de novo).
Sem a sincronização, a ferramenta usa a cópia local mais recente da pasta `TCC`.

Para não perder nada:
- a planilha é reaberta só no fim da coleta, logo antes de gravar. Se alguém tiver incluído
  linhas no Excel Online nesse meio tempo, os IDs novos são ajustados (e as fotos renomeadas);
- antes de salvar, a versão anterior é copiada para `backup_planilha/`, e o OneDrive guarda o
  histórico de versões (no Excel Online: Arquivo > Informações > Histórico de versões);
- evite editar a planilha no Excel Online no exato momento em que o coletor está gravando.
  Depois da gravação, recarregue a página do Excel Online para ver as linhas novas.

Opções: `--conjunto Calibração` (o padrão é Validação), `--sem-fotos`, `--nao-gravar` (só mostra
o resultado) e `--banco CAMINHO` (pasta do Banco de imagens; padrão: `..\Banco de imagens`).

Os sites mudam o layout de vez em quando. Se um campo vier vazio ou errado, corrija na tela de
conferência; se um site parar de funcionar, o script de leitura dele fica em
`is_tcc/coleta/extratores.py`.

**4. Interface web (página para colar o link e ver o resultado)**

```
python -m pip install flask
python interface.py
```

A página abre sozinha em http://127.0.0.1:8777 (só no seu PC). Cole o link do anúncio e clique em
**Analisar**. Aparecem:
- IS v2, IS v1 e só preço, com a classificação de risco;
- a justificativa de cada sinal (quantos pontos e por quê);
- o modelo original sugerido no site da Öus, com o preço oficial. Dá para trocar por outra
  sugestão ou digitar um modelo e um preço, e os índices são recalculados;
- os dados lidos do anúncio;
- o botão **Salvar na base**, com classificação manual, nível de evidência, conjunto, evidência
  e observações. Ele grava a linha na planilha e as fotos no Banco de imagens, como o coletar.py.

Links da Shopee abrem no seu Chrome (já logado). Lá, clique no favorito **Analisar (TCC)** e em
**Ver análise**: o resultado aparece na interface. Para instalar o favorito, clique em
"Instalar o favorito" na página (ou abra `favorito_analisar.html`) e arraste o botão para a barra
de favoritos. Esse favorito é diferente do "Coletor TCC" do coletar.py; os dois podem ficar na
barra.

**5. Testar a ferramenta**

```
python testar.py Base_Dados_Anuncios_TCC.xlsx
```

Confere a busca por palavra inteira, se `criterios.py` é igual às abas da planilha e se o IS v1,
o IS v2 e as classes calculados pela ferramenta são iguais às colunas calculadas da planilha.

## Rótulos usados nas métricas

| Na planilha (classificação manual + nível de evidência) | Rótulo no relatório |
|---|---|
| Falsificado + Confirmado | Falsificado (confirmado) |
| Falsificado + Por indícios | Suspeito (por indícios) |
| Original | Legítimo |

As métricas aparecem em dois escopos: *todos os rótulos* e *só confirmados + legítimos*.
O resultado da calibração não comprova eficácia, porque os pesos do IS v2 foram calculados com
esses mesmos anúncios. O desempenho deve ser lido no conjunto de validação.

## Estrutura

```
avaliar.py          linha de comando (avaliação da base e de um anúncio)
coletar.py          coleta pelo link e gravação na planilha
interface.py        interface web local (Flask) para analisar um link e salvar na base
testar.py           conferência com a planilha
is_tcc/escrita.py   gravação da linha nova na aba Anúncios
is_tcc/coleta/      navegador (Playwright), leitura de cada site, catálogo da Öus e RDAP
is_tcc/criterios.py termos, pesos e limites (definição oficial, congelada)
is_tcc/config.py    monta a configuração e compara o código com a planilha
is_tcc/texto.py     padronização do texto e busca por palavra inteira
is_tcc/indice.py    regras do IS v1, IS v2 e só preço, com justificativas
is_tcc/base.py      leitura da aba Anúncios (colunas localizadas pelo cabeçalho)
is_tcc/metricas.py  matriz de confusão e métricas
is_tcc/relatorio.py saída .xlsx
is_tcc/painel.py    painel interativo .html (modelo em painel_modelo.html)
```
