# Maya ASCII Dataset

172 production `.ma` (Maya ASCII) files collected from public repositories.
For use as a parsing, validation, and tooling test corpus.

---

## Contents

| Category | Count | Notes |
|---|---|---|
| Character rigs | ~20 | 2,900–3,500 nodes each |
| Shader networks | ~30 | blinn, lambert, surface shaders |
| Alembic chasers | ~10 | ABC import/export scenes |
| Instanced geometry | ~15 | instanceGroup, objectSet usage |
| MaterialX | ~8 | MaterialX-connected shaders |
| USD assemblies | ~5 | USD reference nodes |
| Animation scenes | ~20 | keyframe data, anim curves |
| General / mixed | ~64 | Single-object scenes, test rigs, utilities |

Total nodes across all files: 54,015.

---

## File provenance

Collected from public GitHub repositories and open Maya learning resources.
All files were available under permissive or unspecified licenses at time of
collection. No proprietary or studio-internal assets are included.

---

## Usage

These files are suitable as input to any Maya ASCII parser, linter, or
format-migration tool. The corpus covers a wide range of real-world authoring
patterns: multiline `setAttr` blocks, state flags (`-k`, `-l`, `-cb`, `-s`),
Windows float constants (`1.#QNAN`, `1.#INF`), CRLF line endings, inline
comments, and deep parent hierarchies.

Tested against [Maya_Parser](https://github.com/mmejia/Maya_Parser):
172/172 files parsed without crash, 0 false positives.
