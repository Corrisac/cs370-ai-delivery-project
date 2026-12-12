Member A (510557) | Member B (506616) | Member C (509042)

| algorithm    | outcome         |   path_cost |   moves |   nodes_expanded |   max_nodes_stored |   runtime_ms |   peak_memory_kib |
|:-------------|:----------------|------------:|--------:|-----------------:|-------------------:|-------------:|------------------:|
| BFS          | solved          |     273.000 |  48.000 |             1852 |               1997 |        8.763 |           211.961 |
| UCS          | solved          |     242.000 |  51.000 |             2248 |               2340 |       12.576 |           365.133 |
| DLS          | expansion limit |     nan     | nan     |           300000 |                240 |     1484.075 |            20.422 |
| IDS          | expansion limit |     nan     | nan     |           300000 |                 75 |     1633.669 |             5.656 |
| Greedy (PTM) | solved          |     268.000 |  56.000 |               65 |                159 |        1.011 |            15.555 |
| A* (PTM)     | solved          |     242.000 |  51.000 |             1386 |               1753 |       15.529 |           343.934 |
