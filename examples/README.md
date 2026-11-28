# Offline pipeline example

Run `python -m heerbench demo --out runs/offline_demo` from an installed checkout to
generate a fresh software-only demonstration. It uses no API keys or paid calls.
All generated examples are marked mock and unscorable; they are not model results.

For a real experiment, use the fresh-pilot workflow in `docs/PILOT_WINDOWS.md`.
Prepare a plan and run `estimate` to obtain a forecast tied to its actual dataset,
models, prompt, transport and prices. No forecast is represented as measured cost.
