# Project Task 3: Delivery Risk (draft for the report)

Syed Muhammad Ali Jawwad (510557) | Muhammad Aashir Aslam (506616) | Ameer Usman (509042)

Code: `delivery/risk.py` (simulator, counting, network, rejection sampling, risk-aware costs) and
`delivery/task3.py` (experiments). Reproduce: `python run_all.py task3` (about 10 s). Outputs: `results/project/T3_*`.

## 1. The network

Our instance gives two extra causes: **public_event** and **vehicle_condition**. With the four the brief names, plus a
**zone** node that ties the risk to places in our city, the network has 7 nodes and 8 edges (`T3_network.png`):

| Node | States | Parents | Why these parents |
|---|---|---|---|
| zone | centre / north / south / east_west | – | where the van is; the city is split into a central block and three outer areas |
| weather | clear / rain / storm | – | root cause |
| rush_hour | no / yes | – | root cause |
| vehicle_condition | good / worn | – | root cause, our extra cause 2 |
| public_event | no / yes | zone | events happen mostly in the centre (our extra cause 1) |
| congestion | low / medium / high | zone, rush_hour, weather, public_event | traffic builds from place, time, weather and events |
| delay | no / yes | congestion, weather, vehicle_condition | a trip is late because of traffic, weather or a slow van |

Two structural choices matter.
* **Weather has two paths to delay.** One goes through congestion (rain → slower traffic). The other is direct
  (a storm slows the van even on an empty road).
* **vehicle_condition and congestion are independent parents of delay.** Observing delay couples them. This is the
  v-structure that produces explaining away.

## 2. Simulator and learning by counting

The simulator (`simulate`) is a hidden "world" the network never sees. One run is one van crossing one random
reachable cell of our city:
* The cell's zone comes from the map.
* Weather, rush hour, vehicle condition, and the event given the zone are drawn from fixed probabilities.
* Congestion comes from a numeric traffic score: zone base + rush + weather + event + Gaussian noise, cut at 1.2 and 2.4.
* Travel time is 1 + congestion term + weather term + 0.3 if worn + lognormal noise. The trip is **late** if it
  exceeds 1.6× normal.

So the conditional tables are *not* written into the simulator. Congestion and delay come out of a numeric process,
and the network has to learn them.

We ran it **10,000 times** (the brief asks for at least 2,000), and **25% of the runs were late**. Every table is
estimated by counting (`count_cpts`), with add-one (Laplace) smoothing:

    P(X = x | parents = u) = (count(x, u) + 1) / (count(u) + |X|)

Smoothing keeps rare parent combinations away from hard 0 or 1. For example, "storm, worn, low congestion" occurred
58 times, and a hard 0 would make some evidence impossible for the sampler.

Where the simulator has a direct probability, counting recovers it closely:

| Probability | Learned | True |
|---|---|---|
| P(weather = rain) | 0.305 | 0.30 |
| P(weather = storm) | 0.100 | 0.10 |
| P(event \| centre) | 0.244 | 0.25 |
| P(event \| south) | 0.101 | 0.10 |
| P(event \| north) | 0.046 | 0.05 |

Full tables are in `T3_cpt_*.md` and `T3_cpts.csv`, with the count behind every number. Delay has 18 parent
combinations and congestion 48. In the congestion table, 5 combinations were seen fewer than 10 times (the rarest
only 3 times), so those rows lean on the smoothing.

## 3. Exact inference (pgmpy variable elimination, `T3_exact_queries`)

| # | Question | Evidence | Answer |
|---|---|---|---|
| Q1 | Delay on a rainy rush-hour trip? | weather = rain, rush_hour = yes | P(delay) = **0.468** (25% with no evidence) |
| Q2 | Delay in the centre during a public event? | zone = centre, public_event = yes | P(delay) = **0.718** |
| Q3 | The centre is jammed outside rush hour. Is there an event? | zone = centre, congestion = high, rush_hour = no | P(event) = **0.917** (prior in centre 0.24) |
| Q4 | Explaining away (below) | | |
| Q5 | Worst case | storm, worn van, centre, rush hour | P(delay) = **0.980** |

**Q4, explaining away.** How likely is it that the van is worn?

| Evidence | P(vehicle = worn) |
|---|---|
| none (prior) | 0.205 |
| delay = yes | **0.418** |
| delay = yes, congestion = high | **0.203** |

A late delivery doubles our belief that the van is worn, because a worn van is one way to be late. Learning that the
road was jammed *explains* the delay, and the belief falls back to the prior. Nothing about the van itself was
observed: the two causes compete to explain the same effect. This is the pattern dispatchers need. Don't send a van
to the workshop for being late on a jammed day.

## 4. Our rejection sampling vs exact (`T3_sampling_vs_exact`, `T3_sampling_error.png`)

`rejection_sampling` is our own code:
* draw full samples parent-first from the learned tables, by inverse-CDF on each node's column (vectorised with NumPy);
* throw away the samples that disagree with the evidence;
* count the query variable among the rest.

N is the number of samples *generated*. Each setting was repeated 20 times at N = 1,000 and 5 times at N = 100,000,
with different seeds.

| Query | Exact | Accepted (N = 1,000) | Mean abs. error (N = 1,000) | Mean abs. error (N = 100,000) |
|---|---|---|---|---|
| Q1 | 0.468 | 91 (9%) | 0.035 | 0.002 |
| Q2 | 0.718 | 72 (7%) | 0.041 | 0.005 |
| Q3 | 0.917 | 28 (3%) | 0.030 | 0.005 |
| Q4a | 0.418 | 249 (25%) | 0.025 | 0.001 |
| Q4b | 0.203 | 96 (10%) | 0.035 | 0.003 |
| Q5 | 0.980 | **1.8 (0.2%)** | 0.020 | 0.007 |

Findings:
* **100× more samples gives about 10× smaller error**, the 1/√N rate expected of Monte Carlo. At 100,000 samples
  every answer in every repeat is within 0.014 of exact.
* **The error is set by the *accepted* samples, not by N.** Rejection sampling wastes everything that disagrees with
  the evidence.
  * Q4a keeps 25% of the samples and is the most accurate.
  * Q5's evidence has probability 0.002, so 1,000 samples keep fewer than 2 on average. Its "1.000" estimate at
    N = 1,000 came from one or two samples. The small error is luck: the true value is close to 1.
  * Even at 100,000 samples, Q5 keeps only 179.
* Rare evidence is exactly when rejection sampling fails. Likelihood weighting would keep every sample.
* Exact inference answers each query in milliseconds. Sampling 100,000 takes about 40 ms vectorised. On a network
  this small, exact inference is the right tool. Sampling matters for networks too large for variable elimination.

## 5. Risk-aware costs for planning

Every cell gets the cost

    c'(cell) = c(cell) × (1 + λ × P(delay = yes | zone(cell), evidence)),   λ = 1.2 (our instance)

Tunnel jumps keep their cost of 3, since the tunnels are underground and free of traffic. The OEL planner (`Planner`,
A* with PTM) runs unchanged on this cost map. PTM stays admissible because every risk-aware cost is at least the
plain one. Each scenario sets the evidence; zone-specific evidence (such as an event in the centre) applies to that
zone only.

`T3_zone_risk`: the multiplier per zone, 1 + λ·P(delay):

| Scenario | centre | north | south | east_west |
|---|---|---|---|---|
| normal (no evidence) | 1.46 | 1.19 | 1.25 | 1.22 |
| rain + rush hour | 1.82 | 1.38 | 1.50 | 1.47 |
| rush hour + public event in the centre | **2.13** | 1.32 | 1.42 | 1.38 |
| storm + worn van | 2.18 | 2.18 | 2.18 | 2.18 |

When risk is uniform (storm and worn van), every cell scales by the same factor and no route can change. Routes
change only when risk *differs between zones*.

### A route that changes (`T3_route_change.png`, `T3_route_change`)

Scenario: rush hour with a public event in the centre. The trip runs from (0,7) on the north edge to (20,8) on the
south edge.

| Route | Cells | Centre cells | Plain cost | Risk-aware cost | Expected delayed cells (Σ P(delay)) |
|---|---|---|---|---|---|
| Plain (OEL costs) | 27 | 15 | **107** | 194.8 | 17.6 |
| Risk-aware | 29 | **0** | 111 | **152.1** | **9.1** |

The plain route cuts straight through the centre. The risk-aware route goes around the west side of the centre
block. It is 2 cells and 4 cost units (3.7%) longer, but expects **half as many delayed cells**. In this scenario,
**192 of the 520** cross-town legs we tested change route.

**Our own 3-stop OEL tour does not change** (`T3_tour_under_risk`): stop order 2 → 1 → 3, same cells. Our depot
(10,11) sits *inside* the centre zone and all 3 stops are outside it. Every route must leave the centre, and the
plain tour already does so by the cheapest exit. This is worth stating in the report: risk-aware costs change
routes that *cross* a risky zone, not routes that start in it.

## 6. Limitations

* One delay probability per zone is coarse. Risk varies along a street, but the city has only 4 zones.
* The network's structure is our assumption. Counting fits the tables, not the arrows, and we did not compare
  other structures with a score such as BIC.
* Our simulator draws its causes independently. A real city has correlations, such as more events on clear
  weekend evenings, that our structure would miss.
* Rejection sampling is shown as asked. Likelihood weighting or Gibbs sampling would handle rare evidence (Q5) far
  better.
