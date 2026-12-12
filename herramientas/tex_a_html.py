"""Convierte la lectura de un ``tema.tex`` a HTML estructurado por apartado.

Contrato con la vista de lectura (encargo U1):
- párrafos ``<p>``, listas ``<ul>/<ol>``, tablas ``<table class="tabla">``
  con ``<thead>``, subtítulos ``<h4>``;
- cajas ``<section class="box" data-box="TIPO"><h3>Título</h3>…</section>``;
- énfasis ``<strong>``/``<em>``, código ``<code>``/``<pre>``;
- HTML escapado, sin scripts ni enlaces, sin guiones de partición.

La zona de lectura va desde el primer encabezado hasta el primer título
de parada (los mismos patrones que ``recorrido_estudio.STOP``).
``aplicar_html`` alinea los segmentos del ``.tex`` con los apartados que
ya existen (extraídos del PDF por ``read_sections``) sin cambiar su
identificador ni su orden: busca por título normalizado en orden
directo, parte los segmentos con continuación y, si un apartado no
tiene segmento útil, genera su HTML desde el ``text`` ya existente.
"""
import html
import re
import unicodedata

STOP = re.compile(r"^(?:autoevaluacion|desarrollo completo|desarrollo:|test de practica|"
                  r"preguntas (?:del banco|del tema)|soluciones explicadas|prioridades de repaso)")
INTRO = {"esquema y claves", "resumen esencial", "desarrollo del tema", "indice"}
BOX_ENVS = {
    "definicion": "definicion", "clave": "clave", "trampa": "trampa",
    "ejemplo": "ejemplo", "nota": "nota", "dato": "dato",
    "recuerda": "recuerda", "repaso": "repaso", "mnemotecnia": "mnemotecnia",
    "esquema": "esquema",
}
BOX_TITLES = {
    "definicion": "Definición", "clave": "Clave para el examen",
    "trampa": "Trampa habitual", "ejemplo": "Ejemplo práctico",
    "nota": "Nota", "dato": "Dato que cae", "recuerda": "Recuerda",
    "repaso": "Para memorizar", "mnemotecnia": "Regla mnemotécnica",
    "esquema": "Esquema",
}
HEADING_LEVELS = {"opoparte": 1, "opoparteinline": 1, "section": 1,
                  "subsection": 2, "subsubsection": 3,
                  "paragraph": 4, "subparagraph": 4}
VERBATIM_ENVS = {"verbatim", "Highlighting", "lstlisting", "Verbatim"}
TABLE_ENVS = {"tabularx", "tabular", "longtable"}
LIST_ENVS = {"itemize": "ul", "enumerate": "ol", "description": "ul"}

_HEADING_RE = re.compile(r"\\(opoparteinline|opoparte|section|subsection|subsubsection|"
                         r"paragraph|subparagraph)\*?(?![a-zA-Z@])\s*(?:\[[^\]]*\])?\s*\{")
_BEGIN_RE = re.compile(r"\\begin\{([^}]*)\}")
_END_RE = re.compile(r"\\end\{([^}]*)\}")
_TOKEN_RE = re.compile(r"\\begin\{[^}]*\}|\\end\{[^}]*\}|\{|\}")


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text or "")
                   if not unicodedata.combining(c)).casefold()


def title_key(text):
    key = fold(text).replace("—", "-").replace("–", "-")
    key = re.sub(r"^\s*\d+(?:\.\d+)*\.?\s+", "", key)
    key = re.sub(r"[^a-z0-9]+", " ", key)
    return " ".join(key.split())


def base_key(title):
    return title_key(re.split(r"·\s*continuaci", fold(title))[0])


def html_to_text(fragment):
    text = re.sub(r"<[^>]+>", " ", fragment or "")
    return " ".join(html.unescape(text).split())


def _braced(text, i):
    """(contenido, índice tras '}') para el grupo que abre en text[i]=='{'."""
    depth = 0
    j = i
    while j < len(text):
        c = text[j]
        if c == "\\" and j + 1 < len(text):
            j += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return text[i + 1:j], j + 1
        j += 1
    return text[i + 1:], len(text)


def _skip_ws(text, i):
    while i < len(text) and text[i] in " \t\r\n":
        i += 1
    return i


def _optional(text, i):
    """(contenido, índice tras ']') si hay [...] en i; si no (None, i)."""
    i = _skip_ws(text, i)
    if i >= len(text) or text[i] != "[":
        return None, i
    depth = 0
    j = i
    while j < len(text):
        if text[j] == "\\" and j + 1 < len(text):
            j += 2
            continue
        if text[j] == "[":
            depth += 1
        elif text[j] == "]":
            depth -= 1
            if depth == 0:
                return text[i + 1:j], j + 1
        j += 1
    return text[i + 1:], len(text)


def strip_comments(text):
    """Quita comentarios % (respetando \\% y el contenido verbatim)."""
    out = []
    verbatim = None
    for line in text.splitlines(keepends=True):
        if verbatim:
            out.append(line)
            if "\\end{" + verbatim + "}" in line:
                verbatim = None
            continue
        keep = len(line)
        i = 0
        while i < len(line):
            if line[i] == "%" and (i == 0 or line[i - 1] != "\\"):
                keep = i
                break
            i += 1
        kept = line[:keep]
        out.append(kept)
        m = re.search(r"\\begin\{(verbatim|Highlighting|lstlisting|Verbatim)\}", kept)
        if m:
            verbatim = m.group(1)
    return "".join(out)


_STRONG = {"textbf", "hl", "opoimp", "opoterm", "opocita"}
_EM = {"emph", "textit", "textsl", "textsc", "text"}
_CODE = {"texttt", "opocod", "url", "nolinkurl"}
_DROP_ARGS = {"label": 1, "color": 1, "cellcolor": 1, "vspace": 1, "hspace": 1,
              "rule": 2, "setcounter": 2, "setlength": 2, "addtolength": 2,
              "newcounter": 1, "definecolor": 3, "colorlet": 2, "hypersetup": 1,
              "usepackage": 1, "RequirePackage": 1, "LTcaptype": 1, "phantom": 1,
              "hypertarget": 2, "addcontentsline": 3, "includegraphics": 1,
              "centering": 0, "raggedright": 0, "raggedleft": 0}
_SECOND_ARG = {"href", "colorbox", "scalebox", "rotatebox", "raisebox", "fbox"}
_SYMBOLS = {
    "ldots": "…", "dots": "…", "textbullet": "•", "textendash": "–",
    "textemdash": "—", "textgreater": ">", "textless": "<", "textbar": "|",
    "textbackslash": "\\", "textasciitilde": "~", "textasciicircum": "^",
    "textquotesingle": "'", "textquotedbl": '"', "textregistered": "®",
    "textcopyright": "©", "texttrademark": "™", "textdegree": "°",
    "textperiodcentered": "·", "textmu": "µ", "textparagraph": "¶",
    "textsection": "§", "textmasculine": "º", "textfemale": "ª", "euro": "€",
    "pounds": "£", "dag": "†", "ddag": "‡", "S": "§", "P": "¶",
    "ss": "ß", "ae": "æ", "oe": "œ", "aa": "å", "o": "ø", "l": "ł",
    "AE": "Æ", "OE": "Œ", "AA": "Å", "O": "Ø", "L": "Ł",
    "rightarrow": "→", "longrightarrow": "→", "leftarrow": "←",
    "leftrightarrow": "↔", "Rightarrow": "⇒", "Leftarrow": "⇐",
    "Leftrightarrow": "⇔", "to": "→", "gets": "←", "times": "×",
    "cdot": "·", "cdots": "…", "le": "≤", "ge": "≥", "neq": "≠",
    "approx": "≈", "equiv": "≡", "propto": "∝", "infty": "∞", "pm": "±",
    "mp": "∓", "supset": "⊃", "subset": "⊂", "cup": "∪", "cap": "∩",
    "in": "∈", "notin": "∉", "forall": "∀", "exists": "∃", "neg": "¬",
    "land": "∧", "lor": "∨", "sum": "∑", "prod": "∏", "int": "∫",
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε",
    "theta": "θ", "lambda": "λ", "mu": "μ", "pi": "π", "rho": "ρ",
    "sigma": "σ", "tau": "τ", "phi": "φ", "omega": "ω", "Alpha": "Α",
    "Beta": "Β", "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ",
    "Pi": "Π", "Sigma": "Σ", "Phi": "Φ", "Omega": "Ω",
    "lfloor": "⌊", "rfloor": "⌋", "lceil": "⌈", "rceil": "⌉",
    "langle": "⟨", "rangle": "⟩", "odot": "⊙", "oplus": "⊕",
    "log": "log", "ln": "ln", "sin": "sin", "cos": "cos", "tan": "tan",
    "exp": "exp", "lim": "lim", "min": "mín", "max": "máx",
}
_ACCENTS = {"'": "́", "`": "̀", '"': "̈", "^": "̂", "~": "̃",
            "=": "̄", ".": "̇", "u": "̆", "v": "̌", "H": "̋",
            "c": "̧", "d": "̣", "b": "̱", "r": "̊", "k": "̨", "t": "͡"}


_CODE_REPL = [(r"\\textbar\b", "|"), (r"\\textbackslash\b", "\\"),
              (r"\\textless\b", "<"), (r"\\textgreater\b", ">"),
              (r"\\textquotesingle\b", "'"), (r"\\textasciitilde\b", "~"),
              (r"\\textasciicircum\b", "^"), (r"\\ldots\b", "..."),
              (r"\\textbullet\b", "•"), (r"\\&", "&"), (r"\\%", "%"),
              (r"\\\$", "$"), (r"\\#", "#"), (r"\\_", "_"),
              (r"\\\{", "{"), (r"\\\}", "}"), (r"\\\\", "\\")]


def _code_text(raw):
    s = raw or ""
    for _ in range(4):
        s2 = re.sub(r"\\(?:texttt|textbf|emph|textit)\{([^{}]*)\}", r"\1", s)
        if s2 == s:
            break
        s = s2
    for pattern, replacement in _CODE_REPL:
        s = re.sub(pattern, lambda m, value=replacement: value, s)
    return html.escape(" ".join(s.split()))


def _accent(text, i, combining):
    i = _skip_ws(text, i)
    if i < len(text) and text[i] == "{":
        inner, j = _braced(text, i)
        return inline_html(inner) + combining, j
    if text.startswith("\\i", i):
        return "i" + combining, i + 2
    if text.startswith("\\j", i):
        return "j" + combining, i + 2
    if i < len(text):
        return text[i] + combining, i + 1
    return "", i


def _args(text, i, count):
    args = []
    for _ in range(count):
        i = _skip_ws(text, i)
        if i < len(text) and text[i] == "{":
            arg, i = _braced(text, i)
            args.append(arg)
        else:
            break
    return args, i


def inline_html(text, math=False):
    out = []
    i = 0
    while i < len(text):
        c = text[i]
        if c == "\\":
            i = _inline_command(text, i, out, math)
            continue
        if c == "{" and not math:
            inner, i = _braced(text, i)
            out.append(inline_html(inner, math))
            continue
        if c == "{" and math:
            inner, i = _braced(text, i)
            out.append(inline_html(inner, math))
            continue
        if c == "}":
            i += 1
            continue
        if c == "$" and not math:
            j = text.find("$", i + 1)
            if j < 0:
                i += 1
                continue
            out.append(inline_html(text[i + 1:j], math=True))
            i = j + 1
            continue
        if math and c in "^_":
            tag = "sup" if c == "^" else "sub"
            i = _skip_ws(text, i + 1)
            if i < len(text) and text[i] == "{":
                inner, i = _braced(text, i)
                content = inline_html(inner, math=True)
            elif i < len(text):
                content = html.escape(text[i])
                i += 1
            else:
                content = ""
            out.append(f"<{tag}>{content}</{tag}>")
            continue
        if text.startswith("---", i):
            out.append("—")
            i += 3
            continue
        if text.startswith("--", i):
            out.append("–")
            i += 2
            continue
        if text.startswith("``", i):
            out.append("«")
            i += 2
            continue
        if text.startswith("''", i):
            out.append("»")
            i += 2
            continue
        if text.startswith("...", i):
            out.append("…")
            i += 3
            continue
        if c == "~":
            out.append(" ")
        elif c == "`":
            out.append("'")
        else:
            out.append(html.escape(c))
        i += 1
    result = "".join(out)
    result = re.sub(r"\s+", " ", result).strip()
    result = unicodedata.normalize("NFC", result)
    return result


def _inline_command(text, i, out, math):
    """Procesa el comando que empieza en text[i]=='\\\\'; devuelve el nuevo índice."""
    j = i + 1
    if j >= len(text):
        return j
    c = text[j]
    if not c.isalpha() and c != "@":
        # comando de un símbolo: \& \% \\ \' etc.
        if c in _ACCENTS:
            value, j2 = _accent(text, j + 1, _ACCENTS[c])
            out.append(html.escape(value))
            return j2
        if c == "\\":
            out.append(" ")
            return j + 1
        if c in ",;:!":
            out.append(" " if c in ";:" else "")
            return j + 1
        if c == " ":
            out.append(" ")
            return j + 1
        out.append(html.escape(c))
        return j + 1
    k = j
    while k < len(text) and (text[k].isalpha() or text[k] == "@"):
        k += 1
    name = text[j:k]
    if k < len(text) and text[k] == "*":
        k += 1
    if len(name) == 1 and name in _ACCENTS:
        value, k2 = _accent(text, k, _ACCENTS[name])
        out.append(html.escape(value))
        return k2
    if name in ("begin", "end"):
        _, k2 = _args(text, k, 1)
        return k2
    if name == "texorpdfstring":
        args, k2 = _args(text, k, 2)
        if len(args) == 2:
            out.append(inline_html(args[1], math))
        return k2
    if name == "href":
        args, k2 = _args(text, k, 2)
        if len(args) == 2:
            label = fold(html_to_text(inline_html(args[1]))).strip(" .:")
            if label in ("referencia", "referencias", "fuente"):
                # Enlace «Referencia»: el destino se muestra como fuente, no
                # como palabra suelta al final del párrafo (en bloque la
                # trata flush_para como pie; aquí queda el texto alternativo).
                url = re.sub(r"\\(.)", r"\1", args[0].strip())
                out.append(f"Fuente: {html.escape(url)}")
            else:
                out.append(inline_html(args[1], math))
        return k2
    if name == "hyperref":
        _, k2 = _optional(text, k)
        args, k2 = _args(text, k2, 1)
        if args:
            out.append(inline_html(args[0], math))
        return k2
    if name in _DROP_ARGS:
        _, k2 = _args(text, k, _DROP_ARGS[name])
        if _DROP_ARGS[name] == 0:
            return k
        return k2
    if name in _SECOND_ARG:
        args, k2 = _args(text, k, 2)
        if len(args) == 2:
            out.append(inline_html(args[1], math))
        elif args:
            out.append(inline_html(args[0], math))
        return k2
    if name == "frac":
        args, k2 = _args(text, k, 2)
        out.append("/".join(inline_html(a, math) for a in args))
        return k2
    if name in ("sqrt", "text", "mbox", "textrm", "pandocbounded", "passthrough"):
        args, k2 = _args(text, k, 1)
        if args:
            out.append(inline_html(args[0], math))
        return k2
    if name in _STRONG or name in _EM or name in _CODE:
        args, k2 = _args(text, k, 1)
        if args:
            tag = "strong" if name in _STRONG else "em" if name in _EM else "code"
            inner = inline_html(args[0], math) if tag != "code" else _code_text(args[0])
            if tag in ("strong", "em"):
                # \hl{\textbf{...}: resto} generaba <strong><strong>…:
                # desenvolver el primer nivel anidado idéntico.
                while inner.startswith(f"<{tag}>"):
                    close = inner.find(f"</{tag}>", len(tag) + 2)
                    if close < 0:
                        break
                    inner = inner[len(tag) + 2:close] + inner[close + len(tag) + 3:]
            if inner:
                out.append(f"<{tag}>{inner}</{tag}>")
        return k2
    if name in _SYMBOLS:
        out.append(html.escape(_SYMBOLS[name]))
        return k
    if name in ("i", "j"):
        out.append(name)
        return k
    if name in ("quad", "qquad", "enspace", "smallskip", "medskip", "bigskip",
                "newline", "break", "hfill", "vfill", "hfil", "par", "item",
                "tightlist", "protect", "relax", "displaystyle", "limits"):
        out.append(" ")
        return k
    if name in ("textbf", "textit"):
        return k
    # Comando desconocido: se conserva el texto de sus argumentos.
    args, k2 = _args(text, k, 3)
    # \newcommand/\def residuales: no volcar su cuerpo.
    if name in ("newcommand", "renewcommand", "providecommand", "def", "let",
                "newenvironment", "renewenvironment"):
        return k
    if args:
        out.append(" ".join(inline_html(a, math) for a in args))
    return k2


def clean_title(raw):
    return html_to_text(inline_html(raw or ""))


def split_top(text, sep_pattern):
    """Parte por sep_pattern solo a profundidad cero de llaves y entornos."""
    pattern = re.compile(r"\\begin\{[^}]*\}|\\end\{[^}]*\}|\{|\}|(?:" + sep_pattern + r")")
    parts = []
    brace = env = 0
    start = 0
    for m in pattern.finditer(text):
        tok = m.group(0)
        if tok.startswith("\\begin"):
            env += 1
        elif tok.startswith("\\end"):
            env = max(0, env - 1)
        elif tok == "{":
            brace += 1
        elif tok == "}":
            brace = max(0, brace - 1)
        elif brace == 0 and env == 0:
            parts.append(text[start:m.start()])
            start = m.end()
    parts.append(text[start:])
    return parts


def _matching_end(text, start, envname):
    """(inner, índice tras \\end{name}) desde start (tras \\begin{name})."""
    if envname in VERBATIM_ENVS:
        literal = "\\end{" + envname + "}"
        pos = text.find(literal, start)
        if pos < 0:
            return text[start:], len(text)
        return text[start:pos], pos + len(literal)
    depth = 1
    pos = start
    while pos < len(text):
        m = _BEGIN_RE.search(text, pos)
        e = _END_RE.search(text, pos)
        if e is None:
            return text[start:], len(text)
        if m is not None and m.start() < e.start():
            depth += 1
            pos = m.end()
            continue
        depth -= 1
        if depth == 0:
            return text[start:e.start()], e.end()
        pos = e.end()
    return text[start:], len(text)


_RULE_RE = re.compile(r"\\(?:toprule|midrule|bottomrule|hline|cmidrule|addlinespace)"
                      r"(?:\[[^\]]*\])?(?:\{[^{}]*\})?|\\noalign\{[^}]*\}|\\end(?:first)?head"
                      r"|\\endlastfoot|\\LTcaptype\{[^}]*\}")


def _cell_html(cell):
    cell = cell.strip()
    m = re.match(r"\\multicolumn\s*\{(\d+)\}\s*\{", cell)
    colspan = None
    if m:
        _, k = _braced(cell, cell.index("{", m.start()))
        k = _skip_ws(cell, k)
        if k < len(cell) and cell[k] == "{":
            _, k = _braced(cell, k)
            k = _skip_ws(cell, k)
        if k < len(cell) and cell[k] == "{":
            content, _ = _braced(cell, k)
            colspan = int(m.group(1))
            cell = content
    blocks = parse_blocks(cell, nested=True)
    if not blocks:
        return "", colspan
    if len(blocks) == 1 and blocks[0].startswith("<p>"):
        inner = blocks[0][3:-4]
    elif all(b.startswith("<p>") and b.endswith("</p>") for b in blocks):
        inner = "<br>".join(b[3:-4] for b in blocks)
    else:
        inner = "".join(blocks)
    inner = re.sub(r"<h4>(.*?)</h4>", r"<strong>\1</strong>", inner)
    return inner, colspan


def _header_count(rows, header_at):
    """Filas de cabecera: las anteriores a \\midrule o, sin regla, una
    primera fila con todas sus celdas no vacías en negrita (tablas tipo
    ``\\textbf{Formato} & \\textbf{Dimensiones}``, matriz de confusión)."""
    if header_at is not None:
        count = sum(1 for idx, _ in rows if idx < header_at)
        return 0 if count == len(rows) else count
    if len(rows) >= 2:
        cells = rows[0][1]
        nonempty = [value for value, _ in cells if html_to_text(value)]
        if len(cells) >= 2 and len(nonempty) >= 2 and all(
                re.fullmatch(r"<strong>.*</strong>", value, re.S) for value in nonempty):
            return 1
    return 0


def _rows_to_table(rows, header_count, esquema_title=None):
    """rows: lista de listas de (html, colspan)."""
    def render_row(cells, tag):
        tds = []
        for value, colspan in cells:
            attr = f' colspan="{colspan}"' if colspan and colspan > 1 else ""
            if tag == "th":
                # La cabecera ya va en negrita por CSS: sin <strong> duplicado.
                value = re.sub(r"^<strong>(.*)</strong>$", r"\1", value, flags=re.S)
            tds.append(f"<{tag}{attr}>{value}</{tag}>")
        return "<tr>" + "".join(tds) + "</tr>"

    head = rows[:header_count]
    body = rows[header_count:]
    parts = ['<table class="tabla">']
    if head:
        parts.append("<thead>" + "".join(render_row(r, "th") for r in head) + "</thead>")
    parts.append("<tbody>" + "".join(render_row(r, "td") for r in body) + "</tbody></table>")
    table = "".join(parts)
    if esquema_title:
        return (f'<section class="box" data-box="esquema"><h3>{html.escape(esquema_title.strip())}</h3>'
                f"{table}</section>")
    return table


def _table_rows_from_body(body):
    chunks = split_top(body, r"\\\\")
    header_at = None
    for idx, chunk in enumerate(chunks):
        stripped = chunk.lstrip()
        if stripped.startswith("\\midrule") or stripped.startswith("\\cmidrule"):
            header_at = idx
            break
    rows = []
    for idx, chunk in enumerate(chunks):
        cleaned = _RULE_RE.sub(" ", chunk)
        cells = []
        for raw_cell in split_top(cleaned, r"(?<!\\)&"):
            value, colspan = _cell_html(raw_cell)
            cells.append((value, colspan))
        if not any(html_to_text(v) for v, _ in cells):
            continue
        rows.append((idx, cells))
    return rows, header_at


def _parse_table_env(envname, inner, esquema_title=None):
    s = inner
    if envname == "longtable":
        _, k = _optional(s, 0)
        s = s[k:]
    elif envname == "tabularx":
        k = _skip_ws(s, 0)
        if k < len(s) and s[k] == "{":
            _, k = _braced(s, k)
            s = s[k:]
    k = _skip_ws(s, 0)
    if k < len(s) and s[k] == "{":
        _, k = _braced(s, k)
        s = s[k:]
    body = re.sub(r"\\endhead.*?\\endlastfoot", " ", s, flags=re.S)
    body = re.sub(r"\\end(?:first)?head.*?\\endlastfoot", " ", body, flags=re.S)
    caption = ""
    m = re.search(r"\\caption\s*(?:\[[^\]]*\])?\s*\{", body)
    if m:
        cap, kend = _braced(body, body.rindex("{", m.start(), m.end()))
        caption = inline_html(cap)
        body = body[:m.start()] + " " + body[kend:]
    rows, header_at = _table_rows_from_body(body)
    if not rows:
        return []
    header_count = _header_count(rows, header_at)
    table = _rows_to_table([cells for _, cells in rows], header_count, esquema_title)
    blocks = []
    if caption:
        blocks.append(f"<p><em>{caption}</em></p>")
    blocks.append(table)
    return blocks


def _parse_list_env(envname, inner):
    s = inner
    _, k = _optional(s, 0)
    s = s[k:]
    chunks = split_top(s, r"\\item(?![a-zA-Z@])")
    items = []
    for chunk in chunks[1:]:
        label = None
        opt, k = _optional(chunk, 0)
        if opt is not None:
            label = opt
            chunk = chunk[k:]
        blocks = parse_blocks(chunk, nested=True)
        if not blocks:
            continue
        if len(blocks) == 1 and blocks[0].startswith("<p>"):
            content = blocks[0][3:-4]
        else:
            content = "".join(blocks)
        if envname == "description" and label:
            label_html = inline_html(label)
            if label_html:
                content = f"<strong>{label_html}:</strong> {content}"
        items.append(f"<li>{content}</li>")
    if not items:
        return []
    tag = LIST_ENVS[envname]
    return [f"<{tag}>" + "".join(items) + f"</{tag}>"]


def _tcolorbox_title(opts):
    m = re.search(r"title\s*=\s*", opts or "")
    if not m:
        return None
    i = m.end()
    if i < len(opts) and opts[i] == "{":
        value, _ = _braced(opts, i)
        return clean_title(value)
    depth = 0
    j = i
    while j < len(opts):
        if opts[j] == "{":
            depth += 1
        elif opts[j] == "}":
            depth -= 1
        elif opts[j] == "," and depth == 0:
            break
        j += 1
    return clean_title(opts[i:j])


def _tikz_texts(inner):
    texts = []
    for m in re.finditer(r"\\node\b", inner):
        i = m.end()
        _, i = _optional(inner, i)
        # coordenadas entre paréntesis, hasta el último grupo de llaves
        last = None
        while i < len(inner):
            i = _skip_ws(inner, i)
            if i < len(inner) and inner[i] == "(":
                depth = 0
                while i < len(inner):
                    if inner[i] == "(":
                        depth += 1
                    elif inner[i] == ")":
                        depth -= 1
                        if depth == 0:
                            i += 1
                            break
                    i += 1
                continue
            if i < len(inner) and inner[i] == "{":
                value, i = _braced(inner, i)
                last = value
                continue
            break
        if last:
            value = clean_title(last)
            if value:
                texts.append(value)
    return [f"<p>{html.escape(t)}</p>" for t in texts]


def _box(kind, title, inner_blocks):
    return (f'<section class="box" data-box="{kind}"><h3>{html.escape(title)}</h3>'
            + "".join(inner_blocks) + "</section>")


def _skip_control(text, i):
    i = _skip_ws(text, i)
    if i < len(text) and text[i] == "\\":
        m = re.match(r"\\[a-zA-Z@]+|\\.", text[i:], flags=re.S)
        return i + (m.end() if m else 1)
    return i


def _skip_definition(text, i, name):
    j = i + 1 + len(name)
    if name == "def":
        j = _skip_control(text, j)
        j = _skip_ws(text, j)
        if j < len(text) and text[j] == "{":
            _, j = _braced(text, j)
        return j
    if name == "let":
        j = _skip_control(text, j)
        return _skip_control(text, j)
    if name in ("newcommand", "renewcommand", "providecommand"):
        j = _skip_ws(text, j + (1 if j < len(text) and text[j] == "*" else 0))
        _, j = _optional(text, j)
        args, j = _args(text, _skip_ws(text, j), 1)
        _, j = _optional(text, j)
        args, j = _args(text, _skip_ws(text, j), 1)
        return j
    if name in ("newenvironment", "renewenvironment"):
        _, j = _args(text, j, 1)
        _, j = _optional(text, j)
        _, j = _args(text, j, 2)
        return j
    return j


def _env_blocks(env, inner, esquema_title=None, nested=False):
    if env in BOX_ENVS:
        opt, k = _optional(inner, 0)
        title = clean_title(opt) if opt else None
        blocks = parse_blocks(inner[k:] if opt is not None else inner, nested=nested)
        if not any(html_to_text(b) for b in blocks):
            return []
        return [_box(BOX_ENVS[env], title or BOX_TITLES[env], blocks)]
    if env in LIST_ENVS:
        return _parse_list_env(env, inner)
    if env in TABLE_ENVS:
        return _parse_table_env(env, inner, esquema_title)
    if env in VERBATIM_ENVS:
        raw = inner[1:] if inner.startswith("\n") else inner
        if not raw.strip():
            return []
        return [f"<pre><code>{html.escape(raw.rstrip())}</code></pre>"]
    if env == "tikzpicture":
        return _tikz_texts(inner)
    if env == "tcolorbox":
        opt, k = _optional(inner, 0)
        title = _tcolorbox_title(opt)
        blocks = parse_blocks(inner[k:] if opt is not None else inner, nested=nested)
        if title and esquema_title:
            return ([f"<h4>{html.escape(title)}</h4>"] + blocks) if blocks else []
        if title:
            return [_box("esquema", title, blocks)] if blocks else []
        return blocks
    if env == "tcbraster":
        opt, k = _optional(inner, 0)
        return parse_blocks(inner[k:] if opt is not None else inner, nested=nested)
    if env == "minipage":
        _, k = _optional(inner, 0)
        _, k = _args(inner, _skip_ws(inner, k), 1)
        return parse_blocks(inner[k:], nested=nested)
    return parse_blocks(inner, nested=nested)


_LEAD_RE = re.compile(r"\s*(?:\\noindent\s*)?\\(textbf|emph|textit)\s*\{")
_LABEL_KINDS = ("matiz de examen", "como preguntan", "ejemplo", "referencia", "fuente:")
_INTRO_FOLDED = {fold(t) for t in INTRO}


def parse_blocks(text, esquema_title=None, nested=False):
    """Convierte un fragmento LaTeX en una lista de bloques HTML.

    Con ``nested=True`` (ítem de lista o celda) las entradillas en negrita
    no se convierten en caja ni en <h4>: quedan como ``<strong>`` inicial.
    """
    text = strip_comments(text or "")
    blocks = []
    buf = []
    pending_box = [None]

    def _emit_para(raw):
        if "\\\\" in raw and "&" in raw:
            rows, header_at = _table_rows_from_body(raw)
            wide = [r for _, r in rows if len(r) >= 2]
            if len(rows) >= 2 and len(wide) >= max(1, len(rows) // 2):
                blocks.append(_rows_to_table([c for _, c in rows],
                                             _header_count(rows, header_at), esquema_title))
                pending_box[0] = None
                return
        m = _LEAD_RE.match(raw)
        if m:
            title_raw, kend = _braced(raw, raw.rindex("{", m.start(), m.end()))
            title_text = clean_title(title_raw)
            rest_inline = inline_html(raw[kend:])
            folded = fold(title_text).rstrip(".").strip().rstrip(":").strip()
            raw_folded = fold(title_text).strip()
            if not nested and (
                    folded.startswith("matiz de examen") or folded.startswith("como preguntan")):
                h3 = title_text.rstrip(".").strip().rstrip(":").strip()
                # «\textbf{Cómo preguntan}:» deja los dos puntos fuera de
                # las llaves: no abrir el párrafo con ellos huérfanos.
                rest_clean = rest_inline.strip().lstrip(":").strip()
                inner = [f"<p>{rest_clean}</p>"] if html_to_text(rest_clean) else []
                blocks.append(_box("examen", h3, inner))
                pending_box[0] = len(blocks) - 1 if not inner else None
                return
            if not nested and (
                    folded in ("ejemplo", "ejemplos")
                    or raw_folded.startswith(("ejemplo.", "ejemplo:", "ejemplos.", "ejemplos:"))):
                # «\textbf{Ejemplo}:» deja los dos puntos fuera de las llaves.
                rest_clean = rest_inline.strip().lstrip(":").strip()
                inner = [f"<p>{rest_clean}</p>"] if re.search(r"[^\W_]", rest_clean) else []
                blocks.append(_box("ejemplo", BOX_TITLES["ejemplo"], inner))
                pending_box[0] = len(blocks) - 1 if not inner else None
                return
            if not nested and (folded in ("referencia", "referencias")
                               or folded.startswith("referencia ")
                               or raw_folded.startswith("fuente:")):
                rest_clean = rest_inline.strip().lstrip(":").strip()
                if html_to_text(rest_clean):
                    blocks.append(f'<p class="fuente">Fuente: {rest_clean}</p>')
                    pending_box[0] = None
                    return
            if m.group(1) == "textbf" and title_text and not html_to_text(rest_inline):
                if nested:
                    blocks.append(f"<p><strong>{html.escape(title_text)}</strong></p>")
                else:
                    blocks.append(f"<h4>{html.escape(title_text)}</h4>")
                return
        content = inline_html(raw)
        if not html_to_text(content):
            return
        plain = html_to_text(content)
        if not nested and fold(plain).strip() in ("ejemplo:", "ejemplo.", "ejemplos:", "ejemplos."):
            blocks.append(_box("ejemplo", BOX_TITLES["ejemplo"], []))
            pending_box[0] = len(blocks) - 1
        elif not nested and fold(plain).rstrip(".").strip() in _INTRO_FOLDED:
            blocks.append(f"<h4>{html.escape(plain)}</h4>")
            pending_box[0] = None
        elif pending_box[0] is not None:
            idx = pending_box[0]
            blocks[idx] = blocks[idx].replace("</section>", f"<p>{content}</p></section>")
            pending_box[0] = None
        else:
            blocks.append(f"<p>{content}</p>")

    def flush_para():
        raw = "".join(buf)
        buf.clear()
        raw = re.sub(r"(?<=\w)[-‐][ \t]*\n[ \t]*(?=[a-záéíóúñü])", "", raw)
        fuente_url = None
        while raw.strip():
            if not nested:
                href_m = re.search(r"\\href\{([^{}]+)\}\{\s*(?:Referencias?|Fuente)\s*\}", raw)
                if href_m:
                    fuente_url = re.sub(r"\\(.)", r"\1", href_m.group(1).strip())
                    raw = raw[:href_m.start()] + " " + raw[href_m.end():]
                    continue
                # Etiqueta pegada tras una frase («texto. \textbf{Matiz…}»):
                # cerrar el párrafo previo y tratar la etiqueta aparte.
                split_at = None
                for lm in re.finditer(r"\\(?:noindent\s*)?\\(?:textbf|emph|textit)\s*\{", raw):
                    prefix = raw[:lm.start()]
                    # «texto. \smallskip\noindent\textit{Ejemplo.}»: los
                    # comandos de espaciado no esconden el punto final.
                    core = re.sub(r"(?:\\[a-zA-Z@]+\s*|\s)+$", "", prefix)
                    if not core.strip() or not core.endswith((".", "!", "?", ":")):
                        continue
                    lraw, _ = _braced(raw, raw.rindex("{", lm.start(), lm.end()))
                    if any(fold(clean_title(lraw)).strip().startswith(k) for k in _LABEL_KINDS):
                        split_at = lm.start()
                        break
                if split_at is not None:
                    _emit_para(raw[:split_at])
                    raw = raw[split_at:]
                    continue
            _emit_para(raw)
            break
        if fuente_url:
            blocks.append(f'<p class="fuente">Fuente: <code>{html.escape(fuente_url)}</code></p>')

    i = 0
    while i < len(text):
        if text[i] == "\n":
            m = re.match(r"\n[ \t\r]*\n", text[i:])
            if m:
                flush_para()
                i += m.end()
                continue
        c = text[i]
        if c != "\\":
            buf.append(c)
            i += 1
            continue
        m = _BEGIN_RE.match(text, i)
        if m:
            flush_para()
            envname = m.group(1).strip()
            inner, after = _matching_end(text, m.end(), envname)
            new_blocks = _env_blocks(envname, inner, esquema_title, nested=nested)
            if pending_box[0] is not None and new_blocks:
                idx = pending_box[0]
                blocks[idx] = blocks[idx].replace(
                    "</section>", "".join(new_blocks[:1]) + "</section>")
                blocks.extend(new_blocks[1:])
            else:
                blocks.extend(new_blocks)
            pending_box[0] = None
            i = after
            continue
        m = _END_RE.match(text, i)
        if m:
            i = m.end()
            continue
        nm = re.match(r"\\([a-zA-Z@]+)\*?", text[i:])
        name = nm.group(1) if nm else None
        if name in HEADING_LEVELS:
            flush_para()
            j = i + nm.end()
            _, j = _optional(text, j)
            args, j = _args(text, j, 1)
            if name.startswith("opoparte"):
                _, j = _args(text, j, 1)
            title = clean_title(args[0]) if args else ""
            if title:
                blocks.append(f"<h4>{html.escape(title)}</h4>")
            i = j
            continue
        if name == "opoidea":
            flush_para()
            args, j = _args(text, i + nm.end(), 1)
            inner_blocks = parse_blocks(args[0]) if args else []
            if inner_blocks:
                blocks.append(_box("clave", "Idea clave", inner_blocks))
            pending_box[0] = None
            i = j
            continue
        if name == "opopregunta":
            flush_para()
            args, j = _args(text, i + nm.end(), 2)
            inner_blocks = parse_blocks(args[0]) if len(args) > 0 else []
            if len(args) > 1:
                ans_blocks = parse_blocks(args[1])
                if ans_blocks:
                    ans = "".join(ans_blocks)
                    if len(ans_blocks) == 1 and ans.startswith("<p>"):
                        ans = ans[3:-4]
                    inner_blocks = inner_blocks + [
                        f'<details class="gt-revelar"><summary>Mostrar respuesta</summary>'
                        f'<div class="gt-respuesta"><p><strong>Respuesta:</strong> {ans}</p></div></details>']
            if inner_blocks:
                blocks.append(_box("examen", "Intenta responder", inner_blocks))
            pending_box[0] = None
            i = j
            continue
        if name == "opoficha":
            flush_para()
            args, j = _args(text, i + nm.end(), 2)
            inner_blocks = parse_blocks(args[1]) if len(args) > 1 else []
            if inner_blocks:
                blocks.append(_box("nota", clean_title(args[0]) if args else "Nota", inner_blocks))
            i = j
            continue
        if name == "opocompara":
            flush_para()
            args, j = _args(text, i + nm.end(), 4)
            inner_blocks = []
            if len(args) > 1:
                inner_blocks += parse_blocks(args[1])
            if len(args) > 2 and clean_title(args[2]):
                inner_blocks.append(f"<p><strong>{inline_html(args[2])}</strong></p>")
            if len(args) > 3:
                inner_blocks += parse_blocks(args[3])
            if inner_blocks:
                blocks.append(_box("esquema", clean_title(args[0]) if args else "Esquema", inner_blocks))
            i = j
            continue
        if name == "par":
            flush_para()
            i += nm.end()
            continue
        if name in ("clearpage", "newpage", "nopagebreak", "pagebreak"):
            flush_para()
            i += nm.end()
            continue
        if name == "needspace":
            flush_para()
            _, j = _args(text, i + nm.end(), 1)
            i = j
            continue
        if name == "caption":
            flush_para()
            _, j = _optional(text, i + nm.end())
            args, j = _args(text, j, 1)
            if args and inline_html(args[0]):
                blocks.append(f"<p><em>{inline_html(args[0])}</em></p>")
            i = j
            continue
        if name == "includegraphics":
            _, j = _optional(text, i + nm.end())
            _, j = _args(text, j, 1)
            i = j
            continue
        if name in ("def", "let", "newcommand", "renewcommand", "providecommand",
                    "newenvironment", "renewenvironment"):
            if "".join(buf).strip():
                flush_para()
            i = _skip_definition(text, i, name)
            continue
        if name == "item":
            flush_para()
            i += nm.end()
            continue
        buf.append(c)
        i += 1
    flush_para()
    return [b for b in blocks
            if not (b.startswith("<section") and "<p>" not in b and "<ul" not in b
                    and "<ol" not in b and "<table" not in b)]


def _segmentar(text):
    """[(cmd_start, body_start, level, title_raw)] hasta el título de parada."""
    heads = []
    i = 0
    while i < len(text):
        if text[i] == "\\":
            m = _BEGIN_RE.match(text, i)
            if m and m.group(1).strip() in VERBATIM_ENVS:
                _, i = _matching_end(text, m.end(), m.group(1).strip())
                continue
            m = _HEADING_RE.match(text, i)
            if m:
                cmd = m.group(1)
                title_raw, j = _braced(text, m.end() - 1)
                if cmd.startswith("opoparte"):
                    j = _skip_ws(text, j)
                    if j < len(text) and text[j] == "{":
                        _, j = _braced(text, j)
                heads.append((i, j, HEADING_LEVELS[cmd], title_raw))
                i = j
                continue
        i += 1
    endpos = len(text)
    doc_end = text.find("\\end{document}")
    if doc_end >= 0:
        endpos = doc_end
    for cmd_start, _, _, title_raw in heads:
        if STOP.match(fold(clean_title(title_raw))):
            endpos = min(endpos, cmd_start)
            break
    heads = [h for h in heads if h[0] < endpos]
    segments = []
    for idx, (cmd_start, body_start, level, title_raw) in enumerate(heads):
        body_end = heads[idx + 1][0] if idx + 1 < len(heads) else endpos
        segments.append({"level": level, "title_raw": title_raw,
                         "body": text[body_start:body_end]})
    return segments, endpos


def _strip_preamble(text):
    s = text
    macros = {"opoportada": 6, "opotemacabecera": 1, "hypersetup": 1,
              "documentclass": 1, "usepackage": 1}
    out = []
    i = 0
    while i < len(s):
        m = re.match(r"\\(opoportada|opotemacabecera|hypersetup|documentclass|usepackage)\b",
                     s[i:])
        b = re.match(r"\\(?:begin|end)\{document\}", s[i:])
        if b:
            i += b.end()
            continue
        if m:
            j = i + m.end()
            _, j = _optional(s, j)
            _, j = _args(s, j, macros[m.group(1)])
            i = j
            continue
        out.append(s[i])
        i += 1
    return "".join(out)


def tema_segments(tex_source):
    """Segmentos de la lectura: [{level, title, key, blocks}]."""
    clean = strip_comments(tex_source or "")
    raw_segments, _ = _segmentar(clean)
    segments = []
    first_cmd = clean.find("\\", 0)
    # texto previo al primer encabezado (tras quitar la portada)
    heads_end = None
    # el preámbulo llega hasta el inicio del primer comando de encabezado
    m = _HEADING_RE.search(clean)
    preamble = _strip_preamble(clean[:m.start()] if m else "")
    pre_blocks = parse_blocks(preamble) if preamble.strip() else []
    if pre_blocks and len(html_to_text("".join(pre_blocks))) > 200:
        segments.append({"level": 4, "title": "", "key": "",
                         "blocks": pre_blocks})
    for seg in raw_segments:
        title = clean_title(seg["title_raw"])
        esquema_title = title if "esquema" in fold(title) else None
        segments.append({"level": seg["level"], "title": title,
                         "key": title_key(title),
                         "blocks": parse_blocks(seg["body"], esquema_title)})
    return segments


def tema_a_html_por_apartado(tex_source):
    """HTML por apartado de nivel 1-2, sin alinear con el PDF."""
    entries = []
    current = None
    for seg in tema_segments(tex_source):
        if seg["level"] <= 2 and seg["title"]:
            current = {"title": seg["title"], "html": ""}
            entries.append(current)
            current["html"] = "".join(seg["blocks"])
        elif current is not None:
            if seg["title"] and seg["blocks"]:
                current["html"] += f"<h4>{html.escape(seg['title'])}</h4>"
            current["html"] += "".join(seg["blocks"])
        elif seg["blocks"]:
            current = {"title": seg["title"], "html": "".join(seg["blocks"])}
            entries.append(current)
    return entries


_INTRO_KEYS = {title_key(t) for t in INTRO}


def _is_intro(seg):
    return seg["key"] in _INTRO_KEYS


_DEPART_RE = re.compile(r"([^\W\d_]{2,})[-‐]\s+([a-záéíóúñü][^\W\d_]*)")
_WORD_TOKEN_RE = re.compile(r"[^\W\d_]+(?:[-‐][^\W\d_]+)*")


def vocabulario_despartir(textos):
    """Palabras genuinas de unos textos, sin contar fragmentos de partición.

    Cada aparición «sílaba- sílaba» se enmascara antes de tokenizar, así
    que un fragmento solo entra como palabra si aparece asentado en otro
    lugar; los compuestos asentados («instancia-fila») entran enteros y
    por partes.
    """
    vocabulario = set()
    for texto in textos or []:
        limpio = _DEPART_RE.sub(" ", texto or "")
        for token in _WORD_TOKEN_RE.findall(limpio):
            folded = token.casefold().replace("‐", "-")
            vocabulario.add(folded)
            vocabulario.update(folded.split("-"))
    return vocabulario


def despartir(texto, vocabulario=None):
    """Une particiones de fin de línea del PDF («ejer- cicio») con seguridad.

    Solo se actúa con minúscula ante el guion y minúscula tras los
    espacios, y nunca ante una conjunción de una letra («anti- y pro-…»)
    ni tras una sigla («UE- serán»). Con vocabulario del propio texto se
    une cuando la unión aparece asentada, se conserva el guion (sin
    espacio) cuando el compuesto aparece asentado o cuando ambos
    fragmentos son palabras asentadas largas, y el resto sigue el
    patrón claro minúscula-guion-espacio-minúscula.
    """
    if not texto:
        return texto or ""

    def repl(match):
        left, right = match.group(1), match.group(2)
        if not left[-1].islower() or len(right) < 2:
            return match.group(0)
        joined = left + right
        if vocabulario is not None:
            if joined.casefold() in vocabulario:
                return joined
            if f"{left}-{right}".casefold() in vocabulario:
                return f"{left}-{right}"
            previo = match.string[max(0, match.start() - 24):match.start() + len(left)]
            if re.search(r"[^\W\d_]+[-‐]\s+[yoeua]\s+[^\W\d_]+$", previo, re.I):
                return f"{left}-{right}"
            if (left.casefold() in vocabulario and right.casefold() in vocabulario
                    and len(left) > 3 and len(right) > 3):
                return f"{left}-{right}"
        return joined

    return _DEPART_RE.sub(repl, texto)


def html_desde_texto(section):
    textos = [str(paragraph) for paragraph in section.get("text") or []]
    vocabulario = vocabulario_despartir(textos)
    values = []
    for paragraph in textos:
        # Partición a final de línea del PDF ya unido («ejer- cicio»):
        # el guion no forma parte de la palabra y se retira.
        value = despartir(" ".join(paragraph.split()), vocabulario)
        if value:
            values.append(value)
    # La partición también puede caer entre dos párrafos del PDF
    # («…ejer-» + «cicio…»): se unen en un solo párrafo, salvo que lo
    # que sigue sea una palabra de una letra («…anti-» + «y pro-…»).
    merged = []
    for value in values:
        left = re.search(r"([^\W\d_]{2,})[-‐]$", merged[-1]) if merged else None
        first = re.match(r"([^\W\d_]+)", value)
        if (left and first and len(first.group(1)) >= 2
                and first.group(1)[0] in "abcdefghijklmnopqrstuvwxyzáéíóúñü"):
            merged[-1] = merged[-1][:-1] + value
        else:
            merged.append(value)
    parts = []
    for value in merged:
        if fold(value).rstrip(".").strip() in _INTRO_FOLDED:
            parts.append(f"<h4>{html.escape(value)}</h4>")
        else:
            parts.append(f"<p>{html.escape(value)}</p>")
    return "".join(parts)


def _split_blocks(blocks, targets):
    total_target = sum(targets) or 1
    result = [[] for _ in targets]
    if not blocks:
        return result
    lengths = [len(html_to_text(b)) for b in blocks]
    total_len = sum(lengths) or len(blocks)
    bounds = []
    acc = 0
    for target in targets:
        acc += target
        bounds.append(acc / total_target)
    cum = 0
    for block, blen in zip(blocks, lengths):
        mid = (cum + blen / 2) / total_len
        idx = next((k for k, bound in enumerate(bounds) if mid < bound), len(bounds) - 1)
        result[idx].append(block)
        cum += blen
    return result


_BLOCK_TAGS = {"p", "ul", "ol", "table", "section", "h4", "pre"}


def _top_blocks(fragment):
    blocks = []
    stack = []
    start = None
    pattern = re.compile(r"<(/?)(p|ul|ol|li|table|section|thead|tbody|tr|h3|h4|pre|code|strong|em|sup|sub)\b[^>]*>")
    for m in pattern.finditer(fragment):
        closing, tag = bool(m.group(1)), m.group(2)
        if not closing:
            if not stack and start is None and tag in _BLOCK_TAGS:
                start = m.start()
            stack.append(tag)
        else:
            if tag in stack:
                while stack and stack[-1] != tag:
                    stack.pop()
                if stack:
                    stack.pop()
            if not stack and start is not None:
                blocks.append(fragment[start:m.end()])
                start = None
    if start is not None:
        blocks.append(fragment[start:])
    return blocks


def _unit_expand(block):
    m = re.match(r'<section class="box" data-box="([^"]+)"><h3>(.*?)</h3>(.*)</section>$', block, re.S)
    if m:
        head = f'<section class="box" data-box="{m.group(1)}"><h3>{m.group(2)}</h3>'
        out = []
        for inner in _top_blocks(m.group(3)):
            for frag, search in _unit_expand(inner):
                out.append((head + frag + "</section>", search))
        return out or [(block, html_to_text(block))]
    if block.startswith("<table"):
        thead_m = re.search(r"<thead>(.*?)</thead>", block, re.S)
        thead = f"<thead>{thead_m.group(1)}</thead>" if thead_m else ""
        rest = block[thead_m.end():] if thead_m else block
        rows = re.findall(r"<tr>.*?</tr>", rest, re.S)
        if not rows:
            return [(block, html_to_text(block))]
        return [(f'<table class="tabla">{thead}<tbody>{row}</tbody></table>',
                 html_to_text(row)) for row in rows]
    m = re.match(r"<(ul|ol)>(.*)</\1>$", block, re.S)
    if m:
        items = [x for x in _top_blocks(m.group(2)) if x.startswith("<li>")]
        if items:
            return [(f"<{m.group(1)}>{item}</{m.group(1)}>", html_to_text(item))
                    for item in items]
    return [(block, html_to_text(block))]


def _split_blocks_aligned(blocks, texts):
    """Reparte los bloques entre apartados con continuación alineando
    el texto de cada unidad con el ``text`` de cada miembro, en orden."""
    from bisect import bisect_right

    units = []
    for block in blocks:
        units.extend(_unit_expand(block))
    result = [[] for _ in texts]
    if not units:
        return result
    tokens_all = []
    member_of = []
    for idx, text in enumerate(texts):
        toks = re.findall(r"[a-z0-9]+", fold(text))
        tokens_all.extend(toks)
        member_of.extend([idx] * len(toks))
    if not tokens_all:
        targets = [len(t) for t in texts]
        return _split_blocks(blocks, targets)
    starts = []
    pos = 0
    for tok in tokens_all:
        starts.append(pos)
        pos += len(tok) + 1
    joined = " ".join(tokens_all)
    cursor = 0
    for frag, search in units:
        utoks = re.findall(r"[a-z0-9]+", fold(search))
        member = None
        for off in range(0, min(6, max(0, len(utoks) - 2))):
            seq = " ".join(utoks[off:off + 3])
            found = joined.find(seq, cursor)
            if found >= 0:
                member = member_of[bisect_right(starts, found) - 1]
                cursor = found + len(seq)
                break
        if member is None:
            tok_idx = min(bisect_right(starts, cursor) - 1, len(member_of) - 1)
            member = member_of[max(0, tok_idx)]
        result[member].append(frag)
    return result


def aplicar_html(sections, tex_source):
    """Rellena ``section['html']`` conservando id, orden y ``text``."""
    segs = tema_segments(tex_source)
    groups = []
    for section in sections:
        bk = base_key(section.get("title", ""))
        if (groups and bk and bk == groups[-1]["base"]
                and "continuacion" in fold(section.get("title", ""))):
            groups[-1]["sections"].append(section)
        else:
            groups.append({"base": bk, "sections": [section]})
    group_blocks = [[] for _ in groups]
    matched = [False] * len(groups)
    pointer = 0
    skipping = False
    prev_gi = None
    prefix = []

    def append_seg(gi, seg, with_h4):
        if with_h4 and seg["title"] and seg["blocks"]:
            group_blocks[gi].append(f"<h4>{html.escape(seg['title'])}</h4>")
        group_blocks[gi].extend(seg["blocks"])

    def find_from(start, key):
        return next((idx for idx in range(start, len(segs))
                     if segs[idx]["key"] and segs[idx]["key"] == key), None)

    for gi, group in enumerate(groups):
        next_key = groups[gi + 1]["base"] if gi + 1 < len(groups) else None
        j = find_from(pointer, group["base"]) if group["base"] else None
        if j is None and group["base"]:
            j = find_from(0, group["base"])
        if j is not None:
            if j >= pointer:
                for si in range(pointer, j):
                    seg = segs[si]
                    if seg["level"] <= 2 and seg["key"] and not _is_intro(seg):
                        skipping = True
                        continue
                    if skipping:
                        continue
                    if prev_gi is not None:
                        append_seg(prev_gi, seg, with_h4=seg["level"] >= 3)
                    else:
                        prefix.append(seg)
                pointer = j
            matched[gi] = True
            skipping = False
            for seg in prefix:
                append_seg(gi, seg, with_h4=seg["level"] >= 3)
            prefix = []
            append_seg(gi, segs[j], with_h4=False)
            pointer = j + 1
            while pointer < len(segs):
                seg = segs[pointer]
                if seg["key"] and next_key and seg["key"] == next_key:
                    break
                if seg["level"] <= 2 and seg["key"] and not _is_intro(seg):
                    break
                if seg["level"] <= 2 and _is_intro(seg):
                    group_blocks[gi].extend(seg["blocks"])
                    pointer += 1
                    continue
                append_seg(gi, seg, with_h4=True)
                pointer += 1
        prev_gi = gi

    stats = {"apartados": len(sections), "con_tex": 0, "desde_texto": 0}
    for gi, group in enumerate(groups):
        targets = [len(html_to_text(" ".join(s.get("text") or [])))
                   for s in group["sections"]]
        if len(group["sections"]) == 1:
            parts = [group_blocks[gi] if matched[gi] else []]
        else:
            texts = [" ".join(s.get("text") or []) for s in group["sections"]]
            parts = _split_blocks_aligned(group_blocks[gi] if matched[gi] else [], texts)
        for section, target, blocks in zip(group["sections"], targets, parts):
            value = "".join(blocks)
            if not html_to_text(value) or (target and len(html_to_text(value)) < 0.5 * target):
                section["html"] = html_desde_texto(section)
                stats["desde_texto"] += 1
            else:
                section["html"] = value
                stats["con_tex"] += 1
    return stats
