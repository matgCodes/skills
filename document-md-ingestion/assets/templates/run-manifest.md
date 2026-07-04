# Run Manifest (template)

Two manifests per run:

- PRIVATE `manifest.private.json` - full plan, real source path, all resolved paths.
- SAFE `manifest.public.json` - scrubbed; safe to keep beside exported artifacts.

`resolve_workspace.py` writes both. The public manifest shape:

```
{
  "run_id": "<run_id>",
  "public_slug": "doc-<hash>",
  "matter_alias": "matter-<hash> | null",
  "alias_scope": "run | matter",
  "export_base": "<safe export dir>",
  "status": "resolved",
  "note": "Scrubbed manifest. No real filename, source path, or matter id."
}
```

The private manifest additionally records the real source reference, private paths,
and the sync-guard decision. It never leaves the private zone.
