# ARACNE — Relatório do TP5
## Integração final: manipulação, validação e aprendizado de controle

**Disciplina:** Projeto de Bloco — Sistemas Robóticos
**Professor:** Dácio Moreira de Souza
**Aluno:** João Rafael Broz dos Santos
**Instituição:** Instituto Infnet
**Repositório:** https://github.com/Jr-Broz/projeto-pb-Jr-Broz
**Branch de entrega:** `entrega-tp5` · **Tag:** `tp5`

---

## 1. Resumo

O TP5 fecha o projeto com quatro frentes: manipulação 3D com MoveIt 2, validação
do sistema em simulação, e duas abordagens de aprendizado de controle —
Behavioral Cloning e PPO — comparadas contra um PID clássico.

O resultado mais importante desta entrega é **negativo e medido**, e está na
seção 4: as duas redes treinadas por Behavioral Cloning dirigem pior que um
controlador que não faz nada, e o modelo com *data augmentation*, que tem a
**melhor** métrica de validação, é o que dirige **pior**. A análise crítica da
seção 6 parte desses números.

| Item | Gate | Estado |
|---|---|---|
| 1. MoveIt 2, pick-and-place com colisão | G5.1 | completo |
| 2. Validação em simulação avançada | — | completo (reaproveita o TP4) |
| 3. Behavioral Cloning × PID | G5.2–G5.4 | completo |
| 4. PPO com Stable Baselines3 | G5.5 | completo (treino declarado em 120 000 passos) |

---

## 2. Item 1 — MoveIt 2: cinemática inversa, planejamento e colisão

### 2.1 O manipulador

O ARACNE é um robô de inspeção sem braço. Para este item foi adotado o
**Panda**, o manipulador de referência do MoveIt 2, declarado aqui como o
manipulador do sistema. No cenário do projeto, ele seria o braço que recolhe uma
placa identificada ou reposiciona a câmera sobre um alvo; o que o item cobra —
cinemática inversa, planejamento e detecção de colisão — não depende de qual
braço é.

A pilha sobe sem Gazebo:

```bash
ros2 launch moveit_resources_panda_moveit_config demo.launch.py
```

É `ros2_control` com hardware falso. Quatro pacotes do apt são necessários e não
um: o MoveIt não traz os controladores do `ros2_control` que o demo do Panda
sobe, e o pacote do Panda tem as dependências do `move_group` comentadas no
`package.xml` para não criar dependência circular.

### 2.2 O objeto de colisão

```
caixa, centro [0.45, 0.00, 0.20] m, tamanho [0.10, 0.20, 0.40] m, quadro panda_link0
move_group respondeu: success = True
```

### 2.3 As três poses

Com a caixa na cena, quatro alvos (o estado nomeado `ready` mais as três poses
pedidas), todos com `panda_link8` e a garra para baixo:

| Alvo | Posição (m) | Planejamento | t MoveIt | Pontos | Δ juntas | Execução |
|---|---|---|---|---|---|---|
| `ready` | estado do SRDF, por juntas | SUCCESS | 0,039 s | 3 | 0,01 rad | SUCCESS |
| A | (0,45 ; 0,30 ; 0,35) | SUCCESS | 0,038 s | 41 | 4,40 rad | SUCCESS |
| B | (0,45 ; −0,30 ; 0,35) | SUCCESS | 0,044 s | 43 | 4,46 rad | SUCCESS |
| C | (0,45 ; 0,00 ; 0,60) | SUCCESS | 0,061 s | 23 | 1,69 rad | SUCCESS |

**4 de 4 com SUCCESS no planejamento e na execução.**

### 2.4 A prova de que a colisão é detectada

Três poses alcançadas não demonstram detecção de colisão — demonstram alcance.
A evidência é a **mesma lista executada com e sem a caixa**, com uma quarta pose
D deliberadamente dentro do volume dela:

| Alvo | SEM a caixa | Δ juntas | COM a caixa | Δ juntas |
|---|---|---|---|---|
| `ready` | SUCCESS | 0,03 rad | SUCCESS | 0,02 rad |
| A | SUCCESS | 2,32 rad | SUCCESS | **3,02 rad** |
| B | SUCCESS | 3,14 rad | SUCCESS | **3,76 rad** |
| C | SUCCESS | 2,36 rad | SUCCESS | 1,97 rad |
| D (0,45 ; 0,00 ; 0,30) | SUCCESS | 2,88 rad | **GOAL_STATE_INVALID (−27)** | — |

Total: 9 de 10 alvos com SUCCESS no planejamento, 9 de 9 na execução.

Duas leituras, e as duas importam:

**A pose D é recusada.** O mesmo alvo que o planejador alcança sem a caixa passa
a ser impossível com ela: `GOAL_STATE_INVALID (−27)` depois de 5,08 s de busca.
O código significa que nenhuma configuração do braço satisfaz aquela pose sem
colidir. Não é o planejador desistindo por tempo — é a cinemática inversa não
encontrando solução livre.

**As poses A e B ficam mais caras.** A soma do deslocamento das juntas sobe de
2,32 para 3,02 rad em A (+30%) e de 3,14 para 3,76 rad em B (+20%). O alvo é o
mesmo e o braço chega nos dois casos; o que mudou foi o **caminho**. Esse
aumento é o desvio, medido.

**Evidência:** `docs/evidencias/tp5/moveit/tres-poses-comparacao.txt`.

---

## 3. Item 2 — Validação em simulação

Opção B, na forma que o professor definiu na Aula 19: demonstração simulada
declarada, com o critério de **três ou mais waypoints cumpridos sem intervenção,
com bag e gráfico da trajetória**.

A evidência é a sessão de navegação autônoma do TP4, que cumpre o critério com
folga:

| Critério | Exigido | Entregue |
|---|---|---|
| Waypoints sem intervenção | ≥ 3 | **5 de 5**, em 219 s |
| ROS 2 bag da sessão | sim | 66,5 s, 6 419 mensagens, 8 tópicos |
| Gráfico da trajetória | sim | `/odom` × `/amcl_pose`, com o painel do portão de 0,5 m |

A rota é a inspeção das cinco placas de aranha, derivada das posições reais
delas no `sala_aracne.sdf`. Os detalhes estão no relatório do TP4, seções 2 e 3.
Nenhum trabalho novo foi feito aqui: a mesma sessão atende os dois TPs, e isso
está declarado dos dois lados.

**Não** foi usada a opção A (Raspberry Pi), por não haver o hardware.

---

## 4. Item 3 — Behavioral Cloning × PID

Simulador: MetaDrive 0.4.3. Todos os números abaixo vêm da **mesma régua** — o
`avaliar.py` —, com as mesmas 10 sementes (100 a 109), mesma velocidade alvo
(40 km/h) e mesmo tráfego (0). Sem isso a comparação não existe.

### 4.1 O PID (gate G5.3)

`simple-pid` sobre o desvio lateral, com `kp = 0,5`, `ki = 0`, `kd = 0` e ponto
de mira a 5 m à frente.

### 4.2 O dataset (gate G5.2)

Coleta por pilotagem humana, teclado WASD na janela do MetaDrive:

| | |
|---|---|
| Quadros | **1 000** |
| Episódios | 19 (média de 53 quadros cada) |
| Taxa de captura | 2,10 quadros/s |
| Quadros com \|direção\| < 0,02 | 712 (**71%**) |

**Evidências:** `dataset/acoes.csv`, `dataset.md`, `histograma.png`.

Dois fatos do dataset que explicam tudo o que vem depois. **71% dos quadros têm
o volante praticamente parado** — porque dirigir é mais reta do que curva. E
**19 episódios para 1 000 quadros** significa que o carro terminou cedo muitas
vezes: o conjunto está cheio de quadros que antecedem uma saída de pista.

### 4.3 O treino do Behavioral Cloning

CNN de regressão: entrada 80×35, três convoluções, duas densas, 30 épocas, lote
32, BatchNormalization com momentum 0,9, semente 7. Divisão **por episódio** —
quatro episódios inteiros (127 quadros: 104 de reta, 23 de curva) ficam de fora
do treino, para que nenhum quadro vizinho de um quadro de treino apareça na
validação.

| Modelo | MAE treino | MAE ep. separado | MAE reta | MAE curva | Tempo |
|---|---|---|---|---|---|
| BC | 0,034 | 0,065 | 0,033 | 0,209 | 36 s |
| BC + espelhamento | 0,036 | **0,062** | 0,026 | 0,222 | 69 s |
| *base: sempre a média (−0,036)* | — | 0,075 | 0,036 | 0,252 | — |
| *base: sempre zero* | — | **0,042** | — | — | — |

MAE em unidades de volante (1,0 = 40° de roda).

**O primeiro resultado desconfortável já está aqui.** A linha de base "sempre
zero" tem MAE **0,042**; o melhor modelo tem **0,062**. A rede é **48% pior que
responder zero a tudo**. Com 71% dos quadros perto de zero e a validação sendo
104 retas contra 23 curvas, prever zero é uma aposta estatisticamente boa, e a
rede não a superou.

O espelhamento (imagem espelhada, sinal da direção invertido — dobra o conjunto
para 2 000 quadros e equilibra esquerda e direita) melhorou a métrica de
0,065 para 0,062, e melhorou as retas de 0,033 para 0,026. **Piorou as curvas**,
de 0,209 para 0,222.

### 4.4 Os três controladores dirigindo (gate G5.4)

| Medida | PID | BC | BC espelhado | Constante (direção = 0) |
|---|---|---|---|---|
| Concluiu a rota | **10 de 10** | 0 de 10 | 0 de 10 | 0 de 10 |
| Colidiu | 0 de 10 | 0 de 10 | 0 de 10 | 0 de 10 |
| Saiu da pista | **0 de 10** | 10 de 10 | 10 de 10 | 10 de 10 |
| Fração da rota | **0,990 ± 0,002** | 0,147 ± 0,131 | **0,099 ± 0,076** | 0,273 ± 0,037 |
| Velocidade média (km/h) | 38,0 ± 0,3 | 25,9 ± 6,1 | 24,3 ± 3,9 | 33,9 ± 0,4 |
| Passos até o fim | 441 ± 80 | 76 ± 53 | 55 ± 21 | 132 ± 12 |
| Erro lateral médio (m) | **0,021 ± 0,004** | 1,042 ± 0,481 | 0,757 ± 0,280 | 0,162 ± 0,029 |
| Erro lateral máximo (m) | 0,244 ± 0,122 | 3,777 ± 0,390 | 3,733 ± 0,091 | 3,559 ± 0,172 |
| Variância da direção | 0,010 | 0,044 | 0,042 | 0,000 |

Média ± desvio-padrão amostral (n−1) sobre os 10 episódios. Inferência da rede
em NumPy puro: 6,8 ms por quadro (BC) e 7,4 ms (espelhado).

**Evidências:** `resultados/avaliacao-pid.txt`, `avaliacao-constante.txt`,
`avaliacao-bc.txt`, `avaliacao-bc-espelhado.txt`.

### 4.5 Os dois resultados negativos, enunciados

**O BC dirige pior que não dirigir.** O controlador constante, que mantém o
volante em zero, percorre **0,273** da rota. O BC percorre **0,147** e o BC
espelhado, **0,099**. O erro lateral médio do constante é 0,162 m; o do BC é
1,042 m, **seis vezes maior**. A rede não está apenas falhando em corrigir — ela
está ativamente girando o volante na direção errada e acelerando a saída de
pista. A variância da direção confirma: 0,044 no BC contra 0,000 no constante.

**Melhorar a métrica piorou o motorista.** O espelhamento reduziu o MAE de 0,065
para 0,062 e, na pista, reduziu a fração da rota de 0,147 para 0,099 — um terço
a menos. O modelo com a **melhor** validação é o **pior** condutor dos dois.

### 4.6 Uma verificação de sanidade que o exemplo traz

O `treinar_bc.py` mede o mesmo modelo com a entrada deliberadamente errada:

| Entrada | MAE ep. separado | Saída média |
|---|---|---|
| correta (BGR, dividida por 255) | 0,065 | — |
| RGB em vez de BGR | 0,102 | +0,088 |
| sem dividir por 255 | 0,980 | +1,000 |

Isso importa porque um erro de pré-processamento entre o treino e a condução é
silencioso: a rede roda, devolve números, e o carro sai da pista. Os valores
acima dizem com que cara cada erro apareceria. Como o modelo entregue dá 0,065 —
e não 0,102 nem 0,980 — a entrada da condução está correta, e o mau desempenho
da seção 4.5 **não** é um bug de canal ou de escala.

---

## 5. Item 4 — PPO com Stable Baselines3

### 5.1 O ambiente

| | |
|---|---|
| Ambiente | `highway-fast-v0` |
| Algoritmo | PPO, `MlpPolicy`, rede 256×256 |
| Hiperparâmetros | lr 5·10⁻⁴, `n_steps` 768, lote 64, 10 épocas, γ = 0,8 |
| Dispositivo | CPU, torch 2.14.1+cpu, 1 thread |
| Semente | 7 |

Os hiperparâmetros são os do exemplo de PPO da documentação do highway-env, não
os padrões do SB3 (γ = 0,99, 2 048 passos, rede 64×64). O γ baixo tem motivo: o
episódio tem 30 decisões, e o que importa é não bater nos próximos segundos.

`highway-fast-v0` e não `highway-v0`: o segundo simula 15 vezes por decisão
contra 5, tem 4 faixas e 50 carros contra 3 e 20, e episódios de 40 s contra
30 s. Com ele, 300 mil passos levariam dias.

### 5.2 O treino

| | |
|---|---|
| Alvo do enunciado | 300 000 passos |
| Passos efetivamente treinados | **133 665** |
| Checkpoint avaliado | `ppo_120000_steps.zip` (**120 000 passos**) |
| Taxa medida | **29,1 passos/s** |
| Tempo de relógio | 1 h 05 min na última retomada |
| Episódios no `monitor.csv` | 6 226, somando 150 398 passos entre as retomadas |

**O treino foi interrompido deliberadamente em 133 665 passos**, e o checkpoint
de 120 000 é o que foi avaliado. O motivo é prazo de entrega, e a interrupção é
prevista no desenho do script: ele grava checkpoint a cada 20 000 passos e
retoma de onde parou.

**O enunciado estima 30 minutos para 300 mil passos; a medição diz outra
coisa.** A 29,1 passos/s, 300 mil levariam cerca de **2 h 52 min** nesta
máquina. O gargalo é o simulador, que é Python puro — a rede escolhendo uma
ação leva fração de milissegundo. A diferença entre a estimativa do enunciado e
o medido é de ordem de grandeza, não de ajuste fino.

O `monitor.csv` acumula 150 398 passos porque soma as retomadas; o contador da
rodada final parou em 133 665. Cito os dois para que os números batam com os
arquivos entregues.

**Evidência:** `docs/evidencias/tp5/ppo-curva.png`, `monitor.csv`.

### 5.3 A política avaliada

A política de 120 000 passos, contra **duas** linhas de base, nas mesmas 10
sementes (1000 a 1009):

| Medida | PPO | Aleatória | IDLE |
|---|---|---|---|
| Concluiu a rota | **100%** | 10% | 10% |
| Colidiu | **0%** | 90% | 90% |
| Velocidade média (km/h) | 83,1 ± 5,2 | 83,4 ± 9,1 | 87,4 ± 1,8 |
| Recompensa | **24,32 ± 1,25** | 9,75 ± 6,42 | 13,82 ± 6,28 |

E o que cada política de fato fez, somando os episódios:

| Política | Faixa da direita | Trocas/ep | Distribuição das ações |
|---|---|---|---|
| PPO | **92%** do tempo | 1,4 | LANE_RIGHT 141 · FASTER 82 · SLOWER 58 · LANE_LEFT 19 · IDLE 0 |
| Aleatória | 21% | 3,6 | espalhado entre as cinco |
| IDLE | 30% | 0,0 | IDLE 173, nada mais |

Essa segunda tabela é a que mostra que o agente **aprendeu uma política**, e
não apenas tirou um número bom: ele migra para a faixa da direita e fica nela
92% do tempo, acelerando e desacelerando conforme o tráfego, com apenas 1,4
troca de faixa por episódio. A aleatória troca 3,6 vezes e bate em 9 de 10.

Note também que a **velocidade média sozinha não distingue as três** — 83,1,
83,4 e 87,4 km/h. A IDLE é até a mais rápida, porque acelera em linha reta até
bater. Quem separa as políticas é a taxa de colisão, não a velocidade.

**Ressalva estatística, impressa pelo próprio avaliador:** 10 episódios dão uma
taxa de colisão em degraus de 10%, e duas políticas que diferem em uma ou duas
batidas não estão separadas por estes números. A diferença entre 0% e 90%, que
é a que importa aqui, está muito além desse ruído; mas qualquer comparação mais
fina exigiria mais episódios.

---

## 6. Análise crítica: PID × Behavioral Cloning × PPO

### 6.1 O que cada um sabe

**O PID não aprende nada, e ganha.** Ele recebe o desvio lateral já calculado
pelo simulador e devolve uma correção proporcional. Não tem câmera, não tem
rede, não tem treino. Concluiu 10 de 10 rotas com erro lateral médio de 2,1 cm.
Num problema em que a variável a controlar é observável e a relação entre erro e
correção é aproximadamente linear, três constantes bem escolhidas batem uma rede
neural com folga — e custam microssegundos.

**O Behavioral Cloning aprende a imitar, e é aí que falha.** Ele só viu estados
que o piloto humano visitou. O piloto humano dirige razoavelmente, então o
conjunto quase não tem exemplos de "o carro está a 1,5 m do centro, o que
fazer". Quando a rede comete um erro pequeno, o carro entra num estado que ela
nunca viu, e a próxima previsão é pior que a anterior. O erro se acumula até a
saída de pista — em média 76 passos, contra 441 do PID.

Isso explica por que o espelhamento não ajudou: ele dobra o conjunto, mas
**não acrescenta nenhum estado novo**. Espelhar uma reta dá outra reta; não dá
uma recuperação.

**O PPO aprende por consequência, e por isso vê o que o BC não vê.** Ele não
copia ninguém: tenta, bate, recebe recompensa negativa, e ajusta. Os estados de
erro aparecem naturalmente, porque é o próprio agente que entra neles. O preço é
o custo: **1 h 05 min de CPU para 120 000 passos**, a 29,1 passos/s — contra 36
segundos de treino do BC e zero do PID. E esse é o custo de um treino
interrompido a 40% do alvo do enunciado.

O resultado justifica o preço: 100% de conclusão e 0% de colisão, contra 10% e
90% das duas linhas de base.

### 6.2 O que esta comparação não é

**O PPO e os outros dois não rodaram no mesmo simulador.** PID e BC foram
medidos no MetaDrive; o PPO, no highway-env. As recompensas não são
comparáveis, e as tarefas não são a mesma — o highway-env é mudança de faixa em
rodovia com tráfego, o MetaDrive é seguir a faixa. O que dá para comparar é o
**comportamento qualitativo** e o **custo de obtenção**, não os números lado a
lado. Essa limitação é do enunciado, não da execução, e está declarada aqui.

**Dez episódios é pouco.** Com n = 10, "0 de 10" e "1 de 10" não são
distinguíveis com confiança. Os desvios-padrão da seção 4.4 dão a ordem de
grandeza da dispersão, mas nenhuma das diferenças foi submetida a teste
estatístico.

**O dataset do BC é pequeno e desequilibrado.** Mil quadros, 71% com volante
parado, 19 episódios curtos. A literatura de Behavioral Cloning usa ordens de
grandeza a mais, e normalmente com correção de distribuição (DAgger ou câmeras
laterais). Nada disso foi feito. O resultado da seção 4.5 mede **este** dataset,
não o método.

### 6.3 O que eu faria com mais tempo

1. **Coletar com perturbação.** O `coletar.py` tem `--ruido`: o piloto dirige e
   o script injeta desvio, gerando exemplos de recuperação. É a correção mais
   barata do problema da seção 6.1, e não precisa de mais tempo de pilotagem.
2. **Medir o BC com mais episódios** e com teste estatístico.
3. **Rodar o PPO no MetaDrive**, para que a comparação das três abordagens
   aconteça num simulador só.

---

## 7. Ambiente

Tudo do TP5 rodou no **Fedora nativo**, exceto o MoveIt, que rodou na VM Ubuntu
22.04 com ROS 2 Humble.

**O Python do Fedora é o 3.14, e nada deste stack tem wheel para ele** —
`panda3d`, `torch` e `tensorflow` não publicam para essa versão. A saída foi o
`uv`, que baixa o próprio interpretador: `uv venv --python 3.10`. Três ambientes
separados, e a separação tem motivo:

| Ambiente | Conteúdo | Por que separado |
|---|---|---|
| `.venv-rl` | torch CPU, stable-baselines3, highway-env | nunca importa ROS 2 nem o MetaDrive |
| `.venv-metadrive` | metadrive 0.4.3, numpy<2, opencv, simple-pid | o MetaDrive exige NumPy 1 |
| `.venv-cnn` | tensorflow-cpu, opencv-headless, matplotlib, sklearn | o TensorFlow traz NumPy 2 |

O torch foi instalado com `--torch-backend cpu`: sem isso, o resolvedor traz o
torch com CUDA, que são cerca de 3 GB de pacotes `nvidia-*` inúteis numa máquina
sem GPU configurada. Com a opção, 187 MB.

**A ponte entre o venv da CNN e o do MetaDrive é um arquivo `.npz`.** O
`treinar_bc.py` exporta os pesos; o `rede.py` refaz a conta da rede — três
convoluções, duas densas — em NumPy puro, cerca de 40 linhas. Assim o venv que
dirige nunca precisa do TensorFlow, e os dois NumPy não se encontram. Inferência
medida: 6,8 ms por quadro, contra os ~900 ms que o MetaDrive gasta desenhando o
quadro.

**O MetaDrive renderiza nativamente no Fedora** (`DISPLAY=:0`, GPU real). Na VM
isso não funcionava: o Panda3D 0.4.3 só conhece o `glxGraphicsPipe` e disputava
a GPU com o desktop, derrubando o processo e, uma vez, a VM inteira. Lá foi
preciso `xvfb-run`. Registro a diferença porque ela custou horas no TP4.

---

## 8. Artefatos entregues

| Caminho | Item |
|---|---|
| `docs/evidencias/tp5/moveit/tres-poses-comparacao.txt` | 1 |
| `ros2_ws/src/aula18_moveit/` | 1 |
| (referência ao TP4: `docs/evidencias/tp4/`) | 2 |
| `tp5/aula18-pid-bc/dataset/` + `dataset.md` + `histograma.png` | 3 |
| `tp5/aula18-pid-bc/resultados/avaliacao-pid.txt` | 3 |
| `tp5/aula18-pid-bc/resultados/avaliacao-constante.txt` | 3 |
| `tp5/aula18-pid-bc/resultados/avaliacao-bc.txt` | 3 |
| `tp5/aula18-pid-bc/resultados/avaliacao-bc-espelhado.txt` | 3 |
| `tp5/aula18-pid-bc/resultados/treino-bc.txt` | 3 |
| `tp5/aula18-pid-bc/modelo/pesos.npz` | 3 |
| `docs/evidencias/tp5/ppo-curva.png` + `monitor.csv` | 4 |
| `docs/relatorio-tp5.md` | — |

Os 1 000 PNG do dataset e os checkpoints do PPO são arquivos grandes; se
excederem o limite do repositório, os links públicos estão em `ARTEFATOS.md`.

---

## 8.1 O que fica declarado para o AT

Esta entrega do TP5 fecha os quatro itens do enunciado. Há, porém, pendências
conhecidas do projeto como um todo — vindas do feedback do TP2 e da própria
operação do sistema — que **não** são requisito deste TP e serão tratadas na
entrega final. Registro aqui para que não pareçam esquecimento:

| Pendência | Origem | Estado |
|---|---|---|
| Reconhecimento funciona em 1 das 5 placas | TP3, seção 5.3 | é o item de maior peso do AT |
| YOLO rodando no grafo ROS | feedback do TP2, item 1 | decodificador pronto, falta rodar e registrar |
| Capturas visuais válidas (não prints de terminal) | feedback do TP2, item 2 | pendente |
| Script versionado das métricas do filtro de Kalman | feedback do TP2, item 4 | pendente |
| Migração para o repositório da organização | feedback do TP2, item 5 | pendente |
| CNN do TP4 item 4 treinada | TP4, seção 5.2 | 178 de 500 quadros coletados |
| Vídeo do sistema em operação | requisito do AT | pendente |

Duas correções do feedback do TP2 **já foram feitas** durante esta entrega e
estão no repositório: as cinco espécies do dataset passam a ser a declaração
oficial do projeto, com a divergência em relação ao `PROJETO.md` registrada em
`docs/decisoes.md` (item 7 do feedback), e o nó `vigia` passou a publicar em
`/aracne/ficha` a ficha taxonômica completa da espécie confirmada — nome
científico, gênero, família, ordem, classe e filo.

Também foram corrigidos dois riscos de reprodutibilidade, que impediriam o
avaliador de rodar o projeto a partir de um clone: o `bringup.launch.py` usa
`motor:=ogre` por padrão (com `ogre2` a câmera entrega imagem preta sem erro
algum), e o classificador passou a ser instalado em
`share/aracne_sim/modelo/`, em vez de ser procurado numa pasta pessoal.

---

## 9. Uso de IA declarado

**Ferramenta:** Claude (Anthropic).

**Onde foi usada:**
- Leitura e triagem do material da disciplina: identificar, para cada item do
  enunciado, qual exemplo do professor já resolvia aquilo. Praticamente todo o
  código deste TP5 é dele — `aula18-moveit`, `aula18-pid-bc`, `aula18-ppo` —,
  adaptado, não reescrito.
- Adaptação do ambiente para o meu Fedora, que roda Python 3.14: os exemplos
  assumem Ubuntu com Python do sistema, e foi preciso trocar
  `uv venv --system-site-packages` por três ambientes isolados com
  `uv venv --python 3.10`, instalando NumPy e OpenCV dentro de cada um.
- Diagnóstico de falhas: por que o treino do PPO parecia morrer, por que o
  `git switch` recusava trocar de branch, por que o MetaDrive derrubava a VM.
- Redação deste relatório, a partir das tabelas que saíram das minhas execuções.
  A análise da seção 6 foi escrita em conversa e revisada por mim.

**O que eu fiz sozinho:**
- Rodei tudo. A IA não teve acesso a nenhuma das minhas máquinas: cada tabela
  deste relatório é saída de um comando que eu executei.
- **Dirigi os 1 000 quadros do dataset do Behavioral Cloning**, com WASD, em 19
  episódios. É pilotagem humana de verdade, e a coluna `piloto` do `acoes.csv`
  registra isso linha a linha.
- Defini a divisão de trabalho entre as duas máquinas — o que roda no Fedora
  nativo e o que roda na VM — e exigi que cada comando dissesse em qual delas
  rodar.
- Impus como regra que o material do professor fosse consultado **antes** de
  escrever qualquer código novo. Isso mudou a entrega: em vez de reimplementar
  o MoveIt, o PID, a coleta e o PPO, usei os exemplos testados dele e adaptei.
- Decidi parar o item 3 depois da tentativa com espelhamento, em vez de gastar
  a madrugada atrás de um BC que dirigisse. O resultado negativo medido vale
  mais, para este relatório, que um resultado positivo não alcançado.

**O que eu verifiquei:**
- A detecção de colisão do MoveIt, por contraste: a mesma pose D é `SUCCESS`
  sem a caixa e `GOAL_STATE_INVALID (−27)` com ela, e as poses A e B ficam 30%
  e 20% mais longas em deslocamento de juntas quando a caixa está na cena.
- O sinal do PID antes de qualquer coisa: `PID(1,0,0,setpoint=0)(0.5, dt=0.1)`
  tem de dar `−0.5`. É o primeiro lugar a olhar quando o carro vira para o lado
  errado.
- O PID contra uma linha de base, e não sozinho: 10 de 10 rotas concluídas
  contra 0 de 10 do controlador que não faz nada. Sem a linha de base, "10 de
  10" não diria se o PID dirige ou se a pista é fácil.
- Que o mau desempenho do BC **não** é erro de pré-processamento: o
  `treinar_bc.py` mede o mesmo modelo com a entrada errada (RGB em vez de BGR,
  ou sem dividir por 255) e daria MAE 0,102 e 0,980; o modelo entregue dá 0,065.
- Que o modelo com a melhor métrica de validação é o pior condutor — medi os
  dois na mesma régua, com as mesmas 10 sementes.
- Que o MetaDrive renderiza nativamente no Fedora, com `DISPLAY=:0`, enquanto na
  VM precisava de `xvfb-run`.

**O que eu não vou alegar:**
Não escrevi a maior parte do código deste TP5 — ele vem dos exemplos do
professor, e as adaptações foram feitas em conversa com a IA. O que eu posso
prestar contas é do que cada peça faz, de por que o BC falha, de por que a
métrica offline não prevê a condução, e do que cada limitação da seção 6.2
significa.

---

*Documento gerado para a entrega do TP5 — Projeto de Bloco: Sistemas Robóticos — Instituto Infnet.*
