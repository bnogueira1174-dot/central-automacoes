#!/bin/sh
# Cria "Painel Aliest.app" em ~/Applications. Rodar de novo se a pasta do projeto mudar.
set -e
P="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$HOME/Applications"
osacompile -o "$HOME/Applications/Painel Aliest.app" \
  -e "do shell script \"cd '$P' && if curl -s -o /dev/null http://localhost:8765; then open http://localhost:8765; else nohup .venv/bin/python -m streamlit run painel.py > logs/painel.log 2>&1 & fi\""
echo "Criado: $HOME/Applications/Painel Aliest.app"
