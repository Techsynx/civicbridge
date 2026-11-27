# Contributing to CivicBridge

Thank you for helping make civic, legal, and healthcare navigation safer and easier to verify.

## Adding a New Civic Pack

1. Copy `civic_packs/_template_pack/` to `civic_packs/<your_pack_id>/`.
2. Update `manifest.yaml` with `pack_id`, `jurisdiction`, `languages`, `helplines`, `allowed_portals`, and `documents`.
3. Write Markdown guides using explicit section anchor IDs:
   ```markdown
   ## Required Documents {#documents}
   ```
   CivicBridge indexes every `## Heading {#section}` into a verifiable citation tag `[doc_id:section]`.
4. Only add verified official domains (`.gov`, `.gov.pk`, etc.) to `allowed_portals`.

## Running Checks Locally

```bash
pytest -v
ruff check api backend benchmarks tests
python -m benchmarks.run_civicbench
npm run typecheck
npm run build
```
