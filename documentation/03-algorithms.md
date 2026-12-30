# How the Algorithms Work

This document explains every algorithm in the project: the problem it solves, the idea, the exact steps in the code, a worked
example and its limits. You need no robotics background, only basic programming and school mathematics.

The examples are real. `tests/test_guides.py` runs each one and fails if the printed answer is not what the code returns. To try them
yourself, start `python` in the project folder after the installation and paste the lines behind `>>>`.

## 1. The whole picture

### 1.1 The problem in one paragraph

Several robots share a warehouse. Aisles are one robot wide, so two robots that meet head-on inside one are stuck. No computer is in
charge. Each robot knows the floor plan, what its own sensors tell it, and what the other robots broadcast by radio. From that alone it
must decide which job to do, which way to go, who goes first, and when to brake.

### 1.2 One robot, twenty times a second

Each robot runs the same program, `RobotAgent.step` in `backend/agents/agent.py`. One step lasts 50 ms of robot time:

| Order | Step | Algorithm | Explained in |
|---|---|---|---|
| 1 | Where am I? | Extended Kalman filter, corrected by floor markers and lidar | Section 3 |
| 2 | What did the others say? | Decode packets, drop bad and late ones, update link states | Section 5 |
| 3 | What is around me? | Compare the lidar with the floor plan | Section 4 |
| 4 | What should I do next? | Auction, energy check, charging | Section 11 and section 12 |
| 5 | Which way? | D* Lite and SIPP | Section 6 and section 7 |
| 6 | May I enter the next cells? | Claims, a form of Ricart-Agrawala | Section 8 |
| 7 | Are we waiting in a circle? | Wait-for graph | Section 9 |
| 8 | Turn the route into wheel speeds | Path tracker | Section 10.1 |
| 9 | Can I still stop in time? | Safety shield | Section 10.2 |
| 10 | Will we meet in a few seconds? | Risk prediction; a warning makes step 5 run early | Section 10.3 |
| 11 | Tell the others | STATE, INTENT, TASKS, HAZARD messages | Section 5 |

### 1.3 Three layers of protection

A collision needs three different mechanisms to fail:

| Layer | Question | Looks ahead | If the radio fails |
|---|---|---|---|
| Planning | Can we avoid meeting at all? | 15 s | Stops helping |
| Claims | Who may use this cell now? | 3 cells | Silent robots are avoided on sight |
| Shield | Can I stop before what I see? | Lidar range, 6 m | Works unchanged |

The upper layers make the fleet **fast**. The lowest makes it **safe**. This is why a planner that makes a mistake costs time but does
not cause a crash.

### 1.4 An example from start to end

Robots R01 and R02 want to drive through the same aisle from opposite ends.

1. Both announce their route with times (INTENT).
2. The robot with the lower rank sees that the times overlap. SIPP gives it a plan that waits outside or uses another aisle.
3. If the messages crossed and both still drive to the aisle, each *claims* it. Both compare the two scores in the same way, so both
   reach the same verdict. The loser stops before the crossing in front of the aisle, which leaves the way out free.
4. If they wait for each other because of several resources, the wait-for graph shows a circle. The robot with the weakest claim backs
   away.
5. If the radio is dead, neither hears the other. Each sees an unknown object ahead and brakes, using at most half of the gap.

## 2. The map

### 2.1 Cells and zones

The floor is a grid of 1 m cells. A cell is free or a rack. The code sorts the free cells into zones:

| Zone | Meaning | Rule |
|---|---|---|
| Aisle | Between racks, one robot wide | Several robots, but only in the same direction |
| Cross aisle, side lane | Two cells wide | Keep right, as a preference |
| Intersection | Where they meet | Do not stop here while waiting for an aisle |
| Bay | Loading place, parking or charger | One robot |

```python
>>> from backend.core.config import load_config
>>> from backend.core.types import Cell
>>> from backend.environment.layout import WarehouseLayout
>>> cfg = load_config()
>>> hall = WarehouseLayout(cfg.warehouse)
>>> hall.zone_at(Cell(4, 5)).id
'A1'
>>> hall.zone_at(Cell(4, 5)).kind.name
'AISLE'
>>> hall.is_free(Cell(3, 5))    # a rack
False
```

### 2.2 The cost model

All planners use the same estimate of driving time, `backend/planning/costs.py`:

| Part | Seconds | Where it comes from |
|---|---|---|
| One cell straight on | 0.67 | 1 m at 1.5 m/s |
| Corner | 2.7 | Brake, turn by 90 degrees, accelerate. Measured in 200 simulated drives (E5.2) |
| Turning round | 3.4 | The same for 180 degrees |
| Cell against the keep-right direction | 0.4 extra | A preference, so a blocked lane can still be passed |
| Crowded zone | Section 7.4 | Predicted number of users |

A corner costs as much as four cells. That is why good routes have few corners, and why a planner that only counts cells would choose
badly.

## 3. Localization: where am I?

**Problem.** Wheel sensors measure movement, not position, and small errors add up. After 65 s the error could be larger than the 15 cm
of space beside a robot in an aisle.

**Idea.** Keep a best guess *and* how uncertain it is. Moving makes it less certain. Seeing something with a known position makes it more
certain. This is an **extended Kalman filter** (EKF). The code is in `backend/agents/localization.py`.

### 3.1 Predict

The state is the pose (x, y, θ). The covariance matrix P describes the uncertainty: large numbers mean unsure. The wheels report a
distance d and a turn δ since the last step:

```math
x' = x + d\cos(\theta + \delta/2), \qquad
y' = y + d\sin(\theta + \delta/2), \qquad
\theta' = \theta + \delta
```

```math
P' = F P F^{\top} + Q, \qquad
F = \begin{pmatrix} 1 & 0 & -d\sin(\theta+\delta/2) \\ 0 & 1 & d\cos(\theta+\delta/2) \\ 0 & 0 & 1 \end{pmatrix}
```

F says how an error in heading becomes an error in position: with 1 degree of heading error, 10 m of driving puts you 17 cm to the
side. Q is the new uncertainty from the wheels. It grows with the distance driven and the angle turned.

### 3.2 Correct with a floor marker

Crossing a marker gives a direct reading z of the pose with noise R. The **Kalman gain** K decides how much to believe it:

```math
K = P (P + R)^{-1}, \qquad \text{pose} \leftarrow \text{pose} + K (z - \text{pose}), \qquad P \leftarrow (I - K) P
```

A one-dimensional example: you believe you are at 10.00 m with a variance of 4 cm², and a marker says 10.06 m with a variance of
1 cm². Then K = 4/(4 + 1) = 0.8. The new position is 10.048 m with a variance of 0.8 cm², better than either source alone.

**Outliers.** Before using a reading, the filter checks how surprising it is: (z − pose) weighted by the inverse of P + R must stay below
16.27. A correct reading exceeds that once in 1,000 cases. A surprising reading is ignored, but after three in a row the filter concludes
that *it* is wrong and restarts from the marker.

### 3.3 Correct with the lidar

The lidar sends 120 beams and measures distances. The floor plan says how long each beam *should* be from the estimated pose. The
difference, the residual, tells which way the estimate is off. For a wall facing along x, hit at world angle φ and expected distance h,
one beam contributes the row

```math
H_i = \left( -\frac{1}{\cos\varphi},\; 0,\; h\tan\varphi \right)
```

and for a wall facing along y accordingly. All rows together give the correction by weighted least squares:

```math
P \leftarrow \left(P^{-1} + H^{\top}H/\sigma^2\right)^{-1}, \qquad \Delta = P H^{\top} r / \sigma^2, \qquad \sigma = 6\,\text{cm}
```

Beams are left out if they disagree by more than 25 cm, since they probably hit a person or a box, or if they graze a wall. Fewer than
10 good beams are not used. A robot that stands still skips this step, because repeating the same measurement would make it falsely
certain.

**Result (E3.1).** Over 40 runs the error was 4.9 mm on average (RMS) and 36 mm at most. Without lidar matching, 3 of 12 robots stopped
in front of an aisle and never finished (E3.2).

## 4. Perception: what is new here?

**Problem.** The plan knows racks, not a pallet that fell down. A person walking by must not close an aisle, but a pallet should.

**Steps**, 10 times a second, in `backend/agents/perception.py`:

1. Turn each lidar return into a point in the hall.
2. A point within 12 cm of a rack or wall *is* that rack or wall. All others are **foreign**.
3. Foreign points within 0.6 m of a robot known from messages are that robot.
4. For the remaining points, count per cell. A cell with at least 2 points gains one unit of evidence.
5. At 10 units, so after 1 s, the cell counts as **blocked** and all robots are told (HAZARD message).
6. If a beam passes *through* a cell, it loses one unit. At zero it is open again.

Counting up and down in this way is called hysteresis. It prevents a cell from flickering between open and blocked. The shield of
section 10.2 does not wait for this second. It reacts to every single point at once.

## 5. Communication: talking without a server

### 5.1 Messages

Every robot sends UDP packets directly to every other robot. UDP does not notice lost packets. That is no problem here, because each
message contains the **complete present state**, not a change. The next one repairs a loss.

| Message | How often | Content |
|---|---|---|
| STATE | 10 per second, and at once when claims change | Pose, speed, claims, acknowledgements, whom I wait for |
| INTENT | 2 per second | My route with times for the next 15 s |
| TASKS | 2 per second, and at once after a change | Job records and bids |
| HAZARD | 1 per second while needed | Blocked and reopened cells |
| RULES | 1 per second once set | Emergency stop and restricted zones, passed on by every robot |

```python
>>> from backend.communication.codec import MsgType, Packet, decode, encode
>>> data = encode(Packet(MsgType.STATE, "R01", boot=1, seq=7, sent_at=12.5, body={"v": 1.2}))
>>> len(data)
30
>>> decode(data).body
{'v': 1.2}
```

### 5.2 Which packets to ignore

| Check | Protects against |
|---|---|
| Format and version, optionally a keyed signature | Garbage and strangers |
| `boot` not lower than the last one | Packets from before the sender restarted |
| `seq` higher than the last one of this type | Duplicates and packets that overtook each other |
| Not more than 0.5 s late | Old news |

**How can a robot know a packet is late if the clocks differ?** Let o be the receiver's clock minus the sender's timestamp. It is
the unknown clock difference plus the delay. The clock difference is the same for all packets, so the packet with the smallest o had the
smallest delay. A packet whose o is more than 0.5 s above that minimum is late. Example: offsets of 100.01, 100.02 and 100.90 mean that the
third packet took 0.89 s longer than the first, although nobody knows whether the clocks differ by 100 s. The minimum is taken over the
last 10 to 20 s, because real clocks drift.

### 5.3 Silence

| Silent for | State | What the others do |
|---|---|---|
| Up to 1 s | ALIVE | Normal |
| 1 to 3 s | SUSPECT | Shown on the dashboard. Its claims still count |
| Over 3 s | LOST | Its last position is avoided. Nobody waits for its answer. Near it, everyone drives at most 0.8 m/s |

A robot that hears nobody at all drives at most 0.5 m/s and relies on its shield. Once a lidar sees the silent robot, or sees that the
place is empty, the caution ends.

A silent robot and a broken one look the same by radio. No algorithm can tell them apart. The rules above are safe in both cases.

### 5.4 The simulated radio

Real Wi-Fi loses packets in bursts. The simulator uses the **Gilbert-Elliott model**: a link is good or in a burst in which everything is
lost. With average loss p and mean burst length L the switching probabilities per packet are

```math
P(\text{burst ends}) = \frac{1}{L}, \qquad P(\text{burst starts}) = \frac{p}{L(1-p)}
```

For p = 0.3 and L = 5 a burst ends with probability 0.2 and starts with 0.086. The test `test_loss_rate_and_burst_length` counts losses to
confirm both values.

## 6. Finding a way on an empty floor

### 6.1 A*

**Idea.** Explore from the start. Always continue with the place that promises the shortest *total* route:

```math
f(n) = g(n) + h(n)
```

g(n) is the cost so far and h(n) an estimate of the rest that must never be too high. Here h is the number of cells still to go, ignoring
racks, times 0.67 s. Because h never overestimates, the first route that reaches the goal is the best one.

The search state is **(cell, heading)** and not only the cell. Arriving at a crossing from the south or from the west makes a difference of
one corner, 2.7 s.

```
queue = { start with f = h(start) }
while queue is not empty:
    take the state with the smallest f
    if it is the goal: follow the parents back; done
    for each of the 4 neighbours that is free:
        cost = g(state) + turning + 0.67 s + penalties
        if this is cheaper than any way found before:
            remember the cost and the parent; put it into the queue
```

Example: straight through aisle A1, from the lane below to the lane above. Nine cells take 9 · 0.67 s = 6.03 s.

```python
>>> from backend.planning.astar import astar
>>> from backend.planning.costs import NORTH, CostModel, LaneRules
>>> model = CostModel(hall, cfg.planning, LaneRules(hall))
>>> path, seconds = astar(model, Cell(4, 2), Cell(4, 11), heading=NORTH)
>>> len(path) - 1, round(seconds, 2)
(9, 6.03)
```

**In this project** A* plans for the baseline, and is the fallback when no timed route exists.

### 6.2 D* Lite

**Problem.** A pallet blocks one cell. Repeating the whole search would waste the work already done.

**Idea.** Search *backwards* from the goal, so that the results stay valid while the robot moves. Keep two numbers per cell: g, the
distance found earlier, and rhs, the distance that its neighbours suggest now:

```math
\mathit{rhs}(s) = \min_{n \in \text{neighbours}(s)} \bigl( c(s, n) + g(n) \bigr), \qquad \mathit{rhs}(\text{goal}) = 0
```

If g = rhs the cell is *consistent* and nothing needs to be done. After a change only inconsistent cells are processed, and only those that
matter for the robot's position. They are processed in the order of the key

```math
k(s) = \bigl( \min(g, \mathit{rhs}) + h(\text{start}, s) + k_m,\; \min(g, \mathit{rhs}) \bigr)
```

When the robot moves, all h values change. Adding the distance moved to k_m instead keeps the old queue usable.

Example: 9 cells through the aisle. A pallet falls into it. The repaired distance is 15 cells, through a neighbouring aisle.

```python
>>> from backend.planning.dstar_lite import DStarLite
>>> search = DStarLite(hall, Cell(4, 2), Cell(4, 11))
>>> search.distance(Cell(4, 2))
9.0
>>> search.set_blocked({Cell(4, 6)})
True
>>> search.distance(Cell(4, 2))
15.0
```

**In this project** D* Lite counts cells only, without corners or other robots. Its distances serve as the estimate h for SIPP.

**Result (E5.4, E5.5).** A repair expanded 9 cells instead of 40. For SIPP as a whole it brought no gain on an open map. It is kept because it
tells at once when *no* route exists.

### 6.3 Travel times for bids

To bid for ten jobs a robot needs ten travel times, for every auction round. `backend/planning/fields.py` runs one backward search per
destination and stores the time from **every** cell. After that a travel time is a table lookup. The stored times ignore other robots.

## 7. Planning in time: SIPP

### 7.1 The idea

If R02 crosses my way from second 2 to 6, I can slow down, wait, or go elsewhere. A planner that only knows space cannot express this. Adding
time as a third dimension works, but searching each cell at each tenth of a second is slow.

**Safe Interval Path Planning** notes that within one free period of a cell, being early is never worse than being late, because the robot
could simply wait there. So it is enough to remember the *earliest* arrival per free period. The state is (cell, heading, free
period).

### 7.2 The steps

```
queue = { start, now }
while queue is not empty:
    take the state with the smallest cost + estimate
    if it is the goal, and the goal stays free long enough to load: done
    for each neighbour cell, for each free period [begin, end) of it:
        enter  = max(now + turning time, begin)     # wait here if necessary
        arrive = enter + 0.67 s
        if arrive is after the end of MY cell's free period: stop, I cannot wait that long
        if arrive is not before the end of the neighbour's period: try the next period
        remember it if no known way is both cheaper and earlier
```

**Two robots cannot swap places.** During a move the robot occupies *both* cells: the new one from the beginning, the old one until it
has arrived. If two robots tried to swap, each would need the other's cell too early. No extra rule is needed.

Example: R02 has reserved the middle cell of the aisle from second 2 to 6. The best plan enters the aisle, waits one cell before, and
arrives at 10.02 s instead of 6.03 s.

```python
>>> from backend.planning.reservations import ReservationTable
>>> from backend.planning.sipp import sipp
>>> table = ReservationTable()
>>> sipp(model, table, Cell(4, 2), Cell(4, 11), t0=0.0, heading=NORTH).arrive[-1]
6.03
>>> table.add(Cell(4, 6), 2.0, 6.0, "R02")
>>> plan = sipp(model, table, Cell(4, 2), Cell(4, 11), t0=0.0, heading=NORTH)
>>> plan.cells[4], plan.enter[4]
(Cell(x=4, y=6), 6.0)
>>> round(plan.arrive[-1], 2)
10.02
```

### 7.3 Whose plan has to give way?

If everybody planned around everybody, two robots could step aside for each other for ever. So each robot respects:

- **all** of the route of a peer with a higher rank (urgency first, then the lower ID),
- of a weaker peer only what that peer cannot avoid any more: the cells it holds and the aisles it has been granted,
- the place of a parked robot, for ever.

Urgency is 1 with a load on board, 2 on the way to a charger with less than 25% battery, and 0 otherwise. Announced times are widened by 0.5 s
before and 0.8 s after, since nobody drives exactly to plan.

### 7.4 Crowded zones

From the announced routes a robot counts how many peers will use a zone soon. The zone becomes more expensive by

```math
\text{factor} = 1 + \alpha \left( \frac{\text{users}}{\text{capacity}} \right)^{\beta}, \qquad \alpha = 1,\; \beta = 2,\; \text{capacity} = \max(1, \text{cells}/4)
```

An aisle of 8 cells has capacity 2. One user makes it 25% slower, two users 100%, three 225%. The square makes the first user cheap
and a crowd expensive. The formula has the form of the BPR function used in road traffic planning.

### 7.5 Changing one's mind

Once a second a robot compares its route with the best one. It changes only if that saves **at least 2 s**. Without this threshold two
robots keep moving to the "empty" aisle together, see each other there, and move back together.

The part of the route that has already been granted never changes, because the robot may be unable to stop before it.

### 7.6 Limits

Robots plan one after another and not jointly, so the result is not the best possible for the fleet. There can be cases in which a joint plan
exists but this method finds none. Then the robot drives on a route without times, and the claims decide.

**Tested against** brute force: `test_sipp_arrival_is_optimal_against_brute_force` compares the arrival with a search over every time step.
Median computing time with 19 other robots: 0.40 ms (E5.3).

## 8. Right-of-way: who goes first?

This is the core of the project: `backend/collision_avoidance/right_of_way.py`.

### 8.1 The problem

Plans are predictions and can be wrong. Before entering a cell, a robot needs certainty that no other robot will enter it. With a central
server this is a lock. Without one it is **distributed mutual exclusion**, a classical problem of computer science. Ricart and Agrawala
solved it in 1981: ask everybody, enter when all have agreed.

### 8.2 The protocol

A **claim** has a resource (cell or aisle), a direction for aisles, a score, a version number and a mark *held*. Each STATE message
contains all of the sender's claims, and for each peer the number of the newest claim it has seen. That number is the acknowledgement.

Robot i may take a resource when for **every** peer j that is in contact and within 14 m (more in halls with aisles longer than 8 m):

1. j has acknowledged i's newest claim, and
2. j's same message shows no conflicting *held* claim and no conflicting claim that wins.

A claim wins by the higher score. With equal scores the lower robot ID wins, so there is never a draw.

```
every step:
    give back cells that my body has left (with 5 cm to spare)
    cells under my body are mine, whatever anybody says
    for the next 3 cells of my route, in driving order:
        claim the cell (and the aisle, if it begins there)
        if all peers agree: hold it
        else: stop before it, and withdraw claims further on
```

The robot may drive up to the last cell it holds. Three cells are enough to brake from full speed.

### 8.3 Why two robots can never hold the same cell

Suppose both i and j hold cell C, and i took it first.

1. When i took C, i had a message from j that acknowledged i's claim and showed no winning or held claim of j for C.
2. For j to take C later, j needs a message from i that acknowledges j's claim.
3. In that message i lists its own claims, and it contains C as held or as claimed with a better score. So j may not take it.

A contradiction, so it cannot happen. Lost packets only delay the acknowledgement. They never replace it. A score that rises gets a new
version number, so that step 1 holds again for the new score.

The argument assumes that both robots are **in contact**. A robot that has been silent for 3 s is not asked any more, since a broken robot would
block the hall for ever. In that case only the shield protects. This is a deliberate choice. During an interruption no system can be both
always safe by messages and always able to go on (the CAP theorem).

**After the split.** Two robots may then both hold a cell. As soon as they hear each other again, one gives it back (`ClaimBook.settle`):
the robot that is in the cell, or can no longer stop before it, keeps it. If neither is, the stronger claim wins. This rule was missing at first,
and the evaluation showed why it is needed: one fleet blocked itself after a split and never finished (E12.R2).

**Tested** in 300 random protocol runs with up to 70% packet loss: never two holders (E11.2).

### 8.4 The score: what would giving way cost me?

```math
\text{score} = 10 \cdot \bigl( 5 \cdot \text{urgency} + \text{seconds waited} + \text{detour} \bigr), \qquad \text{detour} \leq 30\,\text{s}
```

The detour counts for aisles only: the extra time if this aisle did not exist, found with two A* searches. Waiting raises the score
each second, so nobody waits for ever because of rank alone.

| | R01 | R02 |
|---|---|---|
| Load on board (urgency) | Yes: 5 | No: 0 |
| Has waited | 2 s | 4 s |
| Detour without the aisle | 5.4 s | 9.1 s |
| Score | 10 · 12.4 = 124 | 10 · 13.1 = **131** |

R02 goes first, although R01 carries a load, because R02 would lose more. Both robots compute this comparison from the same two messages. No
judge is needed.

```python
>>> from backend.collision_avoidance.right_of_way import outranks
>>> outranks((131, "R02"), (124, "R01"))
True
>>> outranks((124, "R01"), (124, "R02"))    # equal scores: the first ID wins
True
```

### 8.5 Three rules that keep traffic flowing

| Rule | Without it |
|---|---|
| Aisles are claimed per direction | Followers would wait at the entrance for no reason |
| An aisle or bay is claimed *before the crossing in front of it* | The waiting robot would stand where the other has to come out |
| After a refusal, claims further ahead are withdrawn | A waiting robot would block cells it cannot reach |

A robot that is already inside an aisle gets a bonus of 1,000,000 points. It outranks everybody outside.

## 9. Deadlocks: waiting in a circle

### 9.1 Detection

Scores prevent circles for *one* resource. Circles over several are still possible: R01 waits for a cell of R02, R02 for R03, R03 for
R01. Each robot publishes whom it is waiting for. Every robot draws these arrows as a graph and searches a way from itself back to
itself (breadth-first search):

```python
>>> from backend.deadlock_detection.wait_graph import choose_victim, find_cycle
>>> waits = {"R01": ["R02"], "R02": ["R03"], "R03": ["R01"], "R04": ["R01"]}
>>> find_cycle(waits, "R01")
['R01', 'R02', 'R03']
>>> find_cycle(waits, "R04") is None    # R04 waits, but is not part of the circle
True
```

Messages arrive at different times, so a circle on paper may never have existed. Only a circle that stays for **1 s** counts.

### 9.2 Resolution

All members apply the same rule to the same messages, so they agree on the victim without a vote: the robot with the lowest score that
is able to back away.

```python
>>> choose_victim(["R01", "R02", "R03"], {"R01": 124, "R02": 131, "R03": 60}, unable=[])
'R03'
```

The victim looks for the nearest cell in a wide lane that is on nobody's announced route. It drives there, waits 3 s and plans again. If
there is no such cell, it says so ("cannot yield") for 5 s, and the others choose somebody else.

### 9.3 Waiting that is not in a claim

Two robots can also each *plan* to let the other go first. No claim shows that. So a robot whose plan makes it wait also publishes for
whom, and the peer it waits for then knows that it may go.

As a last resort any robot that has waited 20 s takes a detour or steps aside.

**Limits.** This is a good rule, not a proof that every jam dissolves. In the evaluation with 10 robots there were 8.4 deadlocks per trial. All
trials finished, and it took 0.2 s on average until the victim moved again.

## 10. Driving safely

### 10.1 The tracker: from cells to wheels

`backend/agents/tracking.py` drives from centre to centre and turns on the spot. In an aisle there are 15 cm on either side, so corners are
never cut.

- **Speed**: as fast as still allows stopping at the end of the granted straight part (v² = 2 · 0.7 · a · distance). Only 70% of the
  brakes are planned for. The rest is reserve.
- **Steering**: aim for the lane's centre line. With a sideways error e the desired heading is the lane's direction minus arctan(1.5 e).
- **Order**: if the heading is off by more than 0.15 rad (9 degrees), turn first, then drive.

### 10.2 The shield

**Question.** At this moment, can I still stop before everything I see? The stopping distance has two parts: the reaction time
t_r = 0.15 s, in which the robot drives on, and braking with a = 1 m/s²:

```math
d(v) = v\,t_r + \frac{v^2}{2a}
\qquad\Longleftrightarrow\qquad
v_{\text{safe}}(d) = -a\,t_r + \sqrt{(a\,t_r)^2 + 2 a d}
```

```python
>>> from backend.collision_avoidance.shield import safe_speed, stopping_distance
>>> round(stopping_distance(1.5, brake=1.0, reaction=0.15), 3)
1.35
>>> round(safe_speed(1.35, brake=1.0, reaction=0.15), 3)
1.5
>>> round(safe_speed(0.5, brake=1.0, reaction=0.15), 3)    # only half a metre left
0.861
```

For every lidar point in the robot's lane it computes the free distance:

| Object | Kept free | Share of the gap used |
|---|---|---|
| Rack or wall | 3 cm | All of it, since racks do not move |
| Known robot that is not coming closer | 10 cm | All of it |
| Anything else | 10 cm | **Half**, since it could be a robot that needs the other half to brake |

The smallest speed wins. The shield can only slow down. It never steers and never accelerates, so an error in it cannot push the
robot into something.

**Why this is enough for two robots without radio.** Each uses at most half of the gap to stop, so together at most all of it.

**What it assumes.** The lidar sees the object, the brakes work as modelled, and nothing runs into a standing robot. A person stepping out
directly in front of a robot would be hit. No program can prevent that. Real robots therefore also need certified safety scanners.

### 10.3 Prediction: will we meet?

**Time to collision.** With relative position p, relative velocity v and the sum of the radii R, contact happens when
the distance equals R. That is a quadratic equation in t:

```math
\lvert p + v t \rvert = R \quad\Rightarrow\quad t = \frac{-b - \sqrt{b^2 - a c}}{a},
\qquad a = v \cdot v,\; b = p \cdot v,\; c = p \cdot p - R^2
```

There is no collision if the robots move apart (b ≥ 0) or the root is negative (they pass each other).

```python
>>> from backend.collision_avoidance.prediction import normal_cdf, time_to_collision
>>> round(time_to_collision((6, 0), (-3, 0), 0.7), 2)    # head-on, 6 m apart, 1.5 m/s each
1.77
>>> time_to_collision((6, 1), (-3, 0), 0.7)              # 1 m to the side: they pass
inf
```

**Risk.** Robots turn corners, so straight lines are not enough. Five times a second, robots within 12 m are compared along their *announced
routes*, in steps of 0.2 s over 5 s. The position is uncertain by σ(t), which grows with time:

```math
\text{risk} = \max_{t}\; \Phi\!\left( \frac{R - d(t)}{\sigma(t)} \right), \qquad \sigma(t) = 0.05 + \sigma_{\text{position}} + 0.05\,t
```

Φ is the normal distribution function and d(t) the predicted distance. Example: predicted distance 1.0 m, R = 0.7 m, σ = 0.15 m. Then Φ(−2) = 2.3%.

```python
>>> round(normal_cdf((0.7 - 1.0) / 0.15), 3)
0.023
```

Under this model the value is an upper bound, because the disc of possible contact is replaced by a half-plane that contains it. Above 30% the
weaker robot plans again at once instead of waiting for the next second. The risk only makes robots act *earlier*. Safety does not
depend on it.

## 11. Who does which job? The auction

### 11.1 The bid

A robot bids the time at which it could deliver:

```math
\text{bid} = t_{\text{until free}} + t_{\text{to pickup}} + t_{\text{pickup to drop}} + 2 \cdot 3\,\text{s} + t_{\text{crowding}}
```

A robot that is just delivering may already bid for its next job. It may only bid if its battery is sufficient (section 12).

### 11.2 The steps, four times a second

1. Compute offers for all open jobs and publish the best 10.
2. Consider only jobs known for at least 0.8 s, so that everybody had time to bid.
3. Sort them by *preference*: a short empty trip first. Each second a job has waited counts 0.05 s in its favour, each second of
   expected delay 0.5 s.
4. Take the first job for which no peer has published a lower bid.
5. Write into the shared record that the job is mine.

Nobody announces a winner. Each robot only claims for itself.

```python
>>> from backend.task_allocation.auction import Offer, pick_task
>>> from backend.task_allocation.tasks import Status, Task, merge
>>> a = Task("T1", Cell(5, 5), Cell(8, 0), mass=10, released=0, deadline=300)
>>> b = Task("T2", Cell(20, 5), Cell(8, 0), mass=10, released=0, deadline=300)
>>> mine = [Offer(a, completion=30.0, rank=8.0), Offer(b, completion=45.0, rank=20.0)]
>>> pick_task(mine, {"R02": {"T1": 25.0, "T2": 60.0}}, "R01").task.id    # R02 is better at T1
'T2'
```

### 11.3 When two robots claim the same job

During a radio interruption two robots may both take a job. There is no master list that could decide. Each robot keeps a copy of all
records. When two copies differ, `merge` chooses one by comparing in this order:

| Order | Criterion | Reason |
|---|---|---|
| 1 | Delivered beats stranded beats loaded beats all plans | Facts cannot be negotiated |
| 2 | Higher epoch (how often the job was offered again) | Newer decision |
| 3 | Assigned beats open | |
| 4 | Lower bid, then lower ID | The better robot; never a draw |

```python
>>> from dataclasses import replace
>>> one = replace(a, status=Status.ASSIGNED, owner="R01", bid=30.0)
>>> two = replace(a, status=Status.ASSIGNED, owner="R02", bid=25.0)
>>> merge(one, two).owner, merge(two, one).owner
('R02', 'R02')
>>> merge(two, replace(one, status=Status.CARRIED)).owner    # R01 already has the load
'R01'
```

The order in which copies meet does not matter, and merging twice changes nothing. With these properties all copies become equal once
everybody has talked to everybody. Data structures of this kind are called **CRDTs**.

### 11.4 When a robot fails

| Situation | Reaction |
|---|---|
| Silent for 3 s + 7 s, job not yet loaded | Offered again with a higher epoch |
| Silent, load on board | Marked as stranded. A person has to fetch it; software cannot |
| It comes back | It merges the records, sees that the job has a new owner, and lets go |

## 12. Energy and charging

The power while driving at speed v, with robot mass m and load m_L, is

```math
P = P_{\text{idle}} + \frac{(m + m_L)\,(c_r\,g + a)\,v}{\eta}
```

For planning, the robot assumes top speed all the time plus one start every 10 s. This is slightly too much, so an error is on the safe
side. One minute of driving empty costs about 1.62 Wh and with 50 kg 2.02 Wh, of a 60 Wh battery.

```python
>>> from backend.battery_management.energy import EnergyModel
>>> energy = EnergyModel(cfg)
>>> round(energy.trip(60, payload=0), 2), round(energy.trip(60, payload=50), 2)
(1.62, 2.02)
```

**Rule for accepting a job:**

```math
E_{\text{now}} - E_{\text{present job}} - E_{\text{new job}} - E_{\text{to charger}} \geq 12\,\% \text{ of the capacity}
```

| Situation | Action |
|---|---|
| Idle and below 25%, or no open job is affordable below 60% | Drive to the nearest charger |
| Two robots want the same charger | The emptier one gets it. The other chooses another, or waits at its parking bay |
| Others are waiting | Leave at 60%, otherwise at 90% |
| The way to a charger would leave less than 6% | Give back jobs not yet loaded and charge at once |

## 13. The methods used for comparison

### 13.1 B0: stop and wait

Same robot, map, radio, claims and shield. Switched off are: planning in time, directional aisles, scores, crowding, and the wait-for graph.
A robot takes the shortest way. If a cell is occupied it waits, and after 8 s (16 s for the stronger robot) it drives around.
Jobs go to the nearest idle robot in order of arrival. It is a simple method but an honest one: it has no collisions either.

### 13.2 P- and B0+: half of the proposal each

P- has the traffic methods without the auction, B0+ the auction without the traffic methods. They show which half brings the gain. This is
called an **ablation study**.

### 13.3 B1: a central planner

One computer receives everything. Twice a second it assigns the pair of robot and job with the shortest empty trip, then the next pair, and so on.
Then it plans all routes one after another with SIPP, the most urgent robot first, each around those already planned. Robots follow these
routes and keep claims and shield.

It uses the same planner as the proposal. So the comparison isolates one question: does it cost anything to leave out the center? B1 is a
strong baseline but not the best possible one.

## 14. Two more methods

### 14.1 ORCA: studied but not used

ORCA (optimal reciprocal collision avoidance) chooses a *velocity* 20 times a second. For each neighbour it computes the velocities that
would lead to a contact within 3 s. Each robot moves half of the necessary change away from them. Each neighbour gives one
half-plane of allowed velocities, and a small linear program finds the allowed velocity closest to the desired one.

This is elegant on open ground. In an aisle one robot wide there is no velocity that helps, since one of the two has to drive back, and ORCA
does not look ahead. In the study neither two robots in an aisle nor 12 in a circle arrived (E6.4). The project therefore uses claims.

### 14.2 Learning priorities

The optional policy (`backend/learning/policy.py`) adds to the score of section 8.4 and scales the 2 s threshold and α of section 7:

```math
\text{bonus} = w_1 \cdot \text{waiting for me} + w_2 \cdot \text{robots within 4 m} + w_3 \cdot \text{remaining cells}/10
```

Seven weights are searched with the **cross-entropy method**:

1. Draw 12 random sets of weights around the present mean.
2. Let each drive three simulated shifts and compare the time with the normal method on the same seeds.
3. Take the mean and spread of the best 4 as the new centre.
4. Repeat 5 times, with new seeds each time.
5. Choose on six other seeds, and measure on 20 seeds never used before.

The last step matters. Weights chosen by luck look good on the seeds they were chosen on. The policy cannot break safety, because it only
changes the *order* of robots, not the claims or the shield. All results so far are in the results chapter.

## 15. People in the simulated hall

People are part of the simulator, not of the robots. A person finds the way around racks by breadth-first search, then cuts corners where there is
space. In front of an obstacle a person waits 2.5 s, then looks for another way or turns back.

People see robots coming. They do not step into the stretch that a robot at speed v needs to stop:

```math
\ell(v) = 0.4 + 0.4\,v + v^2/2
```

At 1.5 m/s this is 2.1 m. The robots rely on it. With people who noticed robots only at half a metre there were contacts (E9.3). So the
statement "no collisions with people" holds only for people who behave like this.

## 16. How we know the experiments are fair

| Measure | Reason |
|---|---|
| Same seed, map, jobs, starts and disturbances for each method | Differences come from the method and not from luck |
| 30 seeds per method and fleet size | One run says little: the same method varies by many seconds between seeds |
| Settings tuned on seeds from 101, evaluated on 1 to 30 | Nothing is adapted to the test |
| Paired differences with a bootstrap interval | Shows how sure the average is |
| Wilcoxon signed-rank test | Checks a difference without assuming a normal distribution |
| Unfinished trials count with the full 1,200 s | Failures are not hidden |
| All results shown, also the unfavourable ones | The 20% goal was missed |

**Bootstrap in three sentences.** From the 30 measured differences draw 30 at random, with repetition, and take the mean. Do this 10,000
times. The middle 95% of these means are the interval.

**No collision does not mean impossible.** If nothing happened in T hours, the true rate is below 3/T with 95% confidence (the rule of three).
