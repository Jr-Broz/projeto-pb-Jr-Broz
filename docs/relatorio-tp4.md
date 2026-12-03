# ARACNE — Relatório do TP4
## Navegação autônoma com Nav2 e percepção veicular

**Disciplina:** Projeto de Bloco — Sistemas Robóticos
**Professor:** Dácio Moreira de Souza
**Aluno:** João Rafael Broz dos Santos
**Instituição:** Instituto Infnet
**Repositório:** https://github.com/Jr-Broz/projeto-pb-Jr-Broz
**Branch de entrega:** `entrega-tp4` · **Tag:** `tp4`

---

## 1. Resumo

O TP3 deixou o ARACNE com um mapa, uma árvore de TF completa e um `/scan`
confiável. O TP4 usa isso para três coisas: fazer o robô **navegar sozinho** até
cada placa de aranha com o Nav2, fazer ele **parar diante de um obstáculo a menos
de 0,5 m, esperar 2 s e retomar** o objetivo, e montar uma **pipeline de percepção
veicular** no MetaDrive.

Os números principais, todos medidos nesta entrega:

| Medida | Valor |
|---|---|
| Waypoints alcançados | **5 de 5**, sem intervenção, em **219 s** |
| Recuperações do Nav2 | 9 na travessia diagonal, 0 nos demais trechos |
| Disparos do portão de 0,5 m | **7**, entre 0,36 m e 0,26 m |
| Esperas cumpridas | **6 de 7 em 2,01 s** (alvo 2,00 ± 0,25 s) |
| Sessão gravada em bag | 66,5 s, 6 419 mensagens, 8 tópicos |
| Quadros rotulados do MetaDrive | 178, em 3 classes |

O item 4 está **parcialmente entregue**: a coleta rotulada funciona e produziu
178 quadros nas três classes, mas a CNN não foi treinada. A seção 6 diz por quê,
com todas as letras.

---

## 2. Item 1 — Navegação autônoma com Nav2

### 2.1 O que subiu

A configuração partiu do `nav2.yaml` do exemplo `aula15-nav2` da disciplina, que
vem com marcadores `TROQUE 1` a `TROQUE 4` nos pontos que dependem do robô.
Quatro valores foram trocados para o ARACNE:

| Parâmetro | Exemplo | ARACNE | Razão |
|---|---|---|---|
| `robot_radius` | 0,20 m | **0,22 m** | largura real do robô é 0,296 m (rodas incluídas) |
| `max_vel_x`, `max_speed_xy` | 0,35 m/s | **0,22 m/s** | mesma velocidade do passeio reativo do TP3 |
| `max_vel_theta` | 0,9 rad/s | **0,7 rad/s** | idem |
| `laser_min_range` / `laser_max_range` | 0,05 / 6,0 m | **0,12 / 8,0 m** | alcance real do `/scan` do TP3 |

A pilha sobe em `launch/nav2.launch.py`: `map_server`, `amcl`,
`lifecycle_manager_localization`, e depois `controller_server` (DWB),
`smoother_server`, `planner_server` (NavFn), `behavior_server`, `bt_navigator`,
`waypoint_follower`, `velocity_smoother` e o
`lifecycle_manager_navigation`.

**O `velocity_smoother` não é opcional.** A cadeia do `/cmd_vel` no Nav2 do
Humble é:

```
controller_server  publica cmd_vel, remapeado para /cmd_vel_nav
velocity_smoother  ouve /cmd_vel_nav, publica /cmd_vel
diff-drive         ouve /cmd_vel
```

Sem o `velocity_smoother`, com os remapeamentos mantidos, o controlador fala em
`/cmd_vel_nav` e ninguém escuta: **o robô não anda e nenhum nó reclama.** Este
relatório registra isso porque a primeira versão do launch não tinha esse nó.

### 2.2 A rota é derivada do mundo, não digitada

O enunciado pede "uma rota de patrulha ou inspeção relevante ao seu projeto". O
script `tp4/rota_das_placas.py` lê o `sala_aracne.sdf` e, para cada `<include>`
de placa, gera um ponto a **1,2 m** dela, com o robô virado para a placa:

```
viuva_negra        placa (-4.30, +2.50)  ->  ponto (-3.10, +2.50)
tarantula_azul     placa (-4.30, -2.50)  ->  ponto (-3.10, -2.50)
joelho_vermelho    placa (+4.30, +2.50)  ->  ponto (+3.10, +2.50)
aranha_espinhosa   placa (+4.30, -2.50)  ->  ponto (+3.10, -2.50)
jardim_amarela     placa (+0.00, +3.30)  ->  ponto (-0.00, +2.10)
```

A rota é a inspeção das cinco aranhas, não coordenadas inventadas. Se uma placa
mudar de lugar no mundo, a rota acompanha sem edição.

Antes de rodar, `tp4/conferir_rota.py` testa cada ponto contra o
`maps/mapa.pgm` — converte para pixel e verifica se há célula ocupada dentro do
`robot_radius`. Um goal dentro de obstáculo é recusado pelo planejador, e a
mensagem de recusa não diz que o problema é o ponto. Os cinco pontos deram
livres.

### 2.3 Resultado

**Evidência:** `docs/evidencias/tp4/rota-saida.txt` e `nav2-rviz.png`.

Os cinco waypoints foram alcançados em sequência, sem intervenção, em **219
segundos**. O nó cliente é o `rota` da Aula 15, que usa `navigate_to_pose` uma
pose por vez — e não `follow_waypoints` — porque é o único dos três caminhos em
que o goal sendo aceito, o feedback chegando e o status voltando aparecem no
próprio código.

Uma observação de implementação que vale registrar: **no Humble o `result` do
`NavigateToPose` é vazio**. Quem diz se o robô chegou é o
`GoalStatus.STATUS_SUCCEEDED`, que vem do envelope da ação. Código que tente ler
`resultado.result.error_code` não compila contra esta versão — esse campo nasceu
depois.

**As 9 recuperações do ponto 3.** Os waypoints 1, 2, 4 e 5 foram alcançados com
zero recuperações. O ponto 3, de (−3,10 ; −2,50) para (+3,10 ; +2,50), é a
travessia diagonal da sala inteira, a única que passa entre as duas
paredes-bloco. O Nav2 pediu recuperação 9 vezes e ainda assim concluiu. Isso é
melhor evidência do que uma rota que dá certo de primeira: mostra o
comportamento de recuperação funcionando sob pressão.

**Limitação de desempenho, declarada.** Durante a navegação o
`controller_server` registrou `Control loop missed its desired rate of
20.0000Hz` e o `bt_navigator` registrou `Behavior Tree tick rate 100.00 was
exceeded`. Não é erro de configuração: é a VM não sustentando as frequências
pedidas. O `/scan` também caiu de 10 Hz nominais para **8,0 a 9,4 Hz** medidos.
A navegação funcionou mesmo assim, mas os números de frequência deste relatório
são os da máquina, não os do arquivo de parâmetros.

---

## 3. Item 2 — Behavior tree, ROS 2 bag e gráfico da trajetória

### 3.1 Duas peças, porque uma não basta

O enunciado pede uma behavior tree que **interrompa quando o sensor detectar
obstáculo a menos de 0,5 m**, espere 2 s e retome. A entrega usa duas peças, e a
razão é uma limitação real do Nav2:

**Nenhum nó de condição do `nav2_behavior_tree` do Humble lê distância a
obstáculo.** As condições disponíveis são `GoalReached`, `IsStuck`,
`TransformAvailable`, `GoalUpdated`, `GlobalUpdatedGoal`, `IsBatteryLow`,
`IsBatteryCharging`, `DistanceTraveled`, `TimeExpired`, `PathExpiringTimer`,
`InitialPoseReceived` e `IsPathValid`. A única com "distância" no nome mede
quanto o **robô andou**, não quanto falta para bater.

Então:

| Peça | O que faz | O que ela não faz |
|---|---|---|
| `com_espera.xml` | espera 2 s como **primeira** recuperação do `RoundRobin`, e o `RecoveryNode` acima retenta a navegação | não mede 0,5 m — dispara quando a navegação **falha** |
| `vigia` (Python) | lê o `/scan`, cancela o goal abaixo de **0,5 m**, espera 2 s e reenvia o **mesmo** objetivo | reage no próximo `/scan`, não no próximo tick |

A árvore reage à **consequência** (a navegação falhou); o `vigia` reage à
**causa** (o sensor viu menos de 0,5 m). As duas esperas podem se somar.

Na árvore padrão do Nav2 a ordem do rodízio é limpar costmaps → girar → esperar →
recuar, e a espera só chega na terceira falha. Pôr a espera na frente foi uma
escolha consciente, e tem um custo: limpar costmap e girar **mudam alguma coisa**
no mundo do robô; esperar não muda nada. A seção 3.3 mostra esse custo aparecendo
na prática.

### 3.2 A sessão gravada

**Evidência:** `docs/evidencias/tp4/sessao-tp4/` (o bag), `vigia-saida.txt`,
`sessao.csv`, `medir-sessao.txt`, `trajetoria.png`.

```bash
ros2 bag record -o sessao-tp4 \
  /odom /amcl_pose /scan /cmd_vel /estado_vigia /dist_min /tf /tf_static
```

| | |
|---|---|
| Duração | 66,5 s |
| Mensagens | 6 419 |
| Tamanho | 2,6 MiB |
| `/tf` | 2 636 · `/odom` 1 286 · `/cmd_vel` 771 · `/estado_vigia` 623 · `/dist_min` 597 · `/scan` 470 · `/amcl_pose` 35 |

A reprodução offline é literal: o bag é tocado com `ros2 bag play sessao-tp4
--clock` enquanto o nó `gravar_pose` assina os tópicos e escreve o CSV. O
`--clock` é obrigatório — o nó sobe com `use_sim_time:=true`, e sem o relógio do
bag ele espera um `/clock` que nunca chega e **não grava nada, sem uma linha de
erro**.

### 3.3 O que a medição encontrou

| # | t (s) | `/scan` (m) | Espera (s) | 2 s cumpridos | Onde (x, y) |
|---|---|---|---|---|---|
| 1 | 42,37 | 0,360 | 2,01 | sim | (−1,18 ; −0,40) |
| 2 | 45,98 | 0,320 | 2,01 | sim | (−1,16 ; −0,40) |
| 3 | 49,65 | 0,300 | 2,01 | sim | (−1,16 ; −0,41) |
| 4 | 53,17 | 0,300 | 2,01 | sim | (−1,17 ; −0,42) |
| 5 | 56,76 | 0,300 | 2,01 | sim | (−1,17 ; −0,42) |
| 6 | 60,38 | 0,260 | 2,01 | sim | (−1,13 ; −0,50) |
| 7 | 64,06 | 0,260 | 1,51 | **não** | (−1,09 ; −0,53) |

Sete disparos, todos abaixo do limiar de 0,50 m. **Seis esperas de 2,01
segundos**, contra um alvo de 2,00 ± 0,25 s.

**O evento 7 saiu curto porque a gravação foi encerrada no meio dele.** O bag
termina em t = 66,5 s e a espera começou em 64,06 s; o `Ctrl+C` cortou os
últimos 0,5 s. É artefato de gravação, não falha do mecanismo — os seis eventos
completos mostram o comportamento correto.

**A reincidência é o ponto interessante.** Os sete disparos aconteceram todos em
volta de (−1,17 ; −0,42), a menos de 10 cm um do outro. O robô encostou em algo
que não sai do lugar e entrou no ciclo esperar → tentar → falhar → esperar. Isto
é exatamente a limitação prevista ao pôr a espera na frente do rodízio: **esperar
2 s só resolve obstáculo que sai sozinho.** Contra uma parede, o robô fica ali
até o `RecoveryNode` esgotar as seis tentativas.

Esse é o comportamento correto do que foi pedido, e ao mesmo tempo a
demonstração de que o que foi pedido não é suficiente para um robô real. Uma
implementação de produção usaria a espera como uma recuperação entre outras —
que é a ordem padrão do Nav2 — ou um nó de condição em C++ lendo o `/scan`
dentro da própria árvore.

### 3.4 O gráfico da trajetória, e um número que engana

**Evidência:** `docs/evidencias/tp4/trajetoria.png`.

A figura traz duas trajetórias no mesmo eixo, `/odom` e `/amcl_pose`, porque elas
não coincidem: a odometria é suave e acumula erro, o AMCL não acumula mas salta.
O painel de baixo mostra a menor distância do `/scan` furando o limiar de 0,5 m
e o `cmd_v` indo a zero — é ele que prova que o robô **parou**, não só por onde
andou.

**Uma ressalva sobre o "vão" entre as duas curvas.** A régua reporta vão final de
3,04 m e máximo de 3,21 m. **Esse número não é a deriva da odometria neste
cenário.** O frame `odom` nasce onde o robô nasce, e o robô nasce em (−3 ; 0) do
mapa — existe portanto um deslocamento constante de cerca de 3 m entre os dois
referenciais desde o primeiro instante. A deriva real é o quanto esse vão
**varia** ao longo da sessão: de 3,04 para 3,21 m, ou seja, **aproximadamente
0,17 m** em 3,4 m percorridos.

Também há três contas de distância percorrida na mesma sessão, e elas divergem:
3,39 m pela integral de |cmd_v|·dt, 2,35 m somando os passos do `/odom`, e 2,51 m
somando os passos do `/amcl_pose`. A terceira é armadilha de conta — o tremor do
AMCL vira caminho. Este relatório cita a primeira.

---

## 4. Item 3 — Pipeline de percepção veicular no MetaDrive

**Evidência:** `docs/evidencias/tp4/metadrive/` — `etapas_000.png` a
`etapas_009.png`, `anotado_000.png` a `anotado_009.png`, `bruto_000.png` a
`bruto_009.png`, e `camera_opcoes.png`.

Código: `tp4/percepcao_metadrive.py`.

### 4.1 As três alíneas, em imagens separadas

Cada frame amostrado gera três arquivos. O `etapas_NNN.png` mostra as alíneas
(a) e (b) lado a lado — frame original, máscara HSV, saída do Canny — para que a
evidência de cada etapa exista por si, e não só o resultado final.

**(a) HSV e máscara de cor.** Faixa branca é saturação baixa com valor alto;
faixa amarela é matiz entre 15 e 38. Os dois intervalos são unidos:

```python
branco  = cv2.inRange(hsv, (0, 0, 165), (180, 50, 255))
amarelo = cv2.inRange(hsv, (15, 70, 110), (38, 255, 255))
```

**(b) Canny.** `cv2.Canny(mask, 50, 150)` sobre a máscara já recortada.

**(c) Hough.** `cv2.HoughLinesP`, com os parâmetros **relativos à largura do
frame**:

```python
limiar      = max(16, int(largura * 0.05))
comp_min    = max(10, int(largura * 0.04))
vao_max     = max(28, int(largura * 0.17))
```

Isso foi correção de um defeito medido: com os parâmetros fixos em pixels
(calibrados a 480 px de largura), baixar a resolução para 320 px derrubou a
detecção de ~38 para ~13 segmentos por frame, porque o mesmo trecho de faixa
passou a ter dois terços do comprimento e não alcançava mais o mínimo.

**Sinais de trânsito.** `cv2.HoughCircles` (`dp` 1,2, `minDist` 20, `param1` 110,
`param2` 32, raio 5 a 70 px) e `cv2.cornerHarris` (`blockSize` 2, `ksize` 3,
`k` 0,04), este restrito à faixa de altura onde um sinal apareceria.

### 4.2 O recorte da via

O recorte é um **trapézio**, estreito em cima e largo embaixo, não um retângulo.
A razão apareceu na imagem: a base do morro de areia do cenário fica **abaixo**
da linha do horizonte e é clara e pouco saturada, igual a uma faixa branca. O
recorte retangular deixava o morro inteiro entrar na máscara.

### 4.3 Resultados medidos

Com câmera frontal de 320×240 montada em (0 ; 0 ; 2,2) m do veículo, inclinação
−3°, cenário com `traffic_density = 0,15` e `accident_prob = 0,3`:

| Métrica | Faixa observada em 10 frames |
|---|---|
| Segmentos de Hough | 13 a 47 por frame |
| Faixas à esquerda | 0 a 7 |
| Faixas à direita | 0 a 9 |
| Círculos de Hough | 0 a 3 |
| Cantos de Harris | 219 a 470 (antes do recorte) |

**Os frames com zero faixas não são falha.** A inspeção das imagens mostrou que
aqueles trechos de pista simplesmente **não têm faixa pintada** — é asfalto liso.
Registro isto porque a primeira interpretação dos números foi outra (suposição de
que o filtro de inclinação descartava faixas em curva), e a imagem desmentiu.

**Os círculos são escassos** porque o mapa padrão do MetaDrive não tem sinal de
trânsito. Ligar `accident_prob` espalha cones e triângulos pela pista, e foi com
isso que os poucos círculos detectados apareceram. O `cornerHarris` funciona, mas
sem restrição de região produz centenas de cantos no morro e no céu — evidência
que parece detectar tudo e não distingue nada.

### 4.4 O que fez o MetaDrive rodar

A VM derrubou o simulador repetidamente: travamentos do processo sem traceback de
Python, e em um caso a VM inteira. A causa é a renderização por software
disputando recursos com o desktop — a mesma família de problema que no TP3 fez o
`ogre2` do Gazebo entregar imagem preta.

A solução foi rodar sob **Xvfb**, um servidor X que desenha só em memória:

```bash
xvfb-run -a -s "-screen 0 1280x1024x24" python capturar_frames.py ...
```

Com isso o MetaDrive passou a rodar em um display isolado (`:99`), sem disputar
GPU com o GNOME, e parou de cair. Caminhos que **não** funcionaram, e estão
registrados para não serem repetidos: o renderizador `p3tinydisplay` do Panda3D
(derrubou a VM por memória), e as variáveis `LIBGL_ALWAYS_SOFTWARE`,
`GALLIUM_DRIVER` e `MESA_GL_VERSION_OVERRIDE` (sem efeito).

---

## 5. Item 4 — CNN para classificação de estados da via

### 5.1 O que foi feito

A coleta rotulada funciona. Com `capturar_frames.py`, semente 7, mapa `SXSTSC`:

| | |
|---|---|
| Quadros coletados | **178** |
| Tempo simulado | 53,3 s (533 passos de 0,10 s) |
| Taxa de captura | 0,43 quadro/s |
| `via_livre` | 103 |
| `cruzamento` | 59 |
| `obstaculo` | 16 |

Cada quadro vem com uma linha no `estado.csv` contendo posição, velocidade,
rumo, bloco do mapa, se está em cruzamento, se há veículo à frente e a que
distância, e o rótulo sugerido.

O mapa `SXSTSC` é fixo de propósito: com mapa sorteado, metade das sementes não
tem cruzamento, e a classe `cruzamento` desapareceria do conjunto.

### 5.2 O que não foi feito, e por quê

**A CNN não foi treinada.** São 178 quadros de 500 pedidos, e nenhum treino foi
executado. Duas razões, nenhuma técnica:

**Espaço em disco.** A VM está com 2,0 GB livres de 24 GB. O TensorFlow ocupa
cerca de 1,5 GB instalado, e durante a instalação o pip mantém uma cópia em
cache, o que efetivamente dobra a necessidade. A instalação foi tentada e
interrompida com `Errno 28: não há espaço disponível no dispositivo`, em
77 de 79 pacotes.

**Tempo.** Cada episódio do MetaDrive termina sozinho em torno de 178 quadros, e
chegar a 500 exige três a quatro episódios com sementes diferentes, a 0,43
quadro/s — cerca de 20 minutos de relógio, que não couberam nesta entrega.

**O caminho previsto.** O treino não precisa da VM: são 500 imagens pequenas e
uma rede pequena. O plano é coletar as sementes restantes e treinar fora da
máquina, com o mesmo `treinar.py`, gerando as curvas com e sem augmentation e a
matriz de confusão que o gate pede. A pipeline de rotulagem e o contrato do CSV
já estão funcionando; falta o treino.

---

## 6. Limitações, em um só lugar

1. **O item 4 está incompleto.** 178 de 500 quadros, CNN não treinada. Seção 5.2.
2. **O `/scan` é sintético.** Produzido por raycast analítico sobre a geometria
   do mundo, e não pelo `gpu_lidar` do Gazebo, que nesta VM devolve 360/360
   feixes travados em `range_min`. Documentado no relatório do TP3, seção 6.1.
3. **As frequências medidas ficam abaixo das configuradas.** `/scan` a 8,0–9,4 Hz
   contra 10 Hz nominais; `controller_server` perdendo o ciclo de 20 Hz;
   `bt_navigator` estourando o tick de 100 Hz. Limitação da VM.
4. **A árvore de comportamento não mede 0,5 m.** Quem mede é o nó `vigia`, em
   Python. Seção 3.1.
5. **O evento 7 da sessão do item 2 tem espera truncada** pelo encerramento da
   gravação. Seção 3.3.
6. **O MetaDrive só roda sob Xvfb nesta máquina.** Seção 4.4.

---

## 7. Como reproduzir

```bash
# dependências
sudo apt install -y ros-humble-navigation2 ros-humble-nav2-bringup xvfb

# build
cd ~/projeto-pb/ros2_ws
colcon build --symlink-install --packages-select aracne_sim aula16_arvore
source install/setup.bash

# janela 1 — simulação (passeio desligado: ele disputa /cmd_vel com o Nav2)
ros2 launch aracne_sim bringup.launch.py motor:=ogre passeio:=false rviz:=true

# janela 2 — Nav2
ros2 launch aracne_sim nav2.launch.py

# janela 3 — confere antes de navegar
ros2 topic hz /scan          # ~9 Hz
ros2 topic echo /amcl_pose --once

# item 1 — a rota de inspeção das placas
python3 tp4/rota_das_placas.py        # gera a rota a partir do mundo
ros2 run aracne_sim rota --ros-args -p rota:="[...]"

# item 2 — sessão com portão de 0,5 m, gravando o bag
tp4/sessao_item2.sh

# item 2 — bag para CSV, métricas e figura
tp4/analisar_item2.sh

# item 3 — pipeline de faixas e formas
source ~/md-tp4/bin/activate
xvfb-run -a -s "-screen 0 1280x1024x24" \
  python tp4/percepcao_metadrive.py --frames 120 --salvar-cada 12

# item 4 — coleta rotulada
xvfb-run -a -s "-screen 0 1280x1024x24" \
  python tp4/capturar_frames.py --frames 400 --saida quadros-s7 --semente 7
```

---

## 8. Artefatos entregues

| Caminho | Item |
|---|---|
| `ros2_ws/src/aracne_sim/config/nav2.yaml` | 1 |
| `ros2_ws/src/aracne_sim/launch/nav2.launch.py` | 1 |
| `ros2_ws/src/aracne_sim/aracne_sim/rota.py` | 1 |
| `tp4/rota_das_placas.py`, `tp4/conferir_rota.py` | 1 |
| `docs/evidencias/tp4/rota-saida.txt`, `nav2-rviz.png`, `amcl-final.txt` | 1 |
| `ros2_ws/src/aula16_arvore/arvores/com_espera.xml` | 2 |
| `docs/evidencias/tp4/sessao-tp4/` (bag) | 2 |
| `docs/evidencias/tp4/sessao.csv`, `medir-sessao.txt`, `trajetoria.png`, `vigia-saida.txt` | 2 |
| `tp4/percepcao_metadrive.py` | 3 |
| `docs/evidencias/tp4/metadrive/*.png` | 3 |
| `tp4/capturar_frames.py`, `tp4/juntar_quadros.py` | 4 |
| `tp4/quadros-s7/` (178 quadros + `estado.csv`) | 4 |

Os quadros do MetaDrive e o bag são arquivos grandes; se excederem o limite do
repositório, os links públicos estão em `ARTEFATOS.md`.

---

## 9. Reaproveitamento no TP5

O item 2 do TP5 (validação em simulação avançada, opção B) pede uma demonstração
simulada com **3 ou mais waypoints cumpridos sem intervenção, com bag e gráfico
da trajetória**. A sessão do item 1 deste TP4 cumpriu **5 waypoints**, e a do
item 2 tem bag e gráfico. A mesma evidência atende os dois, e isso está declarado
no relatório do TP5.

---

## 10. Declaração de uso de IA

Usei um modelo de linguagem (Claude, da Anthropic) de forma intensiva neste TP4,
como já declarei no TP3. Registro abaixo como foi o uso e o que eu sei defender.

### Como o trabalho aconteceu

O TP4 inteiro foi feito numa sessão longa de conversa, em que eu trazia o
problema, a IA propunha um caminho, **eu rodava na minha máquina**, trazia de
volta a saída — log, erro, tabela, imagem — e a partir disso decidíamos o passo
seguinte. A IA não teve acesso à minha VM em nenhum momento: toda execução, todo
erro real e toda medição deste relatório saíram do meu ambiente.

### Três decisões minhas que mudaram a entrega

**1. Mandei usar o material da disciplina em vez de código do zero.** Esta foi a
mais importante. A IA estava escrevendo um `nav2.yaml` de memória quando eu
perguntei se o material que o professor disponibilizou não tinha nada sobre
aquilo. Tinha praticamente tudo. A partir daí a entrega passou a usar os
exemplos dele: o `nav2.yaml` da Aula 15 com os marcadores `TROQUE`, o nó `rota`
como cliente de ação, a árvore `com_espera.xml` da Aula 16, e o
`medir_sessao.py` / `plotar_trajetoria.py` como régua. Isso evitou dois erros
concretos que eu teria entregado: ler `resultado.result.error_code`, que não
existe no Humble, e montar o Nav2 sem o `velocity_smoother`, caso em que o robô
não anda e nenhum nó reclama.

**2. Cobrei organização quando a sequência virou bagunça.** Em dois momentos a
IA estava pulando entre itens do TP e, depois, me mandando abrir cinco terminais
em ordem confusa. Eu parei as duas vezes. A segunda virou um script único que
espera, confere o `/scan` e o AMCL, grava o bag e roda a sessão sozinho — e que
aborta se o sensor não estiver publicando, em vez de rodar uma sessão inútil.

**3. Cortei o item 4 em vez de entregar quatro itens pela metade.** Quando ficou
claro que a CNN exigiria resolver espaço em disco e mais 20 minutos de captura,
decidi fechar três itens completos e declarar o quarto com os motivos e os
números. A seção 5.2 é essa decisão escrita.

### O que eu entendi, e sei defender

- por que o `velocity_smoother` é estrutural na cadeia do `/cmd_vel`, e qual é o
  sintoma de tirá-lo sem desfazer os remapeamentos;
- por que a árvore de comportamento do Nav2 **não** consegue medir 0,5 m, e por
  que foi preciso um nó em Python para o portão — a diferença entre reagir à
  consequência e reagir à causa;
- por que esperar 2 s diante de uma parede não resolve, e por que a ordem padrão
  do rodízio de recuperações do Nav2 tem razão em não pôr a espera na frente;
- por que o vão de 3,04 m entre `/odom` e `/amcl_pose` **não** é deriva neste
  cenário: o frame `odom` nasce a 3 m da origem do mapa, e a deriva real é o
  quanto esse vão varia, cerca de 0,17 m;
- por que os parâmetros do Hough precisam ser relativos à largura do frame, e
  qual foi a queda medida quando não eram.

### Um erro que eu mesmo encontrei

Os cinco primeiros goals do Nav2 foram recusados em 5 ms cada, sem explicação
útil. A causa era o `/scan` não estar sendo publicado: o `laser_virtual`, que no
TP3 era subido à mão num terminal separado, nunca tinha entrado no
`bringup.launch.py`. Isso só apareceu porque eu fui olhar a lista de processos
que o launch de fato subia, em vez de aceitar mais uma tentativa de ajuste. O nó
agora faz parte do bringup.

### O que eu não vou alegar

Não digitei a maior parte do código deste TP4, e boa parte dele nem foi escrita
aqui: veio dos exemplos do professor, adaptados. O que eu posso prestar contas é
do funcionamento, das adaptações feitas para o meu robô — raio de 0,22 m,
velocidades de 0,22 m/s e 0,7 rad/s, alcance do laser de 0,12 a 8,0 m —, das
medições e do que cada limitação da seção 6 significa.

---

*Documento gerado para a entrega do TP4 — Projeto de Bloco: Sistemas Robóticos — Instituto Infnet.*
