# Windows setup and fresh pilot

Extract the release ZIP into an unused project directory. Open PowerShell in the extracted repository root. Do not copy an existing virtual environment, run directory or review directory. Enter the required API keys in the empty files under `secrets/`.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m heerbench validate
```

## Plan and run the pilot

```powershell
.\.venv\Scripts\python.exe -m heerbench run --pilot --study pilot --repetitions 1 --plan-only
.\.venv\Scripts\python.exe -m heerbench preflight --study pilot --credentials
.\.venv\Scripts\python.exe -m heerbench estimate --study pilot
.\.venv\Scripts\python.exe -m heerbench run --pilot --study pilot --repetitions 1
.\.venv\Scripts\python.exe -m heerbench status --study pilot
```

The default configuration selects 20 chains, 84 questions and 336 generation requests with two models. Only the fourth command makes paid generation calls. Check the preflight results and budget before execution. To resume an interrupted pilot, repeat the identical generation command. To run another independent pilot, choose a new study name.

After successful generation, prepare a new blinded review panel:

```powershell
.\.venv\Scripts\python.exe -m heerbench calibration-prepare --study pilot --out reviews/judge_v1
```

Continue with the single-expert calibration and judge approval described in [judging.md](judging.md). Normal pooling of compatible segments within the same corpus remains supported. Dataset fingerprints and frozen scientific settings must match. Never edit frozen records to bypass integrity checks.
