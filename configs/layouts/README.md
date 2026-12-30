# Layout Files

Each file is one warehouse. It lists only what differs from [`../default.yaml`](../default.yaml), which it extends. Maps, sizes and all
settings are explained in the [guide to layouts](../README.md).

```bash
python -m backend.main --config configs/layouts/small.yaml layout                 # print the map
python -m backend.main --config configs/layouts/small.yaml dashboard --robots 3   # drive in it
python -m experiments.layouts small                                               # measure one run
```

**Your own:** copy a file, change one number, print the map. `tests/test_environment.py` checks every file in this folder: all places
must be reachable.
