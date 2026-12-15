Syed Muhammad Ali Jawwad (510557) | Muhammad Aashir Aslam (506616) | Ameer Usman (509042)

| query   | question                                                             | target                    | evidence                                                          |   exact |
|:--------|:---------------------------------------------------------------------|:--------------------------|:------------------------------------------------------------------|--------:|
| Q1      | Delay on a rainy rush-hour trip?                                     | P(delay=yes)              | weather=rain, rush_hour=yes                                       |   0.468 |
| Q2      | Delay in the centre during a public event?                           | P(delay=yes)              | zone=centre, public_event=yes                                     |   0.718 |
| Q3      | Diagnosis: centre is jammed outside rush hour; is there an event?    | P(public_event=yes)       | zone=centre, congestion=high, rush_hour=no                        |   0.917 |
| Q4a     | Explaining away (1): a delivery was late; is the van worn?           | P(vehicle_condition=worn) | delay=yes                                                         |   0.418 |
| Q4b     | Explaining away (2): late, and the road was jammed; is the van worn? | P(vehicle_condition=worn) | delay=yes, congestion=high                                        |   0.203 |
| Q5      | Worst case: worn van, centre, storm, rush hour                       | P(delay=yes)              | weather=storm, vehicle_condition=worn, zone=centre, rush_hour=yes |   0.980 |
| Q4-     | Explaining away (0): prior, no evidence                              | P(vehicle_condition=worn) | -                                                                 |   0.205 |
