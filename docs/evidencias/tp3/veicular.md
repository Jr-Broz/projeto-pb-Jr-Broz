# Arquitetura de percepção veicular — e o que dela vale para o ARACNE

**TP3, item 4 · gate G3.5**
João Rafael Broz dos Santos — Projeto de Bloco: Sistemas Robóticos

---

## 1. Os barramentos, e por que são dois

| | **CAN** | **Ethernet automotiva** |
|---|---|---|
| Para que serve | controle: powertrain, freios, portas, painel | dados: câmera, LiDAR, atualização de software |
| Mensagem | curta — 8 bytes no CAN clássico, até 64 no CAN FD | pacote grande, pilha IP completa |
| Arbitragem | todos escutam o mesmo par; a prioridade está no identificador | comutada, ponto a ponto |
| Meio físico | dois fios trançados, 500 kbit/s típico (CAN FD até ~5 Mbit/s) | 100BASE-T1 / 1000BASE-T1, um par trançado |
| Razão de existir | previsibilidade e custo | banda que câmera e LiDAR exigem |

O ponto que organiza tudo: **o CAN é escolhido por previsibilidade, não por
velocidade; a Ethernet entra onde a banda do sensor não cabe no CAN.**

Vale fazer a conta com o meu próprio sensor para ver o tamanho do problema. A
câmera do ARACNE publica 640×480 em RGB8, ou seja 921 600 bytes por quadro. No
CAN clássico, com 8 bytes de carga útil por mensagem, **um único quadro de
vídeo exigiria 115 200 mensagens**. A 500 kbit/s, e contando só a carga útil,
isso passa de 14 segundos por quadro. Não é uma questão de otimizar: o
barramento é da ordem de grandeza errada. Já um comando de freio não precisa de
banda nenhuma — precisa de chegar dentro do prazo, sempre, e é exatamente isso
que a arbitragem por identificador do CAN garante.

## 2. Os sensores, por família

| Família | O que entrega | Onde falha |
|---|---|---|
| Câmera | imagem densa, cor, textura, barata | luz, contraluz, escuro; não dá distância sozinha |
| LiDAR | geometria direta em metros | caro; chuva, poeira e superfície espelhada |
| Radar | velocidade radial direta, atravessa chuva | resolução angular baixa |
| Ultrassom | centímetros, muito barato | alcance curto; estacionamento |
| IMU | aceleração e giro a alta taxa | deriva; integrar erro é acumular erro |
| GNSS | posição absoluta | túnel, garagem, cânion urbano |
| Encoders de roda | odometria barata e de alta taxa | **viés**, não ruído — cresce com a distância |

A distinção entre viés e ruído do último item não é detalhe de vocabulário: ela
decide o que adianta fazer. Ruído se cancela com média, então medir mais vezes
ajuda. Viés tem sinal constante, entra na integral sempre com o mesmo sinal e
cresce com a distância percorrida — rodar mais tempo piora. É por isso que
nenhum filtro sobre a odometria resolve, e por isso o SLAM precisa de uma
referência externa que não se mexe: as paredes.

Eu vi isso acontecer neste projeto. Com o SLAM Toolbox no ar, a aresta
`map → odom` — que é o erro acumulado da odometria com o sinal trocado —
estabilizou em uma translação de **−10 mm em x e +4 mm em y**. Enquanto a
odometria só integrava, essa aresta era uma identidade fixa, isto é, uma
mentira conveniente.

## 3. Como cada sensor entraria no pipeline ROS 2

| Sensor | Entra como | Tópico e tipo | O cuidado |
|---|---|---|---|
| Câmera | driver USB/GigE → `image_transport` | `/camera/image_raw`, `sensor_msgs/Image` | QoS *sensor data*; comprimir antes de gravar bag |
| LiDAR | driver do fabricante | `/scan` (`LaserScan`) ou `/points` (`PointCloud2`) | a TF do sensor até `base_link` precisa estar certa |
| Radar | driver CAN → mensagens do domínio | tópico próprio, `.msg` do projeto | taxa baixa; cuidado ao casar com a câmera |
| IMU | driver serial/I²C | `/imu/data`, `sensor_msgs/Imu` | alta taxa; é o que suaviza a odometria |
| GNSS | driver NMEA | `/fix`, `sensor_msgs/NavSatFix` | referencial diferente de `map`: exige conversão |
| CAN do veículo | SocketCAN → `ros2_socketcan` | `/from_can_bus`, `can_msgs/Frame` | decodificar o quadro é trabalho seu, com o DBC |

Dois cuidados valem para todos, e os dois me morderam neste TP.

**Carimbo de tempo.** Sensores diferentes chegam em instantes diferentes; sem
sincronização, a fusão mistura passado com presente. No meu caso o sintoma foi
literal: o `map_saver_cli` sobe com `use_sim_time` desligado por padrão,
enquanto o `/map` vinha carimbado no tempo da simulação, e ele falhou com
`Failed to spin map subscription` — sem dizer nada sobre tempo.

**TF.** Cada sensor mede no referencial dele; sem a transformada, dois sensores
apontam para coisas diferentes achando que apontam para a mesma. A árvore que o
sistema publica hoje é

```
map ──► odom ──► base_footprint ──► base_link ──┬──► lidar_link
                                                ├──► imu_link
                                                └──► mastro_link ──► camera_base_link
                                                           ──► camera_link ──► camera_optical_frame
```

com `map → odom` publicada pelo SLAM Toolbox a 10,6 Hz e `odom → base_footprint`
pela odometria a 28,0 Hz.

## 4. O que disso vale para o ARACNE

O ARACNE usa quatro fontes de dado, e todas foram medidas rodando:

| Sensor do projeto | Tópico | Taxa medida | Num veículo real iria por |
|---|---|---|---|
| Câmera 640×480 RGB8 | `/camera/image_raw` | 3,4 a 6,8 Hz | **Ethernet** — 921 600 B/quadro não cabe no CAN |
| LiDAR 2D, 360 feixes, 0,12–8,0 m | `/scan` | 10 Hz | **Ethernet** (ou interface dedicada do fabricante) |
| IMU | `/imu/data` | — | **CAN** — payload de dezenas de bytes, taxa alta |
| Encoders / tração diferencial | `/odom` | 23 a 28 Hz | **CAN** — é dado de controle, não de percepção |

A divisão cai exatamente na linha da seção 1: **os dois sensores de percepção
vão para a Ethernet, os dois de estado do veículo vão para o CAN.** O critério
não é importância, é largura de banda contra previsibilidade.

O que eu teria de mudar para que isso fosse verdade, e não só uma tabela:

1. **O `/scan` deste projeto não vem de um sensor.** O LiDAR por GPU do Gazebo
   Harmonic nesta máquina devolvia 360 de 360 feixes grampeados no alcance
   mínimo — enxergando a própria carcaça do robô. Confirmei que era meu e não da
   máquina colocando um sensor de fábrica na mesma cena: ele devolveu 7 418
   feixes válidos de 10 240, o meu devolveu 0. Substituí o produtor por um nó
   que calcula a varredura contra a geometria do mundo, usando a pose da
   odometria. Num robô real esse nó some e entra o driver do LiDAR — e o resto
   do sistema não percebe, porque o contrato (`/scan`, `LaserScan`,
   `lidar_link`) continua o mesmo.

2. **A classificação roda no mesmo computador que tudo o mais.** O
   MobileNetV3-Small leva 7,3 ms por quadro em CPU, o que cabe folgado nos
   ~6 Hz da câmera. Num veículo isso seria uma ECU de percepção separada,
   publicando o resultado — não a imagem — no barramento: o rótulo e a caixa
   cabem em dezenas de bytes, a imagem não.

3. **Não há sincronização explícita entre câmera e LiDAR.** Hoje o robô é lento
   (0,22 m/s) e a defasagem não aparece. A 60 km/h, 100 ms de diferença entre a
   imagem e o scan são 1,7 m de erro de associação — e aí seria obrigatório um
   `message_filters` com `ApproximateTime`, ou carimbo por hardware.

4. **A ordem de grandeza da banda muda a arquitetura, não só o cabo.** Com
   câmera e LiDAR na Ethernet e o controle no CAN, aparece o problema que este
   projeto não tem: fazer as duas redes conversarem com prazo garantido. É o
   papel do *gateway*, e é por isso que carro moderno tem uma arquitetura de
   domínios em vez de um barramento só.

Uma limitação honesta para fechar: **este projeto é simulado e não tem
barramento nenhum.** A análise acima é sobre onde cada sensor cairia se o
ARACNE fosse embarcado. O que o projeto efetivamente demonstra é a camada de
cima — tópicos, tipos de mensagem, TF e carimbo de tempo — que é a mesma nos
dois casos, e é justamente por isso que trocar o produtor de `/scan` não exigiu
mudar mais nada.
