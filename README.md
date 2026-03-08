# C to CFG Flowchart Generator

A powerful Python CLI tool to parse C source code and generate beautiful, mathematically correct Control Flow Graph (CFG) flowcharts using `pycparser` and `Graphviz`.

## Features
- Translates `if`, `for`, `while`, `do-while`, `switch` blocks into strict 90-degree orthogonal branches.
- Prevents line crossing and text overlaps natively through `Graphviz` constraints.
- Maps `break` and `continue` explicitly to their algorithmic endpoints.

## Requirements
- Python 3.8+
- [pycparser](https://github.com/eliben/pycparser)
- [graphviz (Python library)](https://pypi.org/project/graphviz/)
- **Graphviz System Executable**: You must install the system runtime (`winget install graphviz`) for the `.png` rendering to function.

## Usage
Run the script passing the target C file:
```bash
python cfg_generator.py test.c
```
This generates `<function>.dot` and `<function>.png` files in the working directory for every function discovered in the C file.
