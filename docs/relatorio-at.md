# Relatório Final — ARACNE

**Projeto de Bloco: Sistemas Robóticos — INFNET 2026.2**
**Aluno:** João Rafael Broz dos Santos
**Professor:** Dácio Moreira de Souza
**Repositório:** `github.com/Jr-Broz/projeto-pb-Jr-Broz`
**Vídeo de demonstração:** https://youtu.be/Sek9HWBnCZQ

---

## 1. O que é o ARACNE

Um robô diferencial simulado que percorre uma sala, encontra placas com
fotografias de aracnídeos nas paredes, reconhece a espécie e devolve a
ficha taxonômica completa — reino, filo, subfilo, classe, ordem, família,
gênero, espécie e características.

O domínio é a percepção de aracnídeos. A disciplina, porém, é mais larga
que isso: interfaces e ações próprias (TP2), SLAM e Gazebo (TP3), Nav2 e
CNN (TP4), MoveIt 2 e aprendizado por reforço (TP5). O reconhecimento das
aranhas é o fio que atravessa as cinco entregas; cada TP acrescenta uma
camada de robótica ao redor dele.

### As cinco espécies

| Nome comum | Espécie | Família |
|---|---|---|
| Viúva-negra | *Latrodectus mactans* | Theridiidae |
| Tarântula-azul | *Poecilotheria metallica* | Theraphosidae |
| Caranguejeira-joelho-vermelho | *Brachypelma hamorii* | Theraphosidae |
| Aranha-espinhosa | *Gasteracantha cancriformis* | Araneidae |
| Aranha-de-jardim-amarela | *Argiope aurantia* | Araneidae |

A ordem importa: é a ordem alfabética das pastas do dataset, que foi a
ordem dos rótulos no treino. Trocá-la quebra o classificador sem gerar
erro algum — ele continua respondendo, com confiança alta, e errado.

---

## 2. Arquitetura

```
Gazebo (sala_aracne.sdf)
   │
   ├── /camera/image_raw ──► segmentador ──► /vision/segmented
   │                            │            /vision/instancias
   │                            └──────────► /aracne/ficha  (JSON)
   │
   ├── /odom ──► laser_virtual ──► /scan ──► AMCL ──► Nav2
   │                                                    │
   └────────────────────── /cmd_vel ◄───────────────────┘
                                                        ▲
                                            rota ───────┘
```

Três decisões estruturais merecem nota.

**O `/scan` não vem do Gazebo.** O `gpu_lidar` do Gazebo Harmonic nesta VM
devolve 360 de 360 feixes grampeados no alcance mínimo — medido tanto em
mundo próprio quanto no mundo de fábrica. Em vez de brigar com a
renderização, o nó `laser_virtual` calcula a distância até a parede por
marcha de raios contra a geometria do próprio mundo, a mesma técnica do
`mapa.py` da Aula 11.

**O detector de instâncias é intercambiável.** `achar_placas` (contorno)
e `YoloSeg` (YOLOv8-seg) obedecem ao mesmo contrato. A classe, porém, sai
sempre do classificador próprio, porque o YOLO é treinado em COCO e não
conhece espécie de aranha. É o mesmo princípio das interfaces do TP2: o
miolo troca, o contrato fica.

**O classificador é um MobileNetV3-small exportado para ONNX**, carregado
pelo `onnxruntime`. A reserva por `cv2.dnn` existe mas não funciona nesta
VM: o OpenCV 4.5.4 do Ubuntu 22.04 não implementa `HardSigmoid`, e o
MobileNetV3 usa hard-swish.

---

## 3. O percurso TP1 → TP5, em números

| Entrega | Entregue | Resultado medido |
|---|---|---|
| TP1 | sim | Segmentação por cor, serviço `Trigger`, experimento de oclusão |
| TP2 | sim | Interfaces próprias, ação assíncrona, YOLO + filtro de Kalman |
| TP3 | sim | 5 de 5 gates; SLAM e Gazebo |
| TP4 | parcial | Nav2 5/5 waypoints; árvore de comportamento; percepção veicular |
| TP5 | sim | MoveIt 4/4 poses; PID × BC; PPO |

### TP2 — o filtro de Kalman, validado

| Cenário | Erro sem filtro | Erro com filtro | Ganho |
|---|---|---|---|
| Alvo rápido (180 px/s) | 10,38 px | 9,04 px | −12,9% |
| Alvo lento (cena sintética) | 10,38 px | 6,63 px | −36,2% |

Sem o id fornecido pelo rastreador, uma varredura de 15 s a 10 Hz
reportaria 150 "detecções" de uma aranha só. A contagem passou a ser por
identidade, não por quadro.

### TP4 — Nav2 e árvore de comportamento

- 5 de 5 waypoints cumpridos em 219 s, com 9 recuperações na travessia
  diagonal.
- Árvore `com_espera.xml`: 7 disparos do portão (0,36 → 0,26 m) e 6
  esperas de exatamente 2,01 s. A sétima foi truncada pelo Ctrl-C.
- Bag de 66,5 s com 6 419 mensagens.
- Correção importante de interpretação: a diferença de 3,04 m entre odom
  e AMCL **não é deriva** — a odometria nasce a 3 m da origem do mapa. A
  deriva real é de aproximadamente 0,17 m.

O item 4 (CNN sobre o dataset do MetaDrive) ficou **incompleto**: 178 dos
500 quadros coletados (via_livre 103, cruzamento 59, obstáculo 16), rede
não treinada por falta de disco e de tempo. Declarado na seção 5.2
daquele relatório e mantido como pendência aqui.

### TP5 — MoveIt, PID × BC, PPO

**MoveIt 2.** 4 de 4 poses planejadas com sucesso. A detecção de colisão
foi provada por comparação: a pose D (0,45, 0,00, 0,30) é `SUCCESS` sem a
caixa e `GOAL_STATE_INVALID (-27)` com ela. As poses A e B crescem 30% e
20% em percurso articular quando o obstáculo entra na cena.

**Controle lateral.**

| Controlador | Conclusões | Erro lateral médio |
|---|---|---|
| PID | 10/10 | 0,021 m |
| Behavioral Cloning | 0/10 | 1,042 m |
| Constante (referência) | 0/10 | 0,162 m |

Dois resultados negativos valem mais que a tabela. O primeiro: **o BC
dirige pior do que não fazer nada** — erro lateral 6 vezes maior que o do
controlador constante. O segundo: o modelo espelhado, com MAE melhor
(0,062 contra 0,065), **dirige pior** (erro de rota 0,099 contra 0,147). E
a referência trivial "sempre zero" tem MAE 0,042, melhor que os dois
modelos. Isso é a demonstração prática de que erro de regressão sobre o
conjunto de validação não é métrica de controle.

**PPO.** Treino interrompido em 133 665 passos (29,1 passos/s), avaliado
no checkpoint de 120 000.

| Política | Conclusão | Colisão |
|---|---|---|
| PPO | **100%** | **0%** |
| Aleatória | 10% | 90% |
| Parada (IDLE) | 10% | 90% |

Permanece na faixa da direita em 92% do tempo, com 1,4 trocas de faixa por
episódio.

---

## 4. O AT: três defeitos encontrados e corrigidos

Esta é a parte do trabalho que mais ensinou. O sistema estava entregando
zero reconhecimentos num percurso completo, e as três causas eram
independentes. Nenhuma delas era o algoritmo de visão.

### 4.1 O mastro do robô dentro do campo de visão

**Sintoma.** O detector de contorno achava a placa em 1 de 5 posições.

**Causa.** O caminho Otsu escuro procura a placa como região escura contra
a parede. A moldura preta da placa é um contorno fino; sozinha, ela não
preenche a própria caixa. O mastro do robô, que sobe no campo de visão e
desce até y ≈ 262 px, **funde-se com essa moldura** e estica a caixa do
topo do quadro até a ponta do mastro. A razão de preenchimento cai para
0,24–0,36, abaixo do filtro de 0,40.

E isso só acontecia quando a **fotografia** da aranha era clara. Nas
placas de foto escura (espinhosa, jardim-amarela) a região escura é
sólida — preenchimento 0,54 e 0,56 — e passava. Daí o padrão de 2 em 5
que parecia aleatório e não era.

**Correção.** Duas, em camadas. A da raiz: a junta `camera_tilt_joint`
estava montada em zero, com a câmera nivelada a 0,415 m, e as placas estão
mais altas que isso — 60% de cada quadro era piso. Passou a `rpy="0 -0.30
0"`, 17° para cima, dentro do curso de 35° que o próprio projeto da junta
já previa. A de software: `achar_placas` corta o quadro em 0,40 da altura
antes de segmentar, o que tira o piso do histograma do Otsu e a ponta do
mastro da caixa.

**Medido:** 0/3 antes e 3/3 depois nas placas afetadas, sem alterar
nenhum filtro. Platô entre 0,35 e 0,45; em 0,50 a ponta do mastro volta ao
quadro e a detecção zera de novo. Total: **5 de 5 placas detectadas**.

### 4.2 O laser calculava o scan a 3 metros do robô

**Sintoma.** A rota cumpria os waypoints 1 e 2 e travava no 3 — 12
recuperações, caminhos planejados de 11,0 m onde a reta tem 7,9 m, e a
distância restante oscilando entre 0,0 e 11,0 m.

**Causa.** O `/odom` do Gazebo nasce em (0,0) no ponto onde o robô é
criado, e o bringup cria em (−3,0, 0,0). O `laser_virtual` marcha raios
contra a geometria do **mundo**, mas usava a pose crua do odom como se
fosse a pose do mundo. O scan era calculado para um ponto 3 m a leste do
robô.

**Por que só o waypoint 3 quebrava.** A sala vai de x = −5 a x = +5.

| Waypoint | Ponto usado antes | Feixes válidos | Distância média |
|---|---|---|---|
| wp1 (−3,1, +2,5) | (−0,1, +2,5) | 357/360 | 3,79 m |
| wp2 (−3,1, −2,5) | (−0,1, −2,5) | 356/360 | 3,88 m |
| **wp3 (+3,1, +2,5)** | **(+6,1, +2,5)** | **135/360** | **1,60 m** |
| **wp4 (+3,1, −2,5)** | **(+6,1, −2,5)** | **136/360** | **1,60 m** |
| wp5 (0,0, +2,1) | (+3,0, +2,1) | 323/360 | 3,47 m |

Nos waypoints de x negativo o deslocamento ainda cai dentro da sala: o
scan fica errado, mas plausível, e o AMCL manca sem cair. Nos de x
positivo o ponto vai parar **fora da parede leste**, e 62% dos feixes
viram inválidos, com os restantes reportando parede a 1,60 m onde a
verdade são 3,04 m. O custo-mapa enche de obstáculo fantasma, o planejador
contorna, e o controlador entra em recuperação atrás de recuperação.

**Correção.** Três parâmetros novos no nó — `origem_x`, `origem_y`,
`origem_yaw` — compostos com a pose do odom antes da marcha de raios. O
bringup os passa com os mesmos valores do `-x`/`-y` do spawn.

Depois da correção, os cinco waypoints têm de 307 a 360 feixes válidos.

### 4.3 O reconhecimento não estava ligado ao grafo ROS

**Sintoma.** O `segmentador` offline acertava 4 de 5 placas, e o percurso
completo publicava **zero** fichas.

**Causa.** São dois programas diferentes, e o que subia no bringup era o
errado. O `vigia` classifica o **quadro inteiro**, por projeto — está
escrito na própria docstring dele. Com parede, piso e uma placa pequena
dentro do enquadramento, redimensionados para 224 × 224, a aranha ocupa
uma fração mínima da entrada. A confiança nunca alcança o limiar, a
votação de 3 em 5 nunca confirma, e nada é publicado. O `segmentador`, que
**recorta a placa antes de classificar**, tem modo ROS (`--ros`) desde o
TP3 — e nunca foi incluído no `bringup.launch.py`.

**Correção.** O `segmentador --ros` passou a subir no bringup e é dele que
sai a `/aracne/ficha`. O `vigia` continua no repositório, agora desligado
por padrão, como termo de comparação: ele é a medida de quanto a
segmentação contribui.

### 4.4 Duas correções menores, pelo mesmo caminho

**Observação em vez de passagem.** Chegar ao waypoint não é observar a
placa. A votação exige a mesma espécie em 3 dos últimos 5 quadros
processados; a 10 Hz processando 1 de cada 3, são cerca de 1,5 s de vista
estável. O `rota.py` emitia o goal seguinte no mesmo instante da chegada,
o robô já começava a girar e a votação nunca fechava. Novo parâmetro
`pausa_s`, padrão 4,0 s.

**Custo de CPU.** Contorno mais ONNX a cada 100 ms rouba CPU do Gazebo
numa VM de poucos núcleos e derruba o FPS da própria simulação. A 0,22 m/s
o robô anda 2 cm entre quadros: processar 1 de cada 3 (`--cada-n`) não
perde placa e devolve dois terços do custo.

---

## 5. Resultados finais da percepção

### Detecção: 5 de 5 placas

### Classificação: 4 de 5

O recorte foi escolhido por varredura (`--varrer-recorte`), pelo critério
da **pior placa correta** — porque o que derruba uma apresentação é a
placa pior, não a melhor.

| recorte | espinhosa | jardim | joelho | tarântula | viúva | pior correta |
|---|---|---|---|---|---|---|
| 0,06 | errada 59% | 75% | 81% | 50% | 86% | 0,50 |
| 0,18 | errada 59% | 65% | 62% | 59% | 63% | 0,46 |
| **0,22** | errada 67% | 62% | **72%** | **60%** | 57% | **0,57** |

Escolhido `--recorte 0.22` com `--limiar 0.55`.

### A espécie que erra, e por quê

A *Gasteracantha cancriformis* (aranha-espinhosa) é classificada como
*Argiope aurantia* (jardim-amarela) **nos três recortes testados**. Não é
parâmetro: são duas orbitelas (família Araneidae) de padrão amarelo e
escuro, e o erro é do modelo.

O dado que explica o tamanho real do problema está nas métricas do
treino: o classificador tem **98,65% de acurácia na validação limpa** e
**97,30% na validação com imagens impressas**, queda de domínio de apenas
1,35%, sobre 592 imagens de treino e 148 de validação. Ou seja: o modelo
não é fraco. O que muda é o domínio — a placa renderizada no Gazebo, a
640 × 480, com iluminação de simulador e o mastro do robô atravessando o
quadro, é uma terceira distribuição que não estava nem no treino limpo nem
na validação impressa. A queda de 98,65% para 80% (4/5) mede exatamente
esse salto de domínio, e é o resultado mais interessante do trabalho de
percepção.

---

## 6. Limitações conhecidas

1. **Classificação 4/5.** A aranha-espinhosa sai como jardim-amarela.
   Resolver exigiria reunir imagens das placas renderizadas e fazer um
   ajuste fino — trabalho de dataset, não de parâmetro.
2. **Duas instâncias na placa do joelho-vermelho.** O mastro parte a
   região em duas metades de 180 e 157 px, e cada uma vira um candidato.
   Ambas recebem a classe correta, então a ficha sai certa, duplicada.
   Uma ponte morfológica horizontal foi testada até núcleo de 81 px: não
   une as metades e distorce as outras placas. Descartada.
3. **TP4 item 4 incompleto.** 178 dos 500 quadros coletados; CNN do
   MetaDrive não treinada.
4. **YOLO no grafo ROS.** O adaptador `--detector yolo` existe e obedece
   ao mesmo contrato, mas os pesos não estão baixados nesta máquina. No
   exemplo `aula13-instancia` do professor, o detector por modelo tem
   85,8% de erro de contagem contra 0,0% do `cor_watershed`, o que não
   recomenda a troca para este domínio.
5. **Deriva de odometria.** Aproximadamente 0,17 m. O `laser_virtual` usa
   a pose do odom de propósito, para que a deriva apareça no scan como
   apareceria num robô real.

---

## 7. Como rodar

```bash
# Terminal 1 — mundo, câmera, laser e reconhecimento
ros2 launch aracne_sim bringup.launch.py rviz:=true passeio:=false motor:=ogre

# Terminal 2 — navegação
ros2 launch aracne_sim nav2.launch.py

# Terminal 3 — percurso pelas cinco placas
ros2 run aracne_sim rota --ros-args \
  -p rota:="[-3.1, 2.5, 3.14, -3.1, -2.5, 3.14, 3.1, 2.5, -0.0, 3.1, -2.5, -0.0, -0.0, 2.1, 1.57]"

# Em qualquer terminal — as fichas
ros2 topic echo /aracne/ficha --field data
```

Exemplo de ficha publicada:

```json
{"reino": "Animalia", "filo": "Arthropoda", "subfilo": "Chelicerata",
 "classe": "Arachnida", "ordem": "Araneae", "nome_comum": "Viuva-negra",
 "nome_ingles": "Black Widow", "familia": "Theridiidae",
 "genero": "Latrodectus", "especie": "Latrodectus mactans",
 "caracteristicas": "Femea preta brilhante com marca vermelha em ampulheta
 no ventre. Veneno neurotoxico (latrotoxina). Teia irregular, em
 emaranhado.", "confianca": 0.63}
```

---

## 8. Uso de IA declarado

### Onde foi usada

Na fase final (AT), com o Claude. Concretamente:

- Diagnóstico dos três defeitos da seção 4. O da origem do laser foi
  encontrado lendo o `laser_virtual.py` e comparando a pose do `/odom`
  com o `-x`/`-y` do spawn no bringup; o da arquitetura, lendo a
  docstring do `vigia` e o `bringup.launch.py` lado a lado.
- O código das correções: os parâmetros `origem_x`/`origem_y`/`origem_yaw`
  no `laser_virtual`, o corte de horizonte no `achar_placas`, a tabela
  `TAXONOMIA` com a função `ficha()`, a inclusão do `segmentador --ros`
  no `bringup.launch.py`, o parâmetro `pausa_s` no `rota.py` e o
  `--cada-n`.
- Os blocos de comando usados para medir (varredura de recorte, tabela de
  feixes válidos por waypoint, comparação dos quatro contratos de
  entrada do classificador).
- A redação deste relatório.

### O que eu fiz sozinho

Todo o projeto de TP1 a TP5: escolha do domínio e das cinco espécies,
montagem do mundo `sala_aracne.sdf` e do URDF, coleta do dataset e treino
do classificador (MobileNetV3-small, 98,65% de validação), as interfaces
e a ação do TP2, o SLAM do TP3, o Nav2 e a árvore do TP4, o MoveIt e os
experimentos de PID, BC e PPO do TP5.

Na fase do AT: todas as execuções e medições, nas duas máquinas (VM
Ubuntu e Fedora nativo). Nenhum número deste relatório foi estimado — são
saídas de execução real.

E o diagnóstico que destravou a percepção foi meu. Depois de três rodadas
em que a ferramenta ficou ajustando parâmetro do detector de contorno, eu
olhei a imagem da câmera e disse que o problema era a mira — "deve ser o
eixo Z ou sei lá o quê". Estava certo: a junta `camera_tilt_joint` estava
montada em zero e o quadro era 60% piso. A ferramenta tinha os cinco
quadros com o chão ocupando a maior parte da imagem desde o começo e leu
aquilo como enquadramento ruim, não como defeito de montagem.

### O que eu verifiquei

Rodei cada bloco e conferi a saída antes de aceitar a conclusão. Dois
casos em que a verificação derrubou a hipótese da ferramenta:

1. Ela afirmou que havia erro de escala no pré-processamento do
   classificador (0–255 contra 0–1). Rodei o teste e o `prever()` já
   fazia BGR→RGB, `/255.0` e a normalização por média e desvio. O teste
   dela é que estava incompleto. Hipótese descartada por medição.
2. Ela propôs uma ponte morfológica horizontal para unir as duas metades
   da placa partidas pelo mastro. Medi até núcleo de 81 px: não une, e
   distorce as outras placas. Descartada.

### Onde a IA errou

Gastou três rodadas em ajuste de parâmetro antes de abrir o material da
disciplina, depois de eu ter pedido duas vezes que consultasse os
exemplos do professor primeiro. Quando foi, a causa raiz apareceu em
minutos. Propôs também uma correção de ordem de canais RGB/BGR que não
existia. Em ambos os casos o que resolveu foi medir, não argumentar — e
foi essa a lição mais útil do trabalho.
