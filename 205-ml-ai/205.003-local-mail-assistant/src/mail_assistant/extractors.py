"""
extractors.py
Convierte archivos en texto útil para el modelo.

- .sql / .py / .txt …: detecta la codificación (SSMS guarda a menudo en UTF-16).
- .dtsx (SSIS): el XML es enorme y casi todo es ruido (posiciones, GUIDs, metadatos de columnas).
  Se extrae solo lo que importa para entender y migrar el paquete: conexiones, variables,
  tareas en orden, SQL de cada tarea y componente, expresiones y precedencias.
"""

import re
import xml.etree.ElementTree as ET
from pathlib import Path

TASK_TYPES = {
    "Microsoft.ExecuteSQLTask": "Execute SQL",
    "Microsoft.Pipeline": "Data Flow",
    "Microsoft.ScriptTask": "Script Task",
    "Microsoft.ExecutePackageTask": "Execute Package",
    "Microsoft.FileSystemTask": "File System",
    "Microsoft.SendMailTask": "Send Mail",
    "STOCK:SEQUENCE": "Sequence Container",
    "STOCK:FORLOOP": "For Loop",
    "STOCK:FOREACHLOOP": "Foreach Loop",
}
# Propiedades de componentes del Data Flow que explican qué hacen
COMPONENT_PROPS = {
    "SqlCommand": "SQL",
    "SqlCommandVariable": "SQL desde variable",
    "OpenRowset": "Tabla",
    "OpenRowsetVariable": "Tabla desde variable",
    "TableOrViewName": "Tabla",
}
PASSWORD = re.compile(r"((?:password|pwd)\s*=)[^;]*", re.IGNORECASE)


def decode(raw: bytes) -> str:
    """UTF-8 / UTF-16 (con BOM) / Latin-1, en ese orden."""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16")
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _attrs(el: ET.Element) -> dict:
    return {_local(k): v for k, v in el.attrib.items()}


def _children(el: ET.Element, name: str) -> list[ET.Element]:
    return [c for c in el if _local(c.tag) == name]


def _find_all(el: ET.Element, name: str) -> list[ET.Element]:
    return [d for d in el.iter() if _local(d.tag) == name]


def _clean_sql(sql: str) -> str:
    return "\n".join(line.rstrip() for line in sql.strip().splitlines() if line.strip())


def _indent(text: str, prefix: str) -> str:
    return "\n".join(prefix + line for line in text.splitlines())


def _connections(root: ET.Element) -> tuple[list[str], dict]:
    lines, by_id = [], {}
    cms = next((c for c in root if _local(c.tag) == "ConnectionManagers"), None)
    for cm in _children(cms, "ConnectionManager") if cms is not None else []:
        a = _attrs(cm)
        name = a.get("ObjectName", "?")
        by_id[a.get("DTSID", "")] = name
        inner = next((d for d in _find_all(cm, "ConnectionManager") if d is not cm), None)
        conn = _attrs(inner).get("ConnectionString", "") if inner is not None else ""
        conn = PASSWORD.sub(r"\1****", conn)  # nunca mandar contraseñas al modelo
        lines.append(f"- {name} ({a.get('CreationName', '')}): {conn}")
    return lines, by_id


def _variables(root: ET.Element) -> list[str]:
    out = []
    vs = next((c for c in root if _local(c.tag) == "Variables"), None)
    for v in _children(vs, "Variable") if vs is not None else []:
        a = _attrs(v)
        value = next((x.text or "" for x in _children(v, "VariableValue")), "")
        expr = a.get("Expression")
        desc = f"= {expr!r} (expresión)" if expr else f"= {value!r}"
        out.append(f"- {a.get('Namespace', 'User')}::{a.get('ObjectName', '?')} {desc}")
    return out


def _own_properties(el: ET.Element) -> list[ET.Element]:
    """Solo las <property> propias del elemento, no las de sus hijos."""
    return [p for props in _children(el, "properties") for p in _children(props, "property")]


def _object_data(ex: ET.Element) -> list[ET.Element]:
    """Contenido propio de una tarea (sin entrar en tareas anidadas de un contenedor)."""
    return _children(ex, "ObjectData")


def _component(comp: ET.Element) -> list[str]:
    a = _attrs(comp)
    kind = a.get("componentClassID", "").split(".")[-1] or a.get("description", "componente")
    lines = [f"· [{kind}] {a.get('name', '?')}"]
    for prop in _find_all(comp, "property"):
        pa = _attrs(prop)
        label = COMPONENT_PROPS.get(pa.get("name", ""))
        text = (prop.text or "").strip()
        if label and text:
            lines.append(_indent(f"{label}: {_clean_sql(text)}", "    "))
    # Expresiones (Derived Column, Conditional Split): columna/salida = expresión
    for holder in _find_all(comp, "outputColumn") + _find_all(comp, "output"):
        for prop in _own_properties(holder):
            if _attrs(prop).get("name") == "FriendlyExpression" and (prop.text or "").strip():
                lines.append(f"    {_attrs(holder).get('name', '?')} = {prop.text.strip()}")
    for conn in _find_all(comp, "connection"):
        ref = _attrs(conn).get("connectionManagerRefId", "") or _attrs(conn).get("connectionManagerID", "")
        m = re.search(r"\[([^\]]+)\]", ref)
        if m:
            lines.append(f"    conexión: {m.group(1)}")
    return lines


def _executables(parent: ET.Element, conn_by_id: dict, depth: int = 0) -> list[str]:
    out = []
    container = next((c for c in parent if _local(c.tag) == "Executables"), None)
    for ex in _children(container, "Executable") if container is not None else []:
        a = _attrs(ex)
        etype = a.get("ExecutableType", "")
        kind = TASK_TYPES.get(etype, etype.split(",")[0])
        pad = "  " * depth
        disabled = " (DESACTIVADA)" if a.get("Disabled") == "True" else ""
        out.append(f"{pad}- [{kind}] {a.get('ObjectName', '?')}{disabled}")
        if a.get("Description") and a["Description"] != kind:
            out.append(f"{pad}  descripción: {a['Description']}")
        for data in _object_data(ex):
            for sql_task in _find_all(data, "SqlTaskData"):
                sa = _attrs(sql_task)
                conn = conn_by_id.get(sa.get("Connection", ""), sa.get("Connection", ""))
                if conn:
                    out.append(f"{pad}  conexión: {conn}")
                if sa.get("SqlStatementSource"):
                    out.append(_indent("SQL: " + _clean_sql(sa["SqlStatementSource"]), pad + "  "))
            for comp in _find_all(data, "component"):
                out.extend(pad + "  " + sub for line in _component(comp) for sub in line.splitlines())
        if etype == "Microsoft.ScriptTask":
            out.append(f"{pad}  (código C#/VB embebido: no se extrae, revísalo aparte)")
        out.extend(_executables(ex, conn_by_id, depth + 1))
    return out


def _precedences(root: ET.Element) -> list[str]:
    out = []
    for pc in _find_all(root, "PrecedenceConstraint"):
        a = _attrs(pc)
        cond = {"0": "si éxito", "1": "si fallo", "2": "al terminar"}.get(a.get("Value", "0"), "")
        if a.get("Expression"):
            cond += f" y {a['Expression']}"
        name = lambda ref: ref.split("\\")[-1]  # noqa: E731
        out.append(f"- {name(a.get('From', '?'))} → {name(a.get('To', '?'))} ({cond.strip()})")
    return out


def summarize_dtsx(xml_text: str) -> str:
    root = ET.fromstring(xml_text)
    name = _attrs(root).get("ObjectName", "?")
    conns, conn_by_id = _connections(root)
    sections = [f"PAQUETE SSIS: {name}"]
    for title, lines in (
        ("CONEXIONES", conns),
        ("VARIABLES", _variables(root)),
        ("TAREAS (flujo de control)", _executables(root, conn_by_id)),
        ("PRECEDENCIAS (orden de ejecución)", _precedences(root)),
    ):
        if lines:
            sections.append(f"\n{title}:\n" + "\n".join(lines))
    return "\n".join(sections)


def read_source(filename: str, raw: bytes) -> str:
    """Texto listo para el prompt a partir del contenido de un archivo."""
    text = decode(raw)
    if Path(filename).suffix.lower() == ".dtsx":
        try:
            return summarize_dtsx(text)
        except ET.ParseError:
            return text  # si el XML no se puede leer, mejor mandarlo tal cual que nada
    return text
