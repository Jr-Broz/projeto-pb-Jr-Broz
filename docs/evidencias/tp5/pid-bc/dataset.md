# Dataset `dataset`

> Relatorio do `histograma.py`: o que ele achou no `acoes.csv`. Nao diz se o
> dataset serve, nao valida a entrega e nao substitui o enunciado.

| | |
|---|---|
| quadros | 1000 |
| episodios | 19 (sementes 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18) |
| piloto | humano-janela |
| direcao: media, desvio | -0.029, 0.218 |
| direcao: min, max | -1.000, 0.982 |
| abs(direcao) < 0.02 | 712 quadros (71%) |
| esquerda (>= 0.02) / direita (<= -0.02) | 149 / 139 |

Direcao em faixas de 0,02 (+1 = volante todo a esquerda; as pontas juntam
tudo abaixo de -0,2 e acima de +0,2):

```
[-1.00, -0.20)   115 ########
[-0.20, -0.18)     5 
[-0.18, -0.16)     2 
[-0.16, -0.14)     1 
[-0.14, -0.12)     2 
[-0.12, -0.10)     3 
[-0.10, -0.08)     2 
[-0.08, -0.06)     0 
[-0.06, -0.04)     3 
[-0.04, -0.02)     6 
[-0.02, +0.00)     2 
[+0.00, +0.02)   710 ##################################################
[+0.02, +0.04)     3 
[+0.04, +0.06)    28 ##
[+0.06, +0.08)     4 
[+0.08, +0.10)    12 #
[+0.10, +0.12)     1 
[+0.12, +0.14)    21 #
[+0.14, +0.16)     3 
[+0.16, +0.18)     7 
[+0.18, +0.20)     2 
[+0.20, +1.00)    68 #####
```

Por episodio:

| episodio | semente | quadros | abs(direcao) < 0.02 |
|---|---|---|---|
| 0 | 0 | 38 | 58% |
| 1 | 1 | 16 | 25% |
| 2 | 2 | 47 | 85% |
| 3 | 3 | 30 | 70% |
| 4 | 4 | 114 | 74% |
| 5 | 5 | 133 | 74% |
| 6 | 6 | 21 | 67% |
| 7 | 7 | 15 | 0% |
| 8 | 8 | 32 | 78% |
| 9 | 9 | 93 | 69% |
| 10 | 10 | 59 | 83% |
| 11 | 11 | 25 | 32% |
| 12 | 12 | 47 | 89% |
| 13 | 13 | 56 | 79% |
| 14 | 14 | 63 | 76% |
| 15 | 15 | 71 | 62% |
| 16 | 16 | 40 | 70% |
| 17 | 17 | 56 | 59% |
| 18 | 18 | 44 | 100% |

O que isto NAO significa: uma tabela sem nada estranho e "o script nao achou
mais nada para contar", nao "dataset pronto". Se a direcao de verdade das
curvas esta la, so a sua pista e o comportamento do modelo dizem.
