Member A (510557) | Member B (506616) | Member C (509042)

| algorithm    | outcome         |   path_cost |   moves |   nodes_expanded |   max_nodes_stored |   runtime_ms |   peak_memory_kib |
|:-------------|:----------------|------------:|--------:|-----------------:|-------------------:|-------------:|------------------:|
| BFS          | solved          |     273.000 |  48.000 |             1852 |               1997 |        6.762 |           211.961 |
| UCS          | solved          |     242.000 |  51.000 |             2248 |               2340 |       11.759 |           365.133 |
| DLS          | expansion limit |     nan     | nan     |           300000 |                240 |     1408.151 |            20.422 |
| IDS          | expansion limit |     nan     | nan     |           300000 |                 75 |     1415.352 |             5.656 |
| Greedy (PTM) | solved          |     268.000 |  56.000 |               65 |                159 |        1.031 |            15.555 |
| A* (PTM)     | solved          |     242.000 |  51.000 |             1386 |               1753 |       22.936 |           343.934 |
