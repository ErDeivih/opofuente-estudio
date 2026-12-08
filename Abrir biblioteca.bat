@echo off
chcp 65001 >nul
rem Biblioteca de Opofuente: temario en PDF, test por tema y bandeja de recursos nuevos.
pushd "%~dp0" || exit /b 1
where py.exe >nul 2>&1
if not errorlevel 1 (
    py.exe -3 -B biblioteca\herramientas\servidor_biblioteca.py --puerto 8768
) else (
    python.exe -B biblioteca\herramientas\servidor_biblioteca.py --puerto 8768
)
set "resultado=%errorlevel%"
popd
if not "%resultado%"=="0" (
    echo.
    echo La biblioteca no se ha podido abrir. El detalle del error se muestra arriba.
    pause
)
exit /b %resultado%
