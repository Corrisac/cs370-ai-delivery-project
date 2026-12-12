Member A (510557) | Member B (506616) | Member C (509042)

| heuristic                                        |   path_cost |   nodes_expanded |   runtime_ms | stop_order                    |
|:-------------------------------------------------|------------:|-----------------:|-------------:|:------------------------------|
| A* + PTM (admissible)                            |     242.000 |             1386 |       21.718 | (21, 17) -> (15, 1) -> (0, 1) |
| A* + sum-of-distances x mean cost (inadmissible) |     289.000 |              566 |        4.843 | (15, 1) -> (21, 17) -> (0, 1) |
