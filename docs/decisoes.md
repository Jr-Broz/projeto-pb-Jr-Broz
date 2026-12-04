# Decisões do projeto ARACNE

Registro das escolhas que não são óbvias pelo código, com o motivo.

## 1. Cinco espécies, não quatro

O `PROJETO.md` do TP1 declarava **4 espécies**. O dataset usado no treino tem
**5 classes**, e é ele que define a saída do modelo. O professor apontou a
divergência no feedback do TP2 e pediu que uma das duas fosse adotada.

**Decisão: ficam as 5 do dataset.** Mudar para 4 exigiria retreinar o
classificador descartando uma classe, sem ganho para o projeto. As 5, na ordem
dos rótulos (que é a ordem alfabética das pastas do dataset, e por isso não
pode mudar):

| # | Classe do dataset | Nome em português |
|---|---|---|
| 0 | Black Widow | Viúva-negra |
| 1 | Blue Tarantula | Tarântula-azul |
| 2 | Red Knee Tarantula | Caranguejeira-joelho-vermelho |
| 3 | Spiny-backed Orb-weaver | Aranha-espinhosa |
| 4 | Yellow Garden Spider | Aranha-de-jardim-amarela |

## 2. Taxonomia: duas atribuições são inferência, não dado

O nó `vigia` publica a ficha taxonômica em `/aracne/ficha`. A tabela foi montada
a partir dos **nomes comuns** das pastas do dataset, e duas entradas merecem
ressalva explícita:

**"Blue Tarantula" é ambíguo.** O nome comum é usado tanto para
*Poecilotheria metallica* (gooty sapphire) quanto para
*Chromatopelma cyaneopubescens* (greenbottle blue). Adotei a primeira por ser o
uso mais frequente. **Isto é uma escolha, não uma verificação**: o dataset não
documenta a espécie, apenas o nome comum.

**"Red Knee Tarantula" mudou de nome.** A espécie era classificada como
*Brachypelma smithi* até uma revisão taxonômica recente; o nome aceito hoje é
*Brachypelma hamorii*. Muitos datasets ainda usam o antigo. Adotei o atual.

Ordem, classe e filo são comuns às cinco e não têm ambiguidade: Araneae,
Arachnida, Arthropoda.

## 3. Motor de renderização: `ogre`, não `ogre2`

O `bringup.launch.py` tem `motor:=ogre` como padrão. O `ogre2`, que é o padrão
do Gazebo, entrega **imagem totalmente preta** nesta VM — brilho médio medido
0,0 contra 173,9 com o `ogre` —, e sem nenhuma mensagem de erro no log. Quem
clonar e rodar o comando do README com o padrão do Gazebo veria a câmera morta
sem saber por quê.

## 4. Onde mora o classificador

`models/` e `*.onnx` estão no `.gitignore`, conforme a regra da disciplina sobre
arquivos grandes. O modelo é instalado pelo pacote a partir de
`src/aracne_sim/modelo/`, e o nó `vigia` o procura primeiro no `share/` do
pacote instalado. O link público está no `ARTEFATOS.md`.

## 5. O `/scan` é sintético

Produzido por raycast analítico sobre a geometria do mundo, não pelo `gpu_lidar`
do Gazebo, que nesta VM devolve 360 de 360 feixes travados em `range_min`. O
diagnóstico, com o teste controlado que o comprova, está no relatório do TP3,
seção 6.1.

## Percepcao: corte de horizonte, recorte e limiar

O mastro do robo aparece no campo de visao e, no caminho Otsu escuro,
funde-se com a moldura preta da placa. A caixa resultante vai do topo do
quadro ate a ponta do mastro, e o preenchimento cai para 0,24-0,36 sempre
que a FOTO da aranha e clara. Com o filtro em 0,40, isso zerava tres das
cinco placas: joelho-vermelho, tarantula-azul e viuva-negra. As duas que
funcionavam (espinhosa e jardim-amarela) tem foto escura, que preenche a
caixa.

Correcao: `achar_placas` passou a cortar o quadro em 0,40 da altura antes
de segmentar, o que tira o chao do histograma do Otsu e a ponta do mastro
da caixa. Medido nas tres placas que davam zero: 0/3 antes, 3/3 depois,
sem alterar nenhum filtro. Plato entre 0,35 e 0,45; em 0,50 a ponta do
mastro volta ao quadro e a deteccao zera de novo.

Resultado final: deteccao 5/5 placas. Classificacao 4/5. Recorte escolhido
por varredura (`--varrer-recorte`), pelo criterio da pior placa correta:

    recorte  espinhosa  jardim  joelho  tarantula  viuva   pior correta
    0,06     errada 59      75      81         50     86           0,50
    0,18     errada 59      65      62         59     63           0,46
    0,22     errada 67      62      72         60     57           0,57

Escolhido `--recorte 0.22` com `--limiar 0.55`. A aranha-espinhosa e
classificada errada nos tres recortes, sempre como aranha-de-jardim-amarela:
sao duas orbitelas de padrao amarelo e escuro, e a confusao e do modelo,
nao do parametro. Fica declarada como limitacao conhecida.
