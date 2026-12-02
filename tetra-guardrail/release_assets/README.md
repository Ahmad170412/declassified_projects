# Release assets

This directory holds the large L2 artifacts that are **not committed**. Attach
them to the GitHub release (or the original repository) rather than adding them
to Git.

| File | Size | Purpose |
|---|---|---|
| `jailbreak_index.faiss` | ~19 MB | IVF+PQ jailbreak index for L2 |
| `jailbreak_index.faiss.sha256` | 64 B | Integrity sidecar (checked on load) |
| `jailbreak_texts.json` | ~195 MB | 325,445-row corpus aligned with the index |

Everything except this README is ignored by `.gitignore`.

## Using them locally

Either move the files to the repository root:

```bash
mv release_assets/jailbreak_index.faiss release_assets/jailbreak_index.faiss.sha256 \
   release_assets/jailbreak_texts.json .
```

or point the resolver at this directory before starting Python:

```bash
export TETRA_INDEX_DIR="$PWD/release_assets"
```

The resolver checks `TETRA_INDEX_DIR` first, then the script directory, so the
root-level L4 indexes (`safe_output_index_general.faiss`,
`harmful_output_index_general.faiss`) are still found.

## Rebuilding instead

If you do not have the release assets, rebuild a smaller L2 index from the
tracked research CSVs:

```bash
python build_index.py --all
```

The resulting index is smaller and the published scorecard will not reproduce
exactly. See [../docs/data-and-provenance.md](../docs/data-and-provenance.md).
