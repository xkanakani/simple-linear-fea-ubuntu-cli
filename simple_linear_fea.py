#!/usr/bin/env python3
"""Small card-deck linear static solver.

This is intentionally limited to a 2D plane-stress model with UX/UY degrees of
freedom. It reads a small subset of common structural-analysis cards and writes text
results.
"""

from __future__ import annotations

import argparse
import math
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Tuple


ACTIVE_COMPONENTS = {"1": 0, "2": 1}
COMPONENT_LABELS = {0: "UX", 1: "UY"}


@dataclass
class Node:
    nid: int
    x: float
    y: float
    z: float = 0.0


@dataclass
class Material:
    mid: int
    e: float
    nu: float
    rho: float = 0.0


@dataclass
class Property:
    pid: int
    mid: int
    thickness: float


@dataclass
class Element:
    eid: int
    etype: str
    pid: int
    node_ids: Tuple[int, ...]


@dataclass
class Force:
    sid: int
    nid: int
    fx: float
    fy: float


@dataclass
class Model:
    nodes: Dict[int, Node] = field(default_factory=dict)
    materials: Dict[int, Material] = field(default_factory=dict)
    properties: Dict[int, Property] = field(default_factory=dict)
    elements: Dict[int, Element] = field(default_factory=dict)
    constraints: Dict[Tuple[int, int], float] = field(default_factory=dict)
    forces: List[Force] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class ElementResult:
    eid: int
    etype: str
    sx: float
    sy: float
    txy: float
    von_mises: float


@dataclass
class AnalysisResult:
    model: Model
    node_ids: List[int]
    displacements: List[float]
    reactions: List[Tuple[int, int, float]]
    element_results: List[ElementResult]


def parse_float(value: str, default: Optional[float] = None) -> float:
    text = value.strip()
    if not text:
        if default is None:
            raise ValueError("blank float field")
        return default
    text = text.replace("D", "E").replace("d", "E")
    if "E" not in text.upper():
        # Some fixed-field decks use 1.23-4 instead of 1.23E-4.
        match = re.match(r"^([+-]?(?:\d+(?:\.\d*)?|\.\d+))([+-]\d+)$", text)
        if match:
            text = f"{match.group(1)}E{match.group(2)}"
    return float(text)


def parse_int(value: str, default: Optional[int] = None) -> int:
    text = value.strip()
    if not text:
        if default is None:
            raise ValueError("blank integer field")
        return default
    return int(float(text))


def field(fields: Sequence[str], index: int, default: str = "") -> str:
    return fields[index].strip() if index < len(fields) else default


def split_deck_fields(line: str) -> List[str]:
    stripped = line.split("$", 1)[0].rstrip()
    if not stripped.strip():
        return []

    upper = stripped.strip().upper()
    if upper in {"BEGIN", "ENDDATA"}:
        return [upper]

    if "," in stripped:
        return [part.strip() for part in stripped.split(",")]

    return [stripped[i : i + 8].strip() for i in range(0, len(stripped), 8) if stripped[i : i + 8].strip()]


def expand_id_tokens(tokens: Sequence[str]) -> List[int]:
    expanded: List[int] = []
    index = 0
    while index < len(tokens):
        token = tokens[index].strip()
        if not token:
            index += 1
            continue
        if index + 2 < len(tokens) and tokens[index + 1].strip().upper() == "THRU":
            start = parse_int(token)
            end = parse_int(tokens[index + 2])
            step = 1 if end >= start else -1
            expanded.extend(range(start, end + step, step))
            index += 3
        else:
            expanded.append(parse_int(token))
            index += 1
    return expanded


def active_components(comps: str) -> Iterable[int]:
    for char in comps.strip():
        if char in ACTIVE_COMPONENTS:
            yield ACTIVE_COMPONENTS[char]


def read_deck(path: str) -> Model:
    model = Model()
    with open(path, "r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            fields = split_deck_fields(line)
            if not fields:
                continue

            card = fields[0].strip().upper().rstrip("*")
            try:
                if card in {"BEGIN", "ENDDATA"}:
                    continue
                if card == "GRID":
                    nid = parse_int(field(fields, 1))
                    x = parse_float(field(fields, 3), 0.0)
                    y = parse_float(field(fields, 4), 0.0)
                    z = parse_float(field(fields, 5), 0.0)
                    model.nodes[nid] = Node(nid, x, y, z)
                elif card == "MAT1":
                    mid = parse_int(field(fields, 1))
                    e_text = field(fields, 2)
                    g_text = field(fields, 3)
                    nu_text = field(fields, 4)
                    nu = parse_float(nu_text, 0.3)
                    if e_text:
                        e = parse_float(e_text)
                    elif g_text:
                        e = 2.0 * parse_float(g_text) * (1.0 + nu)
                    else:
                        raise ValueError("MAT1 needs E or G")
                    rho = parse_float(field(fields, 5), 0.0)
                    model.materials[mid] = Material(mid, e, nu, rho)
                elif card == "PSHELL":
                    pid = parse_int(field(fields, 1))
                    mid = parse_int(field(fields, 2))
                    thickness = parse_float(field(fields, 3))
                    model.properties[pid] = Property(pid, mid, thickness)
                elif card == "CQUAD4":
                    eid = parse_int(field(fields, 1))
                    pid = parse_int(field(fields, 2))
                    node_ids = tuple(parse_int(field(fields, i)) for i in range(3, 7))
                    model.elements[eid] = Element(eid, "CQUAD4", pid, node_ids)
                elif card == "CTRIA3":
                    eid = parse_int(field(fields, 1))
                    pid = parse_int(field(fields, 2))
                    node_ids = tuple(parse_int(field(fields, i)) for i in range(3, 6))
                    model.elements[eid] = Element(eid, "CTRIA3", pid, node_ids)
                elif card == "SPC":
                    index = 2
                    while index < len(fields):
                        gid_text = field(fields, index)
                        if not gid_text:
                            break
                        gid = parse_int(gid_text)
                        comps = field(fields, index + 1)
                        value = parse_float(field(fields, index + 2), 0.0)
                        ignored = "".join(char for char in comps if char not in ACTIVE_COMPONENTS)
                        if ignored:
                            model.warnings.append(
                                f"Line {line_number}: SPC components {ignored} are ignored; this solver has UX/UY only."
                            )
                        for comp in active_components(comps):
                            model.constraints[(gid, comp)] = value
                        index += 3
                elif card == "SPC1":
                    comps = field(fields, 2)
                    ignored = "".join(char for char in comps if char not in ACTIVE_COMPONENTS)
                    if ignored:
                        model.warnings.append(
                            f"Line {line_number}: SPC1 components {ignored} are ignored; this solver has UX/UY only."
                        )
                    gids = expand_id_tokens(fields[3:])
                    for gid in gids:
                        for comp in active_components(comps):
                            model.constraints[(gid, comp)] = 0.0
                elif card == "FORCE":
                    sid = parse_int(field(fields, 1), 0)
                    gid = parse_int(field(fields, 2))
                    cid = parse_int(field(fields, 3), 0)
                    magnitude = parse_float(field(fields, 4), 0.0)
                    n1 = parse_float(field(fields, 5), 0.0)
                    n2 = parse_float(field(fields, 6), 0.0)
                    if cid != 0:
                        model.warnings.append(
                            f"Line {line_number}: FORCE CID={cid} is treated as global coordinates."
                        )
                    model.forces.append(Force(sid, gid, magnitude * n1, magnitude * n2))
                else:
                    model.warnings.append(f"Line {line_number}: unsupported card {card} ignored.")
            except Exception as exc:
                raise ValueError(f"{path}:{line_number}: failed to parse {card}: {exc}") from exc
    return model


def zeros(rows: int, cols: int) -> List[List[float]]:
    return [[0.0 for _ in range(cols)] for _ in range(rows)]


def transpose(matrix: Sequence[Sequence[float]]) -> List[List[float]]:
    return [list(row) for row in zip(*matrix)]


def matmul(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> List[List[float]]:
    rows = len(a)
    cols = len(b[0])
    inner = len(b)
    out = zeros(rows, cols)
    for i in range(rows):
        for k in range(inner):
            aik = a[i][k]
            if aik == 0.0:
                continue
            for j in range(cols):
                out[i][j] += aik * b[k][j]
    return out


def matvec(a: Sequence[Sequence[float]], x: Sequence[float]) -> List[float]:
    return [sum(aij * xj for aij, xj in zip(row, x)) for row in a]


def solve_linear_system(a: Sequence[Sequence[float]], b: Sequence[float]) -> List[float]:
    n = len(b)
    aug = [list(a[i]) + [b[i]] for i in range(n)]

    for pivot_col in range(n):
        pivot_row = max(range(pivot_col, n), key=lambda row: abs(aug[row][pivot_col]))
        pivot = aug[pivot_row][pivot_col]
        if abs(pivot) < 1.0e-14:
            raise ValueError("singular stiffness matrix; check boundary conditions")
        if pivot_row != pivot_col:
            aug[pivot_col], aug[pivot_row] = aug[pivot_row], aug[pivot_col]

        for row in range(pivot_col + 1, n):
            factor = aug[row][pivot_col] / aug[pivot_col][pivot_col]
            if factor == 0.0:
                continue
            aug[row][pivot_col] = 0.0
            for col in range(pivot_col + 1, n + 1):
                aug[row][col] -= factor * aug[pivot_col][col]

    x = [0.0 for _ in range(n)]
    for row in range(n - 1, -1, -1):
        rhs = aug[row][n] - sum(aug[row][col] * x[col] for col in range(row + 1, n))
        x[row] = rhs / aug[row][row]
    return x


def plane_stress_matrix(material: Material) -> List[List[float]]:
    scale = material.e / (1.0 - material.nu * material.nu)
    shear = material.e / (2.0 * (1.0 + material.nu))
    return [
        [scale, scale * material.nu, 0.0],
        [scale * material.nu, scale, 0.0],
        [0.0, 0.0, shear],
    ]


def b_matrix_quad(coords: Sequence[Tuple[float, float]], xi: float, eta: float) -> Tuple[List[List[float]], float]:
    dxi = [
        -0.25 * (1.0 - eta),
        0.25 * (1.0 - eta),
        0.25 * (1.0 + eta),
        -0.25 * (1.0 + eta),
    ]
    deta = [
        -0.25 * (1.0 - xi),
        -0.25 * (1.0 + xi),
        0.25 * (1.0 + xi),
        0.25 * (1.0 - xi),
    ]

    j00 = sum(dxi[i] * coords[i][0] for i in range(4))
    j01 = sum(dxi[i] * coords[i][1] for i in range(4))
    j10 = sum(deta[i] * coords[i][0] for i in range(4))
    j11 = sum(deta[i] * coords[i][1] for i in range(4))
    det = j00 * j11 - j01 * j10
    if abs(det) < 1.0e-14:
        raise ValueError("zero-area or highly distorted CQUAD4")

    inv00 = j11 / det
    inv01 = -j01 / det
    inv10 = -j10 / det
    inv11 = j00 / det

    b = zeros(3, 8)
    for i in range(4):
        dndx = dxi[i] * inv00 + deta[i] * inv10
        dndy = dxi[i] * inv01 + deta[i] * inv11
        b[0][2 * i] = dndx
        b[1][2 * i + 1] = dndy
        b[2][2 * i] = dndy
        b[2][2 * i + 1] = dndx
    return b, abs(det)


def b_matrix_tri(coords: Sequence[Tuple[float, float]]) -> Tuple[List[List[float]], float]:
    x1, y1 = coords[0]
    x2, y2 = coords[1]
    x3, y3 = coords[2]
    twice_area = (x2 - x1) * (y3 - y1) - (x3 - x1) * (y2 - y1)
    if abs(twice_area) < 1.0e-14:
        raise ValueError("zero-area CTRIA3")

    b_values = [y2 - y3, y3 - y1, y1 - y2]
    c_values = [x3 - x2, x1 - x3, x2 - x1]
    b = zeros(3, 6)
    for i in range(3):
        dndx = b_values[i] / twice_area
        dndy = c_values[i] / twice_area
        b[0][2 * i] = dndx
        b[1][2 * i + 1] = dndy
        b[2][2 * i] = dndy
        b[2][2 * i + 1] = dndx
    return b, abs(twice_area) * 0.5


def element_stiffness(element: Element, model: Model) -> List[List[float]]:
    prop = model.properties[element.pid]
    mat = model.materials[prop.mid]
    d = plane_stress_matrix(mat)
    coords = [(model.nodes[nid].x, model.nodes[nid].y) for nid in element.node_ids]

    if element.etype == "CQUAD4":
        ke = zeros(8, 8)
        gauss = 1.0 / math.sqrt(3.0)
        for xi in (-gauss, gauss):
            for eta in (-gauss, gauss):
                b, det = b_matrix_quad(coords, xi, eta)
                db = matmul(d, b)
                for row in range(8):
                    for col in range(8):
                        ke[row][col] += sum(b[k][row] * db[k][col] for k in range(3)) * prop.thickness * det
        return ke

    if element.etype == "CTRIA3":
        b, area = b_matrix_tri(coords)
        db = matmul(d, b)
        ke = zeros(6, 6)
        for row in range(6):
            for col in range(6):
                ke[row][col] = sum(b[k][row] * db[k][col] for k in range(3)) * prop.thickness * area
        return ke

    raise ValueError(f"unsupported element type {element.etype}")


def validate_model(model: Model) -> None:
    if not model.nodes:
        raise ValueError("no GRID cards found")
    if not model.elements:
        raise ValueError("no supported element cards found")

    for pid, prop in model.properties.items():
        if prop.mid not in model.materials:
            raise ValueError(f"PSHELL {pid} references missing MAT1 {prop.mid}")
        if prop.thickness <= 0.0:
            raise ValueError(f"PSHELL {pid} has non-positive thickness")

    for eid, element in model.elements.items():
        if element.pid not in model.properties:
            raise ValueError(f"element {eid} references missing PSHELL {element.pid}")
        for nid in element.node_ids:
            if nid not in model.nodes:
                raise ValueError(f"element {eid} references missing GRID {nid}")

    for (nid, _comp), _value in model.constraints.items():
        if nid not in model.nodes:
            raise ValueError(f"constraint references missing GRID {nid}")

    for force in model.forces:
        if force.nid not in model.nodes:
            raise ValueError(f"FORCE references missing GRID {force.nid}")


def analyze(model: Model) -> AnalysisResult:
    validate_model(model)

    node_ids = sorted(model.nodes)
    node_index = {nid: index for index, nid in enumerate(node_ids)}
    dof_count = 2 * len(node_ids)
    k_global = zeros(dof_count, dof_count)
    f_global = [0.0 for _ in range(dof_count)]

    for element in model.elements.values():
        ke = element_stiffness(element, model)
        element_dofs: List[int] = []
        for nid in element.node_ids:
            base = 2 * node_index[nid]
            element_dofs.extend([base, base + 1])
        for local_row, global_row in enumerate(element_dofs):
            for local_col, global_col in enumerate(element_dofs):
                k_global[global_row][global_col] += ke[local_row][local_col]

    for force in model.forces:
        base = 2 * node_index[force.nid]
        f_global[base] += force.fx
        f_global[base + 1] += force.fy

    known = [False for _ in range(dof_count)]
    u = [0.0 for _ in range(dof_count)]
    for (nid, comp), value in model.constraints.items():
        dof = 2 * node_index[nid] + comp
        known[dof] = True
        u[dof] = value

    free = [dof for dof, is_known in enumerate(known) if not is_known]
    constrained = [dof for dof, is_known in enumerate(known) if is_known]
    if not free:
        raise ValueError("all DOFs are constrained")
    if not constrained:
        raise ValueError("no active SPC/SPC1 constraints found")

    k_ff = zeros(len(free), len(free))
    rhs = [0.0 for _ in free]
    for row_index, global_row in enumerate(free):
        rhs[row_index] = f_global[global_row] - sum(k_global[global_row][col] * u[col] for col in constrained)
        for col_index, global_col in enumerate(free):
            k_ff[row_index][col_index] = k_global[global_row][global_col]

    solved = solve_linear_system(k_ff, rhs)
    for index, dof in enumerate(free):
        u[dof] = solved[index]

    internal = matvec(k_global, u)
    reactions_all = [internal[dof] - f_global[dof] for dof in range(dof_count)]
    reactions: List[Tuple[int, int, float]] = []
    for (nid, comp), _value in sorted(model.constraints.items()):
        dof = 2 * node_index[nid] + comp
        reactions.append((nid, comp, reactions_all[dof]))

    element_results = compute_element_results(model, node_index, u)
    return AnalysisResult(model, node_ids, u, reactions, element_results)


def compute_element_results(model: Model, node_index: Dict[int, int], u: Sequence[float]) -> List[ElementResult]:
    results: List[ElementResult] = []
    for element in sorted(model.elements.values(), key=lambda item: item.eid):
        prop = model.properties[element.pid]
        mat = model.materials[prop.mid]
        d = plane_stress_matrix(mat)
        coords = [(model.nodes[nid].x, model.nodes[nid].y) for nid in element.node_ids]
        ue: List[float] = []
        for nid in element.node_ids:
            base = 2 * node_index[nid]
            ue.extend([u[base], u[base + 1]])

        if element.etype == "CQUAD4":
            b, _det = b_matrix_quad(coords, 0.0, 0.0)
        else:
            b, _area = b_matrix_tri(coords)

        strain = matvec(b, ue)
        stress = matvec(d, strain)
        sx, sy, txy = stress
        von_mises = math.sqrt(max(0.0, sx * sx - sx * sy + sy * sy + 3.0 * txy * txy))
        results.append(ElementResult(element.eid, element.etype, sx, sy, txy, von_mises))
    return results


def result_to_text(result: AnalysisResult, input_path: str = "") -> str:
    model = result.model
    lines: List[str] = []
    lines.append("SIMPLE LINEAR FEA RESULT")
    lines.append("========================")
    if input_path:
        lines.append(f"INPUT: {input_path}")
    lines.append("ANALYSIS: 2D plane stress, small displacement, linear static")
    lines.append(f"NODES: {len(model.nodes)}")
    lines.append(f"ELEMENTS: {len(model.elements)}")
    lines.append(f"MATERIALS: {len(model.materials)}")
    lines.append(f"PROPERTIES: {len(model.properties)}")
    lines.append(f"FORCES: {len(model.forces)}")
    lines.append(f"CONSTRAINED DOFS: {len(model.constraints)}")
    lines.append("")

    if model.warnings:
        lines.append("WARNINGS")
        lines.append("--------")
        for warning in model.warnings:
            lines.append(f"- {warning}")
        lines.append("")

    lines.append("NODAL DISPLACEMENTS")
    lines.append("-------------------")
    lines.append(f"{'GRID':>8} {'UX':>16} {'UY':>16} {'UMAG':>16}")
    for index, nid in enumerate(result.node_ids):
        ux = result.displacements[2 * index]
        uy = result.displacements[2 * index + 1]
        umag = math.sqrt(ux * ux + uy * uy)
        lines.append(f"{nid:8d} {ux:16.8e} {uy:16.8e} {umag:16.8e}")

    lines.append("")
    lines.append("ELEMENT CENTROID STRESSES")
    lines.append("-------------------------")
    lines.append(f"{'EID':>8} {'TYPE':>8} {'SX':>16} {'SY':>16} {'TXY':>16} {'VON_MISES':>16}")
    for item in result.element_results:
        lines.append(
            f"{item.eid:8d} {item.etype:>8} {item.sx:16.8e} {item.sy:16.8e} "
            f"{item.txy:16.8e} {item.von_mises:16.8e}"
        )

    lines.append("")
    lines.append("SUPPORT REACTIONS")
    lines.append("-----------------")
    lines.append(f"{'GRID':>8} {'DOF':>8} {'REACTION':>16}")
    for nid, comp, reaction in result.reactions:
        lines.append(f"{nid:8d} {COMPONENT_LABELS[comp]:>8} {reaction:16.8e}")

    lines.append("")
    return "\n".join(lines)


def model_summary_text(model: Model, input_path: str = "") -> str:
    lines: List[str] = []
    if input_path:
        lines.append(f"INPUT: {input_path}")
    lines.append(f"NODES: {len(model.nodes)}")
    lines.append(f"ELEMENTS: {len(model.elements)}")
    lines.append(f"MATERIALS: {len(model.materials)}")
    lines.append(f"PROPERTIES: {len(model.properties)}")
    lines.append(f"FORCES: {len(model.forces)}")
    lines.append(f"CONSTRAINED DOFS: {len(model.constraints)}")
    if model.warnings:
        lines.append("")
        lines.append("WARNINGS")
        lines.append("--------")
        for warning in model.warnings:
            lines.append(f"- {warning}")
    lines.append("")
    return "\n".join(lines)


def write_result(result: AnalysisResult, output_path: str, input_path: str = "") -> None:
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write(result_to_text(result, input_path=input_path))


def sample_deck_text(nx: int = 10, ny: int = 10) -> str:
    length = 9.0
    height = 3.0
    total_tip_load = -10000.0
    per_node_load = total_tip_load / ny

    lines = [
        "$ Simple Linear FEA sample: 2D cantilever plate, 100 GRID / 81 CQUAD4",
        "$ Supported by simple_linear_fea.py. Units are SI-like: m, N, Pa.",
        "BEGIN",
        "MAT1,1,2.10E11,,0.30",
        "PSHELL,1,1,0.10",
    ]

    for j in range(ny):
        y = height * j / (ny - 1)
        for i in range(nx):
            x = length * i / (nx - 1)
            nid = j * nx + i + 1
            lines.append(f"GRID,{nid},,{x:.6f},{y:.6f},0.0")

    eid = 1
    for j in range(ny - 1):
        for i in range(nx - 1):
            n1 = j * nx + i + 1
            n2 = n1 + 1
            n3 = n2 + nx
            n4 = n1 + nx
            lines.append(f"CQUAD4,{eid},1,{n1},{n2},{n3},{n4}")
            eid += 1

    left_edge = [j * nx + 1 for j in range(ny)]
    lines.append("SPC1,1,12," + ",".join(str(nid) for nid in left_edge))

    right_edge = [j * nx + nx for j in range(ny)]
    for nid in right_edge:
        lines.append(f"FORCE,1,{nid},0,{abs(per_node_load):.6f},0.0,-1.0,0.0")

    lines.append("ENDDATA")
    lines.append("")
    return "\n".join(lines)


def run(input_path: str, output_path: str) -> AnalysisResult:
    model = read_deck(input_path)
    result = analyze(model)
    write_result(result, output_path, input_path=input_path)
    return result


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Simple 2D linear finite element solver.")
    parser.add_argument("input", nargs="?", help="Card deck file to analyze")
    parser.add_argument("-o", "--output", help="Text result file path")
    parser.add_argument("--write-sample", metavar="PATH", help="Write a 100-node sample deck and exit")
    args = parser.parse_args(argv)

    if args.write_sample:
        sample_path = args.write_sample
        parent = os.path.dirname(os.path.abspath(sample_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(sample_path, "w", encoding="utf-8") as handle:
            handle.write(sample_deck_text())
        print(f"Wrote sample deck: {sample_path}")
        return 0

    if not args.input:
        parser.error("input is required unless --write-sample is used")

    output_path = args.output
    if not output_path:
        root, _ext = os.path.splitext(args.input)
        output_path = root + ".out.txt"

    parent = os.path.dirname(os.path.abspath(output_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    result = run(args.input, output_path)
    print(
        f"Solved {len(result.model.nodes)} nodes / {len(result.model.elements)} elements. "
        f"Result: {output_path}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
