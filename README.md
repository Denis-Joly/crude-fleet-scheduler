# Crude Fleet Scheduler

[![CI](https://github.com/Denis-Joly/crude-fleet-scheduler/actions/workflows/ci.yml/badge.svg)](https://github.com/Denis-Joly/crude-fleet-scheduler/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

How should a tanker fleet cover its cargo commitments, and can a language model translate a dispatcher's instructions into a correct optimisation model? This repository contains three mixed-integer scheduling models and a separate experiment on language-model post-training.

## Dispatch formulation experiment

Given an English dispatch brief and a vessel–cargo cost table, Qwen2.5-Coder-1.5B-Instruct writes a binary integer program. The evaluator checks whether the program allows exactly the schedules specified in the brief and whether the solver returns a valid result. On the synthetic stress test, 39 of 337 feasible briefs produced the right optimal cost with the wrong constraints after LoRA fine-tuning.

| Evaluation | Result on the same briefs |
| --- | --- |
| 420 synthetic stress-test briefs | The LoRA adapter passed 285 (67.9%). The base model with one worked example passed 92 (21.9%). |
| 360 reserved briefs for the reinforcement-learning comparison | GRPO and the supervised control each passed 228 (63.3%). Both started from an adapter that passed 220 (61.1%). |

The experiment directory contains the data, verifier, training code, adapter checkpoints and frozen predictions. The CPU demo replays model outputs and shows a schedule on which an incorrect formulation disagrees with the brief. [Experiment and reproduction commands](experiments/dispatch_formulation/) · [Results and failure analysis](experiments/dispatch_formulation/results/REPORT.md)

## Fleet scheduling models

- **Assignment.** Match cargoes to vessels at minimum cost under capacity and port-draft constraints. [Level 1](src/crude_fleet_scheduler/model/level1.py)
- **Scheduling.** Sequence voyages with loading windows, ballast travel between cargoes and demurrage penalties for late loading. [Level 2](src/crude_fleet_scheduler/model/level2.py)
- **Speed selection.** Choose sailing speeds by balancing charter time against fuel consumption. The model represents the fuel curve with piecewise-linear segments and binary variables so HiGHS can solve it. [Level 3](src/crude_fleet_scheduler/model/level3.py)

## Run locally

From the repository root in a Python virtual environment:

```bash
python -m pip install -c requirements/constraints.txt -e ".[dev]"
python -m pytest tests
python experiments/dispatch_formulation/run_demo.py
```

To run both test suites, including the training-code tests:

```bash
python -m pip install -c requirements/constraints.txt -e ".[dev,research]"
python -m pytest tests experiments/dispatch_formulation/tests
```

## Streamlit prototype

Move the horizon slider to update the React timeline component for two sample vessels. If Streamlit shows a sleeping page, choose **Yes, get this app back up!** and allow the service to start. [Open the live prototype](https://crude-fleet-scheduler.streamlit.app/)

To run the prototype locally, use `streamlit run streamlit_app.py`. The scheduling models run separately. [Screenshot](docs/screenshots/streamlit_app_poc.png) · [Component development instructions](app/components/fleet_timeline/README.md)

## License

[MIT](LICENSE)
