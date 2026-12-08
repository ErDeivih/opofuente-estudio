@echo off
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
where py.exe >nul 2>&1
if not errorlevel 1 (
    py.exe -3 -B herramientas\servir_estudio.py
) else (
    python.exe -B herramientas\servir_estudio.py
)
set "resultado=%errorlevel%"
popd
if not "%resultado%"=="0" (
    echo.
    echo Opofuente no se ha podido abrir. El detalle del error se muestra arriba.
    pause
)
exit /b %resultado%
