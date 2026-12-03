# Resultados del experimento

Generado con `python experiments.py`: 5 semillas, 1000 steps por corrida. Llegaron y En la calle al final son promedios por corrida; Viaje y Espera son promedios en steps por coche que llegó; Se saturó dice en cuántas corridas ya no cupieron coches antes del final.

| Coches cada | Semáforos | Llegaron | En la calle al final | Viaje | Espera | Se saturó |
|---|---|---|---|---|---|---|
| 10 steps | fijos | 379.0 | 24.6 | 55.4 | 9.5 | 0 |
| 10 steps | inteligentes | 383.0 | 21.0 | 46.6 | 1.3 | 0 |
| 5 steps | fijos | 753.2 | 50.6 | 57.8 | 11.1 | 0 |
| 5 steps | inteligentes | 764.8 | 38.4 | 48.2 | 2.6 | 0 |
| 3 steps | fijos | 1225.4 | 102.8 | 70.0 | 22.4 | 0 |
| 3 steps | inteligentes | 1264.8 | 70.0 | 50.9 | 4.6 | 0 |
| 2 steps | fijos | 1687.6 | 143.6 | 77.4 | 29.0 | 0 |
| 2 steps | inteligentes | 1817.8 | 125.4 | 62.0 | 15.3 | 0 |

![Coches detenidos en cada step](img/detenidos_por_step.png)

![Mapa de calor de dónde se detienen los coches](img/mapa_de_calor.png)
