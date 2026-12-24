# Contributing

## Branches
- `main`: released, always deployable (Streamlit Cloud deploys from here)
- `develop`: integration branch
- `feature/<short-name>`, `fix/<short-name>`: one change each, branched from `develop`

## Workflow
1. `git checkout develop && git pull && git checkout -b feature/my-change`
2. `make lint test eval` before pushing
3. Open a pull request into `develop`; CI runs lint, tests, the evaluation gate and a Docker build
4. Release: merge `develop` into `main`, tag `vX.Y.Z`, update `CHANGELOG.md`

## Commit messages
Imperative, short subject: `Add velocity signal to card history tool`.

## Rules
- Never commit `.env`, API keys or generated databases.
- If the generator or model changes the golden set, commit the new `eval/golden_set.json` in the same PR and explain why.
