"""Tiny YAML subset parser (maps, lists, scalars) so the factory runs on
Python stdlib alone. If PyYAML is installed it is used instead.
Supports the subset used by factory/ definition files: indentation maps,
lists of scalars/maps, quoted strings, ints/floats/bools/null, [] and {}.
"""
import re


def _scalar(text):
    text = text.strip()
    if text in ("", "~", "null"):
        return None
    if text == "[]":
        return []
    if text == "{}":
        return {}
    if text in ("true", "True"):
        return True
    if text in ("false", "False"):
        return False
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        pass
    return text


def _strip_comment(line):
    # Remove " # comment" outside quotes (good enough for our files).
    in_q = None
    for i, ch in enumerate(line):
        if in_q:
            if ch == in_q:
                in_q = None
        elif ch in "\"'":
            in_q = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return line[:i].rstrip()
    return line.rstrip()


def parse(text):
    lines = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        line = _strip_comment(raw)
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        lines.append((indent, line.strip()))
    if not lines:
        return {}
    value, idx = _block(lines, 0, lines[0][0])
    if idx != len(lines):
        raise ValueError(f"could not parse YAML near: {lines[idx][1]!r}")
    return value


def _block(lines, i, indent):
    if i >= len(lines):
        return None, i
    if lines[i][1].startswith("- ") or lines[i][1] == "-":
        return _list(lines, i, indent)
    return _map(lines, i, indent)


def _map(lines, i, indent):
    out = {}
    while i < len(lines):
        ind, content = lines[i]
        if ind < indent or content.startswith("- "):
            break
        if ind > indent:
            raise ValueError(f"bad indentation at: {content!r}")
        m = re.match(r"^([^:]+):\s*(.*)$", content)
        if not m:
            raise ValueError(f"expected 'key: value', got: {content!r}")
        key, rest = m.group(1).strip(), m.group(2).strip()
        if key in out:
            raise ValueError(f"duplicate key: {key}")
        i += 1
        if rest:
            out[key] = _scalar(rest)
        elif i < len(lines) and lines[i][0] > indent:
            out[key], i = _block(lines, i, lines[i][0])
        elif i < len(lines) and lines[i][0] == indent and lines[i][1].startswith("- "):
            out[key], i = _list(lines, i, indent)
        else:
            out[key] = None
    return out, i


def _list(lines, i, indent):
    out = []
    while i < len(lines):
        ind, content = lines[i]
        if ind != indent or not (content.startswith("- ") or content == "-"):
            break
        item = content[1:].strip()
        i += 1
        if not item:
            if i < len(lines) and lines[i][0] > indent:
                val, i = _block(lines, i, lines[i][0])
                out.append(val)
            else:
                out.append(None)
        elif re.match(r"^[^:]+:\s", item) or item.endswith(":"):
            # inline first key of a map; following lines are indented deeper
            sub = [(indent + 2, item)]
            while i < len(lines) and lines[i][0] > indent:
                sub.append(lines[i])
                i += 1
            val, _ = _map(sub, 0, indent + 2)
            out.append(val)
        else:
            out.append(_scalar(item))
    return out, i


def load_yaml(text):
    try:
        import yaml  # PyYAML if available
        return yaml.safe_load(text)
    except ImportError:
        return parse(text)
