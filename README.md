![Maya ASCII Mesh Parser](./assets/images/parserthumbnail.png)

# Maya ASCII Mesh Parser

A **Python** parser for Maya ASCII (`.ma`) files. It reads scenes line by line with regex, extracts `createNode mesh` nodes, and writes per-scene JSON plus execution reports.

TechArt Training — Phase 02 / Week 01.

---

## What It Does

- Accepts a path to a single `.ma` file or a folder containing multiple `.ma` files.
- Detects `createNode mesh` blocks and extracts `name`, `parent`, and `attrs` (`setAttr`).
- Writes `<scene>_meshes.json` next to each source file.
- Generates local reports and a general report next to the script with errors, warnings, and reasons.

Maya does not need to be installed.

---

## Requirements

- **Python 3.10+**
- Standard library only (no external dependencies)

---

## Usage

### Single file

```powershell
python ma_to_json.py "Maya_dataset-main\dataset\cube.ma"
```

### Full folder

```powershell
python ma_to_json.py "Maya_dataset-main\dataset"
```

### Absolute path

```powershell
python ma_to_json.py "e:\Formacion_TechArt\Fase_02\Week_01\Parser\Maya_dataset-main\dataset\cube.ma"
```

---

## Generated Output

| File | Location | Description |
|------|----------|-------------|
| `<scene>_meshes.json` | Next to the `.ma` | List of meshes with `name`, `parent`, `attrs` |
| `ma_parse_report.json` | Input folder | Detailed execution report |
| `ma_parse_report.txt` | Input folder | Same report in plain text |
| `ma_parse_general_report.json` | Project root | General report from the latest run |
| `ma_parse_general_report.txt` | Project root | Summary with errors/warnings and **Why** |

Reports and mesh JSON files are **regenerated** on every run. You can delete them safely.

### Mesh JSON format

```json
[
  {
    "name": "pCubeShape1",
    "parent": "pCube1",
    "attrs": {
      ".v": true,
      ".vir": "yes"
    }
  }
]
```

### Exit codes

| Code | Meaning |
|------|---------|
| `0` | All files processed successfully |
| `1` | One or more files failed, or the input path is invalid |

---

## Repository Structure

```text
Parser/
├── assets/
│   └── images/
│       └── parserthumbnail.png    # README cover
├── ma_to_json.py                  # Main script
├── README.md
├── .gitignore
├── ma_parse_general_report.json   # Generated (latest run)
├── ma_parse_general_report.txt    # Generated (latest run)
└── Maya_dataset-main/
    └── dataset/                   # Test corpus (.ma)
        ├── cube.ma
        ├── cube_meshes.json       # Generated
        └── ma_parse_report.json   # Generated
```

---

## Reports and Warnings

The script separates **errors** (file not processed) from **warnings** (processed with notices):

| Warning | Reason |
|---------|--------|
| Mesh without name | The `createNode mesh` line is missing `-n` / `-name` |
| Mesh without parent | The `createNode mesh` line is missing `-p` / `-parent` |

The general report groups all warnings and errors with a **Why** field explaining the cause.

---

## Technical Notes

- Regex-based parser designed to understand Maya ASCII structure in a TA context.
- Supports short flags (`-n`, `-p`) and long flags (`-name`, `-parent`).
- Multiline `setAttr` attributes are accumulated until a `;` is found.
- Scenes with no meshes produce an empty JSON array `[]` and count as a successful run.

---

## Test Dataset

`Maya_dataset-main/dataset/` contains reference `.ma` scenes for validating the parser. Source `.ma` files can be versioned; generated JSON and report files are listed in `.gitignore`.
