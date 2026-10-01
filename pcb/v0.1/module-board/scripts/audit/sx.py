"""Independent s-expression parser for KiCad files (audit suite).

Written from scratch for the 2026-09-30 independent board review. Shares no code
with the project's own sexpr.py.

  parse(text) -> nested Node lists. A Node is either a str (token) or a list.
  Numbers are kept as strings; use to_f() to convert lazily.

Conventions used by consumers of this module:
  node        -> list
  node[0]     -> tag (str), e.g. "pad", "segment", "symbol"
  children     -> remaining elements (str tokens or sub-lists)
  helper fns   -> find / find_all / get_str / get_float
"""

from __future__ import annotations


class Tok:
    __slots__ = ("kind", "val")

    def __init__(self, kind, val):
        self.kind = kind  # 0 = raw token, 1 = string, 2 = '(' , 3 = ')'
        self.val = val


def _tokenize(text):
    toks = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in " \t\r\n":
            i += 1
            continue
        if c == "(":
            toks.append(Tok(2, c)); i += 1; continue
        if c == ")":
            toks.append(Tok(3, c)); i += 1; continue
        if c == '"':
            i += 1
            buf = []
            while i < n and text[i] != '"':
                if text[i] == "\\" and i + 1 < n:
                    buf.append(text[i + 1]); i += 2
                else:
                    buf.append(text[i]); i += 1
            i += 1  # closing quote
            toks.append(Tok(1, "".join(buf)))
            continue
        # raw token up to whitespace / paren / quote
        j = i
        while j < n and text[j] not in ' \t\r\n()"':
            j += 1
        toks.append(Tok(0, text[i:j]))
        i = j
    return toks


def parse(text):
    """Parse text into a nested list structure."""
    toks = _tokenize(text)
    stack = [[]]
    for t in toks:
        if t.kind == 2:
            new = []
            stack[-1].append(new)
            stack.append(new)
        elif t.kind == 3:
            if len(stack) == 1:
                raise ValueError("unbalanced ')'")
            stack.pop()
        else:
            stack[-1].append(t.val)
    if len(stack) != 1:
        raise ValueError("unbalanced '('")
    # return the single top-level expression (e.g. (kicad_pcb ...))
    if len(stack[0]) == 1 and isinstance(stack[0][0], list):
        return stack[0][0]
    return stack[0]


# ---------------------------------------------------------------- helpers

def find(node, tag):
    """First child list whose tag equals `tag`, else None."""
    for ch in node:
        if isinstance(ch, list) and ch and ch[0] == tag:
            return ch
    return None


def find_all(node, tag):
    return [ch for ch in node if isinstance(ch, list) and ch and ch[0] == tag]


def find_all_deep(node, tag, out=None):
    """Recursive search of the whole subtree for `tag`."""
    if out is None:
        out = []
    for ch in node:
        if isinstance(ch, list) and ch:
            if ch[0] == tag:
                out.append(ch)
            find_all_deep(ch, tag, out)
    return out


def get_str(node, index, default=None):
    try:
        v = node[index]
        return v if isinstance(v, str) else default
    except (IndexError, TypeError):
        return default


def get_f(node, index, default=None):
    try:
        return float(node[index])
    except (ValueError, TypeError, IndexError):
        return default


def has_flag(node, flag):
    """True if the bare token `flag` appears among node's direct elements."""
    return any(isinstance(ch, str) and ch == flag for ch in node)


def dump(node, depth=0):
    out = []
    for ch in node:
        if isinstance(ch, list):
            out.append("  " * depth + dump(ch, depth + 1))
        else:
            out.append("  " * depth + str(ch))
    return "\n".join(out)