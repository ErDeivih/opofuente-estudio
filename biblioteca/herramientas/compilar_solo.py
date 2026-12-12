"""Compila un tema en su carpeta (2 pasadas XeLaTeX) sin tocar índices ni copiar el PDF a biblioteca/pdf.

Uso: python compilar_solo.py <tema>
Imprime OK o el primer error de LaTeX, el número de páginas y los desbordamientos horizontales graves.
Es seguro ejecutarlo en paralelo para temas distintos.
"""
import re
import sys

import construir_temario as ct


def main():
    t = sys.argv[1]
    dirs = list(ct.TEX.glob(f"*/{t}"))
    if not dirs:
        print(f"ERROR tema desconocido: {t}")
        sys.exit(2)
    dirt = dirs[0]
    ok, log = ct.compilar(dirt, "tema")
    if not ok:
        print("ERROR de compilación:\n" + log)
        sys.exit(1)
    lg = (dirt / "tema.log").read_text(encoding="utf-8", errors="replace")
    graves = [m for m in re.findall(r"Overfull \\hbox \((\d+\.?\d*)pt too wide\)", lg) if float(m) > 20]
    paginas = ct.datos_pdf(dirt / "tema.pdf").get("paginas")
    print(f"OK {t}: {paginas} páginas; desbordamientos horizontales >20pt: {len(graves)}")


if __name__ == "__main__":
    main()
