# Step 02 Checklist

## Commands
- `make test`
- `make smoke_replay` (or step-specific smoke)
- Validate: `python -m engine_py.export.validate outputs/...`

## Expected
- No exceptions
- Validation OK
- Determinism test passes (if applicable)
- Unity smoke render OK (from step 11 onward)
- No raw JSON in UI (from step 12 onward)

## Gate
- If any RED -> fix before continuing.
