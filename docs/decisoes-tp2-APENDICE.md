<!-- ═══════════════════════════════════════════════════════════════════
     COLE O CONTEUDO ABAIXO NO FIM DE docs/decisoes.md
     (ou rode:  cat docs/decisoes-tp2-APENDICE.md >> docs/decisoes.md
      e depois apague este arquivo)
     ═══════════════════════════════════════════════════════════════════ -->

---

## 2026-09-28 — YOLO via OpenCV DNN em vez de Ultralytics

**O que mudou:** a inferência YOLO passa pelo módulo `dnn` do OpenCV
lendo um peso ONNX, em vez do pacote `ultralytics` com PyTorch.
**Onde:** `ros2_ws/src/percepcao_aracnideos/percepcao_aracnideos/detector.py`,
`scripts/baixar_modelo.sh`.
**Por quê:** `pip install ultralytics` arrasta o PyTorch (2 a 3 GB). A VM
tem espaço apertado e a inferência roda em CPU, onde o PyTorch não traz
ganho. O OpenCV já está instalado; o peso ONNX tem 13 MB. Mesma
arquitetura, mesmos pesos, mesma saída.
**Impacto:** ambiente leve e reproduzível. O caminho do modelo vem do
YAML, então trocar para os pesos próprios no TP4 é mudar configuração,
não código.

---

## 2026-09-28 — Rastreamento com filtro de Kalman

**O que mudou:** as detecções passam por um rastreador multi-alvo com
filtro de Kalman de velocidade constante antes de serem publicadas.
**Onde:** `percepcao_aracnideos/rastreador.py`.
**Por quê:** a bbox do detector treme e falha em frames isolados. Sem
filtro, a trilha fica serrilhada e a contagem de indivíduos não existe —
só há contagem por frame. O filtro dá identidade estável a cada alvo.
**Impacto:** tremor da trilha reduzido em 54–61% e erro de posição em
13–36% (medido em cenário sintético com verdade conhecida). Resolve a
limitação de oclusão documentada no relatório do TP1: dois alvos que se
cruzam mantêm ids distintos.

---

## 2026-09-28 — MultiThreadedExecutor no action server

**O que mudou:** o `varredura_action_server` usa `ReentrantCallbackGroup`
com `MultiThreadedExecutor`.
**Onde:** `percepcao_aracnideos/varredura_action_server.py`.
**Por quê:** com o executor padrão de thread única, o laço de execução do
goal bloqueia a subscrição de `/aracne/deteccoes` e o callback de
cancelamento. O servidor "varre" sem receber detecção e não responde ao
cancelamento — falha silenciosa, sem mensagem de erro.
**Impacto:** feedback com dados reais e cancelamento funcional.

---

## 2026-09-28 — URDF com frame óptico separado e plugins de Gazebo

**O que mudou:** criado `urdf/aracne_bot.urdf` com 11 links e 10 juntas,
incluindo `camera_optical_frame` separado de `camera_link` e plugins de
câmera, LiDAR, IMU e tração diferencial.
**Onde:** `ros2_ws/src/percepcao_aracnideos/urdf/`.
**Por quê:** `sensor_msgs/Image` assume convenção óptica (z para frente),
diferente da mecânica (x para frente). Misturar os dois é a causa mais
comum de nuvem de pontos girada no RViz, e o sintoma só aparece no TP3.
Os plugins de Gazebo ficam escritos desde já para que a migração do TP3
seja spawnar o mesmo URDF.
**Impacto:** árvore TF correta desde o início; menos retrabalho no TP3.

---

## 2026-09-28 — Peso do modelo fora do git

**O que mudou:** `models/` entra no `.gitignore`; o peso é obtido por
`scripts/baixar_modelo.sh`.
**Onde:** `scripts/baixar_modelo.sh`, `.gitignore`.
**Por quê:** regra da disciplina — arquivo grande não entra no git, e
todo artefato derivado tem fonte versionada. O script É a fonte.
**Impacto:** repositório leve; `setup.sh` obtém o peso num clone limpo.
Se o download falhar, o detector degrada para HSV e o sistema continua
demonstrável.

---

## 2026-09-28 — Histerese de limiar no rastreamento

**O que mudou:** o rastreador passou a usar dois limiares de confiança —
`limiar_confianca` (0,45) para criar uma trilha e `limiar_manutencao`
(0,25) para mantê-la.
**Onde:** `percepcao_aracnideos/rastreador.py`, `config/aracne_params.yaml`.
**Por quê:** a confiança do detector oscila com a cena. Um alvo que entra
na sombra cai de 0,62 para 0,32 sem ter se movido; com limiar único a
trilha morre e renasce com id novo, inflando a contagem de indivíduos.
É o mesmo princípio do limiar duplo do detector de bordas de Canny.
**Impacto:** medido em cena com sombra e falsos positivos — limiar único
alto gera 3 ids, limiar único baixo gera 14 (13 fantasmas), histerese
gera 1 id sem fantasma, com o alvo presente em 150/150 frames.

---

## 2026-09-28 — Pré-processamento implementado e desativado por padrão

**O que mudou:** criado `preprocessamento.py` com CLAHE, balanço de
branco, gama adaptativa e filtro bilateral, mais quatro métricas de
qualidade de imagem. O parâmetro `preproc_ativo` tem padrão `false`.
**Onde:** `percepcao_aracnideos/preprocessamento.py`,
`scripts/experimento_robustez.py`.
**Por quê:** a hipótese era que normalizar a imagem aumentaria a
tolerância a iluminação ruim. O experimento de ponto de ruptura mediu
7 degradações e **não confirmou**: 2 melhoras, 2 pioras, 3 empates na
cena sintética; nenhuma melhora e uma piora significativa em fotografia
real. A causa é que o YOLOv8 foi treinado com augmentation e já viu
essa variação — normalizar empurra a entrada para fora da distribuição
de treino.
**Impacto:** o módulo fica disponível e parametrizável (ajuda o detector
clássico e a inspeção visual), mas desligado por padrão. A robustez do
pipeline vem da histerese e do filtro de Kalman, não do filtro de
imagem. Decisão tomada pela medição, não pela intuição.

---

## 2026-09-28 — Instrumentação de qualidade de imagem

**O que mudou:** cada frame é avaliado (brilho, contraste, nitidez por
variância do Laplaciano, pixels saturados) e o veredito viaja em
`ListaDeteccoes` e aparece no HUD do frame anotado.
**Onde:** `preprocessamento.py`, `msg/ListaDeteccoes.msg`, `anotacao.py`.
**Por quê:** um sistema que sabe que não está enxergando vale mais que um
que devolve silêncio. Permite distinguir "não há alvo" de "não dá para
ver" — distinção que nenhum detector faz sozinho.
**Impacto:** custo de ~1 ms por frame. Pixels saturados são o único
defeito irreversível medido: nenhum filtro recupera o que o sensor
perdeu.
