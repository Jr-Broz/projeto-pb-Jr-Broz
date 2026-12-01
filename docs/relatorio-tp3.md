# ARACNE — Relatório do TP3
## Simulação 3D, TFs, SLAM e segmentação semântica por instância

**Disciplina:** Projeto de Bloco — Sistemas Robóticos
**Professor:** Dácio Moreira de Souza
**Aluno:** João Rafael Broz dos Santos
**Instituição:** Instituto Infnet
**Repositório:** https://github.com/Jr-Broz/projeto-pb-Jr-Broz
**Branch de entrega:** `entrega-tp3` · **Tag:** `tp3`

---

## 1. Resumo

O ARACNE é um sistema ROS 2 que identifica espécies de aranha por câmera. No TP1 o
projeto foi especificado; no TP2 o classificador foi treinado e exportado para ONNX
(MobileNetV3-Small, 5 classes, 98,65 % de acurácia de validação, 7,3 ms de inferência
em CPU). Este TP3 coloca esse classificador dentro de um robô: um diferencial de duas
rodas que navega sozinho por uma sala de 10 × 8 m no Gazebo, constrói o mapa dessa sala
com SLAM, enxerga placas com fotos de aranhas penduradas nas paredes e publica o
reconhecimento com máscara por instância.

Tudo sobe com **um único comando**. A árvore de TF está completa de `map` até os frames
ópticos da câmera, o mapa do SLAM fecha em 9,95 × 7,95 m contra uma sala real de
10 × 8 m, e a correção `map → odom` depois de uma volta completa ficou em
**[−0,010 ; +0,004] m** — um centímetro de deriva.

Há uma substituição de arquitetura documentada na seção 6: o LiDAR GPU do Gazebo
Harmonic não funciona nesta máquina, e o `/scan` passou a ser produzido por um nó de
raycast analítico. O contrato do tópico é idêntico; o produtor é que mudou. A seção 6
explica por quê, com a medição que provou o diagnóstico.

---

## 2. Item 1 — Simulação Gazebo e launch único (G3.0, G3.1)

### 2.1 O mundo

`src/aracne_sim/worlds/sala_aracne.sdf` descreve uma sala retangular de **10 × 8 m**,
paredes de 2,50 m de altura e três blocos internos de 1,00 m que funcionam como
obstáculos de navegação. A iluminação foi ajustada (ambiente 0,75, fundo
0,85/0,88/0,92, sombras desligadas) porque, com os valores padrão, as placas ficavam
escuras demais para o classificador.

Cinco placas estão espalhadas pela sala, uma por espécie do dataset do TP2. Cada placa
é um modelo próprio em `src/aracne_sim/models/placa_<slug>/` — um poste cilíndrico
(r = 0,03 m, l = 0,40 m) com um quadro texturizado no topo, a 0,42 m do chão. A textura
é a foto real da espécie, a mesma família de imagens com que o modelo foi treinado.

A altura de 0,42 m não é arbitrária: é o resultado de um erro corrigido. As placas
começaram a 0,95 m, e com a câmera a 0,415 m o alvo saía por cima do quadro assim que o
robô chegava perto (ângulo de +35,5° contra um campo visível de −40° a +20°). Baixar as
placas e zerar a inclinação da câmera resolveu — ver seção 6.3.

### 2.2 O robô

`src/aracne_sim/urdf/aracne_bot.urdf` descreve um diferencial de duas rodas:

| Componente | Geometria | Posição (relativa ao pai) |
|---|---|---|
| Chassi (`base_link`) | caixa 0,34 × 0,24 × 0,06 m | 0,055 m acima de `base_footprint` |
| Rodas motrizes | cilindros r = 0,055 m, l = 0,026 m | y = ±0,135 m |
| Roda boba | esfera r = 0,025 m | x = −0,13 m, z = −0,03 m |
| Mastro | cilindro r = 0,018 m, l = 0,335 m | x = 0,08 m, z = 0,06 m |
| Câmera | 640 × 480, FOV 60°, 10 Hz | z = 0,415 m do solo |
| LiDAR | 360 feixes, 0,12–8,0 m, 10 Hz | z = 0,470 m do solo |
| IMU | 50 Hz | z = 0,062 m de `base_link` |

A largura efetiva do robô é **0,296 m** (rodas incluídas). Esse número volta na
seção 4.2, porque é ele que define a largura do corredor que o navegador testa.

Plugins do `gz-sim` usados: `diff-drive-system` (odometria e `/cmd_vel`),
`sensors-system` (câmera e IMU) e `user-commands-system` (serviço de teleporte
`/world/sala_aracne/set_pose`, usado nos testes).

### 2.3 O launch único

```bash
ros2 launch aracne_sim bringup.launch.py
```

Esse comando sobe, em ordem: Gazebo com o mundo, `robot_state_publisher`,
o spawn do robô, as pontes `ros_gz_bridge` e `ros_gz_image`, o laser,
o navegador reativo (`passeio`), o nó de reconhecimento (`vigia`) e o RViz2
já configurado. Argumentos disponíveis:

| Argumento | Padrão | Função |
|---|---|---|
| `gui` | `false` | abre a janela do Gazebo |
| `rviz` | `true` | abre o RViz2 com `config/aracne.rviz` |
| `passeio` | `true` | liga a navegação autônoma |
| `vigia` | `true` | liga o reconhecimento |
| `motor` | `ogre` | motor de renderização |
| `modelo` | `''` | caminho alternativo para o `.onnx` |

O padrão `motor:=ogre` é deliberado: com `ogre2`, o padrão do Gazebo, a câmera desta VM
entrega imagem totalmente preta (brilho médio medido: **0,0**). Com `ogre`, o brilho
médio é **173,9**. Essa linha única é a diferença entre o pipeline de visão funcionar e
não funcionar.

**Evidência:** `docs/evidencias/tp3/bringup.png` — Gazebo e RViz2 abertos a partir de um
único comando.

### 2.4 Tópicos em operação

| Tópico | Tipo | Taxa medida |
|---|---|---|
| `/scan` | `sensor_msgs/LaserScan` | 10 Hz, 360 feixes |
| `/aracne/camera/image_raw` | `sensor_msgs/Image` | 3,4–6,8 Hz |
| `/odom` | `nav_msgs/Odometry` | 23–28 Hz |
| `/cmd_vel` | `geometry_msgs/Twist` | 10 Hz |
| `/aracne/imagem_anotada` | `sensor_msgs/Image` | 1,35 Hz |
| `/aracne/especie` | `std_msgs/String` | por detecção |
| `/vision/segmented` | `sensor_msgs/Image` | por frame processado |
| `/vision/instancias` | `std_msgs/String` (JSON) | por frame processado |
| `/map` | `nav_msgs/OccupancyGrid` | SLAM Toolbox |

---

## 3. Item 2 — Árvore de TF e SLAM (G3.2, G3.3)

### 3.1 A árvore completa

**Evidência:** `docs/evidencias/tp3/frames.pdf`, gerado com
`ros2 run tf2_tools view_frames` com o sistema no ar.

```
map
 └── odom                        (slam_toolbox)
      └── base_footprint         (diff-drive / odometria)
           └── base_link
                ├── roda_esquerda_link
                ├── roda_direita_link
                ├── roda_boba_link
                ├── imu_link
                ├── lidar_link
                └── mastro_link
                     └── camera_base_link
                          └── camera_link
                               └── camera_optical_frame
```

### 3.2 Cada frame, e por que ele existe

**`map`** — o referencial global fixo da sala. É o único frame que não se move e não
acumula erro. Tudo que precisa de uma posição absoluta e reproduzível (o mapa do SLAM, o
objetivo de uma navegação futura, a posição registrada de uma placa) é expresso aqui. É
publicado pelo SLAM Toolbox.

**`odom`** — o referencial da odometria. É contínuo e suave: nunca salta, porque é a
integração direta dos encoders. Em compensação, ele *deriva*: quanto mais o robô anda,
mais a posição estimada se afasta da real. A separação entre `map` e `odom` é a convenção
REP-105 e existe exatamente para isolar essas duas propriedades — um frame que nunca
salta mas erra, e um frame que não erra mas pode saltar quando o SLAM se recoloca. A
transformada `map → odom` é a *correção*: é o quanto o SLAM precisou empurrar a
odometria para encaixá-la no mapa. Depois de uma volta completa pela sala, essa correção
ficou em **[−0,010 ; +0,004] m**. Um centímetro de erro acumulado em ~4,5 m percorridos.

**`base_footprint`** — a projeção do robô no chão, em z = 0. É o frame com que o SLAM e
o planejamento trabalham, porque navegação 2D não quer saber a que altura o chassi está.
É também o frame-raiz do URDF e o alvo da odometria publicada pelo `diff-drive`.

**`base_link`** — o corpo rígido do robô, 0,055 m acima do `base_footprint` (o raio da
roda). É o pai de todo o resto. Separar `base_footprint` de `base_link` é o que permite
mudar a altura ou a suspensão do chassi sem reescrever a posição de nenhum sensor.

**`roda_esquerda_link` / `roda_direita_link`** — as rodas motrizes, em y = ±0,135 m,
juntas `continuous`. O `robot_state_publisher` gira esses frames conforme o
`/joint_states`, que é o que faz a roda girar no RViz2 junto com o robô no Gazebo. Não
são usadas por nenhum cálculo de percepção; existem para a visualização e para fechar a
cinemática.

**`roda_boba_link`** — a roda boba traseira, em x = −0,13 m. Terceiro ponto de apoio.
Junta fixa: não é atuada nem medida.

**`imu_link`** — o IMU, 50 Hz, em z = 0,062 m de `base_link`. Está praticamente no centro
geométrico do chassi, que é onde um IMU deve estar: fora do centro, a aceleração
centrípeta das curvas contamina a leitura linear. Não é consumido pelo SLAM nesta
entrega, mas está publicado e pronto para a fusão do TP4.

**`lidar_link`** — o LiDAR, em x = 0,08 m, z = 0,470 m do solo. A altura é consequência de
um problema real: nas posições baixas o próprio mastro entrava no campo do sensor. A
posição no topo do mastro é a única em que o sensor tem 360° limpos. Esse é o frame em
que o `/scan` é publicado, e é o `base_frame` que o `slam_toolbox` consome.

**`mastro_link`** — o poste que sustenta a câmera, 0,335 m de comprimento a partir de
z = 0,06 m de `base_link`. Puramente estrutural, mas precisa existir na árvore: é ele que
carrega a altura da câmera, e sem ele a posição da câmera ficaria codificada direto num
offset mágico.

**`camera_base_link`** — o corpo da câmera, no topo do mastro. A junta `camera_tilt_joint`
é `revolute`, o que deixa a inclinação ajustável sem reescrever a cadeia. Hoje está em
`rpy = 0 0 0`: a inclinação de 10° para baixo foi **removida** porque jogava as placas
para fora do quadro quando o robô se aproximava (seção 6.3).

**`camera_link`** — o centro óptico, 0,023 m à frente do corpo da câmera. É a origem
física da projeção.

**`camera_optical_frame`** — a convenção óptica do ROS: **z para frente, x para a
direita, y para baixo**, obtida com `rpy = −π/2, 0, −π/2` em relação a `camera_link`. Os
dois frames ocupam exatamente o mesmo ponto no espaço; o que muda é a orientação dos
eixos. Esse frame existe porque toda a biblioteca de visão do ROS (`image_geometry`,
`image_proc`, `depth_image_proc`) assume essa convenção, enquanto o resto do robô usa a
convenção de robótica (x para frente, z para cima). Sem esse frame intermediário,
qualquer projeção de pixel para o mundo sairia rotacionada em 90°.

### 3.3 SLAM

`slam_toolbox` em modo `async_slam_toolbox_node`, parâmetros em `~/slam_aracne.yaml`
(`base_frame: base_footprint`, `odom_frame: odom`, `map_frame: map`,
`scan_topic: /scan`, `use_sim_time: true`). O wildcard `/**:` no YAML é necessário
porque o nó do `slam_toolbox` lê os parâmetros sem namespace fixo.

O mapa foi salvo com:

```bash
ros2 run nav2_map_server map_saver_cli -f maps/mapa \
  --ros-args -p use_sim_time:=true -p save_map_timeout:=30.0
```

Os dois parâmetros extras são obrigatórios: sem `use_sim_time`, o `map_saver` espera por
um relógio que não avança e falha com *"Failed to spin map subscription"*; sem
`save_map_timeout`, ele desiste antes de o `/map` chegar.

**Resultado:** `maps/mapa.pgm` + `maps/mapa.yaml`, **199 × 159 px a 0,05 m/px =
9,95 × 7,95 m**, contra uma sala real de 10,00 × 8,00 m. Erro de 0,05 m em cada dimensão —
exatamente uma célula do grid, que é o limite inferior do que a resolução escolhida pode
representar. Os três blocos internos aparecem nas posições corretas.

---

## 4. A navegação que alimenta o SLAM

O SLAM só produz mapa se o robô se mover e variar o ponto de vista. O nó `passeio`
(`src/aracne_sim/aracne_sim/passeio.py`) é um navegador reativo com quatro estados —
ANDANDO, GIRANDO, RECUANDO, OLHANDO — e histerese entre eles
(`parar_em = 0,75 m` para frear, `soltar_em = 0,95 m` para voltar a andar; a janela de
0,20 m entre os dois é o que impede o robô de oscilar na borda de um obstáculo).

### 4.1 Por que não um cone angular

A primeira versão testava um cone de ângulos à frente do robô e parava quando a menor
leitura dentro do cone ficava abaixo do limiar. Ela batia nos postes das placas, de forma
reprodutível.

A razão é geométrica, e vale registrar porque é um erro comum. Um cone de abertura fixa
cobre, a uma distância *d*, uma largura de `2·d·tan(θ/2)`. Abaixo de uma certa distância,
essa largura fica **menor que o robô** — o cone passa a olhar por dentro da silhueta do
próprio veículo e deixa de ver o que vai raspar nas quinas. Pior: o LiDAR devolve
*distância em linha reta*, não folga à frente. Com o poste a 0,26 m à frente e deslocado
lateralmente, o feixe que o enxergava reportava 0,31 m. **19 % de folga fantasma**, e o
robô seguia em frente confiando nela.

### 4.2 O teste de corredor

A versão atual projeta cada feixe em coordenadas cartesianas no frame do robô e testa se
ele cai dentro de um **retângulo** — não de um cone:

```python
def _corredor(self, feixes, limite):
    meia = self._par('meia_largura')
    menor = float('inf')
    for ang, r in feixes:
        x, y = r * math.cos(ang), r * math.sin(ang)
        if 0.0 < x < limite and abs(y) <= meia:
            menor = min(menor, x)
    return menor
```

`meia_largura = 0,25 m` dá um corredor de 0,50 m para um robô de 0,296 m: 0,10 m de
margem de cada lado. E o valor retornado é `x`, a **componente frontal** da leitura — a
folga de verdade, não a distância em linha reta.

### 4.3 Detecção de travamento

O robô também detecta que está preso sem olhar para a odometria, porque com as rodas
patinando a odometria continua reportando movimento:

```python
def _travado(self, frente):
    agora = self._agora()
    if self.frente_ref is None:
        self.frente_ref, self.quando_ref = frente, agora
        return False
    if abs(frente - self.frente_ref) > 0.05:
        self.frente_ref, self.quando_ref = frente, agora
        return False
    return (agora - self.quando_ref) > self._par('travado_em')
```

Se a distância frontal não muda mais que 5 cm por 4 s, o robô está preso, independente do
que os encoders digam. Dispara o estado RECUANDO.

**Resultado medido:** 90 s de operação contínua, **0 eventos de travamento**, estado
sempre ANDANDO ou GIRANDO.

---

## 5. Item 3 — Segmentação semântica por instância (G3.4)

### 5.1 O que é publicado

`segmentador.py` publica dois tópicos:

- **`/vision/segmented`** (`sensor_msgs/Image`) — o frame da câmera com as máscaras
  sobrepostas, **cor por classe** e mistura com **alfa 0,5** (`cv2.addWeighted` com peso
  0,5 exato, verificado no código).
- **`/vision/instancias`** (`std_msgs/String`, JSON) — para cada instância: classe,
  confiança, bounding box e área da máscara. É o tópico que um nó de decisão consumiria;
  o `/vision/segmented` é para o humano.

**Evidência:** `docs/evidencias/tp3/segmentacao.png` — `/vision/segmented` no RViz2, com a
viúva-negra segmentada e rotulada a **0,91 de confiança**.

### 5.2 Dois caminhos de detecção

O nó aceita `--detector contorno` ou `--detector yolo`.

**`contorno`** — segmentação clássica, três caminhos de candidatos rodados em paralelo e
depois fundidos e deduplicados:

1. Otsu direto (placa clara sobre fundo escuro)
2. Otsu invertido (placa escura sobre fundo claro)
3. Detecção de bordas (placas pequenas, que o Otsu perde quando a área é dominada pelo
   fundo)

Filtros aplicados aos candidatos: área entre 0,5 % e 70 % do frame, mínimo 20 px, razão
de aspecto entre 0,25 e 4,0, preenchimento ≥ 0,40, rejeição se tocar ≥ 3 bordas do frame,
rejeição por contenção > 0,7 (uma mancha dentro de outra é a mesma instância, não duas).
Cada recorte vai para o MobileNetV3-Small do TP2 e recebe classe e confiança.

**`yolo`** — YOLOv8n-seg exportado para ONNX (13,8 MB, opset 12), rodando em
`onnxruntime`. A decodificação é feita no próprio nó: `output0` é `(1, 116, 8400)` —
4 valores de bbox + 80 classes COCO + 32 coeficientes de máscara — e `output1` é
`(1, 32, 160, 160)`, os protótipos de máscara. A máscara de cada instância sai de
`sigmoid(coeficientes @ protótipos)`, e as caixas são desfeitas do letterbox com
`(x₆₄₀ − dx) / r`.

Esse caminho foi validado contra a implementação de referência do `ultralytics`: **as
caixas batem dentro de 1 px** com confiança 0,25 e 0,10.

### 5.3 O que funciona e o que não funciona

Honestamente: das cinco placas, **uma** (viúva-negra) é detectada e classificada de forma
confiável pelo caminho `contorno`, a 0,91. As outras quatro saem com 0 instâncias. O
caminho `yolo` detecta 0 em todas — e isso é **esperado**, não um defeito: os pesos
`yolov8n-seg` são treinados em COCO, que não tem a classe "aranha". Ele está integrado
porque o enunciado pede segmentação por instância baseada em rede, e porque a
infraestrutura de decodificação fica pronta para quando houver pesos treinados no dataset
do ARACNE.

O gargalo real do caminho `contorno` é que os filtros de contorno foram ajustados contra
as placas renderizadas, e quatro das cinco texturas têm o corpo da aranha em contraste
baixo contra o fundo da foto. O caminho correto é treinar um modelo de segmentação no
dataset do TP2 — o que é trabalho do TP4, não deste TP.

---

## 6. Decisões técnicas e limitações

### 6.1 O LiDAR GPU do Gazebo Harmonic nesta máquina

O `gpu_lidar` do Gazebo devolvia **360 de 360 feixes travados em `range_min`** (0,12 m),
em qualquer posição do robô, em qualquer cena. Isso é um sensor cego reportando parede
colada em todas as direções.

O diagnóstico levou tempo e exigiu um teste controlado. O robô do projeto foi *spawnado
dentro do mundo de fábrica do Gazebo* (`gpu_lidar_sensor.sdf`), que já tem um LiDAR
funcionando. Mesma cena, mesmo motor de renderização, mesmo instante:

| Sensor | Leituras válidas |
|---|---|
| `/lidar` (o sensor de fábrica do mundo) | **7418 / 10240** |
| `/scan` (o sensor do robô ARACNE) | **0 / 360** (todas em 0,12 m) |

Isso descartou a VM, o driver e o motor gráfico: o problema estava na combinação
sensor-no-robô. Baixar o `range_min` para 0,001 mostrou obstáculos a 1–23 mm — ou seja, o
sensor "via" algo coladíssimo. Remover o visual do LiDAR, usar `visualize:=false` e
declarar `<vertical>` explicitamente: nenhum resolveu.

A causa raiz está documentada no próprio tutorial da disciplina: **Humble pareia com
Fortress, Jazzy pareia com Harmonic**, e "não instale o Harmonic no Humble". Esta VM tem
Harmonic sobre Humble. Reinstalar o par correto a esta altura significaria refazer o
ambiente inteiro.

**A solução foi trocar o produtor e manter o contrato.** `laser_virtual.py` faz o parse
do próprio `sala_aracne.sdf`, monta um grid de ocupação (279 × 229 células a 0,04 m,
11 sólidos lidos) e faz raycast a partir da pose de `/odom`, publicando um
`sensor_msgs/LaserScan` em `lidar_link` com exatamente os mesmos 360 feixes, o mesmo
alcance e a mesma taxa. Custo medido: **1,2 ms por varredura**. Nenhum nó a jusante — nem
o SLAM, nem o navegador — sabe a diferença.

Essa é a técnica da própria Aula 11 do professor, aplicada como contorno de um
emparelhamento de versões errado. É uma limitação declarada, não um resultado escondido:
o `/scan` desta entrega é geometricamente correto mas **não tem ruído de sensor**, e um
SLAM que nunca vê ruído está sendo avaliado em condições mais fáceis que a realidade.

### 6.2 Uma lição de método que custou dias

O diagnóstico acima demorou mais do que devia por um erro meu de instrumentação: o script
de diagnóstico usava **o mesmo filtro** que o robô (`rejeitar leituras ≤ range_min ×
1,05`). Com isso, "360 leituras de 0,12 m" era reportado como "0 leituras válidas —
sensor cego", e o sintoma real — *todas as leituras no mínimo* — ficou invisível.

> **Ferramenta de medição não pode compartilhar o filtro do sistema medido.**

### 6.3 Enquadramento da câmera

A câmera estava inclinada 10° para baixo e as placas estavam a 0,95 m. Com a câmera a
0,415 m, uma placa a 1 m de distância aparece a +35,5° de elevação, contra um campo
visível de −40° a +20°. A placa saía pelo topo do quadro exatamente quando o robô chegava
perto o bastante para classificá-la. Corrigido baixando as placas para 0,42 m e zerando a
inclinação.

Também avaliei estreitar o FOV de 60° para 45° para a aranha ocupar mais pixels. **Essa
análise estava errada** e foi revertida: comparei o tamanho angular da placa contra o FOV
*horizontal*, mas a imagem é 4:3 e quem limita é o FOV *vertical*. A 60° a placa já ocupa
82 % da altura do quadro; a 45° ocuparia 111 % e transbordaria. O ganho real seria de
82 % para 85 %, não os "21 pontos" que eu tinha calculado. Mantido em 60°.

### 6.4 Ambiente Python

`onnxruntime` instalado via pip arrasta NumPy 2.x para `~/.local`, que sombreia o NumPy
1.x do sistema e quebra o `python3-opencv` do apt com `_ARRAY_API not found`. O
instalador do projeto fixa `numpy<2` e verifica `import numpy, cv2, onnxruntime`
**juntos**, numa mesma chamada — verificar um por vez não detecta o conflito.

Registre-se também que o OpenCV 4.5.4 do Ubuntu 22.04 **não tem a camada HardSigmoid**, o
que impede carregar o MobileNetV3 por `cv2.dnn`. Daí a dependência de `onnxruntime`.

---

## 7. Item 4 — Arquitetura de percepção veicular (G3.5)

A análise completa está em **`docs/evidencias/tp3/veicular.md`**, nas quatro seções
pedidas. Em resumo:

Os sensores do ARACNE se dividem em dois barramentos por **largura de banda**, não por
importância. Um frame de 640 × 480 RGB tem 921 600 bytes; um quadro CAN clássico carrega
8 bytes de dados, o que daria **115 200 mensagens por frame** e cerca de **14 s** para
transmitir uma única imagem a 1 Mbit/s. Câmera e LiDAR, portanto, só existem sobre
Ethernet automotiva. IMU e encoders — poucos bytes, alta frequência, baixa latência,
críticos para o controle — são exatamente a carga para que o CAN foi projetado.

O documento mapeia cada sensor ao seu barramento, ao nó ROS 2 correspondente no pipeline
atual e discute quatro limitações honestas da transposição, incluindo a substituição do
LiDAR GPU descrita na seção 6.1.

---

## 8. Como reproduzir

```bash
# 1. dependências
cd ~/projeto-pb && ./instalar.sh

# 2. build
cd ~/projeto-pb/ros2_ws
colcon build --symlink-install --packages-select aracne_sim
source install/setup.bash

# 3. subir tudo (um comando)
ros2 launch aracne_sim bringup.launch.py gui:=true

# 4. em outro terminal — SLAM
./rodar-slam.sh

# 5. depois de uma volta completa pela sala — salvar o mapa
./salvar-mapa.sh

# 6. segmentação por instância
ros2 run aracne_sim segmentador --ros --detector contorno
```

---

## 9. Artefatos entregues

| Caminho | Gate | Conteúdo |
|---|---|---|
| `src/aracne_sim/launch/bringup.launch.py` | G3.0, G3.1 | launch único |
| `docs/evidencias/tp3/bringup.png` | G3.1 | Gazebo + RViz2 a partir de um comando |
| `docs/evidencias/tp3/frames.pdf` | **G3.2** | árvore de TF completa |
| `maps/mapa.pgm` + `maps/mapa.yaml` | G3.3 | mapa do SLAM, 199 × 159 px |
| `docs/evidencias/tp3/segmentacao.png` | G3.4 | `/vision/segmented` no RViz2 |
| `docs/evidencias/tp3/veicular.md` | G3.5 | análise de percepção veicular |
| `docs/relatorio-tp3.md` | G3.6 | este documento |
| branch `entrega-tp3`, tag `tp3` | G3.6 | entrega versionada |

Pesos de modelo, datasets e o vídeo **não estão no repositório**, conforme a regra da
disciplina sobre arquivos grandes. Os links públicos estão registrados em
`ARTEFATOS.md`.

---

## 10. Declaração de uso de IA

Usei um modelo de linguagem (Claude, da Anthropic) de forma intensiva neste TP3, e não
faz sentido fingir o contrário. Declaro abaixo como foi o uso, o que foi meu e o que eu
sei defender.

### Como o trabalho aconteceu

Não foi "pedir o código pronto e colar". Foi uma conversa longa, por vários dias, em que
eu trazia o problema e as restrições, a IA propunha um caminho, **eu rodava na minha
máquina**, trazia de volta a saída — log, erro, tabela de medição, print — e a partir
disso a gente decidia o passo seguinte. Toda execução, toda verificação e todo erro real
saíram do meu ambiente. A IA nunca rodou nada: ela não tinha acesso à minha VM.

Em vários momentos eu barrei direção de trabalho. Quando a solução começava a virar dez
etapas, eu pedia o caminho mais simples. Quando ela quis adiantar coisa de etapa
seguinte, eu segurei para fechar a atual. Quando ela quis tratar o vídeo no meio do
desenvolvimento, eu decidi que o vídeo era a última coisa, depois de tudo pronto — e foi.
Sobre o YOLO, a decisão foi minha e condicionada: entra, porque é praticamente requisito
do enunciado, **desde que não quebrasse o resto do código**. E exigi que as placas
tivessem a textura real da aranha, porque sem isso a simulação não estaria demonstrando
nada.

### O que mudou por intervenção minha

Três episódios que valem registrar, porque mudaram o resultado:

**1. O robô que girava no lugar.** A IA estava corrigindo o navegador por raciocínio, não
por medição, e eu cobrei isso diretamente: perguntei qual era exatamente a dificuldade,
em vez de aceitar mais uma tentativa. Foi essa cobrança que trocou o método — a partir
dali passamos a medir antes de mexer, e foi assim que apareceu o problema do LiDAR, que
estava escondido debaixo de tudo.

**2. A hipótese do objeto amarelo.** Olhando a simulação com a GUI aberta, eu levantei a
hipótese de que o robô pudesse estar em cima de um objeto que a gente tinha visto antes
na cena. Estava errada, mas foi ela que levou a abrir o Gazebo com interface gráfica em
vez de seguir cego no terminal — e foi com a cena visível que o resto do diagnóstico
andou.

**3. Enxergar o que o robô enxerga.** Pedi uma forma de ampliar a imagem da câmera,
porque eu mal conseguia ver o que o robô estava vendo no canto do RViz. Isso virou o
`ver_camera.py`, e foi com ele que eu vi o robô encostando no poste — sintoma que o log
não mostrava e que levou à correção do teste de corredor da seção 4.2.

### Onde eu tirei dúvida, e o que eu entendi

Boa parte das minhas mensagens foram perguntas: por que o robô gira antes de andar, por
que o tópico de espécie não responde, por que a aranha fica fora do quadro. As
explicações estão incorporadas neste relatório, e eu sei defender as principais sem
consultar o texto:

- por que `map` e `odom` são frames separados (um não salta mas erra, o outro corrige e
  pode saltar) e por que a transformada entre eles é a métrica de qualidade do SLAM;
- por que `camera_optical_frame` existe mesmo ocupando o mesmo ponto que `camera_link`
  (convenção óptica z-para-frente contra convenção de robótica x-para-frente);
- por que um cone angular falha perto de um obstáculo e um teste de corredor retangular
  não, e por que a distância do LiDAR não é a folga à frente;
- por que o `/scan` desta entrega é sintético, o que isso custa em realismo, e por que
  isso ainda assim não invalida o resultado do SLAM.

### O que eu não vou alegar

Não digitei a maior parte do código deste TP3 linha a linha. Ele foi escrito em conversa
com a IA, revisado e executado por mim. O que eu posso prestar contas é do
funcionamento: o que cada nó faz, por que cada decisão foi tomada, quais medições
justificam cada uma e onde o sistema é frágil. A seção 6 deste relatório existe
exatamente por isso — ela registra três erros que apareceram no caminho, inclusive um
erro de método da própria IA (medir com o mesmo filtro do sistema medido), porque
entender por que uma coisa quebrou é a parte do trabalho que não dá para terceirizar.

---

*Documento gerado para a entrega do TP3 — Projeto de Bloco: Sistemas Robóticos — Instituto Infnet.*
