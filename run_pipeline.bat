@echo off
chcp 65001 >nul
title Pipeline VPMI DROM

echo ============================================================
echo  PIPELINE VPMI DROM - Mise a jour des donnees Power BI
echo ============================================================
echo.

cd /d "%~dp0"

echo Lancement du pipeline...
echo.

"env\Scripts\python.exe" run_pipeline.py

echo.
if %ERRORLEVEL% EQU 0 (
    echo Pipeline termine avec succes.
    echo Les tables sont disponibles dans output_data/
) else (
    echo ERREUR : le pipeline a echoue. Verifiez les logs dans logs/
)

echo.
pause
