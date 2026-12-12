import re

from recorrido_estudio import _con_html_lectura
from tex_a_html import (aplicar_html, despartir, html_desde_texto, inline_html,
                        parse_blocks, tema_a_html_por_apartado, vocabulario_despartir)


def blocks(tex):
    return "".join(parse_blocks(tex))


def test_boxes_map_environment_names_and_titles():
    html = blocks(
        "\\begin{definicion}Una \\textbf{cosa}.\\end{definicion}\n"
        "\\begin{clave}[Mi clave]Recuerda esto.\\end{clave}\n"
        "\\begin{trampa}Ojo con esto.\\end{trampa}\n"
        "\\begin{ejemplo}Un caso concreto.\\end{ejemplo}\n"
        "\\begin{nota}Un detalle.\\end{nota}\n"
        "\\begin{dato}Dato que cae.\\end{dato}\n"
        "\\begin{recuerda}No lo olvides.\\end{recuerda}\n"
        "\\begin{repaso}Para memorizar tres.\\end{repaso}\n"
        "\\begin{mnemotecnia}Regla corta.\\end{mnemotecnia}\n")
    assert 'data-box="definicion"><h3>Definición</h3>' in html
    assert 'data-box="clave"><h3>Mi clave</h3>' in html
    assert 'data-box="trampa"><h3>Trampa habitual</h3>' in html
    assert 'data-box="ejemplo"><h3>Ejemplo práctico</h3>' in html
    assert 'data-box="nota"><h3>Nota</h3>' in html
    assert 'data-box="dato"><h3>Dato que cae</h3>' in html
    assert 'data-box="recuerda"><h3>Recuerda</h3>' in html
    assert 'data-box="repaso"><h3>Para memorizar</h3>' in html
    assert 'data-box="mnemotecnia"><h3>Regla mnemotécnica</h3>' in html
    assert "<strong>cosa</strong>" in html


def test_opoidea_is_clave_and_opopregunta_is_examen_with_answer():
    html = blocks("\\opoidea{La idea \\emph{clave}.}\n"
                  "\\opopregunta{¿Quién declara?}{El Congreso.}\n")
    assert 'data-box="clave"><h3>Idea clave</h3><p>La idea <em>clave</em>.</p>' in html
    assert 'data-box="examen"><h3>Intenta responder</h3>' in html
    assert "<p>¿Quién declara?</p>" in html
    assert '<details class="gt-revelar"><summary>Mostrar respuesta</summary>' in html
    assert "<p><strong>Respuesta:</strong> El Congreso.</p>" in html


def test_matiz_and_como_preguntan_leads_become_examen_boxes():
    html = blocks("\\noindent\\textbf{Matiz de examen.} Distingue A de B.\n\n"
                  "\\textbf{Cómo preguntan en el examen.} Lo preguntan así.\n")
    assert 'data-box="examen"><h3>Matiz de examen</h3><p>Distingue A de B.</p>' in html
    assert 'data-box="examen"><h3>Cómo preguntan en el examen</h3>' in html


def test_matiz_title_only_merges_the_next_paragraph():
    html = blocks("\\noindent\\textbf{Matiz de examen.}\\par\nEl cuerpo del matiz.\n")
    assert ('data-box="examen"><h3>Matiz de examen</h3>'
            "<p>El cuerpo del matiz.</p></section>") in html


def test_bold_lead_paragraph_becomes_h4():
    html = blocks("\\noindent\\textbf{Tres niveles de protección}\\par\\smallskip\n"
                  "El artículo obliga a todos.\n")
    assert "<h4>Tres niveles de protección</h4>" in html
    assert "<p>El artículo obliga a todos.</p>" in html


def test_lists_nested_and_description_labels():
    html = blocks(
        "\\begin{itemize}\\item Uno \\begin{enumerate}\\item Primero\\end{enumerate}\n"
        "\\item Dos\\end{itemize}\n"
        "\\begin{description}\\item[Filtrado] Decide puertos.\\end{description}\n")
    assert "<ul><li><p>Uno</p><ol><li>Primero</li></ol></li><li>Dos</li></ul>" in html
    assert "<ul><li><strong>Filtrado:</strong> Decide puertos.</li></ul>" in html


def test_tabularx_booktabs_becomes_table_with_thead():
    html = blocks(
        "\\begin{tabularx}{\\linewidth}{@{}p{.5\\linewidth}X@{}}\n"
        "\\toprule\nColumna A & Columna B \\\\\n\\midrule\n"
        "Uno & \\textbf{dos} \\\\\nTres & cuatro \\\\\n\\bottomrule\n"
        "\\end{tabularx}\n")
    assert html == ('<table class="tabla"><thead><tr><th>Columna A</th><th>Columna B</th></tr></thead>'
                    "<tbody><tr><td>Uno</td><td><strong>dos</strong></td></tr>"
                    "<tr><td>Tres</td><td>cuatro</td></tr></tbody></table>")


def test_longtable_drops_repeated_head_and_keeps_multicolumn():
    html = blocks(
        "\\begin{longtable}[]{@{}p{.5\\linewidth}p{.5\\linewidth}@{}}\n"
        "\\toprule\n\\multicolumn{2}{@{}p{\\linewidth}@{}}{Encabezado} \\\\\n\\midrule\n"
        "\\endhead\n\\bottomrule\n\\endlastfoot\n"
        "A & B \\\\\nC & D \\\\\n\\bottomrule\n\\end{longtable}\n")
    assert 'colspan="2"' in html
    assert "<td>A</td><td>B</td>" in html and "<td>C</td><td>D</td>" in html
    assert "Encabezado" in html


def test_inline_emphasis_code_links_and_escapes():
    assert inline_html("\\textbf{a} \\emph{b} \\hl{c} \\opoimp{d}") == \
        "<strong>a</strong> <em>b</em> <strong>c</strong> <strong>d</strong>"
    assert inline_html("\\href{https://ejemplo.test/x}{texto visible}") == "texto visible"
    assert inline_html("\\texttt{a \\&\\& b}") == "<code>a &amp;&amp; b</code>"
    assert inline_html("100\\% de \\$5 y a\\_b") == "100% de $5 y a_b"
    assert inline_html("``cita'' -- guion --- largo") == "«cita» – guion — largo"
    assert inline_html("\\url{https://x.test/a_b}") == "<code>https://x.test/a_b</code>"
    assert inline_html("a < b & x > y") == "a &lt; b &amp; x &gt; y"
    assert "<script" not in inline_html("\\textbf{<script>}") or "&lt;script&gt;" in inline_html("<script>")


def test_inline_accents_math_and_symbols():
    assert inline_html("\\'a \\`e \\\"o \\c{c} \\i") == "á è ö ç i"
    assert inline_html("$x^2$ y $a_{n}$") == "x<sup>2</sup> y a<sub>n</sub>"
    assert inline_html("\\textgreater{} 5 \\textbar$x$") == "&gt; 5 |x"


def test_verbatim_and_comments():
    html = blocks("% un comentario con \\textbf{trampa}\n"
                  "Texto 100\\% visible.\n\n"
                  "\\begin{verbatim}\nif a < b:  # % no es comentario\n    pass\n\\end{verbatim}\n")
    assert "trampa" not in html
    assert "<p>Texto 100% visible.</p>" in html
    assert "<pre><code>if a &lt; b:  # % no es comentario\n    pass</code></pre>" in html


def test_paragraphs_join_lines_and_hyphenated_breaks():
    html = blocks("Primera línea de un capí-\ntulo largo sin salto.\n\n"
                  "Segundo párrafo\ncon dos líneas.\n")
    assert html == ("<p>Primera línea de un capítulo largo sin salto.</p>"
                    "<p>Segundo párrafo con dos líneas.</p>")


def test_reading_stops_at_desarrollo_completo():
    entries = tema_a_html_por_apartado(
        "\\opoparte{Repaso}{}Dentro.\n"
        "\\opoparte{Desarrollo completo}{}Fuera del HTML.\n"
        "Más fuera.\n")
    assert len(entries) == 1
    assert entries[0]["title"] == "Repaso"
    assert "Fuera" not in entries[0]["html"]


def test_deep_headings_become_h4_inside_the_section():
    entries = tema_a_html_por_apartado(
        "\\section{Tema}\\subsubsection{Artículo 1}Texto del artículo.\n")
    assert entries == [{"title": "Tema",
                        "html": "<h4>Artículo 1</h4><p>Texto del artículo.</p>"}]


def section(sid, title, text):
    return {"id": sid, "title": title, "text": text}


def test_aplicar_html_preserves_ids_order_and_text():
    sections = [section("a1", "Primero", ["Texto previo uno."]),
                section("b2", "Segundo", ["Texto previo dos."])]
    tex = ("\\section{Primero}Uno \\textbf{fuerte}.\n"
           "\\section{Segundo}Dos con \\begin{trampa}trampa\\end{trampa} final.\n")
    stats = aplicar_html(sections, tex)
    assert [s["id"] for s in sections] == ["a1", "b2"]
    assert sections[0]["text"] == ["Texto previo uno."]
    assert "<strong>fuerte</strong>" in sections[0]["html"]
    assert 'data-box="trampa"' in sections[1]["html"]
    assert stats == {"apartados": 2, "con_tex": 2, "desde_texto": 0}


def test_aplicar_html_splits_continuations_by_aligned_text():
    long_a = " ".join(f"alfa{i} bravo{i} charlie{i}" for i in range(30))
    long_b = " ".join(f"delta{i} eco{i} foxtrot{i}" for i in range(30))
    sections = [section("c1", "Resumen largo", [long_a]),
                section("c2", "Resumen largo · continuación 2", [long_b])]
    tex = "\\section{Resumen largo}\n" + long_a + "\n\n" + long_b + "\n"
    aplicar_html(sections, tex)
    assert "alfa0" in sections[0]["html"] and "foxtrot29" not in sections[0]["html"]
    assert "delta0" in sections[1]["html"] and "alfa29" not in sections[1]["html"]


def test_aplicar_html_falls_back_to_text_when_no_segment_matches():
    sections = [section("x1", "Inventado", ["Contenido <real> & único."])]
    stats = aplicar_html(sections, "\\section{Otro}Texto distinto sin relación alguna.\n")
    assert sections[0]["html"] == "<p>Contenido &lt;real&gt; &amp; único.</p>"
    assert stats["desde_texto"] == 1


def test_aplicar_html_drops_sections_absent_from_the_pdf_route():
    sections = [section("m1", "Mapas mentales", ["Pie del mapa."]),
                section("t1", "Título elegido", ["Texto del título elegido con detalle."])]
    tex = ("\\opoparte{Mapas mentales}{}\\includegraphics{mapa.jpg}\n"
           "\\subsection{Descartado}\\subsubsection{Detalle descartado}Texto descartado.\n"
           "\\subsection{Título elegido}Texto del título elegido con detalle.\n")
    stats = aplicar_html(sections, tex)
    assert sections[0]["html"] == "<p>Pie del mapa.</p>"
    assert "descartado" not in sections[1]["html"].casefold()
    assert stats["desde_texto"] == 1


def test_con_html_lectura_reads_the_tex_of_the_topic(tmp_path):
    tex_dir = tmp_path / "tex" / "tai-2026" / "b1-t01"
    tex_dir.mkdir(parents=True)
    (tex_dir / "tema.tex").write_text(
        "\\section{Primero}Texto \\textbf{desde el tex}.\n", encoding="utf-8")
    sections = [{"id": "a1", "title": "Primero", "text": ["Texto previo."]}]
    _con_html_lectura(tmp_path, {"id": "b1-t01", "program": "tai-2026"}, sections)
    assert "<strong>desde el tex</strong>" in sections[0]["html"]
    # Sin .tex: el HTML se genera desde text y no se lanza excepción.
    _con_html_lectura(tmp_path, {"id": "b9-t99", "program": "tai-2026"}, sections)
    assert sections[0]["html"] == "<p>Texto previo.</p>"


def test_ejemplo_lead_becomes_ejemplo_box():
    html = blocks("\\noindent\\textbf{Ejemplo.} Un complemento del 33\\%.\n")
    assert 'data-box="ejemplo"><h3>Ejemplo práctico</h3><p>Un complemento del 33%.</p>' in html
    assert "<p><strong>Ejemplo.</strong>" not in html


def test_ejemplo_title_only_merges_next_paragraph():
    html = blocks("\\textbf{Ejemplo:}\\par\nEl caso concreto.\n")
    assert ('data-box="ejemplo"><h3>Ejemplo práctico</h3>'
            "<p>El caso concreto.</p></section>") in html
    assert "<p><strong>Ejemplo:</strong></p>" not in html


def test_matiz_glued_after_sentence_splits_into_box():
    html = blocks("Texto previo del párrafo. \\noindent\\textbf{Matiz de examen.} "
                  "Distingue A de B.\n")
    assert "<p>Texto previo del párrafo.</p>" in html
    assert 'data-box="examen"><h3>Matiz de examen</h3><p>Distingue A de B.</p>' in html


def test_ejemplo_inside_list_item_stays_strong_lead():
    html = blocks("\\begin{itemize}\\item \\textbf{Ejemplo:} el bus PCI.\n"
                  "\\item \\textbf{Las claves:}\\par\\smallskip\n"
                  "Primero esto.\\end{itemize}\n")
    assert 'data-box="ejemplo"' not in html
    assert "<h4>" not in html
    assert "<strong>Ejemplo:</strong> el bus PCI." in html


def test_href_referencia_becomes_fuente_foot():
    html = blocks("La firma queda así. \\quad\\href{https://www.boe.es/x}{Referencia}\n")
    assert html == ('<p>La firma queda así.</p>'
                    '<p class="fuente">Fuente: <code>https://www.boe.es/x</code></p>')


def test_referencia_lead_becomes_fuente():
    html = blocks("\\emph{Referencia:} Pregunta 37 del examen TAI 2017.\n")
    assert html == '<p class="fuente">Fuente: Pregunta 37 del examen TAI 2017.</p>'


def test_nested_strong_is_unwrapped():
    html = blocks("\\hl{\\textbf{Integridad Referencial}: \"valor exacto\".}\n")
    assert "<strong><strong>" not in html
    assert '<strong>Integridad Referencial: &quot;valor exacto&quot;.</strong>' in html


def test_bold_first_row_without_rule_becomes_thead():
    html = blocks(
        "\\begin{tabularx}{\\linewidth}{XXX}\n"
        "\\textbf{Formato} & \\textbf{Dimensiones} & \\textbf{Características} \\\\\n"
        "\\textbf{ATX} & 30,5cm & Estándar. \\\\\n"
        "\\end{tabularx}\n")
    assert "<thead><tr><th>Formato</th><th>Dimensiones</th><th>Características</th></tr></thead>" in html
    assert "<tbody><tr><td><strong>ATX</strong></td>" in html


def test_headerless_data_table_keeps_no_thead():
    html = blocks(
        "\\begin{tabularx}{\\linewidth}{XX}\n"
        "31 de octubre de 1978 & Aprobada en las Cortes \\\\\n"
        "6 de diciembre de 1978 & Ratificada en referéndum \\\\\n"
        "\\end{tabularx}\n")
    assert "<thead>" not in html and "<tbody>" in html


def test_html_desde_texto_rejoins_hyphenated_words():
    value = html_desde_texto({"text": ["en el ejer- cicio de sus funciona- miento."]})
    assert value == "<p>en el ejercicio de sus funcionamiento.</p>"


def test_html_desde_texto_intro_heading_becomes_h4():
    value = html_desde_texto({"text": ["Esquema y claves"]})
    assert value == "<h4>Esquema y claves</h4>"


def test_ejemplo_colon_outside_braces_merges_next_paragraph():
    html = blocks("\\textbf{Ejemplo}:\\par\n\nEl bus PCI cuenta esto.\n")
    assert ('data-box="ejemplo"><h3>Ejemplo práctico</h3>'
            "<p>El bus PCI cuenta esto.</p></section>") in html


def test_plain_ejemplo_label_swallows_following_list():
    html = blocks("Ejemplo:\n\\begin{itemize}\\item runlevel 3\\end{itemize}\n")
    assert 'data-box="ejemplo"' in html and "<li>runlevel 3</li>" in html
    assert "<p>Ejemplo:</p>" not in html


def test_html_desde_texto_rejoins_hyphen_across_paragraphs():
    value = html_desde_texto({"text": ["en el ejer-", "cicio de sus competencias."]})
    assert value == "<p>en el ejercicio de sus competencias.</p>"


def test_italic_ejemplo_and_matiz_leads_become_boxes():
    html = blocks("Texto previo. \\smallskip\\noindent\\textit{Ejemplo.} "
                  "Si se deniega un servicio.\n\n"
                  "\\textit{Matiz de examen.} Distingue esto.\n")
    assert "<p>Texto previo.</p>" in html
    assert 'data-box="ejemplo"><h3>Ejemplo práctico</h3><p>Si se deniega un servicio.</p>' in html
    assert 'data-box="examen"><h3>Matiz de examen</h3><p>Distingue esto.</p>' in html
    assert "<em>Ejemplo.</em>" not in html and "<em>Matiz de examen.</em>" not in html


def test_html_desde_texto_escapes_and_joins():
    assert html_desde_texto({"text": [" a  b ", "", "<x>"]}) == \
        "<p>a b</p><p>&lt;x&gt;</p>"
    assert not re.search(r"<script|href=|src=", blocks("\\href{https://x}{y} <script>"))


def test_despartir_une_particiones_del_pdf():
    assert despartir("su ejerci- cio y la pre- gunta") == "su ejercicio y la pregunta"
    assert despartir("del capí‐ tulo segundo") == "del capítulo segundo"
    assert despartir("la Admi- nistración y la Co- ruña") == "la Administración y la Coruña"


def test_despartir_respeta_guiones_legitimos():
    assert despartir("actitudes anti- y aquello") == "actitudes anti- y aquello"
    assert despartir("perteneciente a la UE- serán reconocidos") == \
        "perteneciente a la UE- serán reconocidos"
    texto = "las posiciones anti- y pro- aborto"
    assert despartir(texto, vocabulario_despartir([texto])) == "las posiciones anti- y pro-aborto"


def test_despartir_conserva_el_compuesto_asentado_en_el_texto():
    vocabulario = vocabulario_despartir(
        ["La relación instancia-fila y la clase entidad-tabla del modelo."])
    assert despartir("la entidad- tabla citada", vocabulario) == "la entidad-tabla citada"
    assert despartir("no con- firma el documento",
                     vocabulario_despartir(["con el texto y la firma digital"])) == \
        "no confirma el documento"


def test_html_desde_texto_no_fusiona_ante_conjuncion_de_una_letra():
    value = html_desde_texto({"text": ["posiciones anti-", "y pro- aborto vigente."]})
    assert "antiy" not in value and "posiciones anti-</p>" in value


def test_como_preguntan_con_dos_puntos_fuera_de_llaves():
    html = blocks("\\textbf{Cómo preguntan}: Ubica así los servidores.\n")
    assert html == ('<section class="box" data-box="examen"><h3>Cómo preguntan</h3>'
                    "<p>Ubica así los servidores.</p></section>")


def test_matiz_con_dos_puntos_fuera_y_titulo_solo_fusiona_el_parrafo():
    html = blocks("\\textbf{Matiz de examen}:\\par\nEl cuerpo del matiz.\n")
    assert ('data-box="examen"><h3>Matiz de examen</h3>'
            "<p>El cuerpo del matiz.</p></section>") in html
    assert "<p>:</p>" not in html
